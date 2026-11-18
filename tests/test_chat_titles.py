"""PARITY A2: chat titles are sentence case, 2-6 words, without filler; older Title Case titles are migrated once."""
import json
import sqlite3
import unittest

from router import looks_title_case, request_title, sentence_case_existing_titles, sentence_case_title


class SentenceCaseTests(unittest.TestCase):
    def test_filler_is_dropped_and_common_words_lowered(self):
        self.assertEqual(sentence_case_title('Initial Greeting Exchange', 'hello qwen'), 'Greeting')
        self.assertEqual(sentence_case_title('Budget Planning For Diwali', 'plan a budget'), 'Budget planning for Diwali')
        self.assertEqual(sentence_case_title('Weekly Meal Plan For The', ''), 'Weekly meal plan')

    def test_names_acronyms_and_model_names_keep_their_capitals(self):
        self.assertEqual(sentence_case_title('Samsung Phone Battery Tips', ''), 'Samsung phone battery tips')
        self.assertEqual(sentence_case_title('Pixel 9 Camera Comparison', ''), 'Pixel 9 camera comparison')
        self.assertEqual(sentence_case_title('Convert PDF To Word', ''), 'Convert PDF to word')
        self.assertEqual(sentence_case_title('Qwen3.5 Vs GPT-OSS Speed', ''), 'Qwen3.5 vs GPT-OSS speed')
        self.assertEqual(sentence_case_title('Trip To Lonavala', 'Plan a trip to Lonavala this weekend'), 'Trip to Lonavala')

    def test_at_most_six_words(self):
        self.assertEqual(len(sentence_case_title('One Two Three Four Five Six Seven Eight').split()), 6)

    def test_first_title_starts_with_a_capital(self):
        self.assertEqual(request_title('hello qwen'), 'Hello qwen')
        self.assertEqual(request_title('please summarise this file'), 'Summarise this file')
        self.assertEqual(request_title(''), 'Chat')

    def test_title_case_detection(self):
        self.assertTrue(looks_title_case('Samsung Phone Battery Tips'))
        self.assertFalse(looks_title_case('Samsung phone battery tips'))
        self.assertFalse(looks_title_case('Greeting'))
        self.assertFalse(looks_title_case('iPhone 15 vs Pixel 9'))


class MigrationTests(unittest.TestCase):
    def db(self):
        con = sqlite3.connect(':memory:')
        con.executescript("CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT);CREATE TABLE messages(id INTEGER PRIMARY KEY,chat_id TEXT,role TEXT,content TEXT);"
                          "CREATE TABLE intelligence_meta(key TEXT PRIMARY KEY,value TEXT);")
        con.executemany('INSERT INTO chats VALUES(?,?)', [('a', 'Initial Greeting Exchange'), ('b', 'Trip to Lonavala'), ('c', 'New chat'), ('d', 'Learning Python Basics')])
        con.executemany('INSERT INTO messages(chat_id,role,content) VALUES(?,?,?)', [('a', 'user', 'hello qwen'), ('d', 'user', 'teach me python')])
        return con

    def test_runs_once_and_keeps_every_old_title(self):
        con = self.db()
        self.assertEqual(sentence_case_existing_titles(con), 2)
        titles = dict(con.execute('SELECT id,title FROM chats'))
        self.assertEqual(titles, {'a': 'Greeting', 'b': 'Trip to Lonavala', 'c': 'New chat', 'd': 'Learning Python basics'})
        backup = json.loads(con.execute("SELECT value FROM intelligence_meta WHERE key='title_case_backup'").fetchone()[0])
        self.assertEqual(backup, {'a': 'Initial Greeting Exchange', 'd': 'Learning Python Basics'})
        con.execute("UPDATE chats SET title='Renamed By Me' WHERE id='b'")
        self.assertEqual(sentence_case_existing_titles(con), 0)
        self.assertEqual(con.execute("SELECT title FROM chats WHERE id='b'").fetchone()[0], 'Renamed By Me')

    def test_model_title_prompt_and_cleaner_ask_for_sentence_case(self):
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / 'app.py').read_text(encoding='utf-8')
        self.assertIn('Sentence case: capitalise only the first word and names.', source)
        self.assertIn("return tidy_title(' '.join(words),source)[:48]", source)
        self.assertIn('sentence_case_existing_titles(self.con)', source)


if __name__ == '__main__':
    unittest.main()
