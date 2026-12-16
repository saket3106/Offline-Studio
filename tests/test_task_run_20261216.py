"""One record for a job: parts of a request, what was done, what to do after a failed call, and the offer of a folder (R7, 2026-12-16)."""
import json
import unittest
from types import SimpleNamespace
from unittest import mock

import app
from agent_desktop import agent_followup_prompt
from task_run import TaskRun, next_step, split_parts

JOB = 'Read notes.txt, count the tasks in it and save the result as tasks.csv'


class Parts(unittest.TestCase):
    def test_three_or_more_parts_make_a_list(self):
        self.assertEqual(split_parts(JOB), ['Read notes.txt', 'count the tasks in it', 'save the result as tasks.csv'])
        self.assertEqual(split_parts('1. Read a.txt\n2. Summarize it\n3. Save it as b.md'), ['Read a.txt', 'Summarize it', 'Save it as b.md'])
        self.assertEqual(len(split_parts('Rename the photos by date, then move them into year folders and delete the empty folders. Tell me how many were moved.')), 4)

    def test_one_or_two_parts_and_questions_do_not(self):
        for text in ('organize the files in my project folder', 'fix the bug in app.py and run the tests', '',
                     'What is the biggest file, and which files are older than 2020, and how many are there?'):
            self.assertEqual(split_parts(text), [], text)

    def test_a_list_of_things_stays_with_its_part(self):
        self.assertEqual(split_parts('Read a.txt and b.txt, compare the dates and the names; write the differences to diff.txt')[1], 'compare the dates and the names')


class Record(unittest.TestCase):
    def test_what_calls_and_answer_touch_is_done(self):
        run = TaskRun.of(JOB)
        run.note('read_local_file', {'path': 'notes.txt'}, {'text': 'task one'}); run.note('write_local_file', {'path': 'tasks.csv'}, {'ok': True})
        self.assertEqual((run.finish('There are 4 tasks.'), run.state, run.unmade()), ([], 'done', []))

    def test_a_file_never_touched_is_named(self):
        run = TaskRun.of(JOB); run.note('read_local_file', {'path': 'notes.txt'}, {'text': 'x'})
        run.note('write_local_file', {'path': 'tasks.csv'}, {'error': 'disk full'}, ok=False)
        self.assertEqual(run.finish('I counted 4 tasks and saved tasks.csv.'), ['save the result as tasks.csv'])
        self.assertEqual((run.unmade(), run.state, run.summary()['failed']), (['save the result as tasks.csv'], 'partial', 1))

    def test_the_stored_summary_has_no_content(self):
        run = TaskRun.of(JOB); run.note('read_local_file', {'path': 'notes.txt'}, {'text': 'topsecretword'}); run.finish('done')
        self.assertNotIn('topsecretword', json.dumps(run.summary()))

    def test_each_failure_has_its_own_next_step(self):
        texts = [next_step(status) for status in ('invalid_arguments', 'timeout', 'denied', 'unavailable', 'failed')]
        self.assertEqual(len(set(texts)), 5); self.assertTrue(all(texts)); self.assertEqual(next_step('success'), '')

    def test_continue_starts_with_what_stayed_open(self):
        rows = [('user', JOB, '', '{}'), ('assistant', 'Partly done.', '', json.dumps({'agent_traces': [], 'task_run': {'open': ['save the result as tasks.csv']}}))]
        self.assertIn('Parts of it that stayed open: save the result as tasks.csv', agent_followup_prompt('continue', rows))


class AgentLoop(unittest.TestCase):
    def run_agent(self, plans, parts=True):
        import asyncio
        import tempfile
        from agent_runtime import AgentRuntime
        seen = []; plans = iter(plans)

        def model(messages, *_):
            seen.append([dict(message) for message in messages]); return json.dumps(next(plans))

        class Client:
            def __init__(self, *a, **k): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *a): pass
            async def call(self, name, arguments, *a, **k): return {'path': arguments.get('path', ''), 'text': 'one two'}
        with tempfile.TemporaryDirectory() as root:
            runtime = AgentRuntime(model, root, None, 'chat', lambda _: None, client_factory=Client); runtime.task_parts = parts
            answer = asyncio.run(runtime.run('Read notes.txt, summarize the tasks in it and explain the budget in plan.md'))
        return runtime, answer, seen

    def test_a_part_left_out_is_asked_for_once(self):
        read = lambda path: {'tool': 'read_local_file', 'arguments': {'path': path}}
        runtime, answer, seen = self.run_agent([read('notes.txt'), {'final': 'The tasks are one and two.'}, read('plan.md'), {'final': 'The tasks are one and two. The budget in plan.md is small.'}])
        self.assertIn('3. explain the budget in plan.md', seen[0][1]['content'])
        self.assertIn('not covered yet: explain the budget in plan.md', seen[2][-1]['content'])
        self.assertEqual((runtime.task.state, runtime.task.open), ('done', [])); self.assertNotIn('Not done', answer)

    def test_a_part_still_left_out_is_said_plainly(self):
        runtime, answer, _ = self.run_agent([{'tool': 'read_local_file', 'arguments': {'path': 'notes.txt'}}, {'final': 'The tasks are one and two.'}, {'final': 'The tasks are one and two.'}])
        self.assertIn('Not done: explain the budget in plan.md', answer); self.assertEqual(runtime.state, 'PARTIAL')

    def test_switched_off_the_request_is_unchanged(self):
        _, _, seen = self.run_agent([{'tool': 'read_local_file', 'arguments': {'path': 'notes.txt'}}, {'final': 'The tasks are one and two.'}], parts=False)
        self.assertNotIn('Parts of this request', seen[0][1]['content']); self.assertEqual(len(seen), 2)


class Offer(unittest.TestCase):
    def route(self, text, root='', files=False, switch='on'):
        bridge = SimpleNamespace(agent=SimpleNamespace(root=root), backend=SimpleNamespace(engines=SimpleNamespace(runtime=None)))
        with mock.patch.object(app, 'load_config', return_value={'folder_offer': switch}):
            return json.loads(app.DesktopBridge.routeMessage(bridge, text, files))

    def test_a_job_on_files_without_a_folder_is_offered_one(self):
        self.assertTrue(self.route('rename all photos in my folder by date')['offer'])
        self.assertEqual(self.route('rename all photos in my folder by date', root='C:/work')['route'], 'agent')

    def test_no_offer_for_questions_pasted_code_or_when_switched_off(self):
        self.assertFalse(self.route('How do I delete a folder in Windows?').get('offer'))
        self.assertFalse(self.route('fix the bug in app.py\n```\nprint(1\n```').get('offer'))
        self.assertFalse(self.route('rename all photos in my folder by date', switch='off').get('offer'))
        self.assertFalse(self.route('write a python script that renames files in a folder').get('offer'))


if __name__ == '__main__':
    unittest.main()
