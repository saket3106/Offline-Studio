"""Phase 6 (2026-12-01): the Inno Setup installer, the runtime bundle and the release workflows.

Owner's constraints: per-user install without an administrator prompt, UserData never written or uninstalled, a
running copy closed before files are replaced, a draft (never published) release, and pinned, checked downloads."""
import ctypes
import ctypes.wintypes
import importlib.util
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock

SOURCE = Path(__file__).resolve().parents[1]


def tool(name):
    spec = importlib.util.spec_from_file_location(name, SOURCE / 'tools' / f'{name}.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


class InstallerScriptTests(unittest.TestCase):
    def setUp(self):
        self.iss = (SOURCE / 'build' / 'installer.iss').read_text(encoding='utf-8')

    def test_per_user_install_with_the_owner_settings(self):
        for line in ('PrivilegesRequired=lowest', r'DefaultDirName={localappdata}\Programs\OfflineStudio', 'SolidCompression=yes',
                     'OutputBaseFilename=OfflineStudio-{#AppVersion}-Setup-x64', 'CloseApplications=force', 'DiskSpanning=no'):
            self.assertIn(line, self.iss)
        self.assertNotIn('PrivilegesRequiredOverridesAllowed', self.iss)

    def test_user_data_is_never_written_or_uninstalled(self):
        files = [l for l in self.iss.splitlines() if l.startswith('Source:')]
        self.assertTrue(files)
        self.assertFalse([l for l in files if 'UserData' in l])
        deleting = self.iss.split('[InstallDelete]')[1].split('[Files]')[0] + self.iss.split('[UninstallDelete]')[1].split('[Code]')[0]
        self.assertNotIn('UserData', deleting); self.assertNotIn('Models', deleting)
        self.assertIn(r'Name: "{app}\UserData"; Flags: uninsneveruninstall', self.iss)
        # Removing data only after a question that defaults to No, never in a silent uninstall.
        self.assertIn('MB_DEFBUTTON2', self.iss); self.assertIn('UninstallSilent then', self.iss)

    def test_desktop_shortcut_is_optional(self):
        self.assertIn('Name: "desktopicon"', self.iss)
        self.assertIn('Flags: unchecked', self.iss.split('[Tasks]')[1].split('[Dirs]')[0])


class SessionEndTests(unittest.TestCase):
    """The upgrade test found a running copy ignored the Restart Manager, so setup aborted."""

    def test_end_session_closes_through_the_close_button_path_once(self):
        import app
        calls = []
        f = app.SessionEndFilter(lambda: calls.append(1))
        for message, wparam in ((0x0011, 1), (0x0016, 0), (0x0016, 1), (0x0016, 1)):
            msg = ctypes.wintypes.MSG(); msg.message = message; msg.wParam = wparam
            self.assertEqual(f.nativeEventFilter(b'windows_generic_MSG', ctypes.addressof(msg)), (False, 0))
        self.assertEqual(calls, [1])

    def test_a_running_task_is_cancelled_without_asking(self):
        import app
        window = MagicMock(); window._closing = False; window.backend.busy = True
        app.close_for_session_end(window)
        window.backend.cancel_current.assert_called_once(); window.close.assert_called_once()
        self.assertTrue(window._closing)


class RuntimeBundleTests(unittest.TestCase):
    def test_only_files_pyinstaller_does_not_make_go_in_the_bundle(self):
        rb = tool('runtime_bundle')
        with tempfile.TemporaryDirectory() as folder:
            dist = Path(folder); (dist / 'PySide6').mkdir(); (dist / 'PySide6' / 'Qt6Core.dll').write_bytes(b'')
            rows = [(Path('a'), 'Application/PySide6/Qt6Core.dll'), (Path('b'), 'Application/llama-server.exe'),
                    (Path('c'), 'Models/Engines/llama-vulkan-b12780/llama-server.exe')]
            self.assertEqual([n for _, n in rb.runtime_rows(dist, rows)],
                             ['Application/llama-server.exe', 'Models/Engines/llama-vulkan-b12780/llama-server.exe'])

    def test_install_checks_the_lock_and_never_overwrites_or_escapes(self):
        rb = tool('runtime_bundle')
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder); archive = folder / 'r.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('Application/llama-server.exe', b'x')
            rb.LOCK = folder / 'lock.json'
            rb.LOCK.write_text(json.dumps({'sha256': rb.sha256(archive), 'bytes': archive.stat().st_size}))
            root = folder / 'root'; (root / 'Application').mkdir(parents=True)
            rb.install(archive, root)
            self.assertEqual((root / 'Application' / 'llama-server.exe').read_bytes(), b'x')
            with self.assertRaises(SystemExit):  # already there: never overwritten
                rb.install(archive, root)
            rb.LOCK.write_text(json.dumps({'sha256': '0' * 64, 'bytes': archive.stat().st_size}))
            with self.assertRaises(SystemExit):  # not the pinned archive
                rb.install(archive, folder / 'other')
        # The portable zip of an earlier release: only the listed runtime files come out of it, and all of them must exist.
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder); archive = folder / 'r.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                z.writestr('OfflineStudio/Application/llama-server.exe', b'engine')
                z.writestr('OfflineStudio/Application/Offline Studio.exe', b'old app')
            rb.LOCK = folder / 'lock.json'
            lock = {'sha256': rb.sha256(archive), 'bytes': archive.stat().st_size, 'prefix': 'OfflineStudio/',
                    'only': ['Application/llama-server.exe']}
            rb.LOCK.write_text(json.dumps(lock))
            rb.install(archive, folder / 'root')
            self.assertEqual([p.name for p in (folder / 'root').rglob('*') if p.is_file()], ['llama-server.exe'])
            rb.LOCK.write_text(json.dumps({**lock, 'only': ['Application/llama-server.exe', 'Application/gone.dll']}))
            with self.assertRaises(SystemExit):
                rb.install(archive, folder / 'other')
        # Microsoft's C runtime files the runner's Python build already ships: the build's copy is kept, nothing stops.
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder); archive = folder / 'r.zip'
            with zipfile.ZipFile(archive, 'w') as z:
                for name in ('api-ms-win-core-console-l1-1-0.dll', 'ucrtbase.dll', 'VCOMP140.dll', 'ggml-cpu.dll'):
                    z.writestr(f'Application/{name}', b'bundle')
            rb.LOCK = folder / 'lock.json'
            rb.LOCK.write_text(json.dumps({'sha256': rb.sha256(archive), 'bytes': archive.stat().st_size}))
            app = folder / 'root' / 'Application'; app.mkdir(parents=True)
            for name in ('api-ms-win-core-console-l1-1-0.dll', 'ucrtbase.dll', 'VCOMP140.dll'):
                (app / name).write_bytes(b'build')
            rb.install(archive, folder / 'root')
            self.assertEqual((app / 'ucrtbase.dll').read_bytes(), b'build')
            self.assertEqual((app / 'ggml-cpu.dll').read_bytes(), b'bundle')
            (app / 'ggml-cpu.dll').write_bytes(b'build')
            with self.assertRaises(SystemExit):  # an engine file is never replaced, whatever is there
                rb.install(archive, folder / 'root')
        self.assertFalse(rb.ucrt_redistributable('Application/ggml/api-ms-win-x.dll'))  # only directly in Application
        self.assertFalse(rb.ucrt_redistributable('Models/Engines/v/ucrtbase.dll'))
        for bad in ('../x.dll', '/x.dll', 'C:/x.dll', 'UserData/x', 'Application/../../x'):
            with self.assertRaises(SystemExit, msg=bad):
                rb.safe_name(bad)


class WorkflowTests(unittest.TestCase):
    def test_the_ocr_models_ship_pinned_and_checked(self):
        # 1.4: a fresh install must read scanned PDF pages, so the build adds the models from the pinned wheel.
        ocr = tool('ocr_models')
        iss = (SOURCE / 'build' / 'installer.iss').read_text(encoding='utf-8')
        self.assertIn('Source: "{#SourceDir}\\Models\\OCR\\*"; DestDir: "{app}\\Models\\OCR"', iss)
        flow = (SOURCE / '.github' / 'workflows' / 'release-windows.yml').read_text(encoding='utf-8')
        self.assertLess(flow.index('tools/runtime_bundle.py install'), flow.index('python tools/ocr_models.py install $env:ROOT'))
        self.assertLess(flow.index('python tools/ocr_models.py check $env:ROOT'), flow.index('tools/build_installer.py'))
        import pdf_ocr
        self.assertEqual(set(ocr.MODELS), {pdf_ocr.DET, pdf_ocr.REC})
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'root'
            self.assertEqual(sorted(ocr.missing(root)), sorted(ocr.MODELS))
            wheel = Path(folder) / ocr.WHEEL
            with zipfile.ZipFile(wheel, 'w') as z:
                for name in ocr.MODELS:
                    z.writestr(f'rapidocr_onnxruntime/models/{name}', b'not the model')
            with self.assertRaises(SystemExit):  # a wheel that is not the pinned one is refused
                ocr.extract(wheel, root)
            self.assertFalse((root / 'Models' / 'OCR').exists())
            ocr.WHEEL_SHA256, saved = ocr.digest(wheel.read_bytes()), ocr.WHEEL_SHA256
            try:
                with self.assertRaises(SystemExit):  # so is a model that differs from its pinned hash
                    ocr.extract(wheel, root)
            finally:
                ocr.WHEEL_SHA256 = saved
            self.assertEqual(sorted(ocr.missing(root)), sorted(ocr.MODELS))

    def test_the_speech_models_ship_pinned_and_checked(self):
        # Owner, 2026-12-15: "Hey Studio" and voice input work right after installing.
        voice, package = tool('voice_models'), tool('make_release_zip')
        self.assertEqual(set(voice.MODELS), {'ggml-tiny.en-q8_0.bin', 'ggml-large-v3-turbo-q5_0.bin', 'ggml-small-q5_1.bin'})
        iss = (SOURCE / 'build' / 'installer.iss').read_text(encoding='utf-8')
        self.assertIn('Source: "{#SourceDir}\\Models\\Whisper\\*"; DestDir: "{app}\\Models\\Whisper"; Flags: onlyifdoesntexist', iss)
        flow = (SOURCE / '.github' / 'workflows' / 'release-windows.yml').read_text(encoding='utf-8')
        self.assertLess(flow.index('python tools/voice_models.py check $env:ROOT'), flow.index('tools/build_installer.py'))
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(sorted(voice.missing(Path(folder))), sorted(voice.MODELS))
            (Path(folder) / 'Models' / 'Whisper').mkdir(parents=True)
            (Path(folder) / 'Models' / 'Whisper' / 'ggml-tiny.en-q8_0.bin').write_bytes(b'not the model')
            self.assertEqual(sorted(voice.missing(Path(folder))), sorted(voice.MODELS))
        # In-app updates from 1.4 refuse a list that names any other folder, so the models stay out of that list.
        self.assertFalse(tool('release_manifest').updated('Models/Whisper/ggml-tiny.en-q8_0.bin'))
        if package.APP.is_dir() and not voice.missing(package.ROOT):
            names = lambda **options: {name for _, name in package.files(**options)[0]}
            self.assertIn('Models/Whisper/ggml-large-v3-turbo-q5_0.bin', names())
            portable = names(large_speech=False)  # the zip would pass GitHub's 2 GiB with it
            self.assertIn('Models/Whisper/ggml-tiny.en-q8_0.bin', portable)
            self.assertIn('Models/Whisper/ggml-small-q5_1.bin', portable)
            self.assertNotIn('Models/Whisper/ggml-large-v3-turbo-q5_0.bin', portable)

    def test_the_online_setup_runs_only_the_checked_full_installer(self):
        iss = (SOURCE / 'build' / 'installer-online.iss').read_text(encoding='utf-8')
        self.assertIn("Download.Add('{#BaseUrl}/{#FullName}', '{#FullName}', '{#FullHash}')", iss)
        self.assertIn('https://github.com/saket3106/Offline-Studio/releases/download/v', iss)
        self.assertIn('Uninstallable=no', iss)
        self.assertNotIn('820AD2CC', iss)  # the app's own registration belongs to the full installer
        flow = (SOURCE / '.github' / 'workflows' / 'release-windows.yml').read_text(encoding='utf-8')
        self.assertIn('-Online-Setup.exe', flow)
        self.assertLess(flow.index("Sign 'Setup-x64'"), flow.index('/DFullHash=$hash'))  # the hash of the signed file

    def test_release_only_from_tags_or_by_hand_and_only_as_a_draft(self):
        text = (SOURCE / '.github' / 'workflows' / 'release-windows.yml').read_text(encoding='utf-8')
        self.assertIn("tags: ['v*']", text); self.assertIn('workflow_dispatch:', text)
        self.assertNotIn('branches', text)
        self.assertIn('--draft', text); self.assertIn('SHA256SUMS.txt', text)
        self.assertIn('runtime_bundle.py install', text)  # the checked bundle, not an unchecked download

    def test_a_tag_that_already_has_a_release_builds_nothing(self):
        # Publishing a draft creates its tag, and the tag push started a second full build (v1.2.0, 2026-12-01).
        text = (SOURCE / '.github' / 'workflows' / 'release-windows.yml').read_text(encoding='utf-8')
        check, build = text.split('\n  check:\n')[1].split('\n  build:\n')
        self.assertIn('runs-on: ubuntu-latest', check)
        self.assertIn('select(.tag_name == \\"$tag\\")', check)
        self.assertIn('echo "build=false" >> "$GITHUB_OUTPUT"', check)  # tag push: skipped
        self.assertIn('exit 1', check)  # manual run for a released version: stops before the build
        self.assertTrue(build.startswith("    needs: check\n    if: needs.check.outputs.build == 'true'\n"))

    def test_a_release_tag_must_match_the_app_version_and_signing_is_optional(self):
        text = (SOURCE / '.github' / 'workflows' / 'release-windows.yml').read_text(encoding='utf-8')
        runtime = (SOURCE / 'integrated_runtime.py').read_text(encoding='utf-8')
        self.assertRegex(runtime, r'(?m)^APP_VERSION = "\d+\.\d+\.\d+"$')  # the form the Version step reads
        self.assertIn("-Pattern '^APP_VERSION = \"([^\"]+)\"'", text)
        self.assertIn('does not match APP_VERSION', text)
        self.assertIn("SIGNING: ${{ secrets.WINDOWS_SIGNING_PFX_BASE64 != '' }}", text)
        steps = text.split('      - name: ')
        signing = [s for s in steps if s.startswith('Sign the')]
        self.assertEqual(len(signing), 2)
        for step in signing:
            self.assertIn("if: env.SIGNING == 'true'", step)
        names = [s.split(chr(10), 1)[0] for s in steps]
        self.assertLess(names.index('Sign the app (optional)'), names.index('Installer and portable zip'))
        self.assertLess(names.index('Sign the installer (optional)'), names.index('Checksums'))

    def test_ci_builds_the_page_and_runs_the_suite_without_packaging(self):
        text = (SOURCE / '.github' / 'workflows' / 'ci.yml').read_text(encoding='utf-8')
        self.assertIn('pnpm install --frozen-lockfile', text); self.assertIn('tests/run_suite.py', text)
        for heavy in ('build_installer', 'make_release_zip', 'PyInstaller', 'ISCC'):
            self.assertNotIn(heavy, text)

    def test_the_suite_runner_fails_ci_on_failures(self):
        self.assertIn("sys.exit(1 if totals['failed'] or totals['errors'] or totals['timeouts'] else 0)",
                      (SOURCE / 'tests' / 'run_suite.py').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main()
