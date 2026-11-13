"""Runtime loop for an organize-by-type task (real app 13o): one move short, the answer claimed all were moved."""
import asyncio, json, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agent_runtime import AgentRuntime

TASK = 'Organize the files in my project folder into subfolders by file type'


class Broker:
    def request(self, task, tool, args, preview, event, cancel, timeout):
        return args

    def cancel(self, *_): pass


class OrganizeLoop(unittest.TestCase):
    def test_runtime_sends_the_model_back_for_unmoved_files(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            for name in ('a.csv', 'b.txt'):
                (Path(folder) / name).write_text('x', encoding='utf-8')
            calls = []
            listing = {'inspected': [{'source': 'a.csv'}, {'source': 'b.txt'}], 'unreadable': [], 'coverageComplete': True}

            class Client:
                def __init__(self, *_, **__): pass
                async def __aenter__(self): return self
                async def __aexit__(self, *_): pass
                async def call(self, tool, args, approved=False):
                    calls.append((tool, args.get('path')))
                    return listing if tool == 'inspect_workspace' else {'ok': True, 'path': args.get('path')}

            plans = iter([
                '{"tool":"inspect_workspace","arguments":{}}',
                '{"tool":"rename_local_file","arguments":{"path":"a.csv","new_path":"data/a.csv"}}',
                '{"final":"Moved a.csv to data/ and b.txt to text/."}',
                '{"tool":"rename_local_file","arguments":{"path":"b.txt","new_path":"text/b.txt"}}',
                '{"final":"Moved a.csv to data/ and b.txt to text/."}',
            ])
            prompts = []
            def model(messages, *_):
                prompts.append(messages[-1]['content']); return next(plans)
            task = AgentRuntime(model, folder, None, 'chat', lambda _: None, broker=Broker(), client_factory=Client)
            answer = asyncio.run(task.run(TASK))
            self.assertIn(('rename_local_file', 'b.txt'), calls)
            self.assertTrue(any('b.txt' in p and 'Still at the top level' in p and 'rename_local_file' in p for p in prompts if isinstance(p, str)), prompts)
            self.assertEqual(answer, 'Moved a.csv to data/ and b.txt to text/.')

    def test_a_model_that_never_finishes_cannot_claim_success(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            for name in ('a.csv', 'b.txt'):
                (Path(folder) / name).write_text('x', encoding='utf-8')
            listing = {'inspected': [{'source': 'a.csv'}, {'source': 'b.txt'}], 'unreadable': [], 'coverageComplete': True}

            class Client:
                def __init__(self, *_, **__): pass
                async def __aenter__(self): return self
                async def __aexit__(self, *_): pass
                async def call(self, tool, args, approved=False):
                    return listing if tool == 'inspect_workspace' else {'ok': True, 'path': args.get('path')}

            first = iter(['{"tool":"inspect_workspace","arguments":{}}',
                          '{"tool":"rename_local_file","arguments":{"path":"a.csv","new_path":"data/a.csv"}}'])
            def model(messages, *_):
                return next(first, '{"final":"All files have been organized into data/ and text/."}')
            task = AgentRuntime(model, folder, None, 'chat', lambda _: None, broker=Broker(), client_factory=Client)
            answer = asyncio.run(task.run(TASK))
            self.assertIn('Not every file was moved. Still in the top folder: b.txt.', answer)
            self.assertIn('a.csv -> data/a.csv', answer)
            self.assertNotIn('All files have been organized', answer)

    def test_declined_moves_are_not_requested_again(self):
        from agent_runtime import unmoved_top_level_files
        obs = [{'tool': 'inspect_workspace', 'args': {}, 'result': {'inspected': [{'source': 'a.csv'}], 'unreadable': []}},
               {'tool': 'rename_local_file', 'args': {'path': 'a.csv', 'new_path': 'data/a.csv'}, 'result': {'error': 'You declined this step, so it was not run.'}}]
        self.assertEqual(unmoved_top_level_files(TASK, obs), [])

    def test_next_move_names_the_matching_folder(self):
        # Real app 13p: a markdown/ folder existed but todo.md was never moved.
        from agent_runtime import likely_folder
        moved = [{'tool': 'rename_local_file', 'args': {'path': 'a.txt', 'new_path': 'text/a.txt'}, 'result': {'ok': True}}]
        self.assertEqual(likely_folder('todo.md', ['csv', 'text', 'markdown'], moved), 'markdown')
        self.assertEqual(likely_folder('b.txt', ['csv', 'notes'], moved), 'text')
        self.assertEqual(likely_folder('x.zip', ['csv'], []), '<folder>')

    def test_runtime_proposes_the_last_moves_when_the_model_stalls(self):
        # Real app 13r: the exact call was named twice and still ignored; the runtime proposes it (approval still applies).
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            for name in ('a.txt', 'b.txt', 'c.txt'):
                (Path(folder) / name).write_text('x', encoding='utf-8')
            calls = []
            listing = {'inspected': [{'source': n} for n in ('a.txt', 'b.txt', 'c.txt')], 'unreadable': [], 'coverageComplete': True}

            class Client:
                def __init__(self, *_, **__): pass
                async def __aenter__(self): return self
                async def __aexit__(self, *_): pass
                async def call(self, tool, args, approved=False):
                    calls.append((tool, args.get('path'), args.get('new_path')))
                    return listing if tool == 'inspect_workspace' else {'ok': True, 'path': args.get('path')}

            first = iter(['{"tool":"inspect_workspace","arguments":{}}',
                          '{"tool":"rename_local_file","arguments":{"path":"a.txt","new_path":"text/a.txt"}}'])
            def model(messages, *_):
                return next(first, '{"final":"All done."}')
            task = AgentRuntime(model, folder, None, 'chat', lambda _: None, broker=Broker(), client_factory=Client)
            asyncio.run(task.run(TASK))
            self.assertIn(('rename_local_file', 'b.txt', 'text/b.txt'), calls)
            self.assertIn(('rename_local_file', 'c.txt', 'text/c.txt'), calls)


if __name__ == '__main__':
    unittest.main()
