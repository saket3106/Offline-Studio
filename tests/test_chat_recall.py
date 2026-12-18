"""A plain question about something told in another chat gets the person's own sentence, and nothing else does (chat_recall.py)."""
import os
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import chat_recall  # noqa: E402
from conversation_memory import ConversationMemory  # noqa: E402


class ChatRecall(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory(); self.addCleanup(self.folder.cleanup)
        self.con = sqlite3.connect(":memory:", check_same_thread=False); self.addCleanup(self.con.close)
        self.con.executescript("CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,created REAL,updated REAL);"
                               "CREATE TABLE messages(id INTEGER PRIMARY KEY,chat_id TEXT,role TEXT,content TEXT,created REAL,attachment TEXT,metrics TEXT);")
        self.recall = ConversationMemory(self.con, threading.RLock(), self.folder.name); self.recall.migrate()
        self.count = 0

    def told(self, text, ago=10, project="", role="user"):
        self.count += 1; chat = f"c{self.count}"
        with self.con:
            self.con.execute("INSERT INTO chats VALUES(?,?,0,0)", (chat, "t"))
            self.con.execute("INSERT INTO messages(chat_id,role,content,created,attachment,metrics) VALUES(?,?,?,?,'','')", (chat, role, text, time.time() - ago * 86400))
        if project:
            self.recall.assign(chat, project)
        self.recall.sync()
        return chat

    def ask(self, question, **scope):
        return [item["text"] for item in chat_recall.recall_statements(self.recall, question, **scope)]

    def test_a_fact_inside_a_request_is_found(self):
        self.told("My flight to Lisbon leaves on 14 January at 6:40. What should I pack?")
        self.assertEqual(self.ask("When does my flight leave?"), ["My flight to Lisbon leaves on 14 January at 6:40."])

    def test_the_newest_statement_comes_first_and_repeats_once(self):
        self.told("My dentist appointment is on 3 March.", 30); self.told("My dentist appointment is on 3 March.", 29); self.told("My dentist appointment moved to 9 March.", 5)
        self.assertEqual(self.ask("When is my dentist appointment?"), ["My dentist appointment moved to 9 March.", "My dentist appointment is on 3 March."])

    def test_another_project_is_never_used(self):
        a, b = (self.recall.project(n)["id"] for n in ("Harbor", "Meadow"))
        self.told("Our database is PostgreSQL.", project=a); self.told("The budget is 64,000 dollars.", project=a); self.told("Our database is MongoDB.", project=b)
        self.assertEqual(self.ask("Which database are we using?", project=a), ["Our database is PostgreSQL."])
        self.assertEqual(self.ask("Which database are we using?", project=b), ["Our database is MongoDB."])
        self.assertEqual(self.ask("What is our budget?", project=b), [])
        self.assertEqual(self.ask("What is our budget?"), [])
        self.assertEqual(self.ask("What is our budget for Harbor?"), ["The budget is 64,000 dollars."])

    def test_only_the_persons_own_statements(self):
        self.told("Your locker number is 99.", role="assistant"); self.told("Is my locker number 98?"); self.told("Write a story about my locker number 97.")
        self.told("My locker password is hunter2hunter2."); self.told("My locker number is 96. " + "x " * 1500)
        self.assertEqual(self.ask("What is my locker number?"), [])

    def test_other_questions_get_nothing(self):
        self.told("My trip to France starts on 4 May."); self.told("I like the sky in autumn.")
        for question in ("What is the capital of France?", "Why is the sky blue?", "How do I sort a list in Python?", "Thanks!", "Make it shorter", "What is my blood group?"):
            self.assertEqual(self.ask(question), [], question)

    def test_the_day_it_was_written_is_marked_as_such(self):
        self.told("Dr. Iyer told me to come back on 27 January for the knee."); note = chat_recall.statements_note(chat_recall.recall_statements(self.recall, "When do I have to see Dr. Iyer again?"))
        self.assertRegex(note, r"^- Written on \d{1,2} \w+ 20\d\d: Dr\. Iyer told me"); self.assertIn("never add a year", chat_recall.USE_RULE)

    def test_a_related_word_alone_is_not_enough(self):
        self.told("My train garden window number is orange.")
        self.assertEqual(self.ask("When does my flight leave?"), [])

    def test_excluded_deleted_current_and_switched_off(self):
        chat = self.told("My shoe size is 9."); question = "What is my shoe size?"
        self.assertEqual(len(self.ask(question)), 1); self.assertEqual(self.ask(question, chat=chat), [])
        self.assertEqual(self.ask(question, newer_than=time.time()), [])
        self.recall.exclude(chat); self.assertEqual(self.ask(question), [])
        self.recall.exclude(chat, False); self.recall.sync(); self.assertEqual(len(self.ask(question)), 1)
        with self.con: self.con.execute("INSERT INTO chat_trash VALUES(?,0)", (chat,))
        self.assertEqual(self.ask(question), [])
        with self.con: self.con.execute("DELETE FROM chat_trash")
        self.recall.configure(False); self.assertEqual(self.ask(question), [])

    def test_what_has_ended_answers_only_a_question_about_the_past(self):
        self.told("I am staying in Goa this week.", 40)
        self.assertEqual(self.ask("Where am I staying?"), [])
        found = chat_recall.recall_statements(self.recall, "Where was I staying?")
        self.assertIn("(this has ended since)", chat_recall.statements_note(found))

    def test_names_keep_their_title(self):
        self.told("Dr. Iyer wants to see me on 27 January. Suggest stretches.")
        self.assertEqual(self.ask("When do I have to see Dr. Iyer again?"), ["Dr. Iyer wants to see me on 27 January."])


if __name__ == "__main__":
    unittest.main()
