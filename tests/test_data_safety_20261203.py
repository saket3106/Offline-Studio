"""Chats, files and settings survive crashes, deletion, restore and parallel saves (audit 2026-12-03)."""
import importlib.util
import json
import os
import sqlite3
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app
import integrated_runtime as runtime
from PySide6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])


class StoreCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        patcher = patch.object(app, 'DB_PATH', self.root / 'offline_gpt.sqlite3')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.store = self.open()

    def open(self):
        store = app.Store()
        self.addCleanup(store.con.close)
        return store

    def rows(self, sql, *args):
        return self.store.con.execute(sql, args).fetchall()


class DeletedChatTests(StoreCase):
    def test_no_table_keeps_words_of_a_deleted_chat(self):
        s = self.store
        cid = s.new_chat(); other = s.new_chat()
        mid = s.add(cid, 'user', 'zebracode is my secret word'); s.add(cid, 'assistant', 'zebracode noted')
        s.add(other, 'user', 'keep this')
        s.recall.sync()
        from knowledge_engine import KnowledgeStore
        knowledge = KnowledgeStore(s.workspace)
        for ident, chat, saved in (('r1', cid, 0), ('r2', cid, 1), ('r3', other, 0)):
            knowledge.save_run({'id': ident, 'chatId': chat, 'query': 'zebracode' if chat == cid else 'x', 'state': 'COMPLETED', 'created': time.time()})
            if saved: s.con.execute('UPDATE studio_research SET saved=1 WHERE id=?', (ident,))
        s.set_chat_effort(cid, 'high')
        s.con.execute('INSERT INTO intelligence_meta VALUES(?,?)', ('draft:' + cid, '{"text":"zebracode"}'))
        s.con.execute('INSERT INTO intelligence_meta VALUES(?,?)', ('bookmark:' + str(mid), '1'))
        s.con.commit()
        self.assertTrue(self.rows("SELECT 1 FROM history_fts WHERE history_fts MATCH 'zebracode'"))
        self.assertTrue(s.delete_chat(cid))
        self.assertEqual(self.rows("SELECT 1 FROM history_fts WHERE history_fts MATCH 'zebracode'"), [])
        self.assertEqual({r[0] for r in self.rows('SELECT id FROM studio_research')}, {'r2', 'r3'})
        s.con.execute("DELETE FROM studio_research WHERE saved=1")  # what the person saved is their own note
        for (table,) in self.rows("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE '%fts%'"):
            for row in self.rows(f'SELECT * FROM "{table}"'):
                self.assertNotIn('zebracode', repr(row), table)
                self.assertNotIn(cid, repr(row), table)
        self.assertEqual(len(s.messages(other)), 1)


class UnfinishedAnswerTests(StoreCase):
    def test_an_answer_cut_by_a_crash_comes_back_once(self):
        cid = self.store.new_chat(); self.store.add(cid, 'user', 'Explain tides')
        self.assertTrue(self.store.save_answer_draft(cid, 'op-1', 'Tides come from the Moon'))
        again = self.open()
        self.assertEqual([r[0] for r in again.messages(cid)], ['user', 'assistant'])
        row = again.con.execute("SELECT content,metrics FROM messages WHERE role='assistant'").fetchone()
        self.assertEqual(row[0], 'Tides come from the Moon')
        self.assertTrue(json.loads(row[1])['recovered_after_exit'])
        self.assertEqual(len(self.open().messages(cid)), 2)

    def test_a_saved_answer_is_never_doubled(self):
        cid = self.store.new_chat(); self.store.add(cid, 'user', 'Q'); self.store.save_answer_draft(cid, 'op', 'half')
        self.store.add(cid, 'assistant', 'the whole answer')
        self.assertEqual([r[1] for r in self.open().messages(cid)], ['Q', 'the whole answer'])

    def test_saving_never_waits_for_another_task(self):
        ready, leave = threading.Event(), threading.Event()

        def hold():
            with self.store.lock: ready.set(); leave.wait(5)
        thread = threading.Thread(target=hold); thread.start(); ready.wait(5)
        started = time.perf_counter()
        self.assertFalse(self.store.save_answer_draft('c', 'o', 'text'))
        self.assertLess(time.perf_counter() - started, 0.5)
        leave.set(); thread.join()

    def window(self, cid):
        return SimpleNamespace(_live_reply={'message': {'content': 'word ' * 40}}, store=self.store, current=cid, operation_event_id='op', _answer_draft_at=0)

    def test_streaming_text_is_kept_every_few_seconds_but_not_in_a_temporary_chat(self):
        cid = self.store.new_chat(); window = self.window(cid)
        app.App._keep_answer_draft(window)
        self.assertEqual(len(self.rows("SELECT 1 FROM intelligence_meta WHERE key='answer_draft'")), 1)
        window._live_reply['message']['content'] += 'more'
        app.App._keep_answer_draft(window)
        self.assertNotIn('more', self.rows("SELECT value FROM intelligence_meta WHERE key='answer_draft'")[0][0])
        app.App._end_answer_draft(window)
        self.assertEqual(self.rows("SELECT 1 FROM intelligence_meta WHERE key='answer_draft'"), [])
        self.store.mark_temporary(cid)
        app.App._keep_answer_draft(self.window(cid))
        self.assertEqual(self.rows("SELECT 1 FROM intelligence_meta WHERE key='answer_draft'"), [])


class RegenerateTests(StoreCase):
    def test_a_phone_exchange_never_becomes_the_new_version_of_an_answer(self):
        cid = self.store.new_chat(); self.store.add(cid, 'user', 'Q'); mid = self.store.add(cid, 'assistant', 'old')
        self.store.replacement_response = (cid, mid)
        self.store.add(cid, 'assistant', 'from the phone', separate=True)
        self.assertEqual(self.rows('SELECT content FROM messages WHERE id=?', mid)[0][0], 'old')
        self.store.add(cid, 'assistant', 'new')
        self.assertEqual(self.rows('SELECT content FROM messages WHERE id=?', mid)[0][0], 'new')

    def test_stopping_before_a_new_answer_gives_the_old_one_back(self):
        shown = []
        window = SimpleNamespace(store=SimpleNamespace(replacement_response=None), push_messages=lambda: shown.append(1))
        ended = window.store.replacement_response = ('c', 5)
        app.App._release_replacement(window, ended)
        self.assertIsNone(window.store.replacement_response); self.assertEqual(shown, [1])
        window.store.replacement_response = ('c', 6)  # the next regeneration already started
        app.App._release_replacement(window, ended)
        self.assertEqual(window.store.replacement_response, ('c', 6))


class FileTests(StoreCase):
    def test_a_file_saved_again_without_a_change_stays_searchable(self):
        from knowledge_engine import KnowledgeStore
        knowledge = KnowledgeStore(self.store.workspace)
        note = self.root / 'note.txt'; note.write_text('The orchid house opens at nine.', encoding='utf-8')
        knowledge.index([str(note)])
        self.assertEqual(len(knowledge.search('orchid')), 1)
        os.utime(note, (time.time() + 50, time.time() + 50))
        self.assertEqual(len(knowledge.search('orchid')), 1)
        os.utime(note, (time.time() + 90, time.time() + 90))
        self.assertTrue(self.store.workspace.index([str(note)])[0]['unchanged'])
        self.assertEqual(self.rows('SELECT mtime_ns FROM workspace_documents')[0][0], note.stat().st_mtime_ns)
        note.write_text('The orchid house opens at five.', encoding='utf-8')  # same length, other words
        self.assertEqual(knowledge.search('orchid'), [])

    def test_a_picture_used_by_another_version_is_not_removed(self):
        picture = self.root / 'lake-1.png'; picture.write_bytes(b'x')
        self.store.con.execute('INSERT INTO library_images(id,path,prompt,action,created) VALUES(?,?,?,?,?)', ('img', str(picture), '', 'generate', 1.0)) \
            if {'prompt', 'action'} <= {r[1] for r in self.rows('PRAGMA table_info(library_images)')} else \
            self.store.con.execute('INSERT INTO library_images(id,path) VALUES(?,?)', ('img', str(picture)))
        self.store.con.commit()
        ws = self.store.workspace
        self.assertEqual(ws._library_recycle_path('img', {'img'}), picture.resolve())
        cid = self.store.new_chat(); mid = self.store.add(cid, 'user', 'Draw a lake'); self.store.add(cid, 'assistant', 'Here', attachment=str(picture))
        self.store.branch_at(cid, mid)
        with self.assertRaisesRegex(ValueError, 'another version'): ws._library_recycle_path('img', {'img'})
        self.store.con.execute('DELETE FROM message_branches')
        self.store.add(cid, 'assistant', 'New', metrics={'response_versions': [{'content': 'Old', 'attachment': str(picture), 'metrics': {}}]})
        with self.assertRaisesRegex(ValueError, 'another version'): ws._library_recycle_path('img', {'img'})

    def test_a_backup_from_before_branching_can_be_edited_at_once(self):
        cid = self.store.new_chat(); mid = self.store.add(cid, 'user', 'Q'); self.store.add(cid, 'assistant', 'A')
        old = Path(self.store.workspace.backup(str(self.root / 'b'))['path'])
        con = sqlite3.connect(old); app.migrate_message_tree(con, False); con.close()
        self.store.workspace.restore(str(old), approved=True)
        self.assertEqual(self.store.branch_at(cid, mid), 0)

    def test_deleted_imports_can_be_imported_again(self):
        from conversation_memory import import_history
        export = self.root / 'chat.json'
        export.write_text(json.dumps([{'title': 'T', 'messages': [{'role': 'user', 'content': 'hello'}]}]), encoding='utf-8')
        first = import_history(self.store.recall, export)
        self.assertTrue(import_history(self.store.recall, export)['unchanged'])
        self.store.delete_chat(first['chatIds'][0])
        self.assertTrue(import_history(self.store.recall, export)['imported'])


class BackupScheduleTests(unittest.TestCase):
    def test_a_new_launch_does_not_back_up_again_before_it_is_due(self):
        with tempfile.TemporaryDirectory() as folder:
            asked = []
            config = {'backup_schedule_enabled': True, 'backup_interval_hours': 24, 'backup_directory': folder}
            bridge = lambda: SimpleNamespace(backend=SimpleNamespace(busy=False), workspace_jobs={}, workspaceRequest=lambda *a: asked.append(a))
            run = getattr(app.DesktopBridge._scheduled_backup, '__wrapped__', app.DesktopBridge._scheduled_backup)
            with patch.object(app, 'load_config', return_value=config):
                run(bridge()); self.assertEqual(len(asked), 1)
                saved = Path(folder) / 'conversations-1.sqlite3'; saved.write_bytes(b'x')
                run(bridge()); self.assertEqual(len(asked), 1)
                os.utime(saved, (time.time() - 90000,) * 2)
                run(bridge()); self.assertEqual(len(asked), 2)

    def test_it_is_on_by_default_and_waits_while_somebody_types(self):
        self.assertTrue(runtime.DEFAULT_CONFIG['backup_schedule_enabled'])
        with tempfile.TemporaryDirectory() as folder:
            asked = []; run = getattr(app.DesktopBridge._scheduled_backup, '__wrapped__', app.DesktopBridge._scheduled_backup)
            bridge = lambda: SimpleNamespace(backend=SimpleNamespace(busy=False), workspace_jobs={}, workspaceRequest=lambda *a: asked.append(a))
            saved = Path(folder) / 'conversations-1.sqlite3'; saved.write_bytes(b'x'); os.utime(saved, (time.time() - 86460,) * 2)
            with patch.object(app, 'load_config', return_value={'backup_schedule_enabled': True, 'backup_directory': folder}):
                with patch('idle_work.seconds_since_input', return_value=1): run(bridge()); self.assertEqual(asked, [])
                with patch('idle_work.seconds_since_input', return_value=60): run(bridge()); self.assertEqual(len(asked), 1)


class SettingsFileTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'offline_gpt_config.json'
        for patcher in (patch.object(runtime, 'CONFIG_PATH', self.path), patch.object(runtime, 'CONFIG_SET_ASIDE', None)):
            patcher.start(); self.addCleanup(patcher.stop)

    def test_a_file_saved_by_notepad_is_read(self):
        self.path.write_text('﻿{"voice_language":"hi"}', encoding='utf-8')
        self.assertEqual(runtime.load_config()['voice_language'], 'hi')

    def test_a_damaged_file_is_kept_and_the_app_starts(self):
        for damaged in (b'{"voice_language": "h', b'\xff\xfe\x00', b'[1]', b''):
            with self.subTest(damaged=damaged):
                self.path.write_bytes(damaged)
                self.assertEqual(runtime.load_config()['voice_language'], 'auto')
                self.assertEqual(runtime.CONFIG_SET_ASIDE.read_bytes(), damaged)
                runtime.CONFIG_SET_ASIDE.unlink()

    def test_a_locked_file_is_never_replaced_by_defaults(self):
        self.path.write_text('{"voice_language":"hi"}', encoding='utf-8')
        with patch.object(Path, 'read_bytes', side_effect=PermissionError('locked')), patch.object(runtime.time, 'sleep'):
            with self.assertRaises(RuntimeError): runtime.load_config()
        self.assertEqual(runtime.load_config()['voice_language'], 'hi')

    def test_parallel_changes_all_stay(self):
        runtime.save_config({})
        threads = [threading.Thread(target=lambda n=n: app.update_config(**{f'test_{n}': n})) for n in range(12)]
        with patch.object(app, 'load_config', runtime.load_config), patch.object(app, 'save_config', runtime.save_config):
            for t in threads: t.start()
            for t in threads: t.join()
        saved = runtime.load_config()
        self.assertEqual([saved.get(f'test_{n}') for n in range(12)], list(range(12)))


class RollbackTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('release_inplace_rollback', Path(__file__).resolve().parents[1] / 'tools' / 'release_inplace.py')
        self.tool = importlib.util.module_from_spec(spec); spec.loader.exec_module(self.tool)
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        root = Path(folder.name); self.app = root / 'Application'; backups = root / 'Backups'; current = root / 'Current'
        (self.app / 'ui').mkdir(parents=True); backups.mkdir(); (current / 'R').mkdir(parents=True)
        (self.app / 'Offline Studio.exe').write_bytes(b'new'); (self.app / 'ui' / 'index.html').write_text('new'); (self.app / 'ui' / 'only-new.js').write_text('x')
        self.saved = backups / 'Offline Studio.exe.bak-pre-R'; self.saved.write_bytes(b'old')
        with zipfile.ZipFile(backups / 'ui-pre-R.zip', 'w') as z: z.writestr('index.html', 'old')
        (current / 'R' / 'BUILD_RESULT.json').write_text(json.dumps({'previousExeSha256': self.tool.digest(self.saved)}))
        self.tool.APP, self.tool.UPDATE_BACKUPS, self.tool.CURRENT, self.tool.running = self.app, backups, current, lambda: False

    def test_rollback_restores_the_whole_previous_version(self):
        self.tool.rollback('R')
        self.assertEqual((self.app / 'Offline Studio.exe').read_bytes(), b'old')
        self.assertEqual([p.name for p in (self.app / 'ui').iterdir()], ['index.html'])

    def test_a_damaged_backup_changes_nothing(self):
        self.saved.write_bytes(b'broken')
        with self.assertRaises(SystemExit): self.tool.rollback('R')
        self.assertEqual((self.app / 'Offline Studio.exe').read_bytes(), b'new')
        self.assertTrue((self.app / 'ui' / 'only-new.js').exists())


if __name__ == '__main__':
    unittest.main()
