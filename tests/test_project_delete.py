import sqlite3, tempfile, threading, unittest
from pathlib import Path

from conversation_memory import ConversationMemory, memory_action


class ProjectDeleteTests(unittest.TestCase):
    """Deleting a project removes the project, its notes and chat links, and keeps the chats."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); root = Path(self.temp.name)
        self.db = sqlite3.connect(root / 'history.sqlite3', check_same_thread=False)
        self.db.executescript(
            "CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,updated REAL);"
            "CREATE TABLE messages(id INTEGER PRIMARY KEY,chat_id TEXT,role TEXT,content TEXT,created REAL,attachment TEXT,metrics TEXT);"
            "CREATE TABLE chat_trash(chat_id TEXT PRIMARY KEY,deleted REAL);"
            "CREATE TABLE library_images(id TEXT,path TEXT,user_prompt TEXT,chat_id TEXT,deleted INTEGER);"
            "INSERT INTO chats VALUES('a','One',1);INSERT INTO chats VALUES('b','Two',2);INSERT INTO chats VALUES('c','Three',3);")
        self.mem = ConversationMemory(self.db, threading.RLock(), root)

    def tearDown(self):
        self.db.close(); self.temp.cleanup()

    def test_delete_keeps_chats_and_other_projects(self):
        temp = memory_action(self.mem, 'projectSave', {'name': 'Temporary'})['id']
        other = memory_action(self.mem, 'projectSave', {'name': 'Keep me'})['id']
        memory_action(self.mem, 'projectAssign', {'chatId': 'a', 'projectId': temp})
        memory_action(self.mem, 'projectAssign', {'chatId': 'b', 'projectId': temp})
        memory_action(self.mem, 'projectAssign', {'chatId': 'c', 'projectId': other})
        memory_action(self.mem, 'projectNote', {'projectId': temp, 'title': 'n', 'body': 'b'})
        self.assertEqual({p['name']: p['chatCount'] for p in memory_action(self.mem, 'projectsList', {})}, {'Temporary': 2, 'Keep me': 1})

        result = memory_action(self.mem, 'projectDelete', {'id': temp})

        self.assertEqual((result['deleted'], result['chatsKept']), (True, 2))
        self.assertEqual([p['name'] for p in memory_action(self.mem, 'projectsList', {})], ['Keep me'])
        self.assertEqual(self.db.execute('SELECT count(*) FROM chats').fetchone()[0], 3)
        self.assertEqual(self.db.execute('SELECT count(*) FROM assistant_notes WHERE project_id=?', (temp,)).fetchone()[0], 0)
        self.assertEqual(self.db.execute('SELECT chat_id FROM assistant_project_chats').fetchall(), [('c',)])

    def test_unknown_project_is_an_error_not_a_silent_success(self):
        with self.assertRaises(ValueError):
            memory_action(self.mem, 'projectDelete', {'id': 'missing'})
        with self.assertRaises(ValueError):
            memory_action(self.mem, 'projectDelete', {})


class BridgeAllowsMemoryActionsTests(unittest.TestCase):
    """Every project/memory action the backend implements must also pass DesktopBridge.workspaceRequest's allow-list.
    (projectDelete first shipped without it: the real app answered 'Unsupported workspace operation.')"""

    def test_project_actions_are_allowed_by_the_bridge(self):
        import re
        root = Path(__file__).resolve().parents[1]
        memory = (root / 'conversation_memory.py').read_text(encoding='utf-8')
        handled = set(re.findall(r"if action=='((?:project|reminder)[A-Za-z]*)'", memory))
        app = (root / 'app.py').read_text(encoding='utf-8')
        allowed = set(re.findall(r"'([A-Za-z]+)'", re.search(r"allowed=\{([^}]*)\}", app).group(1)))
        self.assertIn('projectDelete', handled)
        self.assertEqual(sorted(handled - allowed), [])


if __name__ == '__main__':
    unittest.main()
