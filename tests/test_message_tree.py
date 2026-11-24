"""Message branching: reversible migration, edits that keep every earlier path, nested forks, and a dry run on a copy
of the real chat database (counts and digests only, nothing printed)."""
import hashlib
import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])
REAL_DB = Path(os.environ.get("OFFLINE_STUDIO_REAL_DB", Path(__file__).resolve().parents[2] / "UserData" / "offline_gpt.sqlite3"))


def _digest(con):
    h = hashlib.sha256()
    for row in con.execute("SELECT id,chat_id,role,content,created,attachment,metrics FROM messages ORDER BY id"):
        h.update(json.dumps(row, ensure_ascii=False, default=str).encode())
    for row in con.execute("SELECT * FROM chats ORDER BY id"):
        h.update(json.dumps(row, ensure_ascii=False, default=str).encode())
    return h.hexdigest()


def _schema(con):
    return sorted(r for r in con.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'"))


def _visible(store, cid):
    return [(r[0], r[1]) for r in store.con.execute("SELECT role,content FROM messages WHERE chat_id=? ORDER BY id", (cid,))]


class MigrationTests(unittest.TestCase):
    def _plain_db(self):
        con = sqlite3.connect(":memory:")
        con.execute("CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,created REAL)")
        con.execute("CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,role TEXT,content TEXT,created REAL,attachment TEXT,metrics TEXT)")
        con.execute("CREATE TABLE intelligence_meta(key TEXT PRIMARY KEY,value TEXT)")
        con.execute("INSERT INTO chats VALUES('c1','One',1.0)")
        for i, role in enumerate(["user", "assistant", "user", "assistant"]):
            con.execute("INSERT INTO messages(chat_id,role,content,created,attachment,metrics) VALUES('c1',?,?,?,'','{}')", (role, f"m{i}", float(i)))
        con.commit()
        return con

    def test_up_then_down_restores_the_exact_database(self):
        con = self._plain_db()
        before_schema, before_rows = _schema(con), _digest(con)
        app.migrate_message_tree(con, True)
        self.assertTrue(app.message_tree_migrated(con))
        self.assertEqual(_digest(con), before_rows)
        app.migrate_message_tree(con, False)
        self.assertFalse(app.message_tree_migrated(con))
        self.assertEqual(_schema(con), before_schema)
        self.assertEqual(_digest(con), before_rows)
        self.assertEqual(con.execute("SELECT count(*) FROM intelligence_meta").fetchone()[0], 0)

    def test_down_keeps_sibling_paths_in_an_archive(self):
        con = self._plain_db()
        app.migrate_message_tree(con, True)
        con.execute("INSERT INTO message_branches VALUES('c1',2,0,?,5.0)", (json.dumps({"messages": [{"role": "user", "content": "old"}]}),))
        con.commit()
        app.migrate_message_tree(con, False)
        archive = json.loads(con.execute("SELECT value FROM intelligence_meta WHERE key='message_tree_archive'").fetchone()[0])
        self.assertEqual(archive[0]["payload"]["messages"][0]["content"], "old")

    def test_backup_is_written_once_before_migration(self):
        with tempfile.TemporaryDirectory() as tmp:
            con = self._plain_db()
            first = app.backup_before_message_tree(con, tmp)
            self.assertTrue(first and Path(first).is_file())
            copy = sqlite3.connect(str(first))
            try:
                self.assertEqual(_digest(copy), _digest(con))
            finally:
                copy.close()
            app.migrate_message_tree(con, True)
            self.assertIsNone(app.backup_before_message_tree(con, tmp))


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patches = [patch.object(app, "DB_PATH", self.root / "offline_gpt.sqlite3"), patch.object(app, "DATA_DIR", self.root)]
        for p in self.patches:
            p.start()
        self.store = app.Store()
        self.cid = self.store.new_chat("Branching")
        for role, text in [("user", "q1"), ("assistant", "a1"), ("user", "q2"), ("assistant", "a2")]:
            self.store.add(self.cid, role, text)

    def tearDown(self):
        self.store.con.close()
        for p in self.patches:
            p.stop()
        try:
            self.tmp.cleanup()
        except Exception:
            pass

    def _id(self, content):
        return self.store.con.execute("SELECT id FROM messages WHERE chat_id=? AND content=?", (self.cid, content)).fetchone()[0]

    def test_fresh_store_is_migrated_with_a_backup(self):
        self.assertTrue(app.message_tree_migrated(self.store.con))

    def test_edit_keeps_the_old_path_and_switching_is_lossless(self):
        fork = self.store.branch_at(self.cid, self._id("q2"))
        self.assertEqual(fork, 2)
        self.assertEqual(_visible(self.store, self.cid), [("user", "q1"), ("assistant", "a1")])
        self.store.add(self.cid, "user", "q2 edited")
        self.store.add(self.cid, "assistant", "a2 edited")
        self.assertEqual(self.store.forks(self.cid), {2: (1, 2)})

        self.assertTrue(self.store.switch_branch(self.cid, 2, 0))
        self.assertEqual(_visible(self.store, self.cid), [("user", "q1"), ("assistant", "a1"), ("user", "q2"), ("assistant", "a2")])
        self.assertEqual(self.store.forks(self.cid), {2: (0, 2)})
        self.assertTrue(self.store.switch_branch(self.cid, 2, 1))
        self.assertEqual(_visible(self.store, self.cid)[2:], [("user", "q2 edited"), ("assistant", "a2 edited")])
        self.assertFalse(self.store.switch_branch(self.cid, 2, 1))
        with self.assertRaises(ValueError):
            self.store.switch_branch(self.cid, 2, 5)

    def test_third_version_and_nested_fork_travel_with_their_path(self):
        self.store.branch_at(self.cid, self._id("q1"))
        self.store.add(self.cid, "user", "q1 v2")
        self.store.add(self.cid, "assistant", "a1 v2")
        self.store.add(self.cid, "user", "deep")
        self.store.add(self.cid, "assistant", "deep answer")
        self.store.branch_at(self.cid, self._id("deep"))
        self.store.add(self.cid, "user", "deep v2")
        self.assertEqual(self.store.forks(self.cid), {0: (1, 2), 2: (1, 2)})
        self.store.switch_branch(self.cid, 0, 0)
        self.assertEqual([c for _, c in _visible(self.store, self.cid)], ["q1", "a1", "q2", "a2"])
        self.assertEqual(self.store.forks(self.cid), {0: (0, 2)})
        self.store.switch_branch(self.cid, 0, 1)
        self.assertEqual([c for _, c in _visible(self.store, self.cid)], ["q1 v2", "a1 v2", "deep v2"])
        self.assertEqual(self.store.forks(self.cid), {0: (1, 2), 2: (1, 2)})
        self.store.switch_branch(self.cid, 2, 0)
        self.assertEqual([c for _, c in _visible(self.store, self.cid)], ["q1 v2", "a1 v2", "deep", "deep answer"])
        self.store.branch_at(self.cid, self._id("q1 v2"))
        self.store.add(self.cid, "user", "q1 v3")
        self.assertEqual(self.store.forks(self.cid), {0: (2, 3)})

    def test_bookmarks_follow_their_message(self):
        a2 = self._id("a2")
        with self.store.con:
            self.store.con.execute("INSERT INTO intelligence_meta VALUES(?,?)", ("bookmark:" + str(a2), "saved"))
        self.store.branch_at(self.cid, self._id("q2"))
        self.store.add(self.cid, "user", "other")
        self.store.switch_branch(self.cid, 2, 0)
        new_a2 = self._id("a2")
        value = self.store.con.execute("SELECT value FROM intelligence_meta WHERE key=?", ("bookmark:" + str(new_a2),)).fetchone()
        self.assertEqual(value[0], "saved")

    def test_regeneration_preserves_visible_message_id_and_fork(self):
        from types import SimpleNamespace
        excluded = self._id("a1")
        question = self._id("q2")
        with self.store.con:
            self.store.con.execute(
                "INSERT INTO message_forks VALUES(?,?,?,?)", (self.cid, 2, 1, 2)
            )
            self.store.con.execute(
                "INSERT INTO intelligence_meta VALUES(?,?)", ("bookmark:" + str(question), "saved")
            )
        self.store.replacement_response = (self.cid, excluded)
        bridge = SimpleNamespace(backend=SimpleNamespace(store=self.store))
        rows = app.DesktopBridge.messages_for(bridge, self.cid)
        self.assertEqual([row["content"] for row in rows], ["q1", "q2", "a2"])
        self.assertEqual(rows[1]["sourceMessageId"], question)
        self.assertTrue(rows[1]["bookmarked"])
        self.assertEqual(rows[1]["branch"], {"forkIndex": 2, "slot": 1, "count": 2})

    def test_only_user_messages_branch(self):
        with self.assertRaises(ValueError):
            self.store.branch_at(self.cid, self._id("a1"))
        with self.assertRaises(ValueError):
            self.store.branch_at(self.cid, 999999)

    def test_deleting_the_chat_removes_its_versions(self):
        self.store.branch_at(self.cid, self._id("q2"))
        self.store.drop_branches(self.cid)
        self.assertEqual(self.store.forks(self.cid), {})


@unittest.skipUnless(REAL_DB.is_file(), "no local chat database on this machine")
class RealDatabaseCopyTests(unittest.TestCase):
    def test_migration_on_a_copy_of_the_real_database_changes_no_row(self):
        with tempfile.TemporaryDirectory() as tmp:
            copy_path = Path(tmp) / "offline_gpt.sqlite3"
            src = sqlite3.connect(f"file:{REAL_DB.as_posix()}?mode=ro", uri=True)
            dst = sqlite3.connect(str(copy_path))
            try:
                src.backup(dst)
            finally:
                src.close()
            # Simulate a database from before this change.
            for table in ("message_forks", "message_branches"):
                dst.execute(f"DROP TABLE IF EXISTS {table}")
            dst.execute("DELETE FROM intelligence_meta WHERE key IN ('message_tree_schema','temporary_chats')")
            # Title migrations change chat titles on purpose (POLISH 1.4); this test is about the message tree only.
            dst.execute("INSERT OR REPLACE INTO intelligence_meta(key,value) VALUES('title_case_migration_v2','1')")
            dst.commit()
            before_rows, before_count = _digest(dst), dst.execute("SELECT count(*) FROM messages").fetchone()[0]
            dst.close()
            with patch.object(app, "DB_PATH", copy_path), patch.object(app, "DATA_DIR", Path(tmp)):
                store = app.Store()
                try:
                    self.assertTrue(app.message_tree_migrated(store.con))
                    self.assertEqual(store.con.execute("SELECT count(*) FROM messages").fetchone()[0], before_count)
                    self.assertEqual(_digest(store.con), before_rows)
                    backups = list((Path(tmp) / "backups").glob("pre-message-tree-*.sqlite3"))
                    self.assertEqual(len(backups), 1)
                    app.migrate_message_tree(store.con, False)
                    self.assertEqual(_digest(store.con), before_rows)
                finally:
                    store.con.close()


if __name__ == "__main__":
    unittest.main()
