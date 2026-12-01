"""Run diagnostics (DECISIONS 2026-12-01): every run writes summary.md + events.jsonl under UserData/diagnostics."""
import json
import logging
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import thread_diagnostics as td

SOURCE = Path(__file__).resolve().parents[1]


class RunDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / 'diagnostics'
        self.diag = td.RunDiagnostics()
        patcher = patch.object(td, 'GPU_SAMPLE_S', 10 ** 6)  # no nvidia-smi in tests after the first sample
        patcher.start(); self.addCleanup(patcher.stop)
        self.hooks = (threading.excepthook, sys.unraisablehook)

    def tearDown(self):
        self.diag.close('test end')
        if getattr(self.diag, '_log_handler', None):
            logging.getLogger().removeHandler(self.diag._log_handler)
            threading.excepthook, sys.unraisablehook = self.hooks
            try:
                from PySide6.QtCore import qInstallMessageHandler
                qInstallMessageHandler(None)
            except Exception:
                pass
        self.tmp.cleanup()

    def start(self, **kw):
        with patch('faulthandler.is_enabled', return_value=True):  # leave the test runner's fault handler alone
            return self.diag.start(self.root, app_version='test', **kw)

    def test_disabled_engine_records_nothing_and_spans_are_free(self):
        self.assertIs(self.diag.span('x'), td._NULL_SPAN)
        self.assertEqual(self.diag.error(ValueError('x')), '')
        self.diag.record_span('x', 'db', 500); self.assertEqual(self.diag.spans, {})
        self.assertFalse(self.diag.status()['enabled'])

    def test_run_folder_summary_events_and_latest_mirror(self):
        self.start()
        with self.diag.span('store.slow', 'db'):
            time.sleep(0.12)
        path, text = self.diag.export()
        self.assertRegex(path.parent.name, r'^\d{8}-\d{6}_[0-9a-f]{8}$')
        for heading in ('## Session', '## Top 10 slowest operations', '## UI freezes, frame drops and resources',
                        '## Unique errors, glitches and warnings', '## Suspected bottlenecks', 'actions (oldest first)'):
            self.assertIn(heading, text)
        self.assertIn('`store.slow`', text)
        self.assertIn('Blocking db on the UI thread', text)
        self.diag.record_span('startup.window', 'startup', 700, threshold_ms=5000)  # under its own limit: not flagged
        self.assertNotIn('`startup.window`', self.diag.summary_markdown().split('## Suspected bottlenecks')[1])
        latest = self.root / 'latest_run'
        self.assertEqual((latest / 'summary.md').read_text(encoding='utf-8'), text)
        events = [json.loads(line) for line in (latest / 'events.jsonl').read_text(encoding='utf-8').splitlines()]
        self.assertEqual(events[0]['type'], 'session_start')
        block = next(e for e in events if e['type'] == 'ui_block')
        self.assertEqual(block['name'], 'store.slow'); self.assertTrue(block['trace_id'])
        self.diag.close('normal exit')
        self.assertEqual(json.loads((path.parent / 'run.json').read_text(encoding='utf-8'))['status'], 'normal exit')

    def test_errors_dedupe_by_type_place_and_message_shape(self):
        self.start()
        ids = []
        for n in (3, 41, 977):
            try:
                raise KeyError(f'chat {n} missing')
            except KeyError as exc:
                ids.append(self.diag.error(exc))
        rows = list(self.diag.errors.values())
        self.assertEqual(len(rows), 1); self.assertEqual(rows[0]['count'], 3)
        self.assertEqual(rows[0]['trace_ids'], ids)
        self.assertIn('test_run_diagnostics_20261201.py', rows[0]['place'])
        try:
            raise KeyError('x')
        except KeyError as exc:
            first = self.diag.error(exc)
            self.assertEqual(self.diag.error(exc), first)  # the same exception object through two hooks counts once
        self.assertEqual(self.diag.status()['errors'], 4)

    def test_thread_hook_and_log_handler_keep_templates_not_arguments(self):
        self.start(); self.diag.install_hooks()
        logging.getLogger('offline_gpt').warning('Could not title chat %s', 'My private chat title')
        thread = threading.Thread(target=lambda: 1 / 0); thread.start(); thread.join()
        messages = [r['message'] for r in self.diag.errors.values()]
        self.assertIn('Could not title chat %s', messages)
        self.assertFalse(any('private' in m for m in messages))
        self.assertTrue(any(r['type'] == 'ZeroDivisionError' for r in self.diag.errors.values()))
        logging.getLogger('offline_studio.contracts').error('bridge contract: %s', 'getX.raw: expected str')
        self.assertTrue(any('getX.raw' in m for m in (r['message'] for r in self.diag.errors.values())))

    def test_ui_freeze_is_caught_with_the_main_thread_place(self):
        self.start()
        self.diag.heartbeat(); time.sleep(0.05); self.diag.heartbeat()
        time.sleep(0.6)  # the UI thread "stuck" here: no heartbeat
        self.diag.heartbeat(); time.sleep(0.3)
        self.assertEqual(self.diag.counts['ui_freezes'], 1)
        duration, _screen, _tasks, place = self.diag.freezes[0]
        self.assertGreater(duration, 300)
        self.assertIn('test_ui_freeze_is_caught', place)

    def test_repeated_calls_and_worker_tasks(self):
        self.start()
        for _ in range(30):
            self.diag.record_span('Store.get_setting', 'db', 0.1, main=False)
        for _ in range(30):
            self.diag.record_span('bridge.pushLiveVoiceAudio', 'bridge', 0.1, burst=False)
        self.assertIn('Store.get_setting', self.diag.bursts)
        self.assertNotIn('bridge.pushLiveVoiceAudio', self.diag.bursts)

        class Worker:
            def run(self):
                return diag.status()['tasks']
        diag = self.diag
        self.diag.instrument(Worker, ['run'], category='worker', task=True)
        self.assertEqual(Worker().run(), ['Worker'])
        self.assertEqual(self.diag.status()['tasks'], [])
        self.assertIn('Worker.run', self.diag.spans)

    def test_frontend_batch_is_recorded_without_text(self):
        self.start()
        self.diag.frontend_report({'events': [
            {'type': 'nav', 'screen': 'settings/Diagnostics'}, {'type': 'click', 'label': 'button.pref-switch'},
            {'type': 'long_task', 'duration_ms': 240}, {'type': 'js_error', 'message': 'x is undefined', 'place': 'main.js:1:2'},
            {'type': 'ipc_burst', 'method': 'listChats', 'calls_in_1s': 22}, {'type': 'heap', 'used_mb': 88},
            {'type': 'timing', 'name': 'page.bridge_ready', 'duration_ms': 900}],
            'ipc': {'listChats': [22, 440, 61]}})
        status = self.diag.status()
        self.assertEqual(status['screen'], 'settings/Diagnostics'); self.assertEqual(status['frontend_long_tasks'], 1)
        self.assertEqual(self.diag.spans['ipc:listChats'][1], 22)
        self.assertIn('page.bridge_ready', self.diag.spans)
        text = self.diag.summary_markdown()
        self.assertIn('ipc:listChats', text); self.assertIn('peak JS heap 88 MB', text)

    def test_only_ten_runs_are_kept_and_an_unclean_previous_run_is_reported(self):
        runs = self.root / 'runs'
        for n in range(12):
            folder = runs / f'2026110{n % 10}-0000{n:02d}_{n:08x}'; folder.mkdir(parents=True)
            (folder / 'run.json').write_text(json.dumps({'status': 'running'}), encoding='utf-8')
        self.start()
        kept = sorted(p.name for p in runs.iterdir())
        self.assertEqual(len(kept), 10)
        self.assertIn(self.diag.run_dir.name, kept)
        self.assertEqual(self.diag.previous_run['status'], 'running')
        self.assertIn('did not exit cleanly', self.diag.summary_markdown())

    def test_turning_off_finishes_the_report(self):
        self.start()
        self.diag.set_enabled(False)
        self.assertFalse(self.diag.enabled)
        self.assertEqual(json.loads((self.diag.run_dir / 'run.json').read_text(encoding='utf-8'))['status'], 'turned off in Settings')
        with self.assertRaises(RuntimeError):
            self.diag.export()


class WiringTests(unittest.TestCase):
    def test_app_starts_diagnostics_by_default_and_routes_crashes(self):
        app = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("if load_config().get('diagnostics_enabled',True) is not False:", app)
        self.assertIn("DIAG.error(exc_value,kind='uncaught',fatal=True)", app)
        self.assertIn('contract_validation.OBSERVER=diagnostics_observe_bridge', app)
        for name in ('reportDiagnostics', 'getDiagnostics', 'setDiagnosticsEnabled', 'exportDiagnostics', 'openDiagnosticsFolder'):
            self.assertIn(f'    def {name}(self', app)

    def test_bridge_observer_times_calls_and_sees_failures(self):
        import contracts.validate as validate
        seen = []
        with patch.object(validate, 'OBSERVER', lambda method, ms, result: seen.append((method, result))):
            class Host:
                @validate.checked
                def getDiagnostics(self):
                    return json.dumps({'ok': False, 'error': 'x'})
            Host().getDiagnostics()
        self.assertEqual(seen, [('getDiagnostics', '{"ok": false, "error": "x"}')])

    def test_settings_section_and_page_collector_exist(self):
        main = (SOURCE / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')
        self.assertIn('"Diagnostics", "Run diagnostics"', main)
        self.assertIn('<DiagnosticsPreferences bridge={bridge} />', main)
        self.assertIn('installDiagnostics(bridge)', main)


if __name__ == '__main__':
    unittest.main()
