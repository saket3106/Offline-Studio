"""'Always allow' for Agent steps: session-only, per tool (per exact command), never for reviewed-code execution."""
import threading
import unittest

from agent_permissions import ApprovalBroker, StandingApprovals, standing_key


class StandingKeyTests(unittest.TestCase):
    def test_scope(self):
        self.assertEqual(standing_key('write_workspace_file', {'target': 'a.txt'}), ('tool', 'write_workspace_file'))
        self.assertEqual(standing_key('run_command', {'command': ' npm test '}), ('command', 'npm test'))
        self.assertIsNone(standing_key('run_command', {'command': ''}))
        self.assertIsNone(standing_key('run_python_tests', {'command': ['python']}))
        self.assertIsNone(standing_key('anything', {'planSha256': 'a' * 64}))


class BrokerTests(unittest.TestCase):
    def _ask(self, broker, tool, preview, answer):
        """Run one request on a thread; `answer(request)` decides it. Returns (result or exception, request)."""
        seen, out = {}, {}
        cancel = threading.Event()

        def notify(request):
            seen.update(request)
            threading.Thread(target=answer, args=(request,)).start()

        def run():
            try:
                out['value'] = broker.request('task', tool, {'x': 1}, preview, notify, cancel, timeout=5)
            except PermissionError as exc:
                out['value'] = exc
        t = threading.Thread(target=run)
        t.start()
        t.join(10)
        return out.get('value'), seen

    def test_always_allow_skips_the_next_request_for_the_same_tool_only(self):
        broker = ApprovalBroker(standing=StandingApprovals())
        value, seen = self._ask(broker, 'write_workspace_file', {}, lambda r: broker.decide('task', r['requestId'], r['digest'], True, True))
        self.assertEqual(value, {'x': 1})
        self.assertTrue(seen['canAlwaysAllow'])
        value, seen = self._ask(broker, 'write_workspace_file', {}, lambda r: self.fail('should not ask again'))
        self.assertEqual(value, {'x': 1})
        self.assertEqual(seen, {})
        value, seen = self._ask(broker, 'delete_workspace_file', {}, lambda r: broker.decide('task', r['requestId'], r['digest'], False))
        self.assertIsInstance(value, PermissionError)
        self.assertTrue(seen)

    def test_a_command_is_allowed_only_verbatim(self):
        broker = ApprovalBroker(standing=StandingApprovals())
        self._ask(broker, 'run_command', {'command': 'npm test'}, lambda r: broker.decide('task', r['requestId'], r['digest'], True, True))
        value, seen = self._ask(broker, 'run_command', {'command': 'npm test'}, lambda r: self.fail('asked again'))
        self.assertEqual((value, seen), ({'x': 1}, {}))
        value, seen = self._ask(broker, 'run_command', {'command': 'npm test && rm -r x'}, lambda r: broker.decide('task', r['requestId'], r['digest'], False))
        self.assertIsInstance(value, PermissionError)

    def test_execution_cannot_become_standing(self):
        broker = ApprovalBroker(standing=StandingApprovals())
        results = []
        value, seen = self._ask(broker, 'run_python_tests', {'planSha256': 'a' * 64},
                                lambda r: (results.append(broker.decide('task', r['requestId'], r['digest'], True, True)),
                                           broker.decide('task', r['requestId'], r['digest'], True)))
        self.assertEqual(results, [False])
        self.assertFalse(seen['canAlwaysAllow'])
        self.assertEqual(value, {'x': 1})
        self.assertEqual(broker.standing.list(), [])

    def test_always_with_deny_is_refused(self):
        broker = ApprovalBroker(standing=StandingApprovals())
        refused = []
        self._ask(broker, 'write_workspace_file', {}, lambda r: (refused.append(broker.decide('task', r['requestId'], r['digest'], False, True)),
                                                                 broker.decide('task', r['requestId'], r['digest'], False)))
        self.assertEqual(refused, [False])
        self.assertEqual(broker.standing.list(), [])

    def test_default_broker_does_not_share_answers(self):
        self.assertIsNot(ApprovalBroker().standing, ApprovalBroker().standing)


if __name__ == "__main__":
    unittest.main()
