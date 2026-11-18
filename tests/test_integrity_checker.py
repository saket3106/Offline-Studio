"""F3: the integrity checker finds each kind of problem in a temp library and reports 0 on a clean one."""
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'qa'))
import integrity  # noqa: E402


def make_db(root):
    db = root / 'lib.sqlite3'
    con = sqlite3.connect(db)
    con.executescript('''CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,updated REAL);
CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,role TEXT,content TEXT,created REAL,attachment TEXT,metrics TEXT);
CREATE TABLE library_images(id TEXT PRIMARY KEY,path TEXT UNIQUE NOT NULL,thumbnail_path TEXT,chat_id TEXT,deleted INTEGER DEFAULT 0);
CREATE TABLE image_versions(image_id TEXT PRIMARY KEY,parent_id TEXT,operation TEXT,metadata TEXT);''')
    return db, con


class IntegrityChecker(unittest.TestCase):
    def test_clean_library_reports_zero(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / 'images').mkdir()
            a = root / 'images' / 'a.png'; a.write_bytes(b'png'); b = root / 'images' / 'b.png'; b.write_bytes(b'png')
            db, con = make_db(root)
            con.execute("INSERT INTO chats VALUES('c1','QA',0)")
            con.execute("INSERT INTO messages(chat_id,role,content) VALUES('c1','user','QA')")
            con.execute('INSERT INTO library_images(id,path,chat_id) VALUES(?,?,?)', ('i1', str(a), 'c1'))
            con.execute('INSERT INTO library_images(id,path) VALUES(?,?)', ('i2', 'images/b.png'))  # relative to the data folder
            con.execute("INSERT INTO image_versions VALUES('i2','i1','edit','{}')")
            con.commit(); con.close()
            r = integrity.check(db)
            self.assertEqual(r['issues'], 0, r)

    def test_each_problem_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / 'images').mkdir()
            kept = root / 'images' / 'kept.png'; kept.write_bytes(b'png')
            (root / 'images' / 'stray.png').write_bytes(b'png')
            db, con = make_db(root)
            con.execute('INSERT INTO library_images(id,path,thumbnail_path,chat_id) VALUES(?,?,?,?)', ('live', str(kept), str(root / 'gone-thumb.png'), 'nochat'))
            con.execute('INSERT INTO library_images(id,path) VALUES(?,?)', ('lost', str(root / 'images' / 'lost.png')))
            con.execute("INSERT INTO image_versions VALUES('live','ghost','edit','{}')")
            con.execute("INSERT INTO image_versions VALUES('nobody',NULL,'generate','{}')")
            con.execute("INSERT INTO messages(chat_id,role,content) VALUES('deleted-chat','user','QA')")
            con.commit(); con.close()
            r = integrity.check(db)
            self.assertEqual(r['missing_files'], ['lost'])
            self.assertEqual(r['missing_thumbnails'], ['live'])
            self.assertEqual(r['orphan_files'], ['stray.png'])
            self.assertEqual(r['broken_parent_links'], ['live'])
            self.assertEqual(r['orphan_versions'], ['nobody'])
            self.assertEqual(r['orphan_messages'], 1)
            self.assertEqual(r['images_with_missing_chat'], ['live'])
            self.assertEqual(integrity.main(['--db', str(db)]), 1)

    def test_checker_never_writes(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); db, con = make_db(root); con.close()
            before = db.read_bytes()
            integrity.check(db)
            self.assertEqual(db.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
