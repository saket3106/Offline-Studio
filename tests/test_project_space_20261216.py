"""Projects: one file in two projects, nothing leaks between them, delete and restore, the brief (2026-12-16)."""
import json
import sqlite3
import tempfile
import threading
import time
import unittest
from pathlib import Path

from conversation_memory import ConversationMemory, memory_action
from knowledge_engine import KnowledgeStore
from project_space import ProjectSpace


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); self.addCleanup(self.dir.cleanup)
        self.root = Path(self.dir.name)
        self.con = sqlite3.connect(':memory:', check_same_thread=False); self.addCleanup(self.con.close)
        self.lock = threading.RLock()
        self.con.execute('CREATE TABLE chats(id TEXT PRIMARY KEY,title TEXT,created REAL,updated REAL)')
        self.con.execute('CREATE TABLE messages(id INTEGER PRIMARY KEY AUTOINCREMENT,chat_id TEXT,role TEXT,content TEXT,attachment TEXT DEFAULT "",created REAL,metrics TEXT)')
        self.con.execute('CREATE TABLE library_images(id TEXT PRIMARY KEY,path TEXT,user_prompt TEXT,chat_id TEXT,deleted INTEGER DEFAULT 0)')
        from workspace_services import LocalWorkspace, migrate_database
        migrate_database(self.con, self.root)
        self.ws = LocalWorkspace(self.con, self.lock, self.root)
        self.recall = ConversationMemory(self.con, self.lock, self.root)
        self.recall.workspace = self.ws
        self.knowledge = KnowledgeStore(self.ws)
        self.space = ProjectSpace(self.con, self.lock)
        self.a = self.recall.project('Lease', 'Answer about the flat only.')['id']
        self.b = self.recall.project('Taxes')['id']

    def file(self, name, text):
        path = self.root / name; path.write_text(text, encoding='utf-8'); return str(path)

    def index(self, path):
        return self.ws.index([path])[0]['id']

    def attach(self, project, path):
        return self.space.attach(project, path, self.index)


class Files(Base):
    def test_one_file_in_two_projects_is_indexed_once(self):
        lease = self.file('lease.txt', 'The monthly rent is 24500 rupees. The notice period is 60 days.')
        self.assertTrue(self.attach(self.a, lease)['searchable']); self.assertTrue(self.attach(self.b, lease)['searchable'])
        self.assertEqual(self.con.execute('SELECT count(*) FROM workspace_documents').fetchone()[0], 1)
        for project in (self.a, self.b):
            self.assertIn('24500', self.space.evidence(project, 'What is the monthly rent?')['text'])
            self.assertEqual(len(self.knowledge.search('monthly rent', project)), 1)
            self.assertEqual(len(self.knowledge.documents(project)['documents']), 1)
        self.space.detach(self.a, str(Path(lease).resolve()))
        self.assertEqual(self.space.evidence(self.a, 'What is the monthly rent?'), {}); self.assertEqual(self.knowledge.search('monthly rent', self.a), [])
        self.assertIn('24500', self.space.evidence(self.b, 'What is the monthly rent?')['text'])
        self.assertTrue(Path(lease).is_file())

    def test_nothing_leaks_between_projects_or_into_other_chats(self):
        self.attach(self.a, self.file('lease.txt', 'The monthly rent is 24500 rupees.'))
        for project in (self.b, ''):
            self.assertEqual(self.space.evidence(project, 'What does my saved file say about the monthly rent?'), {})
            self.assertEqual(self.knowledge.search('monthly rent', project), []); self.assertEqual(self.space.document_ids(project), [])
        self.index(self.file('diary.txt', 'The bicycle code is 4711.'))
        self.assertEqual(self.space.evidence(self.a, 'What is the bicycle code?'), {})
        self.assertEqual(self.space.evidence('', 'What is the bicycle code?'), {}, 'only when the user points at saved files')
        self.assertIn('4711', self.space.evidence('', 'What is the bicycle code in my saved files?')['text'])

    def test_a_question_that_is_not_about_the_files_gets_nothing(self):
        self.attach(self.a, self.file('lease.txt', 'The monthly rent is 24500 rupees. The house has a garden.'))
        for text in ('hi', 'Thanks!', 'Write a poem about the sea', 'What is the capital of France?', 'How do I boil eggs?'):
            self.assertEqual(self.space.evidence(self.a, text), {}, text)
        self.assertIn('garden', self.space.evidence(self.a, 'Summarise the project files')['text'])
        self.assertIn('garden', self.space.evidence(self.a, 'Give me the main points of my documents')['text'])

    def test_a_file_that_cannot_be_read_is_linked_and_says_why(self):
        picture = self.root / 'plan.png'; picture.write_bytes(b'x'); empty = self.file('empty.txt', ' ')
        self.assertFalse(self.attach(self.a, str(picture))['searchable'])
        self.assertIn('No selectable text', self.attach(self.a, empty)['reason'])
        self.assertEqual([item['name'] for item in self.space.files(self.a)], ['plan.png', 'empty.txt'])
        with self.assertRaises(ValueError): self.attach(self.a, str(self.root / 'nothing.pdf'))
        with self.assertRaises(ValueError): self.attach('unknown', empty)

    def test_a_long_file_is_put_together_without_repeats(self):
        text = '\n\n'.join(f'{n}. Topic {n}\n\n' + f'Sentence about matter {n} number {n}. ' * 60 for n in range(1, 9))
        document = self.index(self.file('long.md', text))
        self.assertEqual(self.space._text(document)[1].split(), text.split())


class Brief(Base):
    def chat(self, ident, title, project, summary=''):
        self.con.execute('INSERT INTO chats VALUES(?,?,?,?)', (ident, title, 1, time.time())); self.recall.assign(ident, project)
        if summary: self.con.execute('INSERT INTO history_episodes VALUES(?,?,1,2,?,"[]",0,0,"")', (ident + ':1', ident, summary))

    def test_the_brief_has_goal_decisions_open_work_files_and_other_chats(self):
        self.recall.note(self.a, 'Deposit agreed: 73500', '', 'VERIFIED'); self.recall.note(self.a, 'Ask about parking', '', 'REQUESTED')
        self.attach(self.a, self.file('lease.txt', 'Rent 24500.'))
        self.chat('c1', 'Rent talk', self.a, 'The user compared two flats.'); self.chat('c2', 'Moving', self.a); self.chat('c3', 'Tax form', self.b, 'Secret tax matter.')
        brief = self.space.brief(self.a, 'c2')
        for part in ('Lease', 'flat only', 'Open work:\n- Ask about parking', 'Deposit agreed', 'lease.txt', 'Rent talk: The user compared two flats.'):
            self.assertIn(part, brief)
        self.assertNotIn('Moving', brief); self.assertNotIn('tax', brief.casefold())
        self.assertNotIn('Rent talk', self.space.brief(self.a, 'c2', summaries=False))
        self.recall.exclude('c1'); self.assertNotIn('two flats', self.space.brief(self.a, 'c2'))


class DeleteAndRestore(Brief):
    def test_everything_comes_back_and_files_stay(self):
        lease = self.file('lease.txt', 'The monthly rent is 24500 rupees.'); self.attach(self.a, lease)
        self.recall.note(self.a, 'Ask about parking', '', 'REQUESTED'); self.chat('c1', 'Rent talk', self.a)
        self.knowledge.memory('save', {'kind': 'project', 'projectId': self.a, 'title': '', 'content': 'The landlord is Asha.'})
        before = self.space.brief(self.a); gone = memory_action(self.recall, 'projectDelete', {'id': self.a})
        self.assertEqual((gone['deleted'], gone['chatsKept']), (True, 1)); self.assertTrue(Path(lease).is_file())
        self.assertNotIn(self.a, [p['id'] for p in self.recall.projects()]); self.assertEqual(self.knowledge.search('monthly rent', ''), [])
        self.assertEqual(self.con.execute('SELECT count(*) FROM studio_memories').fetchone()[0], 0)
        self.assertEqual(self.con.execute('SELECT count(*) FROM chats').fetchone()[0], 1)
        memory_action(self.recall, 'projectRestore', {'id': self.a})
        self.assertEqual(self.space.brief(self.a), before); self.assertIn('24500', self.space.evidence(self.a, 'What is the monthly rent?')['text'])
        self.assertEqual(self.con.execute('SELECT count(*) FROM studio_memories').fetchone()[0], 1)
        with self.assertRaises(ValueError): self.space.restore(self.a)

    def test_a_chat_that_moved_on_stays_where_it_is(self):
        self.chat('c1', 'Rent talk', self.a); self.space.delete(self.a); self.recall.assign('c1', self.b); self.space.restore(self.a)
        self.assertEqual(self.recall.project_context('c1')['id'], self.b)

    def test_after_thirty_days_it_is_gone_but_shared_files_stay_searchable(self):
        own, shared = self.file('own.txt', 'The garage code is 8812.'), self.file('shared.txt', 'The monthly rent is 24500 rupees.')
        self.attach(self.a, own); self.attach(self.a, shared); self.attach(self.b, shared); self.space.delete(self.a)
        self.assertEqual(self.space.purge(), 0); self.assertEqual(self.space.trash()[0]['name'], 'Lease')
        self.assertEqual(self.space.purge(time.time() + 31 * 86400), 1); self.assertEqual(self.space.trash(), [])
        self.assertIn('24500', self.space.evidence(self.b, 'What is the monthly rent?')['text'])
        self.assertEqual(self.con.execute('SELECT count(*) FROM workspace_documents').fetchone()[0], 1)
        self.assertTrue(Path(own).is_file())


class Research(Base):
    def test_a_search_can_be_kept_in_another_project(self):
        source = {'id': 'K1', 'url': 'https://example.org/a', 'title': 'Ferry times', 'excerpt': 'The ferry leaves at 07:40 from pier four.', 'fetchStatus': 'FETCHED', 'contentFingerprint': 'f1'}
        self.knowledge.save_run({'id': 'run1', 'projectId': '', 'chatId': 'c', 'query': 'ferry times', 'state': 'COMPLETED', 'created': time.time(), 'sources': [source]})
        self.assertEqual(self.knowledge.save_to_project('run1', self.a)['sources'], 1)
        self.assertIn('07:40', self.space.evidence(self.a, 'When does the ferry leave from pier four?')['text'])
        self.assertEqual(self.space.evidence(self.b, 'When does the ferry leave from pier four?'), {}); self.assertEqual(self.knowledge.search('ferry pier', ''), [])
        row = self.space.details(self.a)['research'][0]; self.assertEqual((row['query'], row['sources'][0]['url']), ('ferry times', 'https://example.org/a'))



class InTheChat(Base):
    def worker(self, prompt, project, window=16384, **fields):
        from app import ChatWorker
        from intelligence import analyze_request
        from test_answer_checks_20261203 import ScriptedEngine
        engine = ScriptedEngine(['The rent is 24500 rupees.']); engine.expected_chat_context = lambda: window
        analysis = analyze_request(prompt); analysis.update(max_retries=0, project_files=project, **fields)
        worker = ChatWorker('local', [{'role': 'system', 'content': 'S'}, {'role': 'user', 'content': prompt}], engine, analysis)
        worker.text = prompt; worker.recall = self.recall; worker.workspace = self.ws; worker.chat_id = 'c1'
        seen = []; worker.metrics.connect(seen.append); worker.run()
        return engine.requests[0][0], analysis, seen

    def test_matching_passages_go_with_the_question(self):
        self.attach(self.a, self.file('lease.txt', 'The monthly rent is 24500 rupees.'))
        sent, analysis, seen = self.worker('What is the monthly rent?', self.a)
        self.assertIn('24500', sent[-1]['content']); self.assertTrue(sent[-1]['content'].endswith('What is the monthly rent?')); self.assertEqual(sent[0]['content'], 'S')
        self.assertEqual(analysis['project_files_read'], ['lease.txt']); self.assertTrue(any(item.get('document_coverage') for item in seen))
        for project, window in ((self.b, 16384), ('', 16384), (None, 16384), (self.a, 1500)):
            self.assertNotIn('24500', self.worker('What is the monthly rent?', project, window)[0][-1]['content'], (project, window))

    def test_the_search_tool_reads_only_what_the_chat_may_read(self):
        self.attach(self.a, self.file('lease.txt', 'The monthly rent is 24500 rupees.')); self.index(self.file('diary.txt', 'The monthly diary.'))
        found = lambda project: [m['filename'] for m in self.ws.search('monthly', documents=self.space.document_ids(project))['matches']]
        self.assertEqual(len(found(self.a)), 1); self.assertEqual(len(found('')), 1); self.assertNotEqual(found(self.a), found('')); self.assertEqual(found(self.b), [])


if __name__ == '__main__':
    unittest.main()
