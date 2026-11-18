"""F3 Repair library: reversible fixes only. Missing files go to Trash, dead thumbnails are cleared, broken version
links are cut; no file on disk, chat or message is deleted, and a second check reports what is left."""
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from workspace_services import LocalWorkspace, library_integrity


def make_db(d):
    con = sqlite3.connect(':memory:', check_same_thread=False)
    con.executescript('''
        CREATE TABLE library_images(id TEXT PRIMARY KEY,path TEXT,thumbnail_path TEXT,chat_id TEXT,deleted INTEGER DEFAULT 0);
        CREATE TABLE image_versions(image_id TEXT PRIMARY KEY,parent_id TEXT,operation TEXT,metadata TEXT);
        CREATE TABLE operation_journal(id TEXT PRIMARY KEY,kind TEXT,state TEXT,started REAL,finished REAL,error_code TEXT);
        CREATE TABLE chats(id TEXT PRIMARY KEY);
        CREATE TABLE messages(id TEXT PRIMARY KEY,chat_id TEXT);
    ''')
    img = Path(d) / 'images'
    img.mkdir()
    (img / 'ok.png').write_bytes(b'png')
    (img / 'stray.png').write_bytes(b'png')
    con.executemany('INSERT INTO library_images(id,path,thumbnail_path,chat_id) VALUES(?,?,?,?)', [
        ('ok', 'images/ok.png', 'images/thumbs/ok.png', 'c1'),   # file present, thumbnail gone
        ('gone', 'images/gone.png', None, 'c1'),                  # file gone
    ])
    con.executemany('INSERT INTO image_versions VALUES(?,?,?,?)', [('ok', 'deleted-parent', 'edit', '{}')])
    con.execute("INSERT INTO chats VALUES('c1')")
    con.execute("INSERT INTO messages VALUES('m1','c1')")
    con.commit()
    return con, img


class LibraryRepair(unittest.TestCase):
    def test_check_reports_counts(self):
        with tempfile.TemporaryDirectory() as d:
            con, _ = make_db(d)
            ws = LocalWorkspace.__new__(LocalWorkspace)
            ws.con, ws.lock, ws.directory = con, threading.RLock(), Path(d)
            summary = ws.library_check()
            self.assertEqual((summary['missing_files'], summary['missing_thumbnails'], summary['broken_parent_links'], summary['orphan_files']), (1, 1, 1, 1))
            self.assertEqual(summary['images'], 2)
            self.assertNotIn('gone', str(summary), 'the summary carries counts, not ids')

    def test_repair_is_reversible_and_deletes_nothing(self):
        with tempfile.TemporaryDirectory() as d:
            con, img = make_db(d)
            ws = LocalWorkspace.__new__(LocalWorkspace)
            ws.con, ws.lock, ws.directory = con, threading.RLock(), Path(d)
            before_files = sorted(p.name for p in img.iterdir())
            out = ws.library_repair()
            self.assertEqual((out['movedToTrash'], out['thumbnailsCleared'], out['linksCut']), (1, 1, 1))
            self.assertEqual(con.execute("SELECT deleted FROM library_images WHERE id='gone'").fetchone()[0], 1, 'moved to Trash, still restorable')
            self.assertIsNone(con.execute("SELECT thumbnail_path FROM library_images WHERE id='ok'").fetchone()[0])
            self.assertIsNone(con.execute("SELECT parent_id FROM image_versions WHERE image_id='ok'").fetchone()[0])
            self.assertEqual(con.execute('SELECT COUNT(*) FROM library_images').fetchone()[0], 2, 'no row deleted')
            self.assertEqual(con.execute('SELECT COUNT(*) FROM messages').fetchone()[0], 1)
            self.assertEqual(sorted(p.name for p in img.iterdir()), before_files, 'no file on disk touched')
            self.assertEqual(out['after']['issues'], 1, 'only the stray file is left, and it is reported')
            self.assertEqual(out['after']['orphan_files'], 1)
            self.assertEqual(library_integrity(con, d)['missing_files'], [])
            self.assertEqual(ws.library_repair()['movedToTrash'], 0, 'a second repair changes nothing')


if __name__ == '__main__':
    unittest.main()
