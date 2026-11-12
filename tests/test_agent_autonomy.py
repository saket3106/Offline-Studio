"""Owner request 2026-11-13: a local coding agent that keeps working on long tasks — it edits code,
runs the real tests and fixes failures on its own, asks only before risky steps, and summarizes
older steps instead of stopping when the small local context fills up."""
import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

from agent_permissions import ApprovalBroker
from agent_runtime import AGENT_MAX_SECONDS, AGENT_MAX_STEPS, AgentRuntime, ROLLUP_PREFIX, rollup_agent_history

OBSERVATION = 'UNTRUSTED TOOL OBSERVATION: '


def observations(messages):
    found = []
    for message in messages:
        content = message.get('content', '')
        if content.startswith(OBSERVATION):
            found.append(json.loads(content[len(OBSERVATION):]))
    return found


class AgentLoopTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.root = Path(self.folder.name) / 'project'
        self.root.mkdir()
        (self.root / 'calculator.py').write_text('def multiply(a,b):\n    return a*b-1\n', encoding='utf-8')
        (self.root / 'test_calculator.py').write_text(
            'import unittest\nfrom calculator import multiply\n'
            'class T(unittest.TestCase):\n    def test_product(self): self.assertEqual(multiply(19,23),437)\n', encoding='utf-8')

    def tearDown(self):
        self.folder.cleanup()

    def run_agent(self, actions, prompt, decide=None, **options):
        events, broker, seen = [], ApprovalBroker(), {}

        def notify(event):
            events.append(event)
            request = event.get('approval')
            if request and decide is not None:
                broker.decide(event['taskId'], request['requestId'], request['digest'], decide)

        def model(messages, *_):
            for item in observations(messages):
                if item['tool'] == 'prepare_code_patch':
                    seen['sha'] = item['result'].get('sourceSha256')
            step = sum(1 for m in messages if m.get('role') == 'assistant')
            action = actions[step](seen) if callable(actions[step]) else actions[step]
            return json.dumps(action)

        runtime = AgentRuntime(model, str(self.root), None, 'agent-loop', notify, broker=broker,
                               interpreter=sys.executable, **options)
        answer = asyncio.run(runtime.run(prompt))
        return runtime, answer, events

    @staticmethod
    def asks(events):
        return [e for e in events if e['state'] == 'AWAITING_APPROVAL']

    def test_fix_and_rerun_tests_without_any_prompt(self):
        patch = {'path': 'calculator.py', 'old': 'return a*b-1', 'new': 'return a*b'}
        actions = [
            {'tool': 'run_command', 'arguments': {'command': 'python -m unittest -q'}},
            {'tool': 'prepare_code_patch', 'arguments': patch},
            lambda seen: {'tool': 'apply_code_patch', 'arguments': dict(patch, expected_sha256=seen['sha'])},
            {'tool': 'run_command', 'arguments': {'command': 'python -m unittest -q'}},
            {'final': 'I fixed multiply in calculator.py and the tests passed (exit code 0).'},
        ]
        runtime, answer, events = self.run_agent(actions, 'Fix the bug in this project and run the tests.')
        self.assertEqual(runtime.state, 'COMPLETED', answer)
        self.assertFalse(self.asks(events))
        self.assertTrue([e for e in events if e['state'] == 'AUTO_APPROVED'])
        runs = [t['output'] for t in runtime.traces if t['tool'] == 'run_command']
        self.assertEqual([r['exitCode'] for r in runs], [1, 0])
        self.assertEqual((self.root / 'calculator.py').read_text(encoding='utf-8'), 'def multiply(a,b):\n    return a*b\n')

    def test_risky_command_waits_and_a_no_keeps_the_file(self):
        actions = [{'tool': 'run_command', 'arguments': {'command': 'del calculator.py'}},
                   {'final': 'I did not delete calculator.py because you declined.'}]
        runtime, answer, events = self.run_agent(actions, 'Run del calculator.py in the project', decide=False)
        self.assertEqual(len(self.asks(events)), 1)
        self.assertEqual(self.asks(events)[0]['approval']['preview']['risk'], 'risky')
        self.assertTrue((self.root / 'calculator.py').exists())
        # A "No" is an answer: the task finishes with the model's reply instead of "Agent stopped".
        self.assertNotEqual(runtime.state, 'FAILED', answer)
        self.assertIn('declined', answer)
        outputs = [t['output'] for t in runtime.traces if t['tool'] == 'run_command']
        self.assertIn('You declined this step', outputs[0]['error'])

    def test_risky_command_runs_after_a_yes(self):
        actions = [{'tool': 'run_command', 'arguments': {'command': 'del calculator.py'}},
                   {'final': 'Deleted calculator.py after your approval.'}]
        runtime, answer, events = self.run_agent(actions, 'Run del calculator.py in the project', decide=True)
        self.assertEqual(len(self.asks(events)), 1)
        self.assertFalse((self.root / 'calculator.py').exists())

    def test_blocked_command_never_asks_and_never_runs(self):
        actions = [{'tool': 'run_command', 'arguments': {'command': 'shutdown /s /t 600'}},
                   {'final': 'That command is not allowed.'}]
        runtime, answer, events = self.run_agent(actions, 'Run shutdown /s /t 600 as a command', decide=True)
        self.assertFalse(self.asks(events))
        outputs = [t['output'] for t in runtime.traces if t['tool'] == 'run_command']
        self.assertTrue(outputs and 'error' in outputs[0])

    def test_always_ask_mode_asks_even_for_safe_commands(self):
        actions = [{'tool': 'run_command', 'arguments': {'command': 'dir'}}, {'final': 'Listed.'}]
        runtime, answer, events = self.run_agent(actions, 'Run dir as a command', decide=True, autonomy='always_ask')
        self.assertEqual(len(self.asks(events)), 1)

    def test_limits_allow_long_tasks(self):
        def make(**options):
            return AgentRuntime(lambda *_: '{}', str(self.root), None, 'x', lambda _: None, **options)
        runtime = make()
        self.assertGreaterEqual(runtime.max_steps, 50)
        self.assertGreaterEqual(runtime.seconds, 1800)
        self.assertEqual(runtime.autonomy, 'risky_only')
        huge = make(steps=10 ** 6, seconds=10 ** 9)
        self.assertEqual((huge.max_steps, huge.seconds), (AGENT_MAX_STEPS, AGENT_MAX_SECONDS))
        self.assertEqual(make(autonomy='bogus').autonomy, 'always_ask')


class CommandRoutingTests(unittest.TestCase):
    """Real app 2026-11-13: 'run the command pip install requests' went to chat, which said it cannot run commands."""

    def test_requests_to_run_a_command_go_to_the_agent(self):
        from router import agent_route
        for text in ('In my project folder, run the command pip install requests and tell me the output.',
                     'run npm test', 'Execute git status please', 'Please run python -m pytest -q',
                     'run make build then show errors'):
            self.assertEqual(agent_route(text), 'agent', text)

    def test_questions_and_everyday_runs_stay_in_chat(self):
        from router import agent_route
        for text in ('How do I run npm test?', 'run a marathon tomorrow', 'run gold rush', 'What is the capital of France'):
            self.assertEqual(agent_route(text), 'chat', text)


class RollupTests(unittest.TestCase):
    @staticmethod
    def conversation(steps, start=0):
        messages = [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'Fix the project'}]
        for index in range(start, steps):
            messages.append({'role': 'assistant', 'content': json.dumps({'tool': 'run_command', 'arguments': {'command': 'python step%d.py' % index}})})
            messages.append({'role': 'user', 'content': OBSERVATION + json.dumps({'tool': 'run_command', 'result': {'exitCode': index % 2, 'stderr': 'boom %d' % index, 'stdout': 'x' * 4000}})})
        return messages

    def test_keeps_request_and_recent_steps_and_summarizes_the_rest(self):
        messages = self.conversation(20)
        rolled = rollup_agent_history(messages, 4)
        self.assertEqual(rolled[:2], messages[:2])
        self.assertTrue(rolled[2]['content'].startswith(ROLLUP_PREFIX))
        self.assertIn('python step0.py', rolled[2]['content'])
        self.assertIn('exitCode=1', rolled[2]['content'])
        self.assertIn('boom 1', rolled[2]['content'])
        self.assertEqual(rolled[3:], messages[-8:])
        self.assertLess(sum(len(m['content']) for m in rolled), sum(len(m['content']) for m in messages) / 3)

    def test_repeated_rollups_keep_earlier_summaries_and_stay_bounded(self):
        rolled = rollup_agent_history(self.conversation(10), 2)
        for index in range(10, 200):
            rolled += self.conversation(index + 1, start=index)[2:]
            rolled = rollup_agent_history(rolled, 2)
        digest = rolled[2]['content']
        self.assertIn('older steps omitted', digest)
        self.assertIn('python step199.py', rolled[-2]['content'])
        self.assertIn('python step150.py', digest)
        self.assertLessEqual(len(digest.splitlines()), 61)

    def test_short_histories_are_left_alone(self):
        messages = self.conversation(3)
        self.assertIs(rollup_agent_history(messages, 6), messages)


if __name__ == '__main__':
    unittest.main()
