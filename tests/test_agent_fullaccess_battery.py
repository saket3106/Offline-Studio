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


if __name__ == '__main__':
    unittest.main()
