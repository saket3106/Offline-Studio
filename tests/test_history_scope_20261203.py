"""Project, chat and date limits also hold for the neighbouring and related history records (audit 2026-12-03)."""
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from agent_memory import AgentHistory
from conversation_memory import ConversationMemory

BASE = 1760000000


class HistoryScopeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.db = sqlite3.connect(':memory:', check_same_thread=False)
        self.addCleanup(self.db.close)
        self.db.executescript(
            "CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,updated REAL);"
            "CREATE TABLE messages(id INTEGER PRIMARY KEY,chat_id TEXT,role TEXT,content TEXT,created REAL,attachment TEXT,metrics TEXT);"
            "INSERT INTO chats VALUES('a','Alpha',1);INSERT INTO chats VALUES('b','Beta',1);")
        self.memory = ConversationMemory(self.db, threading.RLock(), Path(self.temp.name))
        self.memory.migrate()
        self.alpha = self.memory.project('Alpha')['id']
        self.beta = self.memory.project('Beta')['id']
        self.memory.assign('a', self.alpha)
        self.memory.assign('b', self.beta)
        self.add(1, 'We measured the sampler change in Juniper at 17 seconds.', 'a')
        self.add(2, 'The sampler change for the secret client was 99 seconds.', 'b')
        self.add(3, 'The earlier Juniper meeting was moved.', 'a', days=-30)

    def add(self, mid, body, chat, days=0):
        with self.db:
            self.db.execute('INSERT INTO messages VALUES(?,?,?,?,?,?,?)', (mid, chat, 'user', body, BASE + mid + days * 86400, '', '{}'))

    def ids(self, **scope):
        packet = self.memory.search('Juniper sampler', limit=1, primary_only=True, neighbors=True, **scope)
        return {source['messageId'] for source in packet['sources']}

    def test_without_a_project_related_records_are_still_found(self):
        self.assertIn(2, self.ids())

    def test_another_projects_records_never_join(self):
        found = self.ids(project_id=self.alpha)
        self.assertIn(1, found)
        self.assertNotIn(2, found)

    def test_one_chat_stays_one_chat(self):
        self.assertNotIn(2, self.ids(chat_id='a'))

    def test_neighbours_outside_the_dates_stay_out(self):
        self.assertIn(3, self.ids(chat_id='a'))
        self.assertNotIn(3, self.ids(chat_id='a', since=BASE))

    def test_the_agent_reads_its_own_project_only(self):
        def found(project):
            return {s['messageId'] for s in AgentHistory(self.memory, project_id=project)('sampler change', threading.Event())['sources']}
        self.assertEqual(found(self.alpha), {1})
        self.assertEqual(found(self.beta), {2})
        self.assertEqual(found(''), {1, 2})


if __name__ == '__main__':
    unittest.main()
