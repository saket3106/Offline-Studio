"""Data controls 2026-11-28: archive chats, real storage sizes, voice-cache clean-up, emptying Recently deleted.
Runs against a real temporary database and folder; nothing opens a window or plays sound."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import app  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_qt = QApplication.instance() or QApplication([])
B = app.DesktopBridge


class DataControls(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.patches = [patch.object(app, 'DB_PATH', self.root / 'offline_gpt.sqlite3'), patch.object(app, 'DATA_DIR', self.root),
                        patch.object(app, 'APP_DIR', self.root / 'Application'), patch.object(app, 'load_config', lambda: {})]
        for p in self.patches:
            p.start()
        self.store = app.Store()
        self.backend = SimpleNamespace(store=self.store, busy=False, current='', refresh_history=Mock())
        b = SimpleNamespace(backend=self.backend, historyChanged=Mock(), speech=None)
        b._archived_ids = lambda: B._archived_ids(b)
        b._folder_size = B._folder_size
        b._storage_places = lambda: B._storage_places(b)
        self.bridge = b

    def tearDown(self):
        try:
            self.store.con.close()
        except Exception:
            pass
        for p in self.patches:
            p.stop()
        try:
            self.tmp.cleanup()
        except Exception:
            pass

    def call(self, name, *args):
        return json.loads(getattr(B, name)(self.bridge, *args))

    def chat(self, title='QA data controls'):
        cid = self.store.new_chat(title)
        self.store.add(cid, 'user', 'QA question')
        return cid

    def test_archive_hides_flag_and_restores_without_losing_messages(self):
        a, b = self.chat('QA a'), self.chat('QA b')
        self.assertEqual(self.call('archiveChats', json.dumps([a, 'missing-id']), True), {'ok': True, 'count': 1})
        rows = {c['id']: c for c in self.call('getChats')}
        self.assertTrue(rows[a]['archived'])
        self.assertFalse(rows[b]['archived'])
        self.assertEqual(self.store.con.execute('SELECT COUNT(*) FROM messages WHERE chat_id=?', (a,)).fetchone()[0], 1)
        self.assertEqual(self.call('archiveChats', json.dumps([a]), False)['count'], 1)
        self.assertFalse({c['id']: c for c in self.call('getChats')}[a]['archived'])
        self.bridge.historyChanged.emit.assert_called()

    def test_archive_rejects_bad_input(self):
        self.assertFalse(self.call('archiveChats', '{"x":1}', True)['ok'])
        self.assertFalse(self.call('archiveChats', '[1]', True)['ok'])

    def test_storage_usage_measures_real_files(self):
        (self.root / 'generated').mkdir()
        (self.root / 'generated' / 'one.png').write_bytes(b'x' * 1000)
        (self.root / 'cache' / 'speech').mkdir(parents=True)
        (self.root / 'cache' / 'speech' / 'a.wav').write_bytes(b'x' * 300)
        (self.root / 'cache' / 'edit-references').mkdir()
        (self.root / 'cache' / 'edit-references' / 'r.png').write_bytes(b'x' * 200)
        r = self.call('getStorageUsage')
        places = {p['key']: p for p in r['places']}
        self.assertTrue(r['ok'])
        self.assertEqual(places['images']['bytes'], 1000)
        self.assertEqual(places['speech']['bytes'], 300)
        self.assertEqual(places['editCache']['bytes'], 200, 'speech is not counted twice')
        self.assertGreater(places['conversations']['bytes'], 0)
        self.assertFalse(places['models']['exists'])
        self.assertEqual(r['total'], sum(p['bytes'] for p in r['places'] if p['key'] != 'models'))
        self.assertGreater(r['capacity'], 0)

    def test_open_data_folder_only_known_existing_folders(self):
        self.assertFalse(self.call('openDataFolder', '..')['ok'])
        self.assertFalse(self.call('openDataFolder', 'images')['ok'])  # not created yet
        (self.root / 'generated').mkdir()
        with patch.object(app.os, 'startfile', create=True) as start:
            self.assertTrue(self.call('openDataFolder', 'images')['ok'])
            start.assert_called_once_with(str((self.root / 'generated').resolve()))

    def test_clear_speech_cache_keeps_previews_and_playing_audio(self):
        folder = self.root / 'cache' / 'speech'
        folder.mkdir(parents=True)
        for name in ('old.wav', 'playing.wav', 'preview-af_heart.wav'):
            (folder / name).write_bytes(b'x' * 100)
        self.bridge.speech = SimpleNamespace(ready=[], current={'path': str(folder / 'playing.wav')})
        r = self.call('clearSpeechCache')
        self.assertEqual(r, {'ok': True, 'freed': 100})
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['playing.wav', 'preview-af_heart.wav'])

    def test_empty_trash_erases_only_trashed_chats(self):
        keep, gone = self.chat('QA keep'), self.chat('QA gone')
        self.store.trash_chats([gone])
        self.call('archiveChats', json.dumps([gone]), True)
        self.assertEqual(self.call('emptyTrash'), {'ok': True, 'count': 1})
        ids = {c['id'] for c in self.call('getChats')}
        self.assertIn(keep, ids)
        self.assertIsNone(self.store.con.execute('SELECT 1 FROM chats WHERE id=?', (gone,)).fetchone())
        self.assertEqual(self.store.con.execute('SELECT COUNT(*) FROM messages WHERE chat_id=?', (gone,)).fetchone()[0], 0)
        self.assertNotIn(gone, self.bridge._archived_ids())

    def test_empty_trash_waits_for_a_running_task(self):
        gone = self.chat()
        self.store.trash_chats([gone])
        self.backend.busy = True
        self.assertFalse(self.call('emptyTrash')['ok'])
        self.assertIsNotNone(self.store.con.execute('SELECT 1 FROM chats WHERE id=?', (gone,)).fetchone())


if __name__ == '__main__':
    unittest.main()
