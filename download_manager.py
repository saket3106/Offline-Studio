"""Model downloads: one queue that keeps going whatever page is open, with real progress, pause, resume and cancel.

- A job is one model with all its files (weights, vision part, image encoder...). Jobs run one after another; each file
  uses several connections at once, because one connection to a model host is often capped far below the line speed.
- Progress is kept beside the unfinished file (<file>.part + <file>.part.json), so a pause, a lost connection or a
  restart continues where it stopped. A file is moved into place only after its size and published SHA-256 match.
- The queue is saved in UserData/downloads.json. After a restart unfinished jobs are paused: nothing goes online by itself.

The addresses and checksums come from model_library.CATALOG or from a Hugging Face listing the app read itself
(hub_library); the page only names what to download."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import shutil
import threading
import time
import uuid
from collections import deque
from pathlib import Path

import model_library as ml

MIB = 1024 ** 2
CHUNK = 64 * MIB           # the unit a connection fetches; small enough to keep writes close together on disk
BLOCK = 256 * 1024
CONNECTIONS = 6
SPARE = 512 * MIB          # free space always left on the drive
SAVE_SECONDS = 5
EMIT_SECONDS = 0.4
RETRY_WAITS = (1, 2, 4, 8, 15, 30)
KEEP_FINISHED = 20
ACTIVE = ('queued', 'downloading', 'verifying', 'installing')


class Stopped(Exception):
    """The job was paused or cancelled."""


class RangeIgnored(RuntimeError):
    """The server sent the whole file instead of the part that was asked for."""


def _read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def _write_json(path, value):
    temporary = Path(str(path) + '.tmp')
    temporary.write_text(json.dumps(value), encoding='utf-8')
    os.replace(temporary, path)


class PartFile:
    """An unfinished file and which bytes of it are already there."""

    def __init__(self, final, size, chunk=None):
        self.path = final.with_name(final.name + '.part')
        self.sidecar = final.with_name(final.name + '.part.json')
        self.size = size
        self.lock = threading.Lock()
        self.chunk = chunk or CHUNK
        state = _read_json(self.sidecar, {})
        have = self.path.stat().st_size if self.path.is_file() else 0
        done = state.get('done') if isinstance(state, dict) else None
        if (have and state.get('size') == size and isinstance(done, list) and isinstance(state.get('chunk'), int) and state['chunk'] > 0):
            self.chunk = state['chunk']
            if len(done) == self._count():
                # Never trust more than the file really holds.
                self.done = [max(0, min(int(n), self._length(i), have - i * self.chunk)) for i, n in enumerate(done)]
                return
        # A .part of an older version was written front to back: everything in it counts.
        have = have if not self.sidecar.exists() and have <= size else 0
        self.done = [max(0, min(self._length(i), have - i * self.chunk)) for i in range(self._count())]

    def _count(self):
        return max(1, -(-self.size // self.chunk))

    def _length(self, i):
        return min(self.chunk, self.size - i * self.chunk)

    def total(self):
        return sum(self.done)

    def pending(self):
        return [i for i in range(len(self.done)) if self.done[i] < self._length(i)]

    def restart(self, chunk=None):
        self.chunk = chunk or self.chunk
        self.done = [0] * self._count()

    def save(self):
        with contextlib.suppress(OSError):
            _write_json(self.sidecar, {'size': self.size, 'chunk': self.chunk, 'done': list(self.done)})

    def remove(self):
        self.path.unlink(missing_ok=True)
        self.sidecar.unlink(missing_ok=True)


def _retryable(exc):
    status = getattr(exc, 'status', None)
    return status is None or status in (408, 425, 429) or status >= 500


def _fetch_chunk(spec, part, index, stop, report, connect):
    """Fetch what is missing of one chunk. Returns when it is complete; a short answer raises so the caller retries."""
    offset = index * part.chunk
    start, end = offset + part.done[index], offset + part._length(index) - 1
    whole = len(part.done) == 1 and start == 0
    response, conn = ml._open_download(spec['url'], start, connect, spec['bytes'], end=None if whole else end)
    try:
        if response.status != 206 and start:
            raise RangeIgnored
        if response.status != 206 and not whole:
            raise RangeIgnored
        read = getattr(response, 'read1', response.read)
        with open(part.path, 'r+b') as handle:
            handle.seek(start)
            while part.done[index] < part._length(index):
                if stop.is_set():
                    handle.flush()
                    raise Stopped
                block = read(BLOCK)
                if not block:
                    raise ConnectionError('The connection closed early.')
                if part.done[index] + len(block) > part._length(index):
                    raise ValueError('The server sent more data than expected; the download was stopped.')
                handle.write(block)
                part.done[index] += len(block)
                report(len(block))
    finally:
        conn.close()


def fetch_file(spec, folder, stop=None, report=None, *, connect=None, connections=CONNECTIONS, waits=RETRY_WAITS, verifying=None):
    """Download one file into `folder`, check it and move it into place. Returns the final path.
    `report(n)` gets each received byte count; `verifying(done)` the bytes checked so far."""
    stop = stop or threading.Event()
    report = report or (lambda n: None)
    folder.mkdir(parents=True, exist_ok=True)
    final = folder / spec['file']
    if final.exists():
        raise ValueError(f'{final.name} already exists in {folder}; it was left untouched.')
    part = PartFile(final, spec['bytes'])
    if not part.path.exists():
        part.path.touch()
    restarted = False
    while part.pending():
        try:
            _fetch_parts(spec, part, stop, report, connect, connections, waits)
        except (RangeIgnored, ml.RangeNotSatisfiable):
            # This server cannot continue a file: take it from the start in one piece. The checksum still decides.
            if restarted:
                raise RuntimeError('The server could not send this file. Try again later.') from None
            restarted = True
            report(-part.total())
            part.restart(spec['bytes'])
    digest, checked = hashlib.sha256(), 0
    with open(part.path, 'rb') as handle:
        while block := handle.read(8 * MIB):
            if stop.is_set():
                raise Stopped
            digest.update(block)
            checked += len(block)
            if verifying:
                verifying(checked)
    if checked != spec['bytes'] or digest.hexdigest() != spec['sha256']:
        part.remove()
        report(-spec['bytes'])
        raise RuntimeError(f"{spec['file']} did not match its published checksum, so it was deleted. Try the download again.")
    if spec.get('engine'):
        result = ml._install_engine(spec['engine'], part.path, folder)
        part.remove()
        return result
    os.replace(part.path, final)
    part.remove()
    return str(final)


def _fetch_parts(spec, part, stop, report, connect, connections, waits):
    """Run the connections until every chunk is there, the job is stopped or one fails for good."""
    queue, failure, failed = deque(part.pending()), [], threading.Event()

    class Halt:
        @staticmethod
        def is_set():
            return stop.is_set() or failed.is_set()

    def worker():
        while not Halt.is_set():
            with part.lock:
                if not queue:
                    return
                index = queue.popleft()
            attempt = 0
            while True:
                before = part.done[index]
                try:
                    _fetch_chunk(spec, part, index, Halt, report, connect)
                    break
                except Stopped:
                    return
                except (RangeIgnored, ml.RangeNotSatisfiable, ValueError) as exc:
                    failure.append(exc)
                    failed.set()
                    return
                except Exception as exc:
                    attempt = 0 if part.done[index] > before else attempt
                    if not _retryable(exc) or attempt >= len(waits):
                        failure.append(exc)
                        failed.set()
                        return
                    pause = waits[attempt]
                    attempt += 1
                    until = time.monotonic() + pause
                    while time.monotonic() < until and not Halt.is_set():
                        stop.wait(min(0.2, pause))
                    if Halt.is_set():
                        return

    threads = [threading.Thread(target=worker, name=f'model-download-{n}', daemon=True) for n in range(max(1, min(connections, len(queue))))]
    for thread in threads:
        thread.start()
    saved = time.monotonic()
    while any(thread.is_alive() for thread in threads):
        threads[0].join(0.1) if threads[0].is_alive() else time.sleep(0.05)
        if time.monotonic() - saved >= SAVE_SECONDS:
            saved = time.monotonic()
            part.save()
    part.save()
    if stop.is_set():
        raise Stopped
    if failure:
        raise failure[0]


@contextlib.contextmanager
def keep_awake():
    """Windows does not go to sleep in the middle of a download (the screen still may turn off)."""
    if os.name != 'nt':
        yield
        return
    import ctypes
    call = ctypes.windll.kernel32.SetThreadExecutionState
    call(0x80000001)
    try:
        yield
    finally:
        call(0x80000000)


def friendly_error(exc):
    if isinstance(exc, OSError) and getattr(exc, 'errno', None) == 28:
        return 'The drive is full. Free some space, then resume.'
    if isinstance(exc, (OSError, TimeoutError)) or type(exc).__module__.startswith(('http', 'ssl')):
        return 'The connection was lost. Resume continues from here.'
    return str(exc)[:300] or 'The download stopped.'


class DownloadManager:
    """The queue. Every public method returns at once; one background thread does the work."""

    def __init__(self, directory, root=None, *, emit=None, blocked=None, complete=None, connect=None, disk_fn=None):
        self.store = Path(directory) / 'downloads.json'
        self.root = root or ml.models_root
        self.emit = emit or (lambda snapshot: None)
        self.blocked = blocked or (lambda: None)      # text why going online is not allowed, or None
        self.complete = complete or (lambda job, paths: '')
        self.connect = connect
        self.disk_fn = disk_fn or shutil.disk_usage
        self.lock = threading.RLock()
        self.thread = None
        self.closing = False
        self.samples = deque()
        self.emitted = 0.0
        self.jobs = []
        for job in _read_json(self.store, []) if self.store.is_file() else []:
            if isinstance(job, dict) and job.get('id') and job.get('files'):
                if job.get('state') in ACTIVE:
                    job.update(state='paused', note='Paused when Offline Studio closed')
                self.jobs.append({**job, 'stop': threading.Event()})

    # ---- what the page sees -------------------------------------------------------------------------------------
    def snapshot(self):
        with self.lock:
            rows = []
            for job in self.jobs:
                speed = self._speed() if job['state'] == 'downloading' else 0
                left = max(0, job['total'] - job['done'])
                rows.append({**{k: job.get(k) for k in ('id', 'key', 'name', 'kind', 'source', 'state', 'done', 'total', 'error', 'note', 'added', 'finished', 'checked')},
                             'speed': speed, 'eta': round(left / speed) if speed and left else None,
                             'files': [f['file'] for f in job['files']], 'file': job.get('current') or ''})
            return {'jobs': rows, 'active': sum(1 for r in rows if r['state'] in ACTIVE)}

    def _speed(self):
        """Bytes per second over the last few seconds."""
        now = time.monotonic()
        while self.samples and now - self.samples[0][0] > 6:
            self.samples.popleft()
        if not self.samples:
            return 0
        span = now - self.samples[0][0]
        return round(sum(n for _, n in self.samples) / max(span, 1.0)) if span >= 0.8 else 0

    def _changed(self, save=True):
        with self.lock:
            if save:
                with contextlib.suppress(OSError):
                    self.store.parent.mkdir(parents=True, exist_ok=True)
                    _write_json(self.store, [{k: v for k, v in job.items() if k != 'stop'} for job in self.jobs])
            self.emitted = time.monotonic()
            snapshot = self.snapshot()
        self.emit(snapshot)

    def _job(self, job_id):
        for job in self.jobs:
            if job['id'] == job_id:
                return job
        raise ValueError('This download is no longer in the list.')

    # ---- actions ------------------------------------------------------------------------------------------------
    def add(self, *, key, name, kind, source, files, use=''):
        """Queue a model. files: [{'file','url','bytes','sha256','folder'}]; files already on disk are skipped."""
        refusal = self.blocked()
        if refusal:
            raise ValueError(refusal)
        with self.lock:
            for job in self.jobs:
                if job['key'] == key and job['state'] not in ('done',):
                    return self.resume(job['id'])
            missing = [f for f in files if not (self.root() / f['folder'] / f['file']).is_file()]
            if not files:
                raise ValueError(f'{name} is already on this PC.')
            total = sum(f['bytes'] for f in missing)
            self._room(missing)
            self.jobs = [j for j in self.jobs if j['key'] != key]
            self.jobs.append({'id': uuid.uuid4().hex, 'key': key, 'name': name, 'kind': kind, 'source': source, 'files': [dict(f) for f in files],
                              'state': 'queued', 'done': 0, 'total': total, 'error': '', 'note': '', 'use': use, 'added': time.time(),
                              'finished': None, 'checked': 0, 'current': '', 'stop': threading.Event()})
        self._changed()
        self._start()
        return self.snapshot()

    def _room(self, files):
        """Refuse when the missing part of these files does not fit on the drive."""
        root = self.root()
        root.mkdir(parents=True, exist_ok=True)
        need = 0
        for f in files:
            final = root / f['folder'] / f['file']
            if not final.is_file():
                need += f['bytes'] - PartFile(final, f['bytes']).total()
        free = self.disk_fn(str(root)).free
        if free < need + SPARE:
            raise ValueError(f'Not enough disk space: this needs {ml._size(need)} plus 0.5 GB spare, and {ml._size(free)} is free.')

    def pause(self, job_id):
        with self.lock:
            job = self._job(job_id)
            if job['state'] in ('queued', 'downloading', 'verifying'):
                job['stop'].set()
                job.update(state='paused', note='', error='')
        self._changed()
        return self.snapshot()

    def resume(self, job_id):
        refusal = self.blocked()
        if refusal:
            raise ValueError(refusal)
        with self.lock:
            job = self._job(job_id)
            if job['state'] in ('paused', 'failed'):
                self._room(job['files'])
                job.update(state='queued', error='', note='', stop=threading.Event())
        self._changed()
        self._start()
        return self.snapshot()

    def cancel(self, job_id):
        """Stop and forget the download, and delete its unfinished files (a finished download only leaves the list)."""
        with self.lock:
            job = self._job(job_id)
            job['stop'].set()
            running = job.get('running')
            self.jobs.remove(job)
        if job['state'] != 'done':
            # The connections let go of the file within a moment; the cleanup waits for them off the caller's thread.
            threading.Thread(target=self._discard, args=(job, running), name='download-cleanup', daemon=True).start()
        self._changed()
        return self.snapshot()

    def _discard(self, job, running):
        limit = time.monotonic() + 90
        while running and job.get('running') and time.monotonic() < limit:
            time.sleep(0.1)
        with self.lock:
            kept = {f['file'] for other in self.jobs for f in other['files']}
        for spec in job['files']:
            if spec['file'] in kept:
                continue
            final = self.root() / spec['folder'] / spec['file']
            with contextlib.suppress(OSError):
                final.with_name(final.name + '.part').unlink(missing_ok=True)
                final.with_name(final.name + '.part.json').unlink(missing_ok=True)

    def clear(self):
        with self.lock:
            self.jobs = [j for j in self.jobs if j['state'] != 'done']
        self._changed()
        return self.snapshot()

    def shutdown(self, timeout=3):
        """Closing the app: stop the connections and keep what is already there."""
        with self.lock:
            self.closing = True
            for job in self.jobs:
                if job['state'] in ACTIVE:
                    job['stop'].set()
            thread = self.thread
        if thread and thread.is_alive():
            thread.join(timeout)

    # ---- the worker ---------------------------------------------------------------------------------------------
    def _start(self):
        with self.lock:
            if self.closing or (self.thread and self.thread.is_alive()):
                return
            self.thread = threading.Thread(target=self._run, name='model-downloads', daemon=True)
            self.thread.start()

    def _run(self):
        with keep_awake():
            while True:
                with self.lock:
                    job = next((j for j in self.jobs if j['state'] == 'queued'), None)
                    if job is None or self.closing:
                        self.thread = None
                        return
                    job['running'] = True
                    stop = job['stop']
                try:
                    self._download(job, stop)
                except Stopped:
                    pass
                except Exception as exc:
                    with self.lock:
                        if not stop.is_set():
                            job.update(state='failed', error=friendly_error(exc))
                finally:
                    with self.lock:
                        job['running'] = False
                        job['current'] = ''
                        # Resumed while it was still letting go of its connections.
                self._changed()

    def _download(self, job, stop):
        refusal = self.blocked()
        if refusal:
            raise ValueError(refusal)
        root = self.root()
        finals = [root / f['folder'] / f['file'] for f in job['files']]
        already = [final.is_file() for final in finals]
        with self.lock:
            if stop.is_set():
                raise Stopped
            self.samples.clear()
            # A finished part of a multi-file model counts as done, so the bar never jumps back after a pause.
            job.update(state='downloading', checked=0)
            job['done'] = sum(f['bytes'] if have else PartFile(final, f['bytes']).total()
                              for f, final, have in zip(job['files'], finals, already))
            job['total'] = sum(f['bytes'] for f in job['files'])
        self._changed()

        def report(count):
            with self.lock:
                job['done'] += count
                if count > 0:
                    self.samples.append((time.monotonic(), count))
                due = time.monotonic() - self.emitted >= EMIT_SECONDS
            if due and not stop.is_set():
                self._changed(save=False)

        paths = []
        for spec, final, have in zip(job['files'], finals, already):
            if have:
                paths.append(str(final))
                continue
            with self.lock:
                job['current'] = spec['file']

            def verifying(done, size=spec['bytes']):
                with self.lock:
                    if stop.is_set():
                        return
                    first = job['state'] != 'verifying'
                    job.update(state='verifying', checked=round(done * 100 / size))
                    due = first or time.monotonic() - self.emitted >= EMIT_SECONDS
                if due:
                    self._changed(save=False)
            if spec.get('engine'):
                spec = {**spec, 'engine': ml.catalog_entry(spec['engine'])}
            paths.append(fetch_file(spec, final.parent, stop, report, connect=self.connect, verifying=verifying))
            with self.lock:
                if stop.is_set():
                    raise Stopped
                job.update(state='downloading', checked=0)
                self.samples.clear()
        with self.lock:
            job['state'] = 'installing'
        self._changed(save=False)
        try:
            note = self.complete(job, paths) or ''
        except Exception as exc:
            note = f'Downloaded, but it could not be set up: {str(exc)[:200]}'
        with self.lock:
            job.update(state='done', done=job['total'], finished=time.time(), note=note, error='')
            finished = [j for j in self.jobs if j['state'] == 'done']
            for old in finished[:-KEEP_FINISHED]:
                self.jobs.remove(old)
