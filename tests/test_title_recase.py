"""POLISH 1.4: existing titles move to sentence case without losing brand or model casing."""
import sqlite3
import unittest

import router


class RecaseTitleTests(unittest.TestCase):
    CASES = [
        ('Capital Of Australia', 'Capital of Australia'),
        ('iPhone 16e Vs Pixel 9a', 'iPhone 16e vs Pixel 9a'),
        ('replace Ann Lee with Zoe Qui\u2026', 'Replace Ann Lee with Zoe Qui\u2026'),
        ('Qwen Vs GPT-OSS On CPU/GPU', 'Qwen vs GPT-OSS on CPU/GPU'),
        ('OnePlus 13 Wi-Fi Problems', 'OnePlus 13 Wi-Fi problems'),
        ('Galaxy S25 Battery Life Tips', 'Galaxy S25 battery life tips'),
        ('Capital of Australia', 'Capital of Australia'),
        ('NASA moon plans', 'NASA moon plans'),
    ]

    def test_exact_cases(self):
        for old, new in self.CASES:
            with self.subTest(old=old):
                self.assertEqual(router.recase_title(old), new)

    def test_is_idempotent(self):
        # The migration passes the first user message, which is what keeps names such as Ann Lee capitalised.
        source = 'replace Ann Lee with Zoe Quinn in this letter'
        for _, new in self.CASES:
            self.assertEqual(router.recase_title(new, source), new)

    def test_migration_runs_once_and_keeps_backup(self):
        import json
        con = sqlite3.connect(':memory:')
        con.executescript("CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT);"
                          "CREATE TABLE messages(id INTEGER PRIMARY KEY,chat_id TEXT,role TEXT,content TEXT);"
                          "CREATE TABLE intelligence_meta(key TEXT PRIMARY KEY,value TEXT);")
        con.executemany("INSERT INTO chats VALUES(?,?)", [('a', 'Capital Of Australia'), ('b', 'iPhone 16e Vs Pixel 9a'),
                                                          ('c', 'New chat'), ('d', 'Capital of Australia')])
        self.assertEqual(router.recase_existing_titles(con), 2)
        titles = dict(con.execute("SELECT id,title FROM chats"))
        self.assertEqual(titles, {'a': 'Capital of Australia', 'b': 'iPhone 16e vs Pixel 9a', 'c': 'New chat', 'd': 'Capital of Australia'})
        backup = json.loads(con.execute("SELECT value FROM intelligence_meta WHERE key='title_case_backup_v2'").fetchone()[0])
        self.assertEqual(backup, {'a': 'Capital Of Australia', 'b': 'iPhone 16e Vs Pixel 9a'})
        con.execute("UPDATE chats SET title='Capital Of Australia' WHERE id='a'")
        self.assertEqual(router.recase_existing_titles(con), 0)


if __name__ == '__main__':
    unittest.main()
