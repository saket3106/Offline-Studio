"""In-app updates (owner 2026-12-15): "just the update files are downloaded and installed".

Settings > Desktop & startup > Updates. When the update check finds a newer release, one click:

1. reads the release's file list (OfflineStudio-<v>-files.json: every file with its SHA-256 and its place in the
   portable zip; tools/release_manifest.py) and checks it against SHA256SUMS.txt;
2. compares it with the files this copy has (SHA-256, cached by size and modified time in updates/hashes.json);
3. downloads only the files that differ, straight out of OfflineStudio-<v>-win64.zip with HTTP range requests, and
   checks each one's SHA-256 as it arrives (1.3.0 -> 1.4.0 would have been 103 files, 41 MB of a 1.3 GB release);
4. "Install and restart" checks every file again, starts the release's small updater (build/updater.iss) and closes
   the app the normal way. The updater waits for the app to exit, swaps the files in, puts every old file back if any
   one cannot be replaced, and reopens the app. Its "ok" / "failed: <reason>" is shown on the next start.

Files are staged in UserData\\updates\\<version>\\files; a cancelled or failed download keeps the files already checked.
When the release has no file list, or the connection does not allow range requests, a copy installed by Setup
downloads the full installer instead and runs it silently with /WAITPID and /RELAUNCH (build/installer.iss).

Nothing is downloaded while Internet access is Never / the Offline mode is on; every request is labelled
'Update download' in the network ledger and goes only to this project's GitHub releases. The app is not code-signed,
so the SHA-256 checks are the integrity guard: a file that does not match is deleted and never used.
"""
import hashlib
import json
import logging
import os
import re
import shutil
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from pathlib import Path

logger = logging.getLogger(__name__)

SUMS = 'SHA256SUMS.txt'
MAX_ASSET = 2 * 1024 ** 3          # GitHub's per-file release limit
MAX_LIST = 8 * 1024 ** 2           # the file list is ~340 KB for 1,730 files
MAX_UPDATER = 64 * 1024 ** 2       # the updater is ~2 MB
SPACE_MARGIN = 256 * 1024 ** 2
CHUNK = 1 << 20
RUN_GAP = 256 * 1024               # zip entries closer than this share one range request
RUN_MAX = 64 * 1024 ** 2
LOCAL_HEADER = 30
EXTRA_ALLOWANCE = 1024             # zipfile writes no local extra field below 4 GB
SIGNED_URL_TTL_S = 120             # GitHub's signed file addresses expire after a few minutes
PROGRESS_EVERY_S = 0.25
USER_AGENT = 'OfflineStudio-update'
VERSION = re.compile(r'^\d+\.\d+\.\d+([.-][0-9A-Za-z.-]+)?$')
ALLOWED_HOSTS = ('github.com', 'api.github.com')
ALLOWED_SUFFIX = '.githubusercontent.com'
UPDATED = ('Application/', 'Models/Engines/', 'Models/OCR/')
UPDATED_FILES = ('Models/README.txt', 'START HERE.txt')
REMOVABLE = 'Application/ui/'      # content-hashed page files; Setup clears this folder too ([InstallDelete])
APP_EXE = 'Offline Studio.exe'
UNINSTALLER = 'unins000.exe'
BACKUP = re.compile(r'^\.update-backup-\d+\.\d+\.\d+([.-][0-9A-Za-z.-]+)?$')
WORK = re.compile(r'^\d+\.\d+\.\d+([.-][0-9A-Za-z.-]+)?$')
BUSY_STATES = ('checking', 'downloading', 'verifying', 'installing')

SOURCE_TEXT = 'Updates install into the packaged app; this is a source run.'
LAYOUT_TEXT = ("This copy's folders were rearranged, so it cannot update itself. "
               'Download the new version from the release page.')
BUSY_TEXT = 'Finish the running answer or task first, then install.'
UNEXPECTED_TEXT = 'The download was sent to an unexpected address, so it was stopped.'
RANGE_TEXT = ('Your connection does not allow partial downloads, so the changed files could not be fetched. '
              'Download the new version from the release page.')
STOPPED_TEXT = 'The download stopped early. Check the internet connection and try again.'


class UpdateError(Exception):
    """A reason, in plain words, that the page shows as it is."""


class Cancelled(Exception):
    pass


class RangeUnsupported(Exception):
    pass


def version_key(text):
    """'v1.2.0' / '1.2.0-beta' -> (1, 2, 0). None when it is not a version."""
    match = re.match(r'^v?(\d+)\.(\d+)\.(\d+)', str(text or '').strip())
    return tuple(int(part) for part in match.groups()) if match else None


def asset_names(version):
    return {'installer': f'OfflineStudio-{version}-Setup-x64.exe', 'zip': f'OfflineStudio-{version}-win64.zip',
            'list': f'OfflineStudio-{version}-files.json', 'updater': f'OfflineStudio-{version}-Updater.exe', 'sums': SUMS}


def host_allowed(url):
    parts = urllib.parse.urlsplit(str(url or ''))
    host = (parts.hostname or '').lower()
    return parts.scheme == 'https' and (host in ALLOWED_HOSTS or host.endswith(ALLOWED_SUFFIX))


def safe_path(path, removal=False):
    """A release path the updater may write (or, for removal, delete): only what Setup installs, nothing outside."""
    path = str(path or '')
    if not path or path.startswith('/') or '\\' in path or ':' in path or any(p in ('', '.', '..') for p in path.split('/')):
        return False
    if removal:
        return path.startswith(REMOVABLE)
    return path.startswith(UPDATED) or path in UPDATED_FILES


def parse_sums(text):
    """SHA256SUMS.txt ('<hex>  <name>' or '<hex> *<name>') -> {name: hex}."""
    found = {}
    for line in str(text or '').splitlines():
        match = re.match(r'^\s*([0-9a-fA-F]{64})\s+\*?(\S.*?)\s*$', line)
        if match:
            found[match.group(2)] = match.group(1).lower()
    return found


def pick_release(data, current_version, releases_page):
    """The latest release's update files, when it is newer and every address is this project's own."""
    if not isinstance(data, dict) or data.get('draft') or data.get('prerelease'):
        raise UpdateError('There is no published release to update to.')
    tag = str(data.get('tag_name') or '')
    version = tag[1:] if tag.startswith('v') else tag
    if not VERSION.match(version) or version_key(version) is None:
        raise UpdateError('The latest release has no version number.')
    if version_key(version) <= (version_key(current_version) or (0, 0, 0)):
        raise UpdateError('You already have the latest version.')
    listed = {a.get('name'): a for a in data.get('assets') or [] if isinstance(a, dict)}
    assets = {}
    for kind, name in asset_names(version).items():
        asset = listed.get(name)
        if not asset:
            continue
        url = str(asset.get('browser_download_url') or '')
        if url != f'{releases_page}download/{tag}/{name}':
            raise UpdateError('The release points to an unexpected address, so nothing was downloaded.')
        try:
            size = int(asset.get('size') or 0)
        except (TypeError, ValueError):
            size = 0
        if not 0 < size <= MAX_ASSET:
            raise UpdateError('The release lists a file without a usable size.')
        digest = str(asset.get('digest') or '').lower()
        assets[kind] = {'name': name, 'url': url, 'size': size,
                        'digest': digest[7:] if digest.startswith('sha256:') and len(digest) == 71 else ''}
    if 'sums' not in assets or not ({'zip', 'list', 'updater'} <= set(assets) or 'installer' in assets):
        raise UpdateError('This release has nothing to update from inside the app; get it from the release page.')
    return {'version': version, 'tag': tag, 'assets': assets}


def parse_file_list(raw, release):
    """The release's file list, checked row by row. Raises UpdateError when anything does not fit."""
    try:
        data = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, ValueError) as exc:
        raise UpdateError("The release's file list could not be read.") from exc
    zip_asset = release['assets']['zip']
    if (not isinstance(data, dict) or data.get('format') != 1 or data.get('version') != release['version']
            or data.get('zip') != zip_asset['name'] or data.get('zip_size') != zip_asset['size']
            or not isinstance(data.get('prefix'), str) or not isinstance(data.get('files'), list)):
        raise UpdateError("The release's file list does not belong to this release.")
    rows, seen = [], set()
    for row in data['files']:
        try:
            path, size, sha, offset, csize, method = (row['path'], row['size'], row['sha256'], row['offset'],
                                                      row['csize'], row['method'])
        except (KeyError, TypeError) as exc:
            raise UpdateError("The release's file list is incomplete.") from exc
        valid = (isinstance(path, str) and safe_path(path) and path.lower() not in seen
                 and all(isinstance(n, int) and not isinstance(n, bool) for n in (size, offset, csize, method))
                 and isinstance(sha, str) and re.fullmatch(r'[0-9a-f]{64}', sha) is not None
                 and method in (0, 8) and 0 <= size <= MAX_ASSET and 0 <= offset and 0 <= csize
                 and offset + LOCAL_HEADER + csize <= zip_asset['size'])
        if not valid:
            raise UpdateError("The release's file list names a file it should not, so nothing was downloaded.")
        seen.add(path.lower())
        rows.append({'path': path, 'size': size, 'sha256': sha, 'offset': offset, 'csize': csize, 'method': method,
                     'name': (data['prefix'] + path).encode('utf-8')})
    if not rows:
        raise UpdateError("The release's file list is empty.")
    return sorted(rows, key=lambda r: r['offset'])


def file_sha256(path, cancel=None, progress=None):
    digest = hashlib.sha256()
    with open(path, 'rb') as source:
        for block in iter(lambda: source.read(CHUNK), b''):
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            digest.update(block)
            if progress:
                progress(len(block))
    return digest.hexdigest()


def runs(rows):
    """Group zip entries that sit close together, so a few range requests fetch many small files."""
    group = []
    for row in rows:
        if group:
            end = group[-1]['offset'] + LOCAL_HEADER + len(group[-1]['name']) + EXTRA_ALLOWANCE + group[-1]['csize']
            if row['offset'] - end > RUN_GAP or row['offset'] + row['csize'] - group[0]['offset'] > RUN_MAX:
                yield group
                group = []
        group.append(row)
    if group:
        yield group


def read_exact(response, count):
    parts, left = [], count
    while left:
        block = response.read(min(left, CHUNK))
        if not block:
            raise UpdateError(STOPPED_TEXT)
        parts.append(block)
        left -= len(block)
    return b''.join(parts)


class _GitHubRedirects(urllib.request.HTTPRedirectHandler):
    """Follow GitHub's redirect to its file host, and nowhere else."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not host_allowed(newurl):
            raise UpdateError(UNEXPECTED_TEXT)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


class GitHubHttp:
    """HTTPS to this project's releases only. Range requests go to the file host GitHub redirects to (github.com
    itself refuses them), re-resolved when the signed address is older than two minutes or is refused."""

    def __init__(self, timeout=30):
        self.timeout = timeout
        self._signed = {}

    def open(self, url):
        if not host_allowed(url):
            raise UpdateError(UNEXPECTED_TEXT)
        request = urllib.request.Request(url, headers={'User-Agent': USER_AGENT, 'Accept': 'application/octet-stream'})
        return urllib.request.build_opener(_GitHubRedirects).open(request, timeout=self.timeout)

    def _signed_url(self, url, fresh=False):
        cached = self._signed.get(url)
        if cached and not fresh and time.monotonic() - cached[1] < SIGNED_URL_TTL_S:
            return cached[0]
        if not host_allowed(url):
            raise UpdateError(UNEXPECTED_TEXT)
        try:
            response = urllib.request.build_opener(_NoRedirect).open(
                urllib.request.Request(url, headers={'User-Agent': USER_AGENT}), timeout=self.timeout)
        except urllib.error.HTTPError as exc:
            location = exc.headers.get('Location') if exc.code in (301, 302, 303, 307, 308) else None
            exc.close()
            if not location:
                raise
            target = urllib.parse.urljoin(url, location)
        else:
            response.close()
            target = url
        if not host_allowed(target):
            raise UpdateError(UNEXPECTED_TEXT)
        self._signed[url] = (target, time.monotonic())
        return target

    def open_range(self, url, start, end):
        for attempt in (0, 1):
            target = self._signed_url(url, fresh=attempt == 1)
            request = urllib.request.Request(target, headers={'User-Agent': USER_AGENT, 'Range': f'bytes={start}-{end}'})
            try:
                response = urllib.request.build_opener(_GitHubRedirects).open(request, timeout=self.timeout)
            except urllib.error.HTTPError as exc:
                if attempt == 0 and exc.code in (401, 403, 404, 410):
                    exc.close()
                    continue  # the signed address expired: ask GitHub for a new one
                raise
            if response.status != 206 or not str(response.headers.get('Content-Range') or '').startswith(f'bytes {start}-'):
                response.close()
                raise RangeUnsupported()
            return response
        raise RangeUnsupported()


def launch_detached(args):
    """Start the updater on its own: not a child the app's job could end, and not tied to the app's console."""
    detached, group, breakaway = 0x00000008, 0x00000200, 0x01000000
    cwd = str(Path(args[0]).parent)
    try:
        subprocess.Popen(args, creationflags=detached | group | breakaway, close_fds=True, cwd=cwd)
    except OSError:  # breakaway is refused inside a job that does not allow it; the updater outlives the app either way
        subprocess.Popen(args, creationflags=detached | group, close_fds=True, cwd=cwd)


def _unlink(path):
    try:
        path.unlink()
    except OSError:
        pass


class Updater:
    """One update at a time. status() is what the page shows; emit(status) sends each change as it happens."""

    def __init__(self, data_dir, app_dir, current_version, releases_api, releases_page, blocked=lambda: None,
                 frozen=None, http=None, launch=None, free_space=None, pid=None):
        self.folder = Path(data_dir) / 'updates'
        self.app_dir = Path(app_dir)
        self.root = self.app_dir.parent
        self.current = str(current_version)
        self.releases_api = releases_api
        self.releases_page = releases_page
        self.blocked = blocked  # -> a reason when Internet access is Never / Offline, else None
        self.frozen = bool(getattr(sys, 'frozen', False)) if frozen is None else bool(frozen)
        self.http = http or GitHubHttp()
        self.launch = launch or launch_detached
        self.free_space = free_space or (lambda folder: shutil.disk_usage(folder).free)
        self.pid = pid or os.getpid()
        self.emit = lambda status: None
        self._lock = threading.Lock()
        self._cancel = threading.Event()
        self._thread = None
        self._plan = None
        self._state = {'state': 'idle'}
        self._last_emit = 0.0
        self._load()

    # ---- what this copy can do ----
    def installable(self):
        if not self.frozen:
            return False, SOURCE_TEXT
        if self.app_dir.name != 'Application' or not (self.app_dir / APP_EXE).is_file():
            return False, LAYOUT_TEXT
        return True, ''

    def has_installer(self):
        """Setup installed this copy, so the full installer can update it too."""
        return (self.root / UNINSTALLER).is_file()

    def status(self):
        ok, reason = self.installable()
        with self._lock:
            status = dict(self._state)
        status['installable'] = ok
        if reason:
            status['reason'] = reason
        return status

    def _set(self, throttle=False, **state):
        now = time.monotonic()
        with self._lock:
            self._state = state
            if throttle and now - self._last_emit < PROGRESS_EVERY_S:
                return
            self._last_emit = now
        try:
            self.emit(self.status())
        except Exception:
            logger.debug('update status not sent', exc_info=True)

    def _work(self, version):
        return self.folder / version

    # ---- start-up: the previous update's outcome, a download that is ready, leftovers ----
    def _load(self):
        if not self.folder.is_dir():
            return
        current = version_key(self.current) or (0, 0, 0)
        for work in sorted(self.folder.iterdir(), key=lambda p: version_key(p.name) or (0, 0, 0)):
            if not work.is_dir() or not WORK.match(work.name):
                continue
            key = version_key(work.name)
            try:
                result = (work / 'result.txt').read_text(encoding='utf-8', errors='replace').strip()
            except OSError:
                result = ''
            plan = self._read_plan(work)
            if key == current and plan:
                self._state = {'state': 'updated', 'version': work.name}
            elif key > current and result.startswith('failed'):
                self._state = {'state': 'failed', 'version': work.name,
                               'error': result.partition(':')[2].strip() or 'The update could not be installed.'}
                _unlink(work / 'result.txt')
                _unlink(work / 'plan.json')
            elif key > current and plan and self._plan_present(work, plan):
                self._plan = plan
                self._state = {'state': 'ready', 'version': work.name, 'mode': plan['mode'],
                               'files': plan.get('count', 0), 'total': plan.get('download', 0)}

    def _read_plan(self, work):
        try:
            plan = json.loads((work / 'plan.json').read_text(encoding='utf-8'))
            return plan if isinstance(plan, dict) and plan.get('version') == work.name else None
        except (OSError, ValueError):
            return None

    def _plan_present(self, work, plan):
        try:
            if plan.get('mode') == 'installer':
                return (work / plan['installer']['name']).stat().st_size == plan['installer']['size']
            if (work / plan['updater']['name']).stat().st_size != plan['updater']['size']:
                return False
            return all((work / 'files' / row['path']).stat().st_size == row['size'] for row in plan['files'])
        except (OSError, KeyError, TypeError):
            return False

    def clean(self):
        """Remove downloads this version made obsolete, unfinished parts, and backups a finished update left behind."""
        removed = 0
        with self._lock:
            busy = self._state.get('state') in BUSY_STATES
            ready = (self._plan or {}).get('version')
        if busy:
            return 0
        current = version_key(self.current) or (0, 0, 0)
        if self.folder.is_dir():
            for work in self.folder.iterdir():
                if work.is_dir() and WORK.match(work.name) and (version_key(work.name) <= current or (ready and work.name != ready)):
                    shutil.rmtree(work, ignore_errors=True)
                    removed += 1
        if self.installable()[0] and self.root.is_dir():
            for backup in self.root.iterdir():
                if backup.is_dir() and BACKUP.match(backup.name):
                    shutil.rmtree(backup, ignore_errors=True)
                    removed += 1
        return removed

    # ---- download ----
    def start(self):
        ok, reason = self.installable()
        if not ok:
            raise UpdateError(reason)
        blocked = self.blocked()
        if blocked:
            raise UpdateError(blocked)
        with self._lock:
            if self._state.get('state') in BUSY_STATES:
                return dict(self._state, installable=True)
            self._cancel.clear()
            self._plan = None
            self._thread = threading.Thread(target=self._run, name='update-download', daemon=True)
        self._set(state='checking', done=0, total=0)
        self._thread.start()
        return self.status()

    def cancel(self):
        self._cancel.set()

    def _small(self, url, limit):
        with self.http.open(url) as response:
            data = response.read(limit + 1)
        if len(data) > limit:
            raise UpdateError('The release answered with more data than expected, so the update was stopped.')
        return data

    def _run(self):
        try:
            from netwatch.ledger import purpose
        except Exception:  # the ledger only labels; updating does not depend on it
            from contextlib import nullcontext as purpose
        try:
            with purpose('Update download'):
                release = pick_release(json.loads(self._small(self.releases_api, 512 * 1024).decode('utf-8')),
                                       self.current, self.releases_page)
                version, assets = release['version'], release['assets']
                self._set(state='checking', version=version, done=0, total=0)
                sums = parse_sums(self._small(assets['sums']['url'], 64 * 1024).decode('utf-8', 'replace'))
                work = self._work(version)
                work.mkdir(parents=True, exist_ok=True)
                plan = None
                if {'zip', 'list', 'updater'} <= set(assets):
                    try:
                        plan = self._prepare_patch(release, sums, work)
                    except RangeUnsupported:
                        if not ('installer' in assets and self.has_installer()):
                            raise UpdateError(RANGE_TEXT)
                if plan is None:
                    if not ('installer' in assets and self.has_installer()):
                        raise UpdateError('This release cannot be installed from inside this copy; get it from the release page.')
                    plan = self._prepare_installer(release, sums, work)
                (work / 'plan.json').write_text(json.dumps(plan), encoding='utf-8')
                with self._lock:
                    self._plan = plan
            self._set(state='ready', version=version, mode=plan['mode'], files=plan.get('count', 0), total=plan['download'])
        except Cancelled:
            self._set(state='cancelled')
        except UpdateError as exc:
            self._set(state='failed', error=str(exc))
        except Exception as exc:
            logger.info('Update download failed: %s', exc)
            self._set(state='failed', error='The download did not finish. Check the internet connection and try again.')

    def _expected(self, sums, asset):
        want = sums.get(asset['name'])
        if not want:
            raise UpdateError(f"The release's checksum list does not include {asset['name']}, so it was not downloaded.")
        if asset['digest'] and asset['digest'] != want:
            raise UpdateError("GitHub's checksum and the release's checksum list disagree, so the update was not downloaded.")
        return want

    def _check_space(self, need):
        if self.free_space(self.folder) < need + SPACE_MARGIN:
            raise UpdateError(f'Not enough free space for the update: it needs about {(need + SPACE_MARGIN) / 1e9:.1f} GB '
                              'on the drive with your chats.')

    def _prepare_patch(self, release, sums, work):
        assets, version = release['assets'], release['version']
        raw = self._small(assets['list']['url'], MAX_LIST)
        if hashlib.sha256(raw).hexdigest() != self._expected(sums, assets['list']):
            raise UpdateError("The release's file list did not match its checksum, so nothing was downloaded.")
        rows = parse_file_list(raw, release)
        changed = self._compare(rows, version)
        if not changed:
            raise UpdateError(f'This copy already has the files of {version}. Restart Offline Studio to finish.')
        listed = {row['path'].lower() for row in rows}
        removals = []
        if (self.app_dir / 'ui').is_dir():
            for page in (self.app_dir / 'ui').rglob('*'):
                rel = str(page.relative_to(self.root)).replace('\\', '/')
                if page.is_file() and rel.lower() not in listed:
                    removals.append(rel)
        updater = self._fetch_updater(assets['updater'], self._expected(sums, assets['updater']), work)
        files = work / 'files'
        pending = [row for row in changed if not self._staged_ok(files, row)]
        total = sum(row['csize'] for row in changed)
        done = total - sum(row['csize'] for row in pending)
        self._check_space(sum(row['size'] for row in pending))
        self._set(state='downloading', version=version, done=done, total=total, files=len(changed))
        for group in runs(pending):
            done = self._fetch_run(assets['zip']['url'], group, files, version, done, total, len(changed))
        return {'version': version, 'mode': 'patch', 'count': len(changed), 'download': total,
                'files': [{'path': r['path'], 'size': r['size'], 'sha256': r['sha256']} for r in changed],
                'remove': sorted(removals), 'updater': updater}

    def _compare(self, rows, version):
        """Rows whose file here is missing or different. Hashes are cached by size and modified time."""
        cache_file = self.folder / 'hashes.json'
        try:
            cache = json.loads(cache_file.read_text(encoding='utf-8'))
            cache = cache if isinstance(cache, dict) else {}
        except (OSError, ValueError):
            cache = {}
        changed, to_hash = [], []
        for row in rows:
            try:
                info = (self.root / row['path']).stat()
            except OSError:
                changed.append(row)
                continue
            if info.st_size != row['size']:
                changed.append(row)
                continue
            known = cache.get(row['path'])
            if isinstance(known, list) and len(known) == 3 and known[0] == info.st_size and known[1] == info.st_mtime_ns:
                if known[2] != row['sha256']:
                    changed.append(row)
                continue
            to_hash.append((row, info))
        total, done = sum(info.st_size for _, info in to_hash), 0

        def progress(count):
            nonlocal done
            done += count
            self._set(throttle=True, state='checking', version=version, done=done, total=total)

        try:
            for row, info in to_hash:
                try:
                    digest = file_sha256(self.root / row['path'], self._cancel, progress)
                except OSError:
                    changed.append(row)
                    continue
                cache[row['path']] = [info.st_size, info.st_mtime_ns, digest]
                if digest != row['sha256']:
                    changed.append(row)
        finally:
            try:
                cache_file.write_text(json.dumps(cache), encoding='utf-8')
            except OSError:
                pass
        return sorted(changed, key=lambda r: r['offset'])

    def _staged_ok(self, files, row):
        path = files / row['path']
        try:
            return path.stat().st_size == row['size'] and file_sha256(path, self._cancel) == row['sha256']
        except OSError:
            return False

    def _fetch_updater(self, asset, want, work):
        target = work / asset['name']
        if not self._same(target, {'size': asset['size'], 'sha256': want}):
            data = self._small(asset['url'], MAX_UPDATER)
            if len(data) != asset['size'] or hashlib.sha256(data).hexdigest() != want:
                raise UpdateError("The release's updater did not match its checksum, so nothing was installed.")
            target.write_bytes(data)
        return {'name': asset['name'], 'size': asset['size'], 'sha256': want}

    def _fetch_run(self, url, group, files, version, done, total, count):
        """One range request for a group of zip entries; each file is inflated, hashed and checked as it arrives."""
        start = group[0]['offset']
        last = group[-1]
        end = last['offset'] + LOCAL_HEADER + len(last['name']) + EXTRA_ALLOWANCE + last['csize'] - 1
        with self.http.open_range(url, start, end) as response:
            position = start
            for row in group:
                if self._cancel.is_set():
                    raise Cancelled()
                if row['offset'] < position:
                    raise UpdateError("The release's file list does not match its zip.")
                if row['offset'] > position:
                    read_exact(response, row['offset'] - position)
                header = read_exact(response, LOCAL_HEADER)
                signature, _, _, method, _, _, _, _, _, name_length, extra_length = struct.unpack('<IHHHHHIIIHH', header)
                if signature != 0x04034B50 or method != row['method'] or read_exact(response, name_length) != row['name']:
                    raise UpdateError("The release's file list does not match its zip.")
                if extra_length > EXTRA_ALLOWANCE:
                    raise RangeUnsupported()
                read_exact(response, extra_length)
                done = self._inflate(response, row, files, version, done, total, count)
                position = row['offset'] + LOCAL_HEADER + name_length + extra_length + row['csize']
        return done

    def _inflate(self, response, row, files, version, done, total, count):
        target = files / row['path']
        part = target.with_name(target.name + '.part')
        target.parent.mkdir(parents=True, exist_ok=True)
        inflater = zlib.decompressobj(-15) if row['method'] == 8 else None
        digest, size, left = hashlib.sha256(), 0, row['csize']
        try:
            with open(part, 'wb') as out:
                def write(data):
                    nonlocal size
                    size += len(data)
                    if size > row['size']:
                        raise UpdateError('A downloaded file is larger than the release says, so it was deleted.')
                    digest.update(data)
                    out.write(data)

                while left:
                    if self._cancel.is_set():
                        raise Cancelled()
                    block = response.read(min(left, CHUNK))
                    if not block:
                        raise UpdateError(STOPPED_TEXT)
                    left -= len(block)
                    done += len(block)
                    if inflater is None:
                        write(block)
                    else:
                        write(inflater.decompress(block, 4 * CHUNK))
                        while inflater.unconsumed_tail:
                            write(inflater.decompress(inflater.unconsumed_tail, 4 * CHUNK))
                    self._set(throttle=True, state='downloading', version=version, done=done, total=total, files=count)
                if inflater is not None:
                    write(inflater.flush())
            if size != row['size'] or digest.hexdigest() != row['sha256']:
                raise UpdateError('A downloaded file did not match its published checksum, so it was deleted.')
            os.replace(part, target)
        except BaseException:
            _unlink(part)
            raise
        return done

    def _prepare_installer(self, release, sums, work):
        asset = release['assets']['installer']
        want = self._expected(sums, asset)
        target = work / asset['name']
        part = target.with_name(target.name + '.part')
        expected = {'size': asset['size'], 'sha256': want}
        if not self._same(target, expected):
            self._check_space(asset['size'])
            self._set(state='downloading', version=release['version'], done=0, total=asset['size'], files=0)
            digest, done = hashlib.sha256(), 0
            try:
                with self.http.open(asset['url']) as response, open(part, 'wb') as out:
                    while True:
                        if self._cancel.is_set():
                            raise Cancelled()
                        block = response.read(CHUNK)
                        if not block:
                            break
                        done += len(block)
                        if done > asset['size']:
                            raise UpdateError('The download is larger than the release says, so it was deleted.')
                        digest.update(block)
                        out.write(block)
                        self._set(throttle=True, state='downloading', version=release['version'], done=done,
                                  total=asset['size'], files=0)
                if done != asset['size'] or digest.hexdigest() != want:
                    raise UpdateError('The download did not match its published checksum, so it was deleted and will not be run.')
                os.replace(part, target)
            except BaseException:
                _unlink(part)
                raise
        return {'version': release['version'], 'mode': 'installer', 'count': 0, 'download': asset['size'],
                'installer': {'name': asset['name'], 'size': asset['size'], 'sha256': want}}

    # ---- install ----
    def install(self, close_app, busy=None):
        """Check the download again, start the updater (or Setup) and close the app. Checks run off the UI thread."""
        ok, reason = self.installable()
        if not ok:
            raise UpdateError(reason)
        with self._lock:
            plan = dict(self._plan) if self._plan and self._state.get('state') == 'ready' else None
        if not plan:
            raise UpdateError('Download the update first.')
        if busy:
            raise UpdateError(busy)
        self._set(state='verifying', version=plan['version'], mode=plan['mode'], files=plan.get('count', 0), total=plan['download'])
        threading.Thread(target=self._install, args=(plan, close_app), name='update-install', daemon=True).start()
        return self.status()

    def _install(self, plan, close_app):
        work = self._work(plan['version'])
        try:
            # The files sat in UserData since they were checked; check them again right before they are used.
            if plan['mode'] == 'installer':
                setup = work / plan['installer']['name']
                if not self._same(setup, plan['installer']):
                    raise UpdateError('The downloaded update changed on disk. Download it again.')
                command = [str(setup), '/SILENT', '/SUPPRESSMSGBOXES', '/NORESTART', '/CLOSEAPPLICATIONS', f'/DIR={self.root}',
                           f'/WAITPID={self.pid}', '/RELAUNCH=1', f'/LOG={work / "setup.log"}']
            else:
                updater = work / plan['updater']['name']
                bad = [row['path'] for row in plan['files'] if not self._same(work / 'files' / row['path'], row)]
                if bad or not self._same(updater, plan['updater']):
                    raise UpdateError('Some downloaded files changed on disk. Download the update again.')
                listing = work / 'apply.txt'
                listing.write_text(''.join(f'+{row["path"]}\n' for row in plan['files'])
                                   + ''.join(f'-{path}\n' for path in plan['remove'] if safe_path(path, removal=True)),
                                   encoding='utf-8')
                _unlink(work / 'result.txt')
                command = [str(updater), '/SILENT', '/SUPPRESSMSGBOXES', '/NOCANCEL', '/NORESTART', f'/DIR={self.root}',
                           f'/FROM={work / "files"}', f'/LIST={listing}', f'/RESULT={work / "result.txt"}',
                           f'/WAITPID={self.pid}', '/RELAUNCH=1', f'/LOG={work / "updater.log"}']
            self.launch(command)
        except UpdateError as exc:
            self._forget(work)
            self._set(state='failed', version=plan['version'], error=str(exc))
            return
        except Exception as exc:
            logger.info('Starting the update failed: %s', exc)
            self._set(state='ready', version=plan['version'], mode=plan['mode'], files=plan.get('count', 0),
                      total=plan['download'], error='The update did not start. Try again.')
            return
        self._set(state='installing', version=plan['version'], mode=plan['mode'])
        close_app()

    def _same(self, path, expected):
        try:
            return path.stat().st_size == expected['size'] and file_sha256(path) == expected['sha256']
        except OSError:
            return False

    def _forget(self, work):
        with self._lock:
            self._plan = None
        _unlink(work / 'plan.json')
