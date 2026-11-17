"""Temporary chats: hidden from history, never indexed for memory recall, deleted when left and at start-up."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])


class TemporaryChatTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db_path = self.root / "offline_gpt.sqlite3"

    def tearDown(self):
        try:
            self.tmp.cleanup()
        except Exception:
            pass

    def _store(self):
        return app.Store()

    def test_marked_chat_is_excluded_from_memory_and_deleted_on_discard(self):
        with patch.object(app, "DB_PATH", self.db_path), patch.object(app, "DATA_DIR", self.root):
            store = self._store()
            try:
                keep = store.new_chat("Kept")
                temp = store.new_chat("Temporary")
                store.add(keep, "user", "alpha kept question")
                self.assertTrue(store.mark_temporary(temp))
                store.add(temp, "user", "bravo private question")
                store.recall.sync()
                indexed = {r[0] for r in store.con.execute("SELECT DISTINCT chat_id FROM history_entries")}
                self.assertIn(keep, indexed)
                self.assertNotIn(temp, indexed)
                self.assertEqual(store.temporary_ids(), [temp])

                self.assertEqual(store.discard_temporary(temp), 1)
                self.assertIsNone(store.con.execute("SELECT 1 FROM chats WHERE id=?", (temp,)).fetchone())
                self.assertEqual(store.con.execute("SELECT count(*) FROM messages WHERE chat_id=?", (temp,)).fetchone()[0], 0)
                self.assertEqual(store.temporary_ids(), [])
                self.assertIsNotNone(store.con.execute("SELECT 1 FROM chats WHERE id=?", (keep,)).fetchone())
            finally:
                store.con.close()

    def test_leftover_temporary_chat_is_removed_at_start_up(self):
        with patch.object(app, "DB_PATH", self.db_path), patch.object(app, "DATA_DIR", self.root):
            store = self._store()
            temp = store.new_chat("Temporary")
            store.add(temp, "user", "charlie")
            store.mark_temporary(temp)
            store.con.close()
            again = self._store()
            try:
                self.assertIsNone(again.con.execute("SELECT 1 FROM chats WHERE id=?", (temp,)).fetchone())
                self.assertEqual(again.temporary_ids(), [])
            finally:
                again.con.close()

    def test_mark_unknown_chat_is_refused(self):
        with patch.object(app, "DB_PATH", self.db_path), patch.object(app, "DATA_DIR", self.root):
            store = self._store()
            try:
                self.assertFalse(store.mark_temporary("missing"))
                self.assertFalse(store.mark_temporary(""))
            finally:
                store.con.close()


if __name__ == "__main__":
    unittest.main()
