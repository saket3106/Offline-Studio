"""F0.4 long-job lifecycle: queued -> started -> progress* -> exactly one terminal state, one job_id throughout.
Covers cancel mid-job, two jobs at once, reload resubscribe (getJobs snapshot) and the workspace wiring in app.py."""
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from contracts import ContractError, check_event, validate  # noqa: E402
from contracts.jobs import JobBoard, TERMINAL  # noqa: E402


def board():
    seen = []
    return JobBoard(seen.append), seen


def assert_lifecycle(test, events, job_id):
    mine = [e for e in events if e['job_id'] == job_id]
    test.assertEqual([e['seq'] for e in mine], list(range(len(mine))))
    test.assertEqual(mine[0]['state'], 'queued')
    test.assertEqual(mine[1]['state'], 'started')
    test.assertTrue(all(e['state'] == 'progress' for e in mine[2:-1]))
    test.assertIn(mine[-1]['state'], TERMINAL)
    test.assertEqual(sum(e['state'] in TERMINAL for e in mine), 1)
    for e in mine:
        test.assertIsNone(check_event(json.dumps(e)), e)


class JobBoardOrder(unittest.TestCase):
    def test_happy_path_events_are_ordered_and_contract_valid(self):
        jobs, seen = board()
        jobs.queued('a', 'workspace:index'); jobs.started('a')
        jobs.progress('a', 'Reading 1 of 2', 0.5); jobs.progress('a', 'Reading 2 of 2', 1.0)
        jobs.finish('a', 'succeeded')
        assert_lifecycle(self, seen, 'a')
        self.assertEqual(seen[2]['message'], 'Reading 1 of 2')
        self.assertEqual({e['kind'] for e in seen}, {'workspace:index'})

    def test_cancel_mid_job_ends_once_and_later_reports_are_refused(self):
        jobs, seen = board()
        jobs.queued('a', 'workspace:index'); jobs.started('a'); jobs.progress('a', 'half')
        self.assertTrue(jobs.finish('a', 'cancelled'))
        with patch.object(validate, 'strict', return_value=False), self.assertLogs('offline_studio.contracts', 'ERROR'):
            self.assertFalse(jobs.progress('a', 'late'))
            self.assertFalse(jobs.finish('a', 'succeeded'))
        assert_lifecycle(self, seen, 'a')
        self.assertEqual(seen[-1]['state'], 'cancelled')

    def test_two_jobs_at_once_keep_their_own_ids_and_order(self):
        jobs, seen = board()
        jobs.queued('a', 'workspace:index'); jobs.queued('b', 'workspace:backup')
        jobs.started('b'); jobs.started('a')
        jobs.progress('a', 'x'); jobs.progress('b', 'y'); jobs.progress('a', 'z')
        jobs.finish('b', 'failed', 'Disk full'); jobs.finish('a', 'succeeded')
        assert_lifecycle(self, seen, 'a'); assert_lifecycle(self, seen, 'b')
        self.assertEqual(seen[-2]['error'], 'Disk full')

    def test_out_of_order_transitions_raise_in_development(self):
        jobs, seen = board()
        with patch.object(validate, 'strict', return_value=True), self.assertLogs('offline_studio.contracts', 'ERROR'):
            with self.assertRaises(ContractError):
                jobs.started('never-queued')
            jobs.queued('a', 'k')
            with self.assertRaises(ContractError):
                jobs.queued('a', 'k')
            with self.assertRaises(ContractError):
                jobs.progress('a', 'before start')
        self.assertEqual([e['state'] for e in seen], ['queued'])
        with self.assertRaises(ValueError):
            jobs.finish('a', 'done')

    def test_reload_snapshot_lists_running_jobs_with_their_latest_state(self):
        jobs, _ = board()
        jobs.queued('a', 'workspace:index'); jobs.started('a'); jobs.progress('a', 'half')
        jobs.queued('b', 'workspace:backup'); jobs.started('b'); jobs.finish('b', 'succeeded')
        snap = jobs.snapshot()
        self.assertEqual([(j['job_id'], j['state'], j['seq'], j['message']) for j in snap['running']], [('a', 'progress', 2, 'half')])
        self.assertEqual([(j['job_id'], j['state']) for j in snap['finished']], [('b', 'succeeded')])
        json.dumps(snap)


class WorkspaceWiring(unittest.TestCase):
    """app.py routes every workspace job through the board, and getJobs is a contract method."""

    def setUp(self):
        self.src = (ROOT / 'app.py').read_text(encoding='utf-8')

    def test_workspace_request_queues_starts_and_reports_progress(self):
        self.assertIn("self.jobs.queued(request_id,'workspace:'+action);self.jobs.started(request_id)", self.src)
        self.assertLess(self.src.index('self.jobs.started(request_id)'), self.src.index('thread.start()', self.src.index('self.jobs.started(request_id)')))
        self.assertIn('self.jobs.progress(rid,str(message))', self.src)

    def test_workspace_done_finishes_the_same_job_once(self):
        done = self.src[self.src.index('    def _workspace_done(self,raw):'):]
        done = done[:done.index('\n    @Slot')]
        self.assertEqual(done.count('self.jobs.finish('), 1)
        self.assertIn("self.jobs.finish(result['requestId']", done)

    def test_get_jobs_returns_the_snapshot(self):
        import app
        from contracts import METHOD_BY_NAME
        self.assertIn('getJobs', METHOD_BY_NAME)
        jobs, _ = board()
        jobs.queued('a', 'workspace:index')
        fake = type('B', (), {'jobs': jobs})()
        body = json.loads(app.DesktopBridge.getJobs(fake))
        self.assertTrue(body['ok'])
        self.assertEqual(body['running'][0]['job_id'], 'a')


if __name__ == '__main__':
    unittest.main()
