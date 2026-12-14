"""In-app updates (owner 2026-12-15): "just the update files are downloaded and installed".

app_update.Updater against a real release built in a temp folder: a portable zip, its file list from
tools/release_manifest.py, SHA256SUMS.txt and a GitHub-style release answer. The network is a fake that serves those
bytes (whole files and byte ranges). The updater program itself (build/updater.iss) is compiled and run against a temp
install folder when Inno Setup is on this PC."""
import hashlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path

import app_update
from app_update import RangeUnsupported, Updater, UpdateError

SOURCE = Path(__file__).resolve().parents[1]
PAGE = 'https://github.com/saket3106/Offline-Studio/releases/'
API = 'https://api.github.com/repos/saket3106/Offline-Studio/releases/latest'


def tool(name):
    spec = importlib.util.spec_from_file_location(name, SOURCE / 'tools' / f'{name}.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha(data):
    return hashlib.sha256(data).hexdigest()


OLD = {
    'Application/Offline Studio.exe': b'exe 1.4' * 300,
    'Application/same.dll': b'unchanged library ' * 5000,
    'Application/changed.dll': b'old library ' * 4000,
    'Application/ui/index.html': b'<html>1.4</html>',
    'Application/ui/assets/old-1a2b.js': b'old page code',
    'Models/Engines/llama/llama-server.exe': b'engine ' * 9000,
    'START HERE.txt': b'Offline Studio 1.4.0',
}
NEW = {
    'Application/Offline Studio.exe': b'exe 1.5' * 300,
    'Application/same.dll': OLD['Application/same.dll'],
    'Application/changed.dll': b'new library ' * 4000,
    'Application/stored.bin': os.urandom(3000),
    'Application/new/module.pyd': b'brand new module ' * 700,
    'Application/ui/index.html': b'<html>1.5</html>',
    'Application/ui/assets/new-9f8e.js': b'new page code',
    'Models/Engines/llama/llama-server.exe': OLD['Models/Engines/llama/llama-server.exe'],
    'Models/README.txt': b'models',
    'START HERE.txt': b'Offline Studio 1.5.0',
}
CHANGED = sorted(p for p in NEW if OLD.get(p) != NEW[p])


class FakeHttp:
    """Serves the release's files; ranges like GitHub's file host. ranges=False acts like a proxy that drops them."""

    def __init__(self, files, ranges=True):
        self.files, self.ranges, self.calls = files, ranges, []
        self.before_range = None

    def open(self, url):
        self.calls.append(('get', url))
        if url not in self.files:
            raise OSError('404')
        return io.BytesIO(self.files[url])

    def open_range(self, url, start, end):
        self.calls.append(('range', url, start, end))
        if self.before_range:
            self.before_range()
        if not self.ranges:
            raise RangeUnsupported()
        return io.BytesIO(self.files[url][start:end + 1])


def make_release(folder, version='1.5.0', files=NEW, with_list=True, with_installer=True, tamper=None):
    """A release like the workflow makes: zip, file list, updater, installer, SHA256SUMS.txt and the API answer."""
    folder.mkdir(parents=True, exist_ok=True)
    zip_path = folder / f'OfflineStudio-{version}-win64.zip'
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path, data in files.items():
            method = zipfile.ZIP_STORED if path.endswith('.bin') else zipfile.ZIP_DEFLATED
            archive.writestr(f'OfflineStudio/{path}', data, compress_type=method)
        archive.writestr('OfflineStudio/UserData/', '')
        archive.writestr('OfflineStudio/Models/Chat/.keep', '')
    manifest = tool('release_manifest').build(zip_path)
    assets = {zip_path.name: zip_path.read_bytes(),
              f'OfflineStudio-{version}-Updater.exe': b'MZ updater ' * 100,
              f'OfflineStudio-{version}-Setup-x64.exe': b'MZ full installer ' * 500}
    if tamper:
        tamper(manifest, assets)
    if with_list:
        assets[f'OfflineStudio-{version}-files.json'] = json.dumps(manifest).encode()
    if not with_installer:
        del assets[f'OfflineStudio-{version}-Setup-x64.exe']
    sums = ''.join(f'{sha(data)}  {name}\n' for name, data in assets.items())
    assets['SHA256SUMS.txt'] = sums.encode()
    answer = {'tag_name': f'v{version}', 'draft': False, 'prerelease': False,
              'assets': [{'name': name, 'size': len(data), 'browser_download_url': f'{PAGE}download/v{version}/{name}',
                          'digest': 'sha256:' + sha(data)} for name, data in assets.items()]}
    served = {f'{PAGE}download/v{version}/{name}': data for name, data in assets.items()}
    served[API] = json.dumps(answer).encode()
    return served, manifest


def write_tree(root, files):
    for path, data in files.items():
        target = root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def tree(root):
    return {str(p.relative_to(root)).replace('\\', '/'): p.read_bytes() for p in root.rglob('*') if p.is_file()}


class Case(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='osupd-'))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.root = self.tmp / 'OfflineStudio'
        write_tree(self.root, OLD)
        (self.root / 'UserData').mkdir()
        self.launched = []
        self.closed = []

    def updater(self, served, ranges=True, current='1.4.0', **extra):
        self.http = FakeHttp(served, ranges)
        options = dict(frozen=True, http=self.http, launch=self.launched.append, free_space=lambda _: 10 ** 12, pid=4321)
        options.update(extra)
        return Updater(self.root / 'UserData', self.root / 'Application', current, API, PAGE, **options)

    def run_download(self, updater):
        updater.start()
        updater._thread.join(30)
        return updater.status()


class ReleaseRules(unittest.TestCase):
    def test_only_a_newer_release_of_this_project(self):
        served, _ = make_release(Path(tempfile.mkdtemp(prefix='osrel-')))
        answer = json.loads(served[API])
        release = app_update.pick_release(answer, '1.4.0', PAGE)
        self.assertEqual(release['version'], '1.5.0')
        self.assertEqual(set(release['assets']), {'zip', 'list', 'updater', 'installer', 'sums'})
        self.assertEqual(len(release['assets']['zip']['digest']), 64)
        with self.assertRaisesRegex(UpdateError, 'latest version'):
            app_update.pick_release(answer, '1.5.0', PAGE)
        moved = json.loads(served[API])
        moved['assets'][0]['browser_download_url'] = 'https://example.com/OfflineStudio-1.5.0-win64.zip'
        with self.assertRaisesRegex(UpdateError, 'unexpected address'):
            app_update.pick_release(moved, '1.4.0', PAGE)
        with self.assertRaises(UpdateError):
            app_update.pick_release(dict(answer, prerelease=True), '1.4.0', PAGE)
        bare = dict(answer, assets=[a for a in answer['assets'] if a['name'] != 'SHA256SUMS.txt'])
        with self.assertRaisesRegex(UpdateError, 'release page'):
            app_update.pick_release(bare, '1.4.0', PAGE)

    def test_paths_stay_inside_what_setup_installs(self):
        for path in ('Application/a.dll', 'Application/ui/x.js', 'Models/Engines/e/x.dll', 'Models/OCR/a.onnx',
                     'Models/README.txt', 'START HERE.txt'):
            self.assertTrue(app_update.safe_path(path), path)
        for path in ('UserData/offline_gpt.sqlite3', 'Models/Chat/model.gguf', '../evil.dll', 'Application/../x',
                     '/Application/x', 'Application\\x', 'C:/x', 'Application//x', 'Application/./x', ''):
            self.assertFalse(app_update.safe_path(path), path)
        self.assertTrue(app_update.safe_path('Application/ui/old.js', removal=True))
        self.assertFalse(app_update.safe_path('Application/old.dll', removal=True))

    def test_only_github_hosts(self):
        for url in ('https://github.com/x', 'https://api.github.com/x', 'https://release-assets.githubusercontent.com/x',
                    'https://objects.githubusercontent.com/x'):
            self.assertTrue(app_update.host_allowed(url), url)
        for url in ('http://github.com/x', 'https://github.com.evil.example/x', 'https://evilgithubusercontent.com/x',
                    'https://example.com/x'):
            self.assertFalse(app_update.host_allowed(url), url)
        handler = app_update._GitHubRedirects()
        with self.assertRaisesRegex(UpdateError, 'unexpected address'):
            handler.redirect_request(None, None, 302, 'Found', {}, 'https://example.com/file.exe')

    def test_file_list_from_the_zip(self):
        folder = Path(tempfile.mkdtemp(prefix='osrel-'))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        _, manifest = make_release(folder)
        paths = [row['path'] for row in manifest['files']]
        self.assertEqual(sorted(paths), sorted(NEW))  # UserData and .keep placeholders are not update files
        row = next(r for r in manifest['files'] if r['path'] == 'Application/changed.dll')
        self.assertEqual(row['sha256'], sha(NEW['Application/changed.dll']))
        self.assertEqual(manifest['version'], '1.5.0')
        self.assertEqual(manifest['prefix'], 'OfflineStudio/')
        target = tool('release_manifest').main([str(folder / 'OfflineStudio-1.5.0-win64.zip'), str(folder)])
        self.assertEqual(target.name, 'OfflineStudio-1.5.0-files.json')
        bad = folder / 'release.zip'
        shutil.copy(folder / 'OfflineStudio-1.5.0-win64.zip', bad)
        with self.assertRaises(SystemExit):
            tool('release_manifest').build(bad)


class Download(Case):
    def test_downloads_only_the_changed_files(self):
        served, manifest = make_release(self.tmp / 'release')
        updater = self.updater(served)
        status = self.run_download(updater)
        self.assertEqual(status['state'], 'ready', status)
        self.assertEqual(status['mode'], 'patch')
        self.assertEqual(status['files'], len(CHANGED))
        files = self.root / 'UserData' / 'updates' / '1.5.0' / 'files'
        self.assertEqual(tree(files), {p: NEW[p] for p in CHANGED})
        rows = {r['path']: r for r in manifest['files']}
        self.assertEqual(status['total'], sum(rows[p]['csize'] for p in CHANGED))
        plan = json.loads((files.parent / 'plan.json').read_text())
        self.assertEqual(plan['remove'], ['Application/ui/assets/old-1a2b.js'])
        self.assertEqual(plan['updater']['name'], 'OfflineStudio-1.5.0-Updater.exe')
        # Only byte ranges of the zip were fetched (nearby small files share one request), never the whole release.
        ranges = [c for c in self.http.calls if c[0] == 'range']
        self.assertLess(len(ranges), len(CHANGED))
        self.assertNotIn(('get', f'{PAGE}download/v1.5.0/OfflineStudio-1.5.0-win64.zip'), self.http.calls)
        self.assertNotIn(('get', f'{PAGE}download/v1.5.0/OfflineStudio-1.5.0-Setup-x64.exe'), self.http.calls)

    def test_hashes_are_cached_and_staged_files_reused(self):
        served, _ = make_release(self.tmp / 'release')
        updater = self.updater(served)
        self.assertEqual(self.run_download(updater)['state'], 'ready')
        cache = json.loads((self.root / 'UserData' / 'updates' / 'hashes.json').read_text())
        self.assertEqual(cache['Application/same.dll'][2], sha(OLD['Application/same.dll']))
        again = self.updater(served)
        self.assertEqual(self.run_download(again)['state'], 'ready')
        self.assertFalse([c for c in self.http.calls if c[0] == 'range'])  # every changed file was already here

    def test_a_file_list_that_does_not_match_its_checksum_stops(self):
        served, _ = make_release(self.tmp / 'release')
        url = f'{PAGE}download/v1.5.0/OfflineStudio-1.5.0-files.json'
        served[url] = served[url].replace(b'"format": 1', b'"format":1')  # same meaning, different bytes
        status = self.run_download(self.updater(served))
        self.assertEqual(status['state'], 'failed')
        self.assertIn('did not match its checksum', status['error'])
        self.assertFalse((self.root / 'UserData' / 'updates' / '1.5.0' / 'files').exists())

    def test_a_file_list_naming_user_data_stops(self):
        def tamper(manifest, assets):
            manifest['files'][0]['path'] = 'UserData/offline_gpt.sqlite3'
        served, _ = make_release(self.tmp / 'release', tamper=tamper)
        status = self.run_download(self.updater(served))
        self.assertEqual(status['state'], 'failed')
        self.assertIn('names a file it should not', status['error'])

    def test_a_damaged_download_is_deleted(self):
        served, manifest = make_release(self.tmp / 'release')
        url = f'{PAGE}download/v1.5.0/OfflineStudio-1.5.0-win64.zip'
        row = next(r for r in manifest['files'] if r['path'] == 'Application/stored.bin')
        data = bytearray(served[url])
        data[row['offset'] + 30 + len('OfflineStudio/Application/stored.bin') + 10] ^= 0xFF  # one byte inside the stored file
        served[url] = bytes(data)
        status = self.run_download(self.updater(served))
        self.assertEqual(status['state'], 'failed')
        self.assertIn('did not match its published checksum', status['error'])
        files = self.root / 'UserData' / 'updates' / '1.5.0' / 'files'
        self.assertFalse((files / 'Application' / 'stored.bin').exists())
        self.assertFalse(list(files.rglob('*.part')))

    def test_cancel_keeps_what_was_checked(self):
        served, _ = make_release(self.tmp / 'release')
        updater = self.updater(served)
        self.http.before_range = updater.cancel
        status = self.run_download(updater)
        self.assertEqual(status['state'], 'cancelled')
        self.assertFalse(list((self.root / 'UserData' / 'updates').rglob('*.part')))
        self.assertFalse((self.root / 'UserData' / 'updates' / '1.5.0' / 'plan.json').exists())

    def test_offline_mode_source_runs_and_moved_copies_do_not_download(self):
        served, _ = make_release(self.tmp / 'release')
        with self.assertRaisesRegex(UpdateError, 'Never'):
            self.updater(served, blocked=lambda: 'Internet access is set to Never').start()
        self.assertEqual(self.http.calls, [])
        source = self.updater(served, frozen=False)
        self.assertEqual(source.status()['installable'], False)
        with self.assertRaisesRegex(UpdateError, 'source run'):
            source.start()
        (self.root / 'Application').rename(self.root / 'App')
        moved = Updater(self.root / 'UserData', self.root / 'App', '1.4.0', API, PAGE, frozen=True, http=FakeHttp(served))
        self.assertIn('rearranged', moved.status()['reason'])

    def test_not_enough_space(self):
        served, _ = make_release(self.tmp / 'release')
        status = self.run_download(self.updater(served, free_space=lambda _: 1000))
        self.assertEqual(status['state'], 'failed')
        self.assertIn('Not enough free space', status['error'])

    def test_without_range_requests_an_installed_copy_downloads_setup(self):
        served, _ = make_release(self.tmp / 'release')
        (self.root / 'unins000.exe').write_bytes(b'uninstaller')
        updater = self.updater(served, ranges=False)
        status = self.run_download(updater)
        self.assertEqual((status['state'], status['mode']), ('ready', 'installer'), status)
        updater.install(lambda: self.closed.append(True))
        self.wait_for(updater, 'installing')
        command = self.launched[0]
        self.assertTrue(command[0].endswith('OfflineStudio-1.5.0-Setup-x64.exe'))
        for arg in ('/SILENT', '/SUPPRESSMSGBOXES', f'/DIR={self.root}', '/WAITPID=4321', '/RELAUNCH=1'):
            self.assertIn(arg, command)
        self.assertEqual(self.closed, [True])

    def test_without_range_requests_a_portable_copy_says_why(self):
        served, _ = make_release(self.tmp / 'release')
        status = self.run_download(self.updater(served, ranges=False))
        self.assertEqual(status['state'], 'failed')
        self.assertIn('partial downloads', status['error'])

    def wait_for(self, updater, state):
        for _ in range(200):
            if updater.status()['state'] == state:
                return
            time.sleep(0.02)
        self.fail(updater.status())


class Install(Case):
    def ready(self):
        served, _ = make_release(self.tmp / 'release')
        updater = self.updater(served)
        self.assertEqual(self.run_download(updater)['state'], 'ready')
        return updater

    def wait_for(self, updater, state):
        for _ in range(200):
            if updater.status()['state'] == state:
                return updater.status()
            time.sleep(0.02)
        self.fail(updater.status())

    def test_starts_the_updater_with_the_file_list_and_closes_the_app(self):
        updater = self.ready()
        updater.install(lambda: self.closed.append(True))
        self.wait_for(updater, 'installing')
        work = self.root / 'UserData' / 'updates' / '1.5.0'
        command = self.launched[0]
        self.assertEqual(command[0], str(work / 'OfflineStudio-1.5.0-Updater.exe'))
        for arg in ('/SILENT', '/SUPPRESSMSGBOXES', '/NOCANCEL', f'/DIR={self.root}', f'/FROM={work / "files"}',
                    f'/LIST={work / "apply.txt"}', f'/RESULT={work / "result.txt"}', '/WAITPID=4321', '/RELAUNCH=1'):
            self.assertIn(arg, command)
        lines = (work / 'apply.txt').read_text().splitlines()
        self.assertEqual(sorted(l[1:] for l in lines if l.startswith('+')), CHANGED)
        self.assertEqual([l for l in lines if l.startswith('-')], ['-Application/ui/assets/old-1a2b.js'])
        self.assertEqual(self.closed, [True])

    def test_a_file_changed_after_download_is_not_installed(self):
        updater = self.ready()
        (self.root / 'UserData' / 'updates' / '1.5.0' / 'files' / 'Application' / 'changed.dll').write_bytes(b'swapped')
        updater.install(lambda: self.closed.append(True))
        status = self.wait_for(updater, 'failed')
        self.assertIn('changed on disk', status['error'])
        self.assertEqual((self.launched, self.closed), ([], []))

    def test_busy_or_not_downloaded(self):
        updater = self.ready()
        with self.assertRaisesRegex(UpdateError, 'Finish'):
            updater.install(lambda: None, busy=app_update.BUSY_TEXT)
        shutil.rmtree(self.root / 'UserData' / 'updates')
        fresh = self.updater({})
        with self.assertRaisesRegex(UpdateError, 'Download the update first'):
            fresh.install(lambda: None)

    def test_a_ready_download_survives_a_restart(self):
        self.ready()
        again = self.updater({})
        self.assertEqual(again.status()['state'], 'ready')
        self.assertEqual(again.status()['version'], '1.5.0')

    def test_next_start_shows_the_outcome_and_cleans_up(self):
        self.ready()
        work = self.root / 'UserData' / 'updates' / '1.5.0'
        (work / 'result.txt').write_text('failed: A file is in use and could not be replaced: Application\\x.dll. Your current version was kept.')
        failed = self.updater({})
        self.assertEqual(failed.status()['state'], 'failed')
        self.assertIn('Your current version was kept', failed.status()['error'])
        self.assertFalse((work / 'plan.json').exists())
        # After a successful update the new version starts: it says so and removes the download and the backup.
        (work / 'plan.json').write_text(json.dumps({'version': '1.5.0', 'mode': 'patch'}))
        (self.root / '.update-backup-1.5.0' / 'Application').mkdir(parents=True)
        updated = self.updater({}, current='1.5.0')
        self.assertEqual(updated.status(), {'state': 'updated', 'version': '1.5.0', 'installable': True})
        self.assertEqual(updated.clean(), 2)
        self.assertFalse(work.exists())
        self.assertFalse((self.root / '.update-backup-1.5.0').exists())
        self.assertTrue((self.root / 'Application' / 'same.dll').exists())


def find_iscc():
    try:
        return tool('build_installer').find_iscc()
    except SystemExit:
        return None


@unittest.skipUnless(sys.platform == 'win32' and find_iscc(), 'needs Inno Setup 6 (ISCC.exe)')
class UpdaterProgram(Case):
    """The real updater, compiled from build/updater.iss and run silently against the temp install folder."""

    @classmethod
    def setUpClass(cls):
        cls.out = Path(tempfile.mkdtemp(prefix='osupx-'))
        result = subprocess.run([str(find_iscc()), '/Q', '/DAppVersion=1.5.0', f'/DOutputDir={cls.out}',
                                 str(SOURCE / 'build' / 'updater.iss')], cwd=SOURCE / 'build', capture_output=True, text=True)
        if result.returncode:
            raise AssertionError(result.stdout + result.stderr)
        cls.exe = cls.out / 'OfflineStudio-1.5.0-Updater.exe'

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.out, ignore_errors=True)

    def apply(self, listing, hold=None):
        work = self.root / 'UserData' / 'updates' / '1.5.0'
        files = work / 'files'
        (work / 'apply.txt').write_text(listing, encoding='utf-8')
        waiter = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(1.5)'])
        holder = None
        if hold:
            holder = subprocess.Popen([sys.executable, '-c', f'f = open(r"{self.root / hold}", "rb"); import time; time.sleep(30)'])
            time.sleep(0.5)
        try:
            started = time.monotonic()
            subprocess.run([str(self.exe), '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NOCANCEL', '/NORESTART', f'/DIR={self.root}',
                            f'/FROM={files}', f'/LIST={work / "apply.txt"}', f'/RESULT={work / "result.txt"}',
                            f'/WAITPID={waiter.pid}', f'/LOG={work / "updater.log"}'], timeout=120)
            self.assertGreater(time.monotonic() - started, 0.8)  # it waited for the app's process to exit
        finally:
            if holder:
                holder.kill()
                holder.wait()
            waiter.wait()
        return (work / 'result.txt').read_text(encoding='utf-8')

    def test_downloaded_files_are_swapped_in(self):
        served, _ = make_release(self.tmp / 'release')
        updater = self.updater(served)
        self.assertEqual(self.run_download(updater)['state'], 'ready')
        updater.install(lambda: None)
        for _ in range(200):
            if self.launched:
                break
            time.sleep(0.02)
        listing = (self.root / 'UserData' / 'updates' / '1.5.0' / 'apply.txt').read_text()
        self.assertEqual(self.apply(listing), 'ok')
        after = {p: d for p, d in tree(self.root).items() if not p.startswith('UserData/')}
        self.assertEqual(after, NEW)  # changed and new files in place, the old page file gone, the rest untouched
        self.assertFalse((self.root / '.update-backup-1.5.0').exists())

    def test_a_file_in_use_puts_every_old_file_back(self):
        served, _ = make_release(self.tmp / 'release')
        self.assertEqual(self.run_download(self.updater(served))['state'], 'ready')
        listing = ''.join(f'+{p}\n' for p in CHANGED)
        before = tree(self.root)
        result = self.apply(listing, hold='Application/changed.dll')
        self.assertTrue(result.startswith('failed: A file is in use'), result)
        self.assertIn('Your current version was kept', result)
        after = tree(self.root)
        self.assertEqual({p: d for p, d in after.items() if not p.startswith('UserData/')},
                         {p: d for p, d in before.items() if not p.startswith('UserData/')})
        # The new files went back to the download folder, so trying again downloads nothing.
        self.assertEqual(tree(self.root / 'UserData' / 'updates' / '1.5.0' / 'files'), {p: NEW[p] for p in CHANGED})

    def test_a_path_outside_the_app_is_refused(self):
        served, _ = make_release(self.tmp / 'release')
        self.assertEqual(self.run_download(self.updater(served))['state'], 'ready')
        before = tree(self.root)
        result = self.apply('+Application/changed.dll\n+../outside.txt\n')
        self.assertIn('outside the app', result)
        self.assertFalse((self.tmp / 'outside.txt').exists())
        self.assertEqual(tree(self.root)['Application/changed.dll'], before['Application/changed.dll'])


class BridgeWiring(unittest.TestCase):
    """DesktopBridge.updateRequest: the page's requests, the busy guard and the start-up report."""

    def setUp(self):
        import app
        from types import SimpleNamespace
        from unittest.mock import Mock
        self.app = app
        self.fake = Mock()
        self.fake.status.return_value = {'state': 'idle', 'installable': True}
        self.fake.start.return_value = {'state': 'checking', 'installable': True}
        self.fake.install.return_value = {'state': 'verifying', 'installable': True}
        old = app._app_updater
        app._app_updater = self.fake
        self.addCleanup(setattr, app, '_app_updater', old)
        self.backend = SimpleNamespace(busy=False, voice_mode_active=False)
        self.bridge = SimpleNamespace(backend=self.backend, event=Mock(), agent=SimpleNamespace(worker=None), workspace_jobs={},
                                      workspace_finished_ids=set(), updateQuit=SimpleNamespace(emit=Mock()))

    def call(self, op):
        return json.loads(self.app.DesktopBridge.updateRequest(self.bridge, json.dumps({'op': op})))

    def test_requests_and_the_busy_guard(self):
        self.assertEqual(self.call('status')['status']['state'], 'idle')
        self.assertEqual(self.call('download')['status']['state'], 'checking')
        self.call('cancel')
        self.fake.cancel.assert_called_once_with()
        self.call('install')
        self.fake.install.assert_called_with(self.bridge.updateQuit.emit, None)
        self.backend.busy = True
        self.call('install')
        self.fake.install.assert_called_with(self.bridge.updateQuit.emit, app_update.BUSY_TEXT)
        self.backend.busy = False
        self.bridge.agent.worker = object()
        self.call('install')
        self.fake.install.assert_called_with(self.bridge.updateQuit.emit, app_update.BUSY_TEXT)
        self.assertFalse(self.call('unknown')['ok'])
        self.fake.emit({'state': 'downloading'})  # progress reaches the page as updateProgress events
        self.assertEqual(json.loads(self.bridge.event.emit.call_args[0][0]), {'type': 'updateProgress', 'status': {'state': 'downloading'}})

    def test_after_an_update_the_app_says_how_it_went_once(self):
        self.fake.status.return_value = {'state': 'updated', 'version': '1.5.0', 'installable': True}
        self.app.DesktopBridge._update_startup(self.bridge)
        for _ in range(100):
            if self.fake.clean.called:
                break
            time.sleep(0.02)
        self.fake.clean.assert_called_once_with()
        event = json.loads(self.bridge.event.emit.call_args[0][0])
        self.assertEqual(event['status'], {'state': 'updated', 'version': '1.5.0', 'installable': True, 'notice': True})


class ReleaseScripts(unittest.TestCase):
    def test_the_workflow_publishes_the_file_list_and_the_updater(self):
        workflow = (SOURCE / '.github' / 'workflows' / 'release-windows.yml').read_text(encoding='utf-8')
        for name in ('OfflineStudio-$env:VERSION-files.json', 'OfflineStudio-$env:VERSION-Updater.exe'):
            self.assertIn(name, workflow)
        self.assertIn("'.exe', '.zip', '.json'", workflow)  # both are in SHA256SUMS.txt
        build = (SOURCE / 'tools' / 'build_installer.py').read_text(encoding='utf-8')
        self.assertIn("'updater.iss'", build)
        self.assertIn("release_tool('release_manifest')", build)

    def test_setup_waits_for_the_app_and_reopens_it_after_a_silent_update(self):
        iss = (SOURCE / 'build' / 'installer.iss').read_text(encoding='utf-8')
        self.assertIn("{param:waitpid|0}", iss)
        self.assertIn('Check: RelaunchAfterUpdate', iss)
        self.assertIn("WizardSilent and (ExpandConstant('{param:relaunch|0}') = '1')", iss)
        # Program files an update added are removed on uninstall, unless an old portable copy kept chats there.
        self.assertIn(r"DelTree(Folder + '\Application', True, True, True)", iss)
        self.assertIn(r"FileExists(Folder + '\Application\offline_gpt.sqlite3')", iss)

    def test_the_updater_only_touches_what_setup_installs(self):
        iss = (SOURCE / 'build' / 'updater.iss').read_text(encoding='utf-8')
        for text in ('Uninstallable=no', 'PrivilegesRequired=lowest', "'application\\ui\\'", "'models\\engines\\'",
                     'function RollBack', "Param('waitpid')", "'Inno Setup: App Path'"):
            self.assertIn(text, iss)
        self.assertNotIn('userdata', iss.lower().split('[code]')[1].replace("'userdata", ''))


if __name__ == '__main__':
    unittest.main()
