"""Third diagnostics round (DECISIONS 2026-12-01 "Diagnostics round 3").

- The sidebar reloaded its project list as a workspace job on every view change, so the page's own
  job was refused with "A workspace task is already running" (4 times in one tour).
- Opening the Library made ~10 file checks and 3.5 path resolutions per image on the UI thread (120 ms).
- Every model-status poll asked llama-server /health over HTTP on the UI thread (timeout 1.5 s)."""
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app
import integrated_runtime as ir
import workspace_services


def job(action):
    return (object(), SimpleNamespace(action=action))


class QuickReadsNeverBlockTests(unittest.TestCase):
    def test_a_running_project_list_does_not_block_other_tasks(self):
        bridge = SimpleNamespace(workspace_jobs={'a': job('projectsList'), 'b': job('remindersList')}, workspace_finished_ids=set())
        self.assertFalse(app.workspace_task_running(bridge))

    def test_real_tasks_still_block_until_finished(self):
        bridge = SimpleNamespace(workspace_jobs={'a': job('projectsList'), 'b': job('index')}, workspace_finished_ids=set())
        self.assertTrue(app.workspace_task_running(bridge))
        bridge.workspace_finished_ids.add('b')
        self.assertFalse(app.workspace_task_running(bridge))

    def test_a_project_save_neither_waits_nor_blocks(self):
        # Projects saves by itself while the user types (2026-12-15), also while a model answers.
        self.assertEqual(app.WORKSPACE_QUICK_WRITES, {'projectSave', 'projectNote', 'projectAssign', 'projectDelete', 'projectRestore', 'projectDetach'})
        bridge = SimpleNamespace(workspace_jobs={'a': job('projectSave')}, workspace_finished_ids=set())
        self.assertFalse(app.workspace_task_running(bridge))

    def test_unknown_job_shapes_count_as_running(self):
        self.assertTrue(app.workspace_task_running(SimpleNamespace(workspace_jobs={'x': (object(), object())}, workspace_finished_ids=set())))

    def test_quick_reads_skip_the_single_task_check_and_every_gate_uses_the_helper(self):
        source = Path(app.__file__).read_text(encoding='utf-8')
        self.assertIn('model_read=model_read or action in WORKSPACE_QUICK_READS', source)
        self.assertNotIn('any(i not in self.workspace_finished_ids for i in self.workspace_jobs)', source)
        self.assertEqual(app.WORKSPACE_QUICK_READS, {'projectsList', 'projectDetails', 'projectTrash', 'remindersList'})


class LibraryPathKeyTests(unittest.TestCase):
    def test_resolved_keys_are_remembered_per_path(self):
        workspace_services.resolved_path_key.cache_clear()
        with patch.object(workspace_services.Path, 'resolve', autospec=True, side_effect=lambda p, strict=False: p) as resolve:
            first = workspace_services.resolved_path_key(r'C:\Images\A.png')
            second = workspace_services.resolved_path_key(r'C:\Images\A.png')
        workspace_services.resolved_path_key.cache_clear()
        self.assertEqual(first, second); self.assertEqual(resolve.call_count, 1)

    def test_aliases_still_group_by_resolved_path(self):
        images = [{'id': 1, 'path': r'C:\x\a.png', 'messageId': 5}, {'id': 2, 'path': r'C:\X\A.png'}]
        grouped = workspace_services.group_library_aliases(images)
        self.assertEqual(len(grouped), 1); self.assertEqual(grouped[0]['id'], 1); self.assertEqual(grouped[0]['aliasIds'], [1, 2])

    def test_background_discovery_warms_the_library_list(self):
        store = SimpleNamespace(auto_discover_historical_images=lambda: 0, calls=[])
        store.get_library_images = lambda: store.calls.append('list') or []
        app.Store.start_background_discovery(store).join(5)
        self.assertEqual(store.calls, ['list'])

    def test_launch_discovery_waits_until_after_startup(self):
        store = SimpleNamespace(calls=[], get_library_images=lambda: [])
        store.auto_discover_historical_images = lambda: store.calls.append(time.monotonic()) or 0
        started = time.monotonic()
        app.Store.start_background_discovery(store, delay=0.2).join(5)
        self.assertGreaterEqual(store.calls[0] - started, 0.15)  # Windows clock ticks ~16 ms
        self.assertGreaterEqual(app.LIBRARY_DISCOVERY_DELAY_S, 5)
        self.assertIn('self.start_background_discovery(delay=LIBRARY_DISCOVERY_DELAY_S)', Path(app.__file__).read_text(encoding='utf-8'))

    def test_backend_start_is_timed_per_step(self):
        with patch('thread_diagnostics.DIAG.span') as span:
            self.assertEqual(app.startup_step('store', lambda: 5), 5)
        span.assert_called_once_with('startup.backend.store', 'startup', threshold_ms=1000)


class HealthSnapshotTests(unittest.TestCase):
    def server(self, pid=7, healthy=True, delay=0.3):
        s = ir._LocalLlamaServer.__new__(ir._LocalLlamaServer)
        s.port = 1234; s.process = SimpleNamespace(pid=pid, poll=lambda: None); s.callers = []
        def check():
            s.callers.append(threading.current_thread()); time.sleep(delay); return healthy
        s._is_healthy = check
        return s

    def wait(self, s):
        deadline = time.monotonic() + 3
        while getattr(s, '_health_busy', False) and time.monotonic() < deadline:
            time.sleep(0.02)

    def test_status_never_waits_for_the_http_check(self):
        s = self.server(healthy=False)
        started = time.perf_counter()
        self.assertTrue(s.health_snapshot())  # alive and ready: assumed healthy until the first answer
        self.assertLess(time.perf_counter() - started, 0.1)
        self.wait(s)
        self.assertFalse(s.health_snapshot())
        self.assertNotIn(threading.current_thread(), s.callers)

    def test_a_dead_or_unready_process_is_reported_at_once(self):
        s = self.server(); s.process = SimpleNamespace(pid=7, poll=lambda: 1)
        self.assertFalse(s.health_snapshot()); self.assertEqual(s.callers, [])
        s = self.server(); s.port = None
        self.assertFalse(s.health_snapshot())

    def test_a_new_process_is_not_judged_by_the_old_answer(self):
        s = self.server(healthy=False, delay=0)
        s.health_snapshot(); self.wait(s); self.assertFalse(s.health_snapshot())
        s.process = SimpleNamespace(pid=8, poll=lambda: None)
        self.assertTrue(s.health_snapshot())

    def test_chat_status_uses_the_snapshot(self):
        source = Path(ir.__file__).read_text(encoding='utf-8')
        self.assertIn('runtime.health_snapshot() if callable(getattr(type(runtime), "health_snapshot", None))', source)


if __name__ == '__main__':
    unittest.main()
