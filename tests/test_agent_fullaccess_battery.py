"""Fixes from the full-access battery on a throwaway project (real app 13s)."""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_runtime import request_text, strip_json_tail, is_same_objective_recovered
from agent_desktop import agent_followup_prompt
from router import agent_route

NL = chr(10)
CONTEXT = NL + NL + '[Earlier in this chat - context for this request]' + NL


class Routing(unittest.TestCase):
    def test_folder_and_workspace_image_requests_go_to_the_agent(self):
        self.assertEqual(agent_route('Look through my project folder and tell me what this project does.'), 'agent')
        self.assertEqual(agent_route('Describe what is in the image assets/logo.jpg.'), 'agent')
        self.assertEqual(agent_route('What is in photo.png?'), 'agent')

    def test_questions_about_my_folder_without_an_action_verb_go_to_the_agent(self):
        # Real app 13ze: answered in chat with "I do not have access to your local file system".
        self.assertEqual(agent_route('Which files in this folder are Python files?'), 'agent')
        self.assertEqual(agent_route('Which file in my project has the bug?'), 'agent')
        self.assertEqual(agent_route('What is a folder?'), 'chat')
        self.assertEqual(agent_route('Which files in this folder are Python files?', has_files=True), 'chat')

    def test_picture_requests_without_a_workspace_file_stay_in_chat(self):
        self.assertEqual(agent_route('Generate an image like logo.png but blue'), 'chat')
        self.assertEqual(agent_route('Describe this picture', has_files=True), 'chat')
        self.assertEqual(agent_route('Draw a logo for my bakery'), 'chat')


class OwnWords(unittest.TestCase):
    def test_model_words_from_the_earlier_reply_never_become_requirements(self):
        prompt = ('Delete tmp.log, it is not needed.' + CONTEXT + 'My previous request: Create a CHANGELOG.md' + NL
                  + 'Your previous reply: share the relevant files for review of the code.')
        self.assertEqual(request_text(prompt), 'Delete tmp.log, it is not needed.')

    def test_go_ahead_keeps_the_earlier_request(self):
        prompt = 'Go ahead' + CONTEXT + 'My previous request: Organize my files by type' + NL + 'Your previous reply: I will move them.'
        self.assertEqual(request_text(prompt), 'Go ahead' + NL + 'Organize my files by type')
        self.assertEqual(request_text('Fix the bug'), 'Fix the bug')


class JsonTail(unittest.TestCase):
    def test_stray_envelope_end_is_removed(self):
        self.assertEqual(strip_json_tail('No fixes were made."}'), 'No fixes were made.')
        self.assertEqual(strip_json_tail('Use {"a": "b"}'), 'Use {"a": "b"}')
        self.assertEqual(strip_json_tail('Plain answer.'), 'Plain answer.')


class EditRecovery(unittest.TestCase):
    def failed(self, error='Patch target must occur exactly once'):
        return {'tool': 'apply_code_patch', 'args': {'path': 'expenses/report.py'}, 'result': {'error': error}}

    def test_a_later_committed_write_of_the_same_file_settles_a_failed_patch(self):
        fixed = {'tool': 'edit_local_file', 'args': {'path': 'expenses\\report.py'}, 'result': {'ok': True, 'path': 'expenses/report.py'}}
        self.assertTrue(is_same_objective_recovered(self.failed(), [fixed], []))

    def test_other_files_previews_and_refusals_do_not(self):
        other = {'tool': 'edit_local_file', 'args': {'path': 'README.md'}, 'result': {'ok': True, 'path': 'README.md'}}
        preview = {'tool': 'prepare_code_patch', 'args': {'path': 'expenses/report.py'}, 'result': {'ok': True, 'path': 'expenses/report.py'}}
        same = {'tool': 'edit_local_file', 'args': {'path': 'expenses/report.py'}, 'result': {'ok': True, 'path': 'expenses/report.py'}}
        self.assertFalse(is_same_objective_recovered(self.failed(), [other, preview], []))
        self.assertFalse(is_same_objective_recovered(self.failed('Permission denied: outside the folder'), [same], []))


def rows(*items):
    return [(role, text, '', json.dumps(metrics)) for role, text, metrics in items]


class EarlierAgentTurn(unittest.TestCase):
    def test_the_agent_job_before_a_chat_turn_is_still_found(self):
        history = rows(('user', 'Run the tests and fix the bugs', {'agent_resources': []}),
                       ('assistant', 'Fixed totals_by_category in expenses/report.py.', {'agent_traces': []}),
                       ('user', 'What is a changelog?', {}), ('assistant', 'A list of changes.', {}))
        prompt = agent_followup_prompt('Create a CHANGELOG.md that summarizes the fixes you made.', history)
        self.assertIn('My previous request: Run the tests and fix the bugs', prompt)
        self.assertIn('Your previous reply: Fixed totals_by_category', prompt)

    def test_old_agent_turns_are_not_carried(self):
        history = rows(('user', 'Fix x', {'agent_resources': []}), ('assistant', 'Fixed', {'agent_traces': []}),
                       *[(r, 'chat', {}) for _ in range(4) for r in ('user', 'assistant')])
        self.assertEqual(agent_followup_prompt('Go ahead', history), 'Go ahead')


class CodeClaims(unittest.TestCase):
    # Real app 13s: the fix was `=` -> accumulate and `min` -> `max`; the answer said it changed `max(totals, key=str)`.
    def obs(self):
        original = 'def biggest_category(rows):' + NL + '    return min(totals, key=totals.get)'
        fixed = 'def biggest_category(rows):' + NL + '    return max(totals, key=totals.get)'
        return [{'tool': 'inspect_source_code', 'args': {'path': 'r.py'}, 'result': {'source': original}},
                {'tool': 'edit_local_file', 'args': {'path': 'r.py', 'content': fixed}, 'result': {'ok': True, 'path': 'r.py'}},
                {'tool': 'run_command', 'args': {'command': 'python -m unittest'}, 'result': {'stderr': 'FAILED (failures=2)'}}]

    def test_invented_code_is_found(self):
        from agent_runtime import unverified_code_claims
        self.assertEqual(unverified_code_claims('I changed `max(totals, key=str)` to `max(totals, key=lambda k: totals[k])`.', self.obs()),
                         ['max(totals, key=str)', 'max(totals, key=lambda k: totals[k])'])

    def test_real_code_names_and_output_pass(self):
        from agent_runtime import unverified_code_claims
        self.assertEqual(unverified_code_claims('Changed `min(totals, key=totals.get)` to `max(totals, key=totals.get)` in `biggest_category()`; '
                                                'it was `FAILED (failures=2)`. See `r.py`.', self.obs()), [])
        self.assertEqual(unverified_code_claims('`x = 1`', self.obs()[:1]), [])  # nothing edited: not checked


class SecondRun(unittest.TestCase):
    """Real app 13s, second battery run."""
    def test_patch_tolerates_a_collapsed_blank_line_but_not_ambiguity(self):
        from agent_mcp import whitespace_tolerant_span
        source = 'def a():' + NL + '    return 1' + NL + NL + NL + 'def b():' + NL + '    return 2' + NL
        old = 'def a():' + NL + '    return 1' + NL + NL + 'def b():' + NL + '    return 2'
        start, end = whitespace_tolerant_span(source, old)
        self.assertEqual(source[start:end], source.rstrip(NL))
        self.assertIsNone(whitespace_tolerant_span(source + source, old))  # two places: refuse
        self.assertIsNone(whitespace_tolerant_span(source, '    return 1'))  # single lines must match exactly
        self.assertIsNone(whitespace_tolerant_span(source, 'def a():' + NL + '    return 3'))

    def test_claimed_fixes_without_a_completed_edit_are_caught(self):
        from agent_runtime import claims_unmade_change
        failed = [{'tool': 'apply_code_patch', 'args': {'path': 'r.py'}, 'result': {'error': 'Patch target must occur exactly once'}}]
        done = [{'tool': 'edit_local_file', 'args': {'path': 'r.py'}, 'result': {'ok': True}}]
        tools = {'edit_local_file', 'apply_code_patch'}
        self.assertTrue(claims_unmade_change('I have identified and fixed two bugs in report.py.', failed, tools))
        self.assertTrue(claims_unmade_change('The bug has been fixed.', [], tools))
        self.assertFalse(claims_unmade_change('I have identified and fixed two bugs.', done, tools))
        self.assertFalse(claims_unmade_change('Nothing was changed; the patch failed.', failed, tools))
        self.assertFalse(claims_unmade_change('I fixed it.', [], {'read_local_file'}))

    def test_two_earlier_agent_turns_are_carried_and_new_tasks_are_not_redone(self):
        history = rows(('user', 'Run the tests and fix the bugs', {'agent_resources': []}), ('assistant', 'Fixed report.py', {'agent_traces': []}),
                       ('user', 'Describe the image assets/logo.jpg', {'agent_resources': []}), ('assistant', 'Vision failed', {'agent_traces': []}))
        prompt = agent_followup_prompt('Create a CHANGELOG.md that summarizes the fixes you made.', history)
        self.assertLess(prompt.index('Run the tests'), prompt.index('Describe the image'))
        self.assertIn('Never redo or re-answer an earlier request', prompt)
        self.assertEqual(request_text('Go ahead' + prompt[prompt.index(NL + NL):]), 'Go ahead' + NL + 'Describe the image assets/logo.jpg')

    def test_vision_completions_may_take_longer_than_template_requests(self):
        import inspect, integrated_runtime
        source = inspect.getsource(integrated_runtime)
        self.assertIn("limit = 900 if path == '/v1/chat/completions' else 30", source)


class RequestedFile(unittest.TestCase):
    # Real app 13s (third run): the changelog text was shown in chat and CHANGELOG.md was never written.
    def test_a_requested_file_must_be_written(self):
        from agent_runtime import unwritten_requested_file
        ask = 'Create a CHANGELOG.md that summarizes the fixes you made.'
        self.assertEqual(unwritten_requested_file(ask, []), 'CHANGELOG.md')
        wrote = [{'tool': 'write_local_file', 'args': {'path': 'CHANGELOG.md'}, 'result': {'ok': True, 'path': 'CHANGELOG.md'}}]
        self.assertEqual(unwritten_requested_file(ask, wrote), '')
        failed = [{'tool': 'write_local_file', 'args': {'path': 'CHANGELOG.md'}, 'result': {'error': 'denied'}}]
        self.assertEqual(unwritten_requested_file(ask, failed), 'CHANGELOG.md')
        self.assertEqual(unwritten_requested_file('Write notes to docs/notes.txt', []), 'docs/notes.txt')

    def test_other_requests_need_no_file(self):
        from agent_runtime import unwritten_requested_file
        for text in ('Fix the bug in report.py', 'What does README.md say?', 'Add a comment to report.py', 'Delete tmp.log'):
            self.assertEqual(unwritten_requested_file(text, []), '', text)


class RequestedFileLoop(unittest.TestCase):
    def test_runtime_sends_the_model_back_to_write_the_file(self):
        import asyncio, tempfile
        from agent_runtime import AgentRuntime

        class Broker:
            def request(self, task, tool, args, preview, event, cancel, timeout): return args
            def cancel(self, *_): pass

        calls = []

        class Client:
            def __init__(self, *_, **__): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *_): pass
            async def call(self, tool, args, approved=False):
                calls.append((tool, args.get('path')))
                return {'ok': True, 'path': args.get('path')}

        plans = iter(['{"final":"# Changelog - Fixed totals"}',
                      '{"tool":"write_local_file","arguments":{"path":"CHANGELOG.md","content":"# Changelog"}}',
                      '{"final":"Created CHANGELOG.md with the two fixes."}'])
        prompts = []
        def model(messages, *_):
            prompts.append(messages[-1]['content']); return next(plans)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            task = AgentRuntime(model, folder, None, 'chat', lambda _: None, broker=Broker(), client_factory=Client)
            answer = asyncio.run(task.run('Create a CHANGELOG.md that summarizes the fixes.'))
        # The write itself needs the persistent artifact journal of the real app (verified there); here the
        # point is that the chat-only answer was not accepted and the model was sent back to write the file.
        self.assertTrue(any('has not been written' in str(p) and 'write_local_file' in str(p) for p in prompts))
        self.assertNotEqual(answer.strip(), '# Changelog - Fixed totals')
        self.assertEqual(len(prompts), 2)


class BadHashRepair(unittest.TestCase):
    # Real app 13s (fourth run): a made-up expected_sha256 twice ended the task with "Agent stopped".
    def test_two_bad_hashes_are_corrected_with_the_real_one(self):
        import asyncio, hashlib, tempfile
        from agent_runtime import AgentRuntime

        class Broker:
            def request(self, task, tool, args, preview, event, cancel, timeout): return args
            def cancel(self, *_): pass

        class Client:
            def __init__(self, *_, **__): pass
            async def __aenter__(self): return self
            async def __aexit__(self, *_): pass
            async def call(self, tool, args, approved=False): return {'ok': True}

        bad = '{"tool":"apply_code_patch","arguments":{"path":"r.py","old":"a","new":"b","expected_sha256":"abc123"}}'
        plans = iter([bad, bad, '{"final":"Could not patch r.py; nothing was changed."}'])
        prompts = []
        def model(messages, *_):
            prompts.append(messages[-1]['content']); return next(plans)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            (Path(folder) / 'r.py').write_text('a = 1' + NL, encoding='utf-8')
            real = hashlib.sha256(('a = 1' + NL).encode()).hexdigest()
            task = AgentRuntime(model, folder, None, 'chat', lambda _: None, broker=Broker(), client_factory=Client)
            answer = asyncio.run(task.run('Fix r.py'))
        self.assertNotIn('Agent stopped', answer)
        self.assertTrue(any(real in str(p) and 'expected_sha256' in str(p) for p in prompts), prompts)


class EarlierTestEvidence(unittest.TestCase):
    """Real app 13za: a CHANGELOG answer repeating last turn's passing tests was marked "Task is partial"."""
    def rows(self, output, tool='run_python_tests', args=None, status='completed'):
        trace = {'tool': tool, 'status': status, 'input_args': args or {}, 'output': output}
        return [('user', 'Run the tests and fix the bugs', '', '{}'),
                ('assistant', 'All tests now pass.', '', json.dumps({'agent_traces': [trace]}))]

    def test_stored_passing_run_counts_as_earlier_evidence(self):
        from agent_desktop import earlier_tests_verified
        self.assertTrue(earlier_tests_verified(self.rows({'passed': True, 'testsRun': 2})))
        self.assertTrue(earlier_tests_verified(self.rows({'exitCode': 0, 'completed': True}, 'run_command', {'command': 'python -m unittest -v'})))

    def test_reply_text_failures_and_non_test_commands_are_not_evidence(self):
        from agent_desktop import earlier_tests_verified
        self.assertFalse(earlier_tests_verified([('assistant', 'All tests now pass.', '', '{}')]))
        self.assertFalse(earlier_tests_verified(self.rows({'passed': False, 'testsRun': 2})))
        self.assertFalse(earlier_tests_verified(self.rows({'passed': True, 'testsRun': 0})))
        self.assertFalse(earlier_tests_verified(self.rows({'exitCode': 0}, 'run_command', {'command': 'dir'})))
        self.assertFalse(earlier_tests_verified(self.rows({'exitCode': 1}, 'run_command', {'command': 'python -m unittest'})))

    def test_repeated_claim_is_history_but_a_new_request_still_needs_a_run(self):
        from agent_runtime import execution_evidence_findings
        answer = 'CHANGELOG.md created. All tests pass with these changes.'
        self.assertTrue(execution_evidence_findings('Create a CHANGELOG.md', answer, []))
        self.assertEqual(execution_evidence_findings('Create a CHANGELOG.md', answer, [], True), [])
        self.assertTrue(execution_evidence_findings('Run the tests again', answer, [], True))


class WrongPathRead(unittest.TestCase):
    """Real app 13zb: a wrong-path read the Agent corrected itself made a finished task "partial"."""
    missed = {'tool': 'read_local_file', 'args': {'path': 'expenses/test_report.py'},
              'result': {'error': "Local MCP tool failed: Error executing tool workspace_operation: Workspace file not found: 'test_report.py'"}}

    def test_using_the_file_from_its_real_path_settles_the_miss(self):
        ran = {'tool': 'run_command', 'args': {'command': 'python -m unittest test_report.py -v'},
               'result': {'command': 'python -m unittest test_report.py -v', 'exitCode': 1, 'stderr': 'FAILED (failures=2)'}}
        read = {'tool': 'read_local_file', 'args': {'path': 'test_report.py'}, 'result': {'path': 'test_report.py', 'text': 'x'}}
        self.assertTrue(is_same_objective_recovered(self.missed, [ran], []))
        self.assertTrue(is_same_objective_recovered(self.missed, [read], []))

    def test_unrelated_or_failing_use_and_refusals_do_not_settle_it(self):
        other = {'tool': 'read_local_file', 'args': {'path': 'README.md'}, 'result': {'path': 'README.md', 'text': 'x'}}
        gone = {'tool': 'run_command', 'args': {'command': 'python test_report.py'},
                'result': {'command': 'python test_report.py', 'exitCode': 2, 'stderr': "can't open file 'test_report.py'"}}
        self.assertFalse(is_same_objective_recovered(self.missed, [other, gone], []))
        refused = {'tool': 'read_local_file', 'args': {'path': 'secret/test_report.py'}, 'result': {'error': 'Path is outside the authorized workspace: not found'}}
        read = {'tool': 'read_local_file', 'args': {'path': 'test_report.py'}, 'result': {'path': 'test_report.py', 'text': 'x'}}
        self.assertFalse(is_same_objective_recovered(refused, [read], []))


class AgentChatTitles(unittest.TestCase):
    """Real app 13zd: Agent-only chats kept "New chat" and vanished from the sidebar after a restart."""
    def test_request_title_matches_the_chat_rule(self):
        from router import request_title
        self.assertEqual(request_title('Please look through my project folder and tell me what this project does.'), 'Look through my project folder and tell me wh')  # PARITY A2: sentence case
        self.assertEqual(request_title('Delete tmp.log, it is not needed.'), 'Delete tmp.log, it is not needed')
        self.assertEqual(request_title('  '), 'Chat')

    def test_untitled_chats_with_messages_get_their_first_request_as_title(self):
        import sqlite3
        from router import title_untitled_chats
        con = sqlite3.connect(':memory:')
        con.execute('CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,updated REAL)')
        con.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,role TEXT,content TEXT)')
        con.executemany('INSERT INTO chats VALUES(?,?,?)', [('a', 'New chat', 1), ('b', 'New chat', 2), ('c', 'My notes', 3)])
        con.executemany('INSERT INTO messages(chat_id,role,content) VALUES(?,?,?)', [('a', 'user', 'Run the tests and fix the bugs'), ('a', 'assistant', 'Done'), ('c', 'user', 'hi')])
        self.assertEqual(title_untitled_chats(con), 1)
        titles = dict(con.execute('SELECT id,title FROM chats'))
        self.assertEqual(titles, {'a': 'Run the tests and fix the bugs', 'b': 'New chat', 'c': 'My notes'})
        self.assertEqual(title_untitled_chats(con), 0)


if __name__ == '__main__':
    unittest.main()
