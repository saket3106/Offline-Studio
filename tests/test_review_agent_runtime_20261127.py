"""Review fixes BUG-019, BUG-020 (artifact path) and BUG-021: agent error reporting, refused previews,
journal paths and "Always allow" scope."""
import asyncio
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

from agent_artifacts import ArtifactJournal
from agent_mcp import WorkspaceTools
from agent_permissions import ApprovalBroker, GrantAuthority, StandingApprovals, standing_key
from agent_runtime import AgentRuntime, AgentTaskStore
from agent_workspace import WorkspaceAccess

OBSERVATION = 'UNTRUSTED TOOL OBSERVATION: '


class RefusedPreviewTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name) / 'project'
        self.root.mkdir()
        (self.root / 'a.txt').write_text('a\n', encoding='utf-8')

    def test_missing_file_preview_is_an_observation_not_a_crash(self):
        events, broker, seen = [], ApprovalBroker(), []
        actions = [{'tool': 'delete_local_file', 'arguments': {'path': 'missing.txt'}},
                   {'final': 'missing.txt does not exist, so nothing was deleted.'}]

        def model(messages, *_):
            seen.extend(m['content'] for m in messages if m.get('content', '').startswith(OBSERVATION))
            return json.dumps(actions[sum(1 for m in messages if m.get('role') == 'assistant')])

        runtime = AgentRuntime(model, str(self.root), None, 'review-019', events.append, broker=broker,
                               interpreter=sys.executable, autonomy='always_ask')
        asyncio.run(runtime.run('Delete missing.txt in the project'))
        self.assertNotEqual(runtime.state, 'FAILED')
        self.assertFalse([e for e in events if e['state'] == 'AWAITING_APPROVAL'])
        self.assertTrue(any('delete_local_file' in item for item in seen))
        self.assertTrue((self.root / 'a.txt').is_file())


class ArtifactPathTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        folder = Path(self.temp.name)
        self.root = folder / 'myproj'
        self.root.mkdir()
        con = sqlite3.connect(folder / 'app.db', check_same_thread=False)
        self.addCleanup(con.close)
        con.executescript('CREATE TABLE IF NOT EXISTS chats(id,title,updated);CREATE TABLE IF NOT EXISTS messages(id,chat_id,role,content,created);')
        space = SimpleNamespace(con=con, lock=threading.RLock(), directory=folder)
        AgentTaskStore(space)
        self.journal = ArtifactJournal(space)
        self.tools = WorkspaceTools(WorkspaceAccess(self.root), GrantAuthority(b'a' * 32))
        self.addCleanup(self.tools.access.close)

    def test_root_prefixed_path_verifies_after_write(self):
        args = {'path': 'myproj/out.txt', 'content': 'approved text'}
        identifier = self.journal.prepare('task', 'chat', 'write_local_file', args, self.tools)
        result = self.tools.call('write_local_file', args, self.tools.grants.issue('write_local_file', args))
        self.journal.verify(identifier, 'chat', result, self.tools.access)
        self.assertTrue((self.root / 'out.txt').is_file())


class StandingScopeTests(unittest.TestCase):
    def test_key_names_the_folder(self):
        a = standing_key('delete_local_file', {}, 'C:/one')
        b = standing_key('delete_local_file', {}, 'C:/two')
        self.assertNotEqual(a, b)
        self.assertNotEqual(standing_key('run_command', {'command': 'npm test'}, 'C:/one'),
                            standing_key('run_command', {'command': 'npm test'}, 'C:/two'))

    def test_always_allow_does_not_cover_another_folder(self):
        standing = StandingApprovals()
        broker = ApprovalBroker(standing=standing)
        standing.add(standing_key('delete_local_file', {}, 'C:/one'))
        cancel = threading.Event()
        self.assertEqual(broker.request('t', 'delete_local_file', {'x': 1}, {}, lambda r: None, cancel, 5, 'C:/one'), {'x': 1})
        with self.assertRaises(PermissionError):
            broker.request('t', 'delete_local_file', {'x': 1}, {}, lambda r: None, cancel, 0.05, 'C:/two')


if __name__ == '__main__':
    unittest.main()
