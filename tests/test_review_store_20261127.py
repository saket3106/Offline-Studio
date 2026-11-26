"""Review fix BUG-011: temporary chats are never forgotten by a count cap, and the library thumbnail
pass leaves no open transaction behind. Isolated database only."""
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import app
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])


class StoreReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        patches = [patch.object(app, 'DB_PATH', self.root / 'review.sqlite3'), patch.object(app, 'DATA_DIR', self.root)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.store = app.Store()
        self.addCleanup(self.store.con.close)

    def test_more_than_64_temporary_chats_are_all_discarded(self):
        ids = [self.store.new_chat(f'T{i}') for i in range(70)]
        for cid in ids:
            self.assertTrue(self.store.mark_temporary(cid))
        self.assertEqual(len(self.store.temporary_ids()), 70)
        self.assertEqual(self.store.discard_temporary(), 70)
        left = {r[0] for r in self.store.con.execute('SELECT id FROM chats')}
        self.assertFalse(left & set(ids))
        self.assertEqual(self.store.temporary_ids(), [])

    def test_concurrent_marking_keeps_every_chat(self):
        ids = [self.store.new_chat(f'C{i}') for i in range(20)]
        threads = [threading.Thread(target=self.store.mark_temporary, args=(cid,)) for cid in ids]
        for t in threads:
            t.start()
        for t in threads:
            t.join(10)
        self.assertEqual(sorted(self.store.temporary_ids()), sorted(ids))

    def test_library_listing_leaves_no_open_transaction(self):
        self.store.get_library_images()
        self.assertFalse(self.store.con.in_transaction)


if __name__ == '__main__':
    unittest.main()
