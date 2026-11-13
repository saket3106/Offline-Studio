"""Agent carries out described plans and a short follow-up continues the previous Agent job (real app 1109f)."""
import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_runtime import plan_only_answer
from agent_desktop import agent_followup_prompt

WRITES = {'create_workspace_directory', 'rename_local_file'}
TASK = 'Organize the files in my project folder into subfolders by file type'
PLAN = 'I will create the necessary directories and move the files accordingly.'


class PlanOnly(unittest.TestCase):
    def test_described_plan_without_changes_is_sent_back(self):
        self.assertTrue(plan_only_answer(TASK, PLAN, False, WRITES))
        self.assertTrue(plan_only_answer('go ahead', "Here's the plan: 1. create csv/ 2. move files", False, WRITES))

    def test_finished_work_questions_and_read_only_sessions_are_left_alone(self):
        self.assertFalse(plan_only_answer(TASK, 'Created data/ and moved budget.csv into it.', True, WRITES))  # work done, nothing announced
        # Real app 13l: one change made, then "Let me proceed with moving the files" and the run ended.
        self.assertTrue(plan_only_answer(TASK, 'budget.csv edited. Let me proceed with moving the files correctly.', True, WRITES))
        self.assertFalse(plan_only_answer('What is in budget.csv?', 'I will list it: rent 500', False, WRITES))
        self.assertFalse(plan_only_answer(TASK, PLAN, False, {'read_local_file'}))  # no write tools offered
        self.assertFalse(plan_only_answer(TASK, 'Moved 5 files into csv/ and text/.', False, WRITES))
        self.assertFalse(plan_only_answer(TASK + ", just describe the plan, don't change anything", PLAN, False, WRITES))
        self.assertFalse(plan_only_answer('How would you organize my files?', PLAN, False, WRITES))


def rows(*items):
    return [(role, text, '', json.dumps(metrics)) for role, text, metrics in items]


class FollowUp(unittest.TestCase):
    def test_go_ahead_carries_the_previous_agent_turn(self):
        history = rows(('user', TASK, {'agent_resources': []}), ('assistant', PLAN, {'agent_traces': []}))
        prompt = agent_followup_prompt('Go ahead', history)
        self.assertTrue(prompt.startswith('Go ahead'))
        self.assertIn('My previous request: ' + TASK, prompt)
        self.assertIn('Your previous reply: ' + PLAN, prompt)

    def test_current_message_already_stored_is_skipped(self):
        history = rows(('user', TASK, {'agent_resources': []}), ('assistant', PLAN, {'agent_traces': []}), ('user', 'yes', {}))
        self.assertIn('My previous request: ' + TASK, agent_followup_prompt('yes', history))

    def test_plain_chat_history_and_long_new_tasks_are_unchanged(self):
        chat = rows(('user', 'hello', {}), ('assistant', 'Hi! How can I help?', {}))
        self.assertEqual(agent_followup_prompt('Go ahead', chat), 'Go ahead')
        self.assertEqual(agent_followup_prompt('Go ahead', []), 'Go ahead')
        long_task = 'Summarise every document in the folder ' * 10
        agent = rows(('user', TASK, {'agent_resources': []}), ('assistant', PLAN, {'agent_traces': []}))
        self.assertEqual(agent_followup_prompt(long_task, agent), long_task)


class MoveClaims(unittest.TestCase):
    # Real app 13j: one file was moved and the answer said all five were.
    def obs(self):
        from agent_runtime import unverified_move_claims
        listing = {'tool': 'list_workspace_files', 'args': {}, 'result': {'files': [{'path': p} for p in ('budget.csv', 'sales.csv', 'todo.md')]}}
        moved = {'tool': 'rename_local_file', 'args': {'path': 'ws/budget.csv', 'new_path': 'data/budget.csv'}, 'result': {'ok': True}}
        return unverified_move_claims, [listing, moved]

    def test_claimed_but_unmoved_files_are_found(self):
        check, obs = self.obs()
        self.assertEqual(check('- budget.csv -> data/budget.csv' + chr(10) + '- sales.csv -> data/sales.csv' + chr(10) + '- todo.md moved to docs/', obs), ['sales.csv', 'todo.md'])

    def test_honest_reports_pass(self):
        check, obs = self.obs()
        self.assertEqual(check('budget.csv -> data/budget.csv' + chr(10) + 'sales.csv was not moved.', obs), [])


class OrganizePolicy(unittest.TestCase):
    # Real app 13l: asked to organize files, the model overwrote budget.csv with a note.
    def excluded(self, text):
        from agent_runtime import request_tool_policy
        return request_tool_policy(text, [])['excluded']

    def test_organizing_cannot_rewrite_or_delete_content(self):
        for text in (TASK, 'Move the csv files into a data folder',
                     'Go ahead' + chr(10) * 2 + '[Earlier in this chat - context for this request]' + chr(10) + 'My previous request: ' + TASK + chr(10) + 'Your previous reply: I will edit and move files'):
            self.assertTrue({'edit_local_file', 'apply_code_patch', 'write_local_file', 'delete_local_file'} <= self.excluded(text), text)
            self.assertNotIn('rename_local_file', self.excluded(text))
            self.assertNotIn('create_workspace_directory', self.excluded(text))

    def test_content_requests_keep_their_tools(self):
        self.assertNotIn('edit_local_file', self.excluded('Organize my notes and fix the typos'))
        self.assertNotIn('apply_code_patch', self.excluded('Fix the bug in cart.py'))


class UnmovedFiles(unittest.TestCase):
    # Real app 13m: one folder was created, then the final answer said it was still creating the next one.
    def test_whole_folder_requests_list_what_is_left(self):
        from agent_runtime import unmoved_top_level_files
        obs = [{'tool': 'list_workspace_files', 'args': {}, 'result': {'files': [{'path': p} for p in ('budget.csv', 'todo.md', 'old/x.txt')]}},
               {'tool': 'rename_local_file', 'args': {'path': 'ws/budget.csv', 'new_path': 'data/budget.csv'}, 'result': {'ok': True}}]
        self.assertEqual(unmoved_top_level_files(TASK, obs), ['todo.md'])
        self.assertEqual(unmoved_top_level_files('Move the csv files into a data folder', obs), [])  # a subset was asked for
        self.assertEqual(unmoved_top_level_files('Sort these numbers: 3 1 2', obs), [])
        # Real app 13n: the folder was listed with inspect_workspace instead.
        inspected = [{'tool': 'inspect_workspace', 'args': {}, 'result': {'inspected': [{'source': 'budget.csv'}, {'source': 'todo.md'}], 'unreadable': []}}]
        self.assertEqual(unmoved_top_level_files(TASK, inspected), ['budget.csv', 'todo.md'])


if __name__ == '__main__':
    unittest.main()
