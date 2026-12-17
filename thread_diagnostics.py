"""GIL-held bounded diagnostic sampler; no native timed traceback watchdog."""
import sys
import threading
import time
import traceback

class StackSampler:
    def __init__(self,stream,delay=450,repeat=False):
        if delay<=0:raise ValueError('Positive sampling interval required')
        self.stream=stream;self.delay=delay;self.repeat=repeat;self.stop_event=threading.Event();self.samples=0;self.error=None;self.thread=None
    def _run(self):
        try:
            while not self.stop_event.wait(self.delay):
                frames=sys._current_frames()
                try:
                    self.stream.write('PYTHON STACK SNAPSHOT '+str(time.monotonic())+'\n')
                    for tid,frame in list(frames.items())[:32]:
                        if tid!=threading.get_ident():
                            self.stream.write('Thread '+str(tid)+'\n');traceback.print_stack(frame,limit=40,file=self.stream)
                    self.stream.flush();self.samples+=1
                finally:del frames
                if not self.repeat:break
        except BaseException as exc:self.error=repr(exc)
    def __enter__(self):
        if self.thread is not None:raise RuntimeError('Sampler cannot be restarted')
        self.thread=threading.Thread(target=self._run,name='OfflineGPT-owned-stack-sampler',daemon=True)
        try:self.thread.start()
        except BaseException:self.thread=None;raise
        return self
    def __exit__(self,*exc):
        self.stop_event.set();self.thread.join(5)
        if self.thread.is_alive():raise RuntimeError('Owned diagnostic sampler did not stop; retain its output stream')


class ThreadDiagnostics:
    """Own diagnostic file and sampler, preserving an existing fatal handler."""
    def __init__(self,path,interval=20):
        from pathlib import Path
        self.path=Path(path);self.interval=interval;self.stream=None;self.sampler=None;self.owns_fatal=False;self.closed=False
    def start(self):
        import atexit
        import faulthandler
        if self.stream is not None or self.closed:raise RuntimeError('Diagnostic session cannot restart')
        self.path.parent.mkdir(parents=True,exist_ok=True)
        self.stream=self.path.open('a',encoding='utf-8')
        try:
            self.owns_fatal=not faulthandler.is_enabled()
            if self.owns_fatal:faulthandler.enable(file=self.stream)
            self.sampler=StackSampler(self.stream,self.interval,True)
            self.sampler.__enter__();atexit.register(self.close)
            return self
        except BaseException:
            self.close();raise
    def close(self):
        import atexit
        import faulthandler
        if self.closed:return
        try:
            if self.sampler and self.sampler.thread:self.sampler.__exit__(None,None,None)
        except BaseException:
            # A sampler that will not stop keeps its stream, but the process-wide
            # fatal handler must still be released if this object owns it.
            if self.owns_fatal:faulthandler.disable();self.owns_fatal=False
            raise
        if self.owns_fatal:faulthandler.disable();self.owns_fatal=False
        if self.stream:self.stream.close()
        atexit.unregister(self.close);self.closed=True


# ---------------------------------------------------------------------------------------------------------------------
# Run diagnostics (owner 2026-12-01): every run of Offline Studio records slow steps, UI freezes, resource spikes,
# errors and the last 50 actions into UserData/diagnostics/runs/<time>_<session>/ (summary.md + events.jsonl), mirrored
# to diagnostics/latest_run/, so a run can be handed to an AI assistant for debugging. Local files only, no network.
# Cost on the app: a perf_counter pair and a dict update per timed call; files are written by one background thread.
# Never recorded: message text, prompts, transcripts, chat titles or arguments of calls (only names, timings, places).
# ---------------------------------------------------------------------------------------------------------------------
import collections
import contextlib
import functools
import json
import os
import platform
import queue
import re
import shutil
import uuid
from pathlib import Path

FRAME_MS = 16.7          # one frame at 60 Hz
PAGE_PAUSE_MS = 120000  # no page task runs this long: the PC slept in the middle of one
UI_BLOCK_MS = 100        # a synchronous call on the UI thread longer than this is a visible stall
SLOW_MS = 1000           # background work longer than this is slow (unless its category allows more)
CATEGORY_SLOW_MS = {'llm': 20000, 'model': 30000, 'speech': 8000, 'image': 120000, 'worker': 15000, 'startup': 8000}
FREEZE_MS = 300          # the UI thread missed its heartbeat this long: a freeze
HEARTBEAT_MS = 100
# Bridge calls whose time is mostly a Windows file dialog the user is in (the page cannot tell it apart).
DIALOG_METHODS = frozenset({'choosePath', 'exportChats', 'pickAttachment', 'pickLibraryExportFile', 'pickMemoryImportFile', 'saveImage', 'saveTextFile'})
SAMPLE_S = 5             # process memory/CPU
GPU_SAMPLE_S = 30        # nvidia-smi, if present
SUMMARY_S = 60           # summary.md rewritten while running (a crash still leaves a recent one)
KEEP_RUNS = 10
MAX_EVENTS_BYTES = 25 * 1024 * 1024
BREADCRUMBS = 50
_RUN_DIR = re.compile(r'^\d{8}-\d{6}_[0-9a-f]{8}$')
_FULL_MESSAGE_LOGGERS = ('offline_studio.contracts',)
_THIRD_PARTY = {'PySide6', 'shiboken6', 'numpy', 'psutil', 'PIL', 'onnxruntime', 'kokoro_onnx', 'mcp', 'anyio', 'pydantic',
                'pydantic_core', 'docx', 'pptx', 'lxml', 'pymupdf', 'fitz', 'jsonschema', 'httpx', 'httpcore', 'win32', 'pythonwin'}


def _now_ms():
    return round(time.time() * 1000)


def _clip(value, limit=300):
    text = str(value if value is not None else '')
    return text if len(text) <= limit else text[:limit - 1] + '…'


def _norm_message(text):
    """Error identity: numbers, hex ids and quoted values replaced, so the same fault on other data dedupes."""
    text = re.sub(r"'[^']{0,200}'|\"[^\"]{0,200}\"", "'…'", str(text or ''))
    text = re.sub(r'0x[0-9a-fA-F]+|\b[0-9a-f]{8,}\b|\d+(?:\.\d+)?', '#', text)
    return _clip(text, 160)


def frame_place(frames, source_root=None):
    """(place, stack lines) for a list of traceback.FrameSummary: the innermost frame in the app's own source
    (not the standard library or site-packages) is the place."""
    lines = [f'{Path(f.filename).name}:{f.lineno} in {f.name}' for f in frames]
    place = ''
    stdlib = getattr(sys, 'stdlib_module_names', ())
    for f in reversed(frames):
        name = f.filename.replace('\\', '/')
        # The installed exe stores module paths relative ('app.py', 'threading.py'): the standard library is
        # recognised by module name, third-party packages by their folder.
        if 'site-packages' in name or Path(name).stem in stdlib or name.split('/')[0] in _THIRD_PARTY:
            continue
        if source_root and Path(name).is_absolute() and not str(Path(f.filename)).lower().startswith(str(source_root).lower()):
            continue
        place = f'{Path(f.filename).name}:{f.lineno} in {f.name}'
        break
    if not place and frames:
        f = frames[-1]; place = f'{Path(f.filename).name}:{f.lineno} in {f.name}'
    return place, lines[-25:]


class _Span:
    __slots__ = ('diag', 'name', 'category', 'threshold', 'start')

    def __init__(self, diag, name, category, threshold):
        self.diag, self.name, self.category, self.threshold = diag, name, category, threshold

    def __enter__(self):
        self.start = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        self.diag.record_span(self.name, self.category, (time.perf_counter() - self.start) * 1000, ok=exc_type is None,
                              threshold_ms=self.threshold)
        return False


class _NullSpan:
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


_NULL_SPAN = _NullSpan()


class RunDiagnostics:
    """One per process (``DIAG``). Disabled until start(); every method is safe to call when disabled."""

    def __init__(self):
        self.enabled = False
        self.session_id = ''
        self.run_dir = None
        self.root = None
        self.lock = threading.Lock()
        self.queue = queue.SimpleQueue()
        self.stop_event = threading.Event()
        self.summary_due = threading.Event()
        self.main_ident = threading.main_thread().ident
        self.source_root = None
        self._reset()

    def _reset(self):
        self.started_mono = time.monotonic(); self.started_wall = time.time()
        self.spans = {}                      # name -> [category, count, total, max, main_count, over, failures]
        self.calls = {}                      # name -> deque of recent call times (repeated-call detection)
        self.bursts = {}                     # name -> [count of bursts, max calls in 1 s, last flagged]
        self.errors = {}                     # key -> dict
        self.breadcrumbs = collections.deque(maxlen=BREADCRUMBS)
        self.screen = ''
        self.tasks = collections.Counter()
        self.counts = collections.Counter()
        self.freezes = []                    # (duration_ms, screen, tasks, place) longest kept
        self.frontend_long = []              # (duration_ms, screen)
        self.samples = collections.deque(maxlen=1440)   # (t_s, rss_mb, children_mb, cpu, avail_mb)
        self.gpu = {}                        # last {used_mb,total_mb,util,name}
        self.gpu_peak = 0
        self.peaks = {'rss_mb': 0, 'children_mb': 0, 'cpu': 0, 'js_heap_mb': 0}
        self.spikes = []
        self.last_beat = None
        self.waiting = 0                     # native dialogs open right now (file picker, confirm box)
        self.wait_spans = collections.deque(maxlen=20)  # (start, end) perf_counter of recent dialogs on the UI thread
        self.events_bytes = 0
        self.dropped = 0
        self.meta = {}
        self.previous_run = None
        self.status_text = 'running'
        self.closed = False

    # ----------------------------------------------------------------------------------------------- lifecycle
    def start(self, root, *, app_version='', enabled=True, source_root=None, keep=KEEP_RUNS, extra_meta=None):
        """Start a session: create the run folder, rotate old runs, start the writer and watchdog threads."""
        if self.enabled or not enabled:
            return self
        self._reset()
        self.root = Path(root); self.source_root = source_root
        self.session_id = uuid.uuid4().hex[:8]
        stamp = time.strftime('%Y%m%d-%H%M%S', time.localtime(self.started_wall))
        runs = self.root / 'runs'
        runs.mkdir(parents=True, exist_ok=True)
        self.previous_run = self._previous_run(runs)
        self.run_dir = runs / f'{stamp}_{self.session_id}'
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self._rotate(runs, keep)
        self.meta = {'session_id': self.session_id, 'started': time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.started_wall)),
                     'app_version': app_version, 'os': platform.platform(), 'python': platform.python_version(),
                     'frozen': bool(getattr(sys, 'frozen', False)), 'pid': os.getpid(), 'cpu': platform.processor() or platform.machine(),
                     **(extra_meta or {})}
        try:
            import psutil
            self.meta.update(cpu_cores=psutil.cpu_count(logical=False), cpu_threads=psutil.cpu_count(), ram_gb=round(psutil.virtual_memory().total / 1024 ** 3, 1))
        except Exception:
            pass
        self._write_json(self.run_dir / 'run.json', {**self.meta, 'status': 'running'})
        self.enabled = True
        self.stop_event.clear()
        self._native_crash = None
        try:
            import faulthandler
            if not faulthandler.is_enabled():
                self._native_crash = (self.run_dir / 'native_crash.txt').open('w', encoding='utf-8')
                faulthandler.enable(file=self._native_crash)
        except Exception:
            self._native_crash = None
        self.writer = threading.Thread(target=self._writer_loop, name='OfflineStudio-diagnostics-writer', daemon=True)
        self.watchdog = threading.Thread(target=self._watchdog_loop, name='OfflineStudio-diagnostics-watchdog', daemon=True)
        self.writer.start(); self.watchdog.start()
        self.emit('session_start', **{k: v for k, v in self.meta.items() if k in ('app_version', 'os', 'frozen')},
                  previous_run=self.previous_run)
        self.breadcrumb('state', 'app launched')
        return self

    def _previous_run(self, runs):
        """The newest earlier run, and whether it ended cleanly (a run killed or crashed stays 'running')."""
        try:
            dirs = sorted((p for p in runs.iterdir() if p.is_dir() and _RUN_DIR.match(p.name)), key=lambda p: p.name)
            if not dirs:
                return None
            last = dirs[-1]; info = json.loads((last / 'run.json').read_text(encoding='utf-8'))
            crash = last / 'native_crash.txt'
            return {'folder': last.name, 'status': info.get('status', 'unknown'),
                    'native_crash': bool(crash.is_file() and crash.stat().st_size > 0)}
        except Exception:
            return None

    @staticmethod
    def _rotate(runs, keep):
        dirs = sorted((p for p in runs.iterdir() if p.is_dir() and _RUN_DIR.match(p.name)), key=lambda p: p.name)
        for old in dirs[:max(0, len(dirs) - keep)]:
            shutil.rmtree(old, ignore_errors=True)

    def close(self, status='normal exit'):
        """Final summary and run.json status; idempotent. Called on quit, at exit and after a fatal error."""
        if not self.enabled or self.closed:
            return
        self.closed = True; self.status_text = status
        self.breadcrumb('state', 'session end: ' + status)
        self.emit('session_end', status=status, duration_s=round(time.monotonic() - self.started_mono, 1))
        self.stop_event.set()
        for thread in (getattr(self, 'writer', None), getattr(self, 'watchdog', None)):
            if thread is not None and thread.is_alive() and thread is not threading.current_thread():
                thread.join(3)
        self._drain()
        self.write_summary(final=True)
        self._write_json(self.run_dir / 'run.json', {**self.meta, 'status': status, 'ended': time.strftime('%Y-%m-%d %H:%M:%S')})
        self._mirror(full=True)
        try:
            if self._native_crash is not None:
                import faulthandler
                faulthandler.disable(); self._native_crash.close()
                path = self.run_dir / 'native_crash.txt'
                if path.stat().st_size == 0:
                    path.unlink()
        except Exception:
            pass

    def set_enabled(self, on, root=None, **start_kw):
        """Settings switch: off stops collecting now (files stay); on starts a new session."""
        if on and not self.enabled:
            self.closed = False
            return self.start(root or self.root, **start_kw)
        if not on and self.enabled:
            self.close('turned off in Settings'); self.enabled = False
        return self

    # ----------------------------------------------------------------------------------------------- recording
    def emit(self, event_type, **fields):
        if not self.enabled:
            return
        event = {'ts': _now_ms(), 't_ms': round((time.monotonic() - self.started_mono) * 1000), 'type': event_type}
        if self.screen and 'screen' not in fields:
            event['screen'] = self.screen
        event.update(fields)
        self.queue.put(event)

    def span(self, name, category='op', threshold_ms=None):
        """with DIAG.span('store.load_chats', 'db'): ...  (a no-op object when disabled)"""
        return _Span(self, name, category, threshold_ms) if self.enabled else _NULL_SPAN

    def timed(self, name=None, category='op', threshold_ms=None):
        """Decorator form of span()."""
        def wrap(fn):
            label = name or getattr(fn, '__qualname__', getattr(fn, '__name__', 'call'))

            @functools.wraps(fn)
            def inner(*args, **kwargs):
                if not self.enabled:
                    return fn(*args, **kwargs)
                start = time.perf_counter(); ok = False
                try:
                    out = fn(*args, **kwargs); ok = True
                    return out
                finally:
                    self.record_span(label, category, (time.perf_counter() - start) * 1000, ok=ok, threshold_ms=threshold_ms)
            inner.__diagnostics_wrapped__ = True
            return inner
        return wrap

    def record_span(self, name, category, ms, ok=True, threshold_ms=None, main=None, count=1, total=None, max_ms=None, burst=True):
        if not self.enabled:
            return
        main = threading.get_ident() == self.main_ident if main is None else main
        if main and count == 1 and self.wait_spans and total is None and max_ms is None:
            ms = max(0.0, ms - self._waited_ms(ms))  # time the user spent in a Windows dialog is not a slow call
        total = ms if total is None else total; max_ms = ms if max_ms is None else max_ms
        limit = threshold_ms or (UI_BLOCK_MS if main else CATEGORY_SLOW_MS.get(category, SLOW_MS))
        now = time.monotonic()
        with self.lock:
            row = self.spans.get(name)
            if row is None:
                row = self.spans[name] = [category, 0, 0.0, 0.0, 0, 0, 0]
            row[1] += count; row[2] += total; row[3] = max(row[3], max_ms)
            if main:
                row[4] += count
            if max_ms > limit:
                row[5] += 1
            if not ok:
                row[6] += 1
            if count == 1 and burst:
                recent = self.calls.get(name)
                if recent is None:
                    recent = self.calls[name] = collections.deque(maxlen=40)
                recent.append(now)
                if len(recent) >= 25 and now - recent[0] < 1.0:
                    burst = self.bursts.setdefault(name, [0, 0, 0.0])
                    burst[1] = max(burst[1], len(recent))
                    if now - burst[2] > 30:
                        burst[0] += 1; burst[2] = now
                        self.queue.put({'ts': _now_ms(), 't_ms': round((now - self.started_mono) * 1000), 'type': 'repeated_calls',
                                        'name': name, 'calls_in_1s': len(recent), 'screen': self.screen, 'tasks': self._task_list()})
            if main and max_ms > FRAME_MS:
                self.counts['frame_budget_overruns'] += 1
        if max_ms > limit:
            kind = 'ui_block' if main else 'slow_op'
            self.counts[kind] += 1
            self.emit(kind, name=name, category=category, duration_ms=round(max_ms, 1), threshold_ms=limit, ok=ok,
                      tasks=self._task_list(), trace_id=uuid.uuid4().hex[:8])

    def task_started(self, name):
        with self.lock:
            self.tasks[name] += 1

    def task_finished(self, name):
        with self.lock:
            self.tasks[name] -= 1
            if self.tasks[name] <= 0:
                del self.tasks[name]

    def _task_list(self):
        return sorted(self.tasks)

    def breadcrumb(self, kind, detail, **fields):
        if not self.enabled:
            return
        crumb = {'t_ms': round((time.monotonic() - self.started_mono) * 1000), 'kind': kind, 'detail': _clip(detail, 120), **fields}
        with self.lock:
            self.breadcrumbs.append(crumb)
        if kind in ('nav', 'state'):
            self.emit('breadcrumb', kind=kind, detail=crumb['detail'])

    def set_screen(self, screen):
        screen = _clip(screen, 60)
        if screen and screen != self.screen:
            self.screen = screen
            self.breadcrumb('nav', screen)

    def error(self, exc=None, *, kind='exception', message=None, stack=None, place=None, source='python', fatal=False, context=None):
        """Record an error; identical ones (same type, place and message shape) are counted, not repeated.
        Returns the trace_id of the first occurrence."""
        if not self.enabled:
            return ''
        if exc is not None:
            if getattr(exc, '_diag_trace_id', None):
                return exc._diag_trace_id
        etype = type(exc).__name__ if exc is not None else kind
        if exc is not None and stack is None:
            frames = traceback.extract_tb(exc.__traceback__) if exc.__traceback__ else []
            place, stack = frame_place(frames, self.source_root) if frames else (place or '', [])
        message = _clip(message if message is not None else (str(exc) if exc is not None else ''), 400)
        key = (source, etype, place or '', _norm_message(message))
        now = _now_ms()
        with self.lock:
            row = self.errors.get(key)
            first = row is None
            if first:
                row = self.errors[key] = {'source': source, 'type': etype, 'place': place or '', 'message': message, 'count': 0,
                                          'first_ts': now, 'trace_ids': [], 'fatal': False, 'level': 'error' if kind != 'warning' else 'warning'}
            row['count'] += 1; row['last_ts'] = now; row['fatal'] = row['fatal'] or fatal
            trace_id = uuid.uuid4().hex[:8]
            if len(row['trace_ids']) < 5:
                row['trace_ids'].append(trace_id)
            crumbs = list(self.breadcrumbs)[-15:]
        if exc is not None:
            try:
                exc._diag_trace_id = trace_id
            except Exception:
                pass
        self.counts['warnings' if kind == 'warning' else 'errors'] += 1
        if first or row['count'] in (10, 100, 1000):
            self.emit('warning' if kind == 'warning' else 'error', trace_id=trace_id, source=source, error_type=etype, place=place or '',
                      message=message, count=row['count'], fatal=fatal, stack=(stack or [])[-25:] if first else None,
                      tasks=self._task_list(), breadcrumbs=crumbs if first else None, context=context)
        if fatal:
            self.summary_due.set()
        return trace_id

    def warning(self, message, *, source='python', place='', context=None):
        return self.error(kind='warning', message=message, place=place, source=source, context=context)

    def bridge_result(self, method, result):
        """A bridge call that answered {"ok": false, "error": ...}: a failure the user may only see as a toast."""
        if not self.enabled or not isinstance(result, str) or not result.startswith('{"ok": false'):
            return
        try:
            error = json.loads(result).get('error', '')
        except Exception:
            error = ''
        self.error(kind='bridge_failure', message=f'{method}: {_clip(error, 200)}', place=f'bridge.{method}', source='bridge')

    # ----------------------------------------------------------------------------------------------- frontend
    def frontend_report(self, payload):
        """Batch from the page (diagnostics.js): breadcrumbs, long tasks, errors, bridge round trips, JS heap."""
        if not self.enabled or not isinstance(payload, dict):
            return
        for item in (payload.get('events') or [])[:400]:
            if not isinstance(item, dict):
                continue
            kind = item.get('type')
            if kind == 'nav':
                self.set_screen(str(item.get('screen') or ''))
            elif kind == 'click':
                self.breadcrumb('click', str(item.get('label') or ''), screen=self.screen)
            elif kind == 'action':
                self.breadcrumb('action', str(item.get('label') or ''))
            elif kind == 'long_task':
                ms = float(item.get('duration_ms') or 0)
                if ms > PAGE_PAUSE_MS:
                    self.breadcrumb('state', 'page paused (the PC slept)')
                    continue
                self.counts['frontend_long_tasks'] += 1
                self.counts['frontend_dropped_frames'] += int(ms // FRAME_MS)
                with self.lock:
                    self.frontend_long.append((round(ms), self.screen))
                    self.frontend_long = sorted(self.frontend_long, reverse=True)[:20]
                if ms > UI_BLOCK_MS:
                    self.emit('frontend_long_task', duration_ms=round(ms), trace_id=uuid.uuid4().hex[:8], tasks=self._task_list())
            elif kind in ('js_error', 'rejection', 'render_error'):
                self.error(kind=kind, message=item.get('message'), stack=[_clip(s, 200) for s in (item.get('stack') or [])[:25]],
                           place=_clip(item.get('place') or '', 160), source='frontend')
            elif kind in ('console_error', 'console_warn'):
                self.error(kind='warning' if kind == 'console_warn' else 'console_error', message=item.get('message'),
                           place='console', source='frontend')
            elif kind == 'ipc_burst':
                with self.lock:
                    burst = self.bursts.setdefault('ipc:' + str(item.get('method')), [0, 0, 0.0])
                    burst[0] += 1; burst[1] = max(burst[1], int(item.get('calls_in_1s') or 0))
                self.emit('repeated_calls', name='ipc:' + _clip(item.get('method'), 60), calls_in_1s=item.get('calls_in_1s'))
            elif kind == 'timing':
                try:
                    self.record_span(_clip(item.get('name'), 60), 'startup', float(item.get('duration_ms') or 0), main=False,
                                     threshold_ms=5000)
                except (TypeError, ValueError):
                    pass
            elif kind == 'heap':
                mb = float(item.get('used_mb') or 0)
                with self.lock:
                    self.peaks['js_heap_mb'] = max(self.peaks['js_heap_mb'], round(mb))
        for method, (count, total, max_ms) in list((payload.get('ipc') or {}).items())[:200]:
            if method in DIALOG_METHODS:
                continue  # the page timed the user choosing a file in a Windows dialog
            try:
                self.record_span('ipc:' + _clip(method, 60), 'ipc', float(max_ms), main=False, count=int(count), total=float(total),
                                 max_ms=float(max_ms), threshold_ms=2000)
            except (TypeError, ValueError):
                continue

    # ----------------------------------------------------------------------------------------------- user waits
    @contextlib.contextmanager
    def user_wait(self):
        """A native dialog is open on the UI thread. The 2026-12-13 run counted the user reading a confirm box
        or browsing the file picker as an 806 ms freeze and 1-2.5 s bridge blocks; that time is now left out."""
        start = time.perf_counter(); self.waiting += 1
        try:
            yield
        finally:
            self.waiting -= 1
            self.wait_spans.append((start, time.perf_counter()))
            self.last_beat = time.monotonic()
            if self.enabled:
                self.counts['user_waits'] += 1

    def _waited_ms(self, ms):
        end = time.perf_counter(); start = end - ms / 1000
        return sum(max(0.0, min(e, end) - max(s, start)) for s, e in list(self.wait_spans)) * 1000

    def wrap_dialogs(self, *classes, names=('question', 'warning', 'critical', 'information', 'getOpenFileName',
                                             'getOpenFileNames', 'getSaveFileName', 'getExistingDirectory')):
        """Time inside these static Qt dialog helpers counts as user time (see user_wait). Once per class."""
        diag = self
        for cls in classes:
            for name in names:
                fn = getattr(cls, name, None)
                if fn is None or getattr(fn, '__user_wait__', False):
                    continue

                def make(original):
                    def wrapped(*args, **kwargs):
                        with diag.user_wait():
                            return original(*args, **kwargs)
                    wrapped.__user_wait__ = True; wrapped.__wrapped__ = original
                    return wrapped
                setattr(cls, name, staticmethod(make(fn)))

    # ----------------------------------------------------------------------------------------------- Qt hooks
    def heartbeat(self):
        """Called by a 100 ms QTimer on the UI thread. A late beat is jank; a missing one is a freeze (watchdog)."""
        now = time.monotonic(); last = self.last_beat; self.last_beat = now
        if last is None or not self.enabled:
            return
        late = (now - last) * 1000 - HEARTBEAT_MS
        if late > 50 and not self.waiting:
            self.counts['ui_jank'] += 1
            self.counts['ui_dropped_frames'] += int(late // FRAME_MS)

    def attach_qt(self, app):
        """Heartbeat timer, flush on quit and when the window loses focus/minimizes. app: the QApplication.
        Once per process (the timer and the signals stay; they do nothing while diagnostics are off)."""
        if app is None or getattr(self, '_timer', None) is not None:
            return
        try:
            from PySide6.QtCore import QTimer, Qt
            # CoarseTimer (±5% = ±5 ms, under the 50 ms jank threshold): a PreciseTimer asks Windows for 1 ms timer
            # precision for as long as the app is open, which costs power while idle (DECISIONS 2026-12-14).
            timer = QTimer(app); timer.setTimerType(Qt.CoarseTimer); timer.timeout.connect(self.heartbeat); timer.start(HEARTBEAT_MS)
            self._timer = timer
            app.aboutToQuit.connect(lambda: self.close('normal exit'))
            app.applicationStateChanged.connect(lambda state: self._app_state(state))
        except Exception as exc:
            self.warning('diagnostics: Qt hooks unavailable: ' + _clip(exc, 160), place='thread_diagnostics')

    def _app_state(self, state):
        try:
            from PySide6.QtCore import Qt
            if state != Qt.ApplicationActive:
                self.breadcrumb('state', 'window inactive')
                if time.monotonic() - getattr(self, '_last_bg_flush', 0) > 30:
                    self._last_bg_flush = time.monotonic(); self.summary_due.set()
            else:
                self.breadcrumb('state', 'window active')
        except Exception:
            pass

    def install_hooks(self, logger_root=None):
        """threading/unraisable exception hooks and a WARNING+ log handler (message templates only, not arguments).
        sys.excepthook stays the app's (its fatal handler calls DIAG.error(..., fatal=True)). Once per process."""
        if getattr(self, '_log_handler', None) is not None:
            return
        previous_thread_hook = threading.excepthook

        def thread_hook(args):
            if args.exc_value is not None:
                self.error(args.exc_value, context={'thread': getattr(args.thread, 'name', '')})
            previous_thread_hook(args)
        threading.excepthook = thread_hook
        previous_unraisable = sys.unraisablehook

        def unraisable(args):
            if args.exc_value is not None:
                self.error(args.exc_value, kind='unraisable')
            previous_unraisable(args)
        sys.unraisablehook = unraisable
        import logging
        diag = self

        class _Handler(logging.Handler):
            def emit(self, record):
                if getattr(record, 'diag_skip', False) or record.name.startswith('asyncio'):
                    return
                place = f'{Path(record.pathname).name}:{record.lineno} in {record.funcName}'
                # Only the message template is kept (its arguments may be user text), except for loggers whose
                # arguments are generated by code, such as the bridge contract checker.
                if record.name.startswith(_FULL_MESSAGE_LOGGERS):
                    try:
                        record = logging.makeLogRecord({**record.__dict__, 'msg': record.getMessage(), 'args': None})
                    except Exception:
                        pass
                if record.exc_info and record.exc_info[1] is not None:
                    diag.error(record.exc_info[1], message=_clip(record.msg, 200) + ': ' + _clip(record.exc_info[1], 200), source='log')
                elif record.levelno >= logging.ERROR:
                    diag.error(kind='logged_error', message=_clip(record.msg, 300), place=place, source='log')
                else:
                    diag.warning(_clip(record.msg, 300), place=place, source='log')
        handler = _Handler(level=logging.WARNING)
        (logger_root or logging.getLogger()).addHandler(handler)
        self._log_handler = handler
        try:
            from PySide6.QtCore import qInstallMessageHandler, QtMsgType
            previous_qt = None

            def qt_messages(mode, context, message):
                if mode in (QtMsgType.QtWarningMsg, QtMsgType.QtCriticalMsg, QtMsgType.QtFatalMsg):
                    text = str(message)
                    # Page console lines come through diagnostics.js with their own place; the browser's ResizeObserver
                    # layout notice is not an app error (nothing failed).
                    if 'js:' not in text and 'ResizeObserver loop' not in text:
                        self.warning(_clip(text, 300), source='qt', place=_clip(f'{context.file or "qt"}:{context.line}', 120))
                if previous_qt:
                    previous_qt(mode, context, message)
                elif sys.stderr is not None:  # Qt's own default handler printed to the console
                    try:
                        sys.stderr.write(str(message) + '\n')
                    except Exception:
                        pass
            previous_qt = qInstallMessageHandler(qt_messages)
        except Exception:
            pass

    def instrument(self, cls, names=None, category='op', prefix=None, threshold_ms=None, task=False):
        """Wrap methods of cls with spans (all public methods when names is None). task=True also marks the
        method as the running task (worker run())."""
        label = prefix or cls.__name__
        for name in (names or [n for n, v in vars(cls).items() if callable(v) and not n.startswith('_')]):
            fn = vars(cls).get(name)
            if fn is None or not callable(fn) or getattr(fn, '__diagnostics_wrapped__', False) or isinstance(fn, (staticmethod, classmethod, type)):
                continue
            setattr(cls, name, self._wrap_method(fn, f'{label}.{name}', category, threshold_ms, label if task else None))

    def _wrap_method(self, fn, label, category, threshold_ms, task):
        diag = self

        @functools.wraps(fn)
        def inner(*args, **kwargs):
            if not diag.enabled:
                return fn(*args, **kwargs)
            if task:
                diag.task_started(task)
            start = time.perf_counter(); ok = False
            try:
                out = fn(*args, **kwargs); ok = True
                return out
            except BaseException as exc:
                if task and not isinstance(exc, (KeyboardInterrupt, SystemExit, GeneratorExit)):
                    diag.error(exc, context={'task': task})
                raise
            finally:
                diag.record_span(label, category, (time.perf_counter() - start) * 1000, ok=ok, threshold_ms=threshold_ms)
                if task:
                    diag.task_finished(task)
        inner.__diagnostics_wrapped__ = True
        return inner

    # ----------------------------------------------------------------------------------------------- threads
    def _watchdog_loop(self):
        freeze_start = None; frozen_place = None; frozen_stack = None
        last_loop = time.monotonic(); next_sample = 0.0; next_gpu = 0.0
        proc = None
        try:
            import psutil
            proc = psutil.Process(); proc.cpu_percent(None)
        except Exception:
            proc = None
        while not self.stop_event.wait(0.1):
            now = time.monotonic()
            suspended = now - last_loop > 5  # the whole process (or PC) slept: not a UI freeze
            last_loop = now
            beat = self.last_beat
            if self.waiting:
                freeze_start = None  # a Windows dialog is opening or open: the user is in it, not a freeze
            elif beat is not None and not suspended:
                lag = (now - beat) * 1000
                if lag > FREEZE_MS and freeze_start is None:
                    freeze_start = beat
                    frozen_place, frozen_stack = self._main_stack()
                elif freeze_start is not None and lag < FREEZE_MS / 2:
                    duration = round((self.last_beat - freeze_start) * 1000 - HEARTBEAT_MS)
                    if duration > FREEZE_MS:
                        self._record_freeze(duration, frozen_place, frozen_stack)
                    freeze_start = None
            elif suspended:
                # The PC slept. The old beat is from before it, so without this the next look called nine hours a freeze.
                freeze_start = None
                if beat is not None:
                    self.last_beat = now
            if now >= next_sample:
                next_sample = now + SAMPLE_S
                self._sample(proc, now)
            if now >= next_gpu and (getattr(self, 'helpers_running', True) or not self.gpu):
                # With no engine of the app running it holds no graphics memory: polling nvidia-smi then only
                # kept a laptop's GPU awake. One sample at start still names the card.
                next_gpu = now + GPU_SAMPLE_S
                self._sample_gpu()

    def _main_stack(self):
        try:
            frame = sys._current_frames().get(self.main_ident)
            if frame is None:
                return '', []
            frames = traceback.extract_stack(frame, limit=30)
            del frame
            return frame_place(frames, self.source_root)
        except Exception:
            return '', []

    def _record_freeze(self, duration, place, stack):
        self.counts['ui_freezes'] += 1
        tasks = self._task_list(); screen = self.screen
        with self.lock:
            self.freezes.append((duration, screen, tasks, place or ''))
            self.freezes = sorted(self.freezes, key=lambda f: -f[0])[:20]
            crumbs = list(self.breadcrumbs)[-10:]
        rss = self.samples[-1][1] if self.samples else None
        self.emit('ui_freeze', duration_ms=duration, place=place, stack=stack[-15:], tasks=tasks, rss_mb=rss,
                  breadcrumbs=crumbs, trace_id=uuid.uuid4().hex[:8])

    def _sample(self, proc, now):
        if proc is None:
            return
        try:
            import psutil
            rss = proc.memory_info().rss / 1024 ** 2
            children = 0.0; helpers = {}
            for child in proc.children(recursive=True):
                try:
                    mb = child.memory_info().rss / 1024 ** 2; children += mb
                    helpers[child.name()] = round(helpers.get(child.name(), 0) + mb)
                except Exception:
                    continue
            self.helpers_running = bool(helpers)
            cpu = proc.cpu_percent(None) / max(1, psutil.cpu_count() or 1)
            avail = psutil.virtual_memory().available / 1024 ** 2
        except Exception:
            return
        t = round(now - self.started_mono, 1)
        previous = self.samples[-1] if self.samples else None
        self.samples.append((t, round(rss), round(children), round(cpu, 1), round(avail)))
        with self.lock:
            self.peaks['rss_mb'] = max(self.peaks['rss_mb'], round(rss)); self.peaks['children_mb'] = max(self.peaks['children_mb'], round(children))
            self.peaks['cpu'] = max(self.peaks['cpu'], round(cpu, 1))
            self.helpers = helpers
        reasons = []
        if previous:
            if rss - previous[1] > 250:
                reasons.append(f'app memory +{round(rss - previous[1])} MB in {SAMPLE_S} s')
            if children - previous[2] > 1024:
                reasons.append(f'helper processes +{round(children - previous[2])} MB in {SAMPLE_S} s')
            if cpu > 85 and previous[3] > 85:
                reasons.append(f'app CPU {round(cpu)}% for {2 * SAMPLE_S} s')
        if avail < 1024:
            reasons.append(f'only {round(avail)} MB RAM free on the PC')
        if reasons:
            self.counts['resource_spikes'] += 1
            with self.lock:
                self.spikes.append({'t_s': t, 'why': '; '.join(reasons), 'screen': self.screen, 'tasks': self._task_list(), 'rss_mb': round(rss)})
                self.spikes = self.spikes[-30:]
            self.emit('resource_spike', why='; '.join(reasons), rss_mb=round(rss), children_mb=round(children), helpers=helpers,
                      cpu=round(cpu, 1), avail_mb=round(avail), tasks=self._task_list(), trace_id=uuid.uuid4().hex[:8])
        if int(t) % 60 < SAMPLE_S:
            self.emit('resource', rss_mb=round(rss), children_mb=round(children), helpers=helpers, cpu=round(cpu, 1), avail_mb=round(avail),
                      gpu=self.gpu or None)

    def _sample_gpu(self):
        exe = shutil.which('nvidia-smi')
        if not exe:
            return
        try:
            import subprocess
            out = subprocess.run([exe, '--query-gpu=name,memory.used,memory.total,utilization.gpu', '--format=csv,noheader,nounits'],
                                 capture_output=True, text=True, timeout=3, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)).stdout
            rows = [r.split(',') for r in out.strip().splitlines() if r.strip()]
            if len(rows) != 1:
                return
            name, used, total, util = [x.strip() for x in rows[0]]
            self.gpu = {'name': name, 'used_mb': int(float(used)), 'total_mb': int(float(total)), 'util': int(float(util))}
            self.meta.setdefault('gpu', f"{name} ({self.gpu['total_mb']} MiB)")
            self.gpu_peak = max(self.gpu_peak, self.gpu['used_mb'])
            if self.gpu['total_mb'] - self.gpu['used_mb'] < 300:
                self.counts['resource_spikes'] += 1
                self.emit('resource_spike', why=f"GPU memory nearly full ({self.gpu['used_mb']}/{self.gpu['total_mb']} MiB)",
                          gpu=self.gpu, tasks=self._task_list(), trace_id=uuid.uuid4().hex[:8])
        except Exception:
            return

    def _writer_loop(self):
        path = self.run_dir / 'events.jsonl'
        next_summary = time.monotonic() + 5
        with path.open('a', encoding='utf-8') as out:
            self._out = out
            while not self.stop_event.is_set():
                self._drain(out, wait=1.0)
                now = time.monotonic()
                if self.summary_due.is_set() or now >= next_summary:
                    self.summary_due.clear(); next_summary = now + SUMMARY_S
                    try:
                        self.write_summary(); self._mirror()
                    except Exception:
                        pass
            self._drain(out)
            self._out = None

    def _drain(self, out=None, wait=0.0):
        out = out or getattr(self, '_out', None)
        own = None
        if out is None and self.run_dir is not None:
            try:
                own = out = (self.run_dir / 'events.jsonl').open('a', encoding='utf-8')
            except OSError:
                return
        try:
            first = True
            while True:
                try:
                    event = self.queue.get(timeout=wait) if (first and wait) else self.queue.get_nowait()
                except queue.Empty:
                    break
                first = False
                line = json.dumps({k: v for k, v in event.items() if v is not None}, ensure_ascii=False, default=str) + '\n'
                if self.events_bytes + len(line) > MAX_EVENTS_BYTES and event.get('type') not in ('error', 'session_end', 'ui_freeze'):
                    self.dropped += 1
                    continue
                out.write(line); self.events_bytes += len(line)
            out.flush()
        except Exception:
            pass
        finally:
            if own is not None:
                own.close()

    # ----------------------------------------------------------------------------------------------- reports
    def status(self):
        """Live numbers for Settings ▸ Diagnostics."""
        if not self.enabled:
            return {'enabled': False, 'folder': str(self.root) if self.root else ''}
        with self.lock:
            unique = len(self.errors); errors = sum(r['count'] for r in self.errors.values() if r['level'] == 'error')
            warnings = sum(r['count'] for r in self.errors.values() if r['level'] == 'warning')
        return {'enabled': True, 'session_id': self.session_id, 'folder': str(self.run_dir), 'root': str(self.root),
                'duration_s': round(time.monotonic() - self.started_mono), 'errors': errors, 'warnings': warnings, 'unique_issues': unique,
                'slow_ops': self.counts['slow_op'], 'ui_blocks': self.counts['ui_block'], 'ui_freezes': self.counts['ui_freezes'],
                'frontend_long_tasks': self.counts['frontend_long_tasks'], 'resource_spikes': self.counts['resource_spikes'],
                'peak_ram_mb': self.peaks['rss_mb'], 'peak_helpers_mb': self.peaks['children_mb'], 'gpu': self.gpu or None,
                'screen': self.screen, 'tasks': self._task_list()}

    def export(self):
        """Flush everything now; returns (summary path, summary text)."""
        if not self.enabled:
            raise RuntimeError('Diagnostics are off. Turn them on in Settings ▸ Diagnostics.')
        self.breadcrumb('action', 'diagnostics exported')
        self._drain()
        path = self.write_summary()
        self._mirror(full=True)
        return path, path.read_text(encoding='utf-8')

    def _mirror(self, full=False):
        """diagnostics/latest_run/: summary.md, events.jsonl (copied while under 8 MB, always when full) and run.json."""
        if self.run_dir is None:
            return
        latest = self.root / 'latest_run'
        try:
            latest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self.run_dir / 'summary.md', latest / 'summary.md')
            events = self.run_dir / 'events.jsonl'
            if events.is_file() and (full or events.stat().st_size < 8 * 1024 * 1024):
                shutil.copyfile(events, latest / 'events.jsonl')
            self._write_json(latest / 'run.json', {**self.meta, 'status': self.status_text, 'run_folder': str(self.run_dir)})
        except OSError:
            pass

    @staticmethod
    def _write_json(path, value):
        tmp = path.with_suffix('.tmp')
        tmp.write_text(json.dumps(value, indent=2, default=str), encoding='utf-8'); os.replace(tmp, path)

    def write_summary(self, final=False):
        if self.run_dir is None:
            return None
        text = self.summary_markdown(final)
        path = self.run_dir / 'summary.md'; tmp = path.with_suffix('.tmp')
        tmp.write_text(text, encoding='utf-8'); os.replace(tmp, path)
        return path

    def summary_markdown(self, final=False):
        with self.lock:
            spans = {k: list(v) for k, v in self.spans.items()}
            errors = [dict(v) for v in self.errors.values()]
            freezes = list(self.freezes); front = list(self.frontend_long); spikes = list(self.spikes)
            bursts = {k: list(v) for k, v in self.bursts.items()}
            crumbs = list(self.breadcrumbs); peaks = dict(self.peaks); helpers = dict(getattr(self, 'helpers', {}))
        samples = list(self.samples); c = self.counts
        dur = time.monotonic() - self.started_mono
        L = []
        L.append(f'# Offline Studio run diagnostics — {self.session_id}')
        L.append('')
        L.append(f"Status: **{self.status_text if final else 'running (updated every minute)'}** · run length {int(dur // 60)} min {int(dur % 60)} s · "
                 f"written {time.strftime('%Y-%m-%d %H:%M:%S')}")
        L.append('Grep `events.jsonl` (same folder) by `trace_id` for full stacks, breadcrumbs and context. Times in ms.')
        L.append('')
        L.append('## Session')
        m = self.meta
        L.append(f"- App: {m.get('app_version') or 'source run'} ({'installed exe' if m.get('frozen') else 'from source'}), Python {m.get('python')}")
        L.append(f"- OS: {m.get('os')}; CPU: {m.get('cpu')} ({m.get('cpu_cores', '?')} cores / {m.get('cpu_threads', '?')} threads); RAM {m.get('ram_gb', '?')} GB")
        if m.get('gpu'):
            L.append(f"- GPU: {m['gpu']}")
        for key in ('chat_model', 'voice_model', 'assistant_model'):
            if m.get(key):
                L.append(f'- {key.replace("_", " ").capitalize()}: {m[key]}')
        L.append(f"- Started {m.get('started')}, folder `{self.run_dir}`")
        if self.previous_run:
            p = self.previous_run
            note = '' if p['status'] in ('normal exit', 'turned off in Settings') else ' ⚠ did not exit cleanly (crash, kill or power loss)'
            L.append(f"- Previous run `{p['folder']}`: {p['status']}{note}{'; native crash dump present (native_crash.txt)' if p.get('native_crash') else ''}")
        L.append('')
        L.append('## Top 10 slowest operations')
        rows = sorted(spans.items(), key=lambda kv: -kv[1][3])[:10]
        if rows:
            L.append('| Operation | Kind | Calls | Max | Avg | Total | Over limit | On UI thread | Failed |')
            L.append('|---|---|---:|---:|---:|---:|---:|---:|---:|')
            for name, (cat, n, total, mx, main, over, fails) in rows:
                L.append(f'| `{name}` | {cat} | {n} | {mx:.0f} | {total / max(1, n):.0f} | {total:.0f} | {over} | {main} | {fails} |')
            L.append('')
            L.append('By total time: ' + ', '.join(f'`{k}` {v[2] / 1000:.1f} s ({v[1]}×)' for k, v in sorted(spans.items(), key=lambda kv: -kv[1][2])[:8]))
        else:
            L.append('No timed operations yet.')
        L.append('')
        L.append('## UI freezes, frame drops and resources')
        L.append(f"- UI thread (Python/Qt): {c['ui_freezes']} freezes > {FREEZE_MS} ms, {c['ui_block']} calls > {UI_BLOCK_MS} ms, "
                 f"{c['frame_budget_overruns']} calls > {FRAME_MS:.0f} ms, {c['ui_jank']} late heartbeats (~{c['ui_dropped_frames']} frames)")
        L.append(f"- Page (React): {c['frontend_long_tasks']} long tasks (~{c['frontend_dropped_frames']} dropped frames); peak JS heap {peaks['js_heap_mb']} MB")
        if samples:
            first, last = samples[0], samples[-1]
            L.append(f"- App RAM: start {first[1]} MB, now {last[1]} MB, peak {peaks['rss_mb']} MB; helper processes peak {peaks['children_mb']} MB"
                     + (f" (now: {', '.join(f'{k} {v} MB' for k, v in sorted(helpers.items(), key=lambda kv: -kv[1])[:5])})" if helpers else ''))
            L.append(f"- App CPU peak {peaks['cpu']}% of the PC; lowest free RAM {min(s[4] for s in samples)} MB")
        if self.gpu:
            L.append(f"- GPU memory now {self.gpu['used_mb']}/{self.gpu['total_mb']} MiB, peak {self.gpu_peak} MiB (all processes)")
        for duration, screen, tasks, place in freezes[:8]:
            L.append(f"  - freeze {duration} ms on `{screen or 'startup'}`{' during ' + ', '.join(tasks) if tasks else ''} — UI thread at `{place or '?'}`")
        for ms, screen in front[:5]:
            L.append(f"  - page long task {ms} ms on `{screen or '?'}`")
        for s in spikes[-8:]:
            L.append(f"  - spike at {s['t_s']} s on `{s['screen'] or 'startup'}`: {s['why']}{' (tasks: ' + ', '.join(s['tasks']) + ')' if s['tasks'] else ''}")
        L.append('')
        L.append('## Unique errors, glitches and warnings')
        errors.sort(key=lambda e: (e['level'] != 'error', not e['fatal'], -e['count']))
        if errors:
            L.append('| Level | Count | Source | Type | Place | Message | First → last | trace_ids |')
            L.append('|---|---:|---|---|---|---|---|---|')
            for e in errors[:40]:
                when = time.strftime('%H:%M:%S', time.localtime(e['first_ts'] / 1000)) + ' → ' + time.strftime('%H:%M:%S', time.localtime(e.get('last_ts', e['first_ts']) / 1000))
                msg = e['message'].replace('|', '/').replace('\n', ' ')
                L.append(f"| {'FATAL' if e['fatal'] else e['level']} | {e['count']} | {e['source']} | {e['type']} | `{e['place'] or '?'}` | {_clip(msg, 160)} | {when} | {' '.join(e['trace_ids'])} |")
            if len(errors) > 40:
                L.append(f'… {len(errors) - 40} more unique issues in events.jsonl')
        else:
            L.append('None recorded.')
        L.append('')
        L.append('## Suspected bottlenecks')
        flags = []
        for name, (cat, n, total, mx, main, over, fails) in spans.items():
            if main and over and cat in ('db', 'io', 'bridge'):
                flags.append(f'Blocking {cat} on the UI thread: `{name}` up to {mx:.0f} ms ({over} slow of {n})')
            elif main and over:
                flags.append(f'Slow call on the UI thread: `{name}` up to {mx:.0f} ms ({over} slow of {n}) — move off the UI thread or cache')
        for name, (times, most, _) in bursts.items():
            flags.append(f'Repeated calls (N+1 / re-render loop?): `{name}` reached {most} calls within 1 s ({times}×)')
        if len(samples) >= 24:
            quarter = samples[:max(1, len(samples) // 4)]; base = min(s[1] for s in quarter); tail = samples[-max(3, len(samples) // 10):]
            low = min(s[1] for s in tail)
            if low - base > 400:
                flags.append(f'Memory growth without release: app RAM never fell below {low} MB in the last part of the run (was {base} MB early on)')
        if c['ui_freezes']:
            flags.append(f"{c['ui_freezes']} UI freezes — the `place` column above is where the UI thread was stuck")
        if c['frontend_long_tasks'] > 20:
            flags.append(f"{c['frontend_long_tasks']} long page tasks — heavy React renders; check the screens listed above")
        failing = [(e['place'], e['count']) for e in errors if e['source'] == 'bridge']
        for place, count in failing[:5]:
            flags.append(f'Silent failure: `{place}` answered ok:false {count}× (the user only sees a toast or nothing)')
        L.extend(f'- {f}' for f in flags[:20]) if flags else L.append('None flagged.')
        L.append('')
        L.append(f'## Last {len(crumbs)} actions (oldest first)')
        for b in crumbs:
            L.append(f"- {b['t_ms'] / 1000:.1f} s · {b['kind']} · {b['detail']}" + (f" (on {b['screen']})" if b.get('screen') else ''))
        if self.dropped:
            L.append('')
            L.append(f'_{self.dropped} low-priority events were not written (events.jsonl reached {MAX_EVENTS_BYTES // 1024 ** 2} MB)._')
        L.append('')
        L.append('Other logs: `UserData/logs/app.log`, `intelligence.log` (model requests with timings), `turn_trace.jsonl` (per-turn voice/chat timings), `llama-server.log`.')
        return '\n'.join(L) + '\n'


DIAG = RunDiagnostics()
