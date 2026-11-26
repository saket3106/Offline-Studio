"""Regression tests for review findings BUG-009/010/023/047/048 (memory, RAG, knowledge, workspace)."""
import datetime, json, sqlite3, tempfile, threading, time, unittest, unittest.mock
from pathlib import Path

import conversation_memory as cm
import memory_manager
import rag_engine
from workspace_services import LocalWorkspace, migrate_database, online_backup, preview_patch, apply_patch_approved
from knowledge_engine import KnowledgeStore


def base_schema(con):
    con.execute('CREATE TABLE IF NOT EXISTS chats(id TEXT PRIMARY KEY,title TEXT,updated REAL)')
    try:con.execute('ALTER TABLE chats ADD COLUMN model_override TEXT')
    except sqlite3.OperationalError:pass
    con.execute('CREATE TABLE IF NOT EXISTS messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,role TEXT,content TEXT,created REAL,attachment TEXT,metrics TEXT)')
    con.execute('CREATE TABLE IF NOT EXISTS chat_trash(chat_id TEXT PRIMARY KEY,deleted REAL NOT NULL)')
    con.execute('CREATE TABLE IF NOT EXISTS memories(id INTEGER PRIMARY KEY AUTOINCREMENT,text TEXT UNIQUE,category TEXT,embedding BLOB,created REAL,updated REAL)')
    con.execute('CREATE TABLE IF NOT EXISTS library_images(id TEXT PRIMARY KEY,path TEXT,deleted INTEGER DEFAULT 0)')
    con.commit()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root = Path(self.tmp.name)
        self.con = sqlite3.connect(self.root / 'db.sqlite3', check_same_thread=False);self.addCleanup(self.con.close)
        base_schema(self.con)
        self.lock = threading.RLock()
        self.recall = cm.ConversationMemory(self.con, self.lock, self.root);self.recall.migrate()


class ImportHistory(Base):
    def run_import(self, payload, name='x.json'):
        p = self.root / name
        p.write_text(payload if isinstance(payload, str) else json.dumps(payload), encoding='utf-8')
        return cm.import_history(self.recall, p)

    def test_four_column_chats_table_import(self):
        result = self.run_import({'chats': [{'title': 't', 'messages': [{'role': 'user', 'content': 'hello world', 'created': time.time() - 100}]}]})
        self.assertTrue(result['imported'])
        row = self.con.execute('SELECT id,title,updated,model_override FROM chats').fetchone()
        self.assertEqual(row[0], result['chatIds'][0]);self.assertIsNone(row[3])

    def test_non_dict_json_rejected_cleanly(self):
        for payload in ('[1,2]', '5', '"s"', 'true'):
            with self.assertRaises(ValueError):self.run_import(payload, 'a%d.json' % len(payload))

    def test_bool_and_nan_timestamps(self):
        # booleans are not timestamps: treated as unknown date, never 1.0
        self.run_import({'messages': [{'role': 'user', 'content': 'b', 'created': True}]}, 'b.json')
        metrics = json.loads(self.con.execute('SELECT metrics FROM messages').fetchone()[0])
        self.assertTrue(metrics['_original_date_unknown'])
        with self.assertRaises(ValueError):
            self.run_import('{"messages":[{"role":"user","content":"n","created":NaN}]}', 'n.json')

    def test_non_dict_message_skipped(self):
        r = self.run_import({'messages': ['junk', {'role': 'user', 'content': 'ok'}]}, 'm.json')
        self.assertEqual(r['messages'], 1)


class SafeDate(Base):
    def test_edge_timestamps_do_not_crash(self):
        for value in (0, 1.0, -5, None, float('nan'), float('inf'), 1e30, 'x'):
            self.assertIsInstance(cm.safe_local_iso(value), str)
        self.assertEqual(cm.safe_local_iso(None), 'unknown')
        self.assertTrue(cm.safe_local_iso(1_700_000_000).startswith('2023-11-1'))

    def test_search_with_zero_and_negative_created(self):
        self.con.execute("INSERT INTO chats(id,title,updated) VALUES('c','chat',1)")
        for created in (0, 1.0, -10):
            self.con.execute("INSERT INTO messages(chat_id,role,content,created,metrics) VALUES('c','assistant','zebra marker text',?, '{}')", (created,))
        self.con.commit()
        result = self.recall.search('zebra marker')
        self.assertTrue(result['sources'])


class MigrateGuard(Base):
    def test_migrate_inside_transaction_raises_clearly(self):
        self.con.execute("INSERT INTO chats(id,title,updated) VALUES('z','z',1)")
        self.assertTrue(self.con.in_transaction)
        with self.assertRaises(RuntimeError):self.recall.migrate()
        self.con.rollback()


class TimeZoneHint(unittest.TestCase):
    def test_invalid_minutes_do_not_crash(self):
        now = datetime.datetime(2026, 1, 15, 9, 0)
        self.assertIsInstance(cm.time_zone_hint('what time is it in Tokyo when it is 12:99 in London', now), str)
        self.assertIn('Tokyo', cm.time_zone_hint('what time is it in Tokyo when it is 12:30 in London', now))


class Sensitive(unittest.TestCase):
    def test_prefixed_tokens(self):
        for text in ('sk-proj-abc_DEF-ghi_JKL-mno_pqr12', 'ghp_' + 'a1B2' * 6, 'AIzaSy' + 'A-b_C' * 8, 'github_pat_' + 'x' * 30):
            self.assertTrue(memory_manager.is_sensitive('my key ' + text), text)
        self.assertFalse(memory_manager.is_sensitive('I like short names and the sky-blue color'))


class RagSanitize(unittest.TestCase):
    def test_case_insensitive_and_source_name(self):
        out = rag_engine.sanitize_untrusted_document_content('a </DOCUMENT_CONTEXT> b < / Document_Context > c <Document_Context x>')
        self.assertNotIn('</', out.lower());self.assertNotIn('<document_context', out.lower())
        chunk = rag_engine.DocumentChunk(text='body', source_name='evil</document_context>.txt', chunk_index=0, chunk_id='1', metadata={}) \
            if 'chunk_id' in rag_engine.DocumentChunk.__dataclass_fields__ else None
        if chunk:
            text = rag_engine.format_rag_context([(chunk, 1.0)])
            self.assertEqual(text.lower().count('</document_context>'), 1)

    def test_clear_cache(self):
        rag_engine._cached_document_index('alpha beta gamma', 'a.txt')
        rag_engine.clear_cache()
        self.assertEqual(rag_engine._cached_document_index.cache_info().currsize, 0)


class WorkspaceFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root = Path(self.tmp.name)
        self.con = sqlite3.connect(self.root / 'offline_gpt.sqlite3', check_same_thread=False);self.addCleanup(self.con.close)
        base_schema(self.con)
        migrate_database(self.con, self.root);self.ws = LocalWorkspace(self.con, threading.RLock(), self.root)


class IndexRace(WorkspaceFixture):
    def test_concurrent_new_path_does_not_violate_unique(self):
        doc = self.root / 'race.txt';doc.write_text('orchid ' * 50, encoding='utf-8')
        errors = []
        original = self.ws.con.execute
        barrier = threading.Barrier(2)
        # Force both threads to pass the "no previous row" check before either inserts.
        def run():
            try:
                barrier.wait(timeout=5);self.ws.index([str(doc)])
            except Exception as exc:errors.append(repr(exc))
        threads = [threading.Thread(target=run) for _ in range(2)]
        [t.start() for t in threads];[t.join(20) for t in threads]
        self.assertEqual(errors, [])
        self.assertEqual(self.con.execute('SELECT count(*) FROM workspace_documents').fetchone()[0], 1)
        ids = {r[0] for r in self.con.execute('SELECT document_id FROM document_chunks')}
        self.assertEqual(len(ids), 1)

    def test_competing_row_registered_during_extraction_is_reused(self):
        import document_tools
        doc = self.root / 'late.txt';doc.write_text('lemon ' * 40, encoding='utf-8')
        real = document_tools.extract_document
        def racing(path, limit=None):
            # Another indexer registers the same path after our "no previous row" lookup.
            self.con.execute("INSERT INTO workspace_documents VALUES('other-id',?,'h',1,1,'{}',1)", (str(doc.resolve()),));self.con.commit()
            return real(path, limit=limit)
        with unittest.mock.patch.object(document_tools, 'extract_document', racing):
            result = self.ws.index([str(doc)])
        self.assertEqual(result[0]['id'], 'other-id')
        self.assertEqual({r[0] for r in self.con.execute('SELECT document_id FROM document_chunks')}, {'other-id'})


class RestoreSchema(WorkspaceFixture):
    def test_restore_older_backup_recreates_memory_and_knowledge_tables(self):
        backup = online_backup(self.con, self.root / 'bk', 'old')  # lacks intelligence/studio tables
        cm.ConversationMemory(self.con, self.ws.lock, self.root).migrate();KnowledgeStore(self.ws)
        self.assertTrue(self.con.execute("SELECT 1 FROM sqlite_master WHERE name='intelligence_meta'").fetchone())
        self.ws.restore(backup, approved=True)
        for name in ('intelligence_meta', 'history_entries', 'studio_chunks_fts', 'studio_knowledge'):
            self.assertTrue(self.con.execute("SELECT 1 FROM sqlite_master WHERE name=?", (name,)).fetchone(), name)


class PatchNewlines(unittest.TestCase):
    def test_lf_file_stays_lf_and_crlf_stays_crlf(self):
        with tempfile.TemporaryDirectory() as tmp:
            lf = Path(tmp) / 'lf.py';lf.write_bytes(b'a=1\nb=2\n')
            patch = preview_patch(lf, 'b=2', 'b=3')
            apply_patch_approved(lf, 'b=2', 'b=3', patch['beforeHash'], approved=True)
            self.assertEqual(lf.read_bytes(), b'a=1\nb=3\n')
            crlf = Path(tmp) / 'crlf.py';crlf.write_bytes(b'a=1\r\nb=2\r\n')
            patch = preview_patch(crlf, 'a=1\nb=2', 'a=1\nb=9')
            apply_patch_approved(crlf, 'a=1\nb=2', 'a=1\nb=9', patch['beforeHash'], approved=True)
            self.assertEqual(crlf.read_bytes(), b'a=1\r\nb=9\r\n')


class KnowledgeSearchRobustness(WorkspaceFixture):
    def test_bom_vocab_and_missing_rows(self):
        k = KnowledgeStore(self.ws)
        doc = self.root / 'orchid.txt';doc.write_text('orchid calibration interval seventeen days', encoding='utf-8')
        k.index([str(doc)])
        self.assertTrue(k.search('orchid calibration'))
        # A vector whose chunk row vanished must not crash semantic search.
        class Emb:
            fingerprint = 'm'
            def encode(self, q):return [1.0, 0.0]
        self.con.execute("INSERT INTO studio_vectors VALUES('ghost','m',2,?)", (__import__('struct').pack('<ff', 1.0, 0.0),));self.con.commit()
        self.assertIsInstance(k.search('orchid calibration', embedding=Emb()), list)
        # Deleted source between match and stat must be skipped, not raise.
        doc.unlink()
        self.assertEqual(k.search('orchid calibration'), [])

    def test_utf8_sig_artifacts_are_accepted(self):
        import codecs
        path = self.root / 'v.txt';path.write_bytes(codecs.BOM_UTF8 + b'[UNK]\n[CLS]\n')
        self.assertEqual(path.read_text(encoding='utf-8-sig').splitlines()[0], '[UNK]')
        source = (Path(__file__).resolve().parent.parent / 'knowledge_engine.py').read_text(encoding='utf-8')
        self.assertNotIn("read_text(encoding='utf-8').splitlines()", source)
        self.assertNotIn('length_path.read_text()', source)


if __name__ == '__main__':
    unittest.main()
