"""Fourth diagnostics round: the owner's 56-minute run of 20261213b (2026-12-13).

- Opening the Library re-scanned the disk on the UI thread (refreshLibrary(true): 120-290 ms, one 322 ms freeze in realpath).
- whisper-wake.log was appended forever (15.8 MB); whisper-runtime.log and turn_trace.jsonl likewise.
- The user browsing the file picker or reading a confirm box was counted as an 806 ms freeze and 1-2.5 s bridge blocks.
- A closing menu set aria-hidden while its clicked item still had focus (Chromium warning).
- getModelResidency was polled every 2 s all session (1,676 calls)."""
from tests.page_source import page_source
import json
import logging
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import thread_diagnostics as td

SOURCE = Path(__file__).resolve().parents[1]


class UserWaitTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.diag = td.RunDiagnostics()
        patcher = patch.object(td, 'GPU_SAMPLE_S', 10 ** 6)
        patcher.start(); self.addCleanup(patcher.stop)
        self.hooks = (threading.excepthook, sys.unraisablehook)
        with patch('faulthandler.is_enabled', return_value=True):
            self.diag.start(Path(self.tmp.name) / 'diagnostics', app_version='test')

    def tearDown(self):
        self.diag.close('test end')
        if getattr(self.diag, '_log_handler', None):
            logging.getLogger().removeHandler(self.diag._log_handler)
            threading.excepthook, sys.unraisablehook = self.hooks
        self.tmp.cleanup()

    def test_time_in_a_dialog_is_not_a_ui_block(self):
        with self.diag.user_wait():
            time.sleep(0.3)
        self.diag.record_span('bridge.choosePath', 'bridge', 310)
        _cat, count, _total, max_ms, main, over, _fail = self.diag.spans['bridge.choosePath']
        self.assertEqual((count, main, over), (1, 1, 0))
        self.assertLess(max_ms, 100)
        self.assertEqual(self.diag.counts['ui_block'], 0)
        self.assertEqual(self.diag.counts['user_waits'], 1)

    def test_work_outside_the_dialog_still_counts(self):
        self.diag.record_span('bridge.refreshLibrary', 'bridge', 250)
        self.assertEqual(self.diag.counts['ui_block'], 1)

    def test_no_freeze_while_a_dialog_holds_the_ui_thread(self):
        self.diag.heartbeat(); time.sleep(0.05); self.diag.heartbeat()
        with self.diag.user_wait():
            time.sleep(0.6)  # the native dialog opening: no heartbeat
        self.diag.heartbeat(); time.sleep(0.3)
        self.assertEqual(self.diag.counts['ui_freezes'], 0)

    def test_wrap_dialogs_marks_static_helpers_once(self):
        seen = []

        class Box:
            @staticmethod
            def question(*args):
                seen.append(self.diag.waiting)
                return 'yes'
        self.diag.wrap_dialogs(Box); self.diag.wrap_dialogs(Box)
        self.assertEqual(Box.question(None, 't', 'm'), 'yes')
        self.assertEqual(seen, [1])
        self.assertEqual(self.diag.waiting, 0)
        self.assertEqual(Box.question.__wrapped__.__name__, 'question')

    def test_page_timings_of_file_dialog_calls_are_skipped(self):
        self.diag.frontend_report({'ipc': {'choosePath': [1, 2485, 2485], 'getSettings': [2, 4, 3]}})
        self.assertNotIn('ipc:choosePath', self.diag.spans)
        self.assertIn('ipc:getSettings', self.diag.spans)

    def test_app_wraps_qt_dialogs_when_diagnostics_start(self):
        app_src = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn('DIAG.wrap_dialogs(QMessageBox,QFileDialog)', app_src)


class LibraryAndLogTests(unittest.TestCase):
    def test_forced_library_refresh_scans_off_the_ui_thread(self):
        import app
        scanned = threading.Event(); emitted = []
        release = threading.Event()

        def scan():
            release.wait(2); scanned.set(); return 2
        store = SimpleNamespace(auto_discover_historical_images=scan, get_library_images=lambda: [{'id': 'a'}])
        backend = SimpleNamespace(store=store, emit_frontend=emitted.append)
        bridge = SimpleNamespace(backend=backend)
        start = time.perf_counter()
        out = app.DesktopBridge.refreshLibrary.__wrapped__(bridge, True)
        self.assertLess(time.perf_counter() - start, 0.5)  # did not wait for the scan
        self.assertEqual(json.loads(out), [{'id': 'a'}])
        app.DesktopBridge._discover_library_async(bridge)  # a second refresh while one runs starts nothing
        release.set(); bridge._library_discovery.join(3)
        self.assertTrue(scanned.is_set())
        self.assertEqual(emitted, [{'type': 'libraryUpdated'}])

    def test_library_keys_reuse_the_resolved_path_cache(self):
        import workspace_services as ws
        ws.resolved_path_key.cache_clear()
        with tempfile.TemporaryDirectory() as tmp:
            ws.library_asset_key('a.png', tmp); ws.library_asset_key('a.png', tmp)
        self.assertEqual(ws.resolved_path_key.cache_info().hits, 1)

    def test_side_logs_rotate_past_the_limit(self):
        import app
        with tempfile.TemporaryDirectory() as tmp:
            log = Path(tmp) / 'whisper-wake.log'
            log.write_bytes(b'x' * 50)
            self.assertEqual(app.bounded_log(log, limit=100), log)
            self.assertTrue(log.is_file())
            log.write_bytes(b'y' * 150)
            app.bounded_log(log, limit=100)
            self.assertFalse(log.exists())
            self.assertEqual((Path(tmp) / 'whisper-wake.log.1').read_bytes(), b'y' * 150)

    def test_every_speech_server_log_is_bounded(self):
        app_src = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertNotIn("with (logs/'whisper-wake.log')", app_src)
        self.assertNotIn("with (logs/'whisper-runtime.log')", app_src)
        self.assertEqual(app_src.count("bounded_log(logs/'whisper-runtime.log')"), 2)


class LongPasteTests(unittest.TestCase):
    def test_last_question_is_linear_and_matches_the_regex(self):
        import random
        import intelligence as I
        rng = random.Random(7)
        for _ in range(3000):
            t = "".join(rng.choice("ab ?.!\nxy") for _ in range(rng.randint(0, 24)))
            a, b = I._LAST_QUESTION_RE.search(t), I._LAST_QUESTION.search(t)
            self.assertEqual(a is None, b is None, repr(t))
            if a:
                self.assertEqual((a.group(1), a.start(1), a.end(1)), (b.group(1), b.start(1), b.end(1)), repr(t))
        note = "Explain this long note in chat: " + "context detail " * 4500
        start = time.perf_counter()
        I._LAST_QUESTION.search(note); I.compute_question(note[:11000])
        self.assertLess(time.perf_counter() - start, 0.05)  # the regex took 13.5 s on this note


class PageTests(unittest.TestCase):
    def test_closing_menus_are_inert_without_aria_hidden(self):
        presence = (SOURCE / 'frontend-source' / 'src' / 'presence.js').read_text(encoding='utf-8')
        self.assertIn('closing ? { inert: true } : {}', presence)
        self.assertNotIn('"aria-hidden": true', presence)

    def test_model_residency_poll_backs_off_when_steady(self):
        main = page_source()
        self.assertIn('if (Date.now() - lastChange > 20000 && !answering.current && tick % 10) return;', main)


if __name__ == '__main__':
    unittest.main()
