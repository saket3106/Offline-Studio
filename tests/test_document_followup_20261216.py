"""A question that goes on about the chat's document is answered from the document, with the conversation (2026-12-16)."""
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import app
import document_followup as df

TEXT = '''Branch handbook. The Nagpur branch is managed by Asha Rao. The Pune branch is managed by Vikram Joshi.
Joel Dsouza may spend up to 40,000 rupees a month. Travel claims close on the 5th of every month.
The Nagpur branch opens at 09:30 and the Pune branch opens at 10:00.'''
READ = {'document_total_ms': 900}


def chat(question='Who manages the Nagpur branch?', answer='Asha Rao manages the Nagpur branch.', path='C:/handbook.txt', metrics=READ):
    return [('user', question, path, {}), ('assistant', answer, '', metrics)]


class Decision(unittest.TestCase):
    def ask(self, text, rows=None): return df.about_document(text, rows or chat(), TEXT)[0]

    def test_follow_ups(self):
        for text in ('And Pune?', 'How much may Joel spend?', 'When does it open?', 'What about the Pune branch?', 'Who does the other job, and by when?',
                     'When do travel claims close?', 'Which page?', 'Since when?', 'और पुणे?'):
            with self.subTest(text): self.assertTrue(self.ask(text))

    def test_everything_else_stays_in_the_chat(self):
        for text in ('Thanks!', 'What time is it?', 'And what is the capital of France?', 'Make it shorter.', 'Write a poem about the sea.',
                     'Translate that into Hindi.', 'How do I boil eggs?', 'Set a reminder for tomorrow', '', 'Fix this:\n```python\nprint(1)\n```'):
            with self.subTest(text): self.assertFalse(self.ask(text))

    def test_a_pronoun_after_other_talk_is_not_about_the_document(self):
        rows = chat() + [('user', 'Tell me about Saturn.', '', {}), ('assistant', 'Saturn has rings.', '', {})]
        self.assertFalse(self.ask('Is it bigger than Earth?', rows))
        self.assertTrue(self.ask('And how much may Joel spend?', rows))

    def test_the_search_carries_what_the_question_continues(self):
        queries = df.search_queries('And Pune?', chat())
        self.assertTrue(any('manages the Nagpur branch' in q and 'Pune' in q for q in queries))
        self.assertEqual(df.search_queries('How much may Joel spend every month?', chat()), ['How much may Joel spend every month?'])


class ActiveDocument(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.doc, self.picture = Path(folder.name) / 'a.txt', Path(folder.name) / 'b.png'
        self.doc.write_text(TEXT, encoding='utf-8'); self.picture.write_bytes(b'x')
        self.find = lambda rows: df.active_documents(rows, lambda v: [v] if v else [], lambda p: str(p).endswith('.txt'))

    def test_the_last_document_is_the_subject_until_something_else_is(self):
        rows = chat(path=str(self.doc))
        self.assertEqual(self.find(rows), [str(self.doc)])
        self.assertEqual(self.find(rows + [('user', 'What is this?', str(self.picture), {}), ('assistant', 'A picture.', '', {})]), [])
        self.assertEqual(self.find(rows + [('user', 'x', '', {}), ('assistant', 'y', '', {})] * 8), [])
        self.assertEqual(self.find([]), [])

    def test_a_deleted_file_is_not_used(self):
        self.doc.unlink(); self.assertEqual(self.find(chat(path=str(self.doc))), [])


class History(unittest.TestCase):
    def test_it_is_bounded_and_starts_with_the_user(self):
        rows = [row for n in range(30) for row in (('user', f'Question {n}?', '', {}), ('assistant', 'Long answer. ' * 400, '', {}))]
        kept = df.history_messages(rows, 2000, lambda text: len(text) // 4)
        self.assertEqual(kept[0]['role'], 'user'); self.assertEqual(kept[-1]['role'], 'assistant')
        self.assertLessEqual(sum(len(m['content']) // 4 for m in kept), 2000)


class Worker(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'handbook.txt'; self.path.write_text(TEXT, encoding='utf-8'); self.requests = []

    def run_worker(self, text, **attributes):
        def complete(messages, **kwargs): self.requests.append(messages); return 'Vikram Joshi manages the Pune branch.'
        engine = SimpleNamespace(chat_completion=complete, ensure_chat=lambda *a, **k: 'local', expected_chat_context=lambda: 16384,
                                 runtime=SimpleNamespace(last_generation_diagnostics={'generated_token_count': 20}))
        worker = app.DocumentWorker('local', text, str(self.path), '', engine)
        for name, value in attributes.items(): setattr(worker, name, value)
        done, failed = [], []; worker.done.connect(done.append); worker.failed.connect(failed.append); worker.run()
        self.assertEqual(failed, []); return done

    def test_the_model_gets_the_document_and_the_conversation(self):
        self.run_worker('And Pune?', followup=True, history=chat())
        sent = self.requests[0]
        self.assertEqual([m['role'] for m in sent], ['system', 'user', 'assistant', 'user'])
        self.assertIn('Vikram Joshi', sent[0]['content']); self.assertEqual(sent[1]['content'], 'Who manages the Nagpur branch?')
        self.assertTrue(sent[-1]['content'].startswith('And Pune?'))

    def test_a_follow_up_never_edits_the_file(self):
        before = self.path.read_bytes()
        self.run_worker('Replace Pune with Surat?', followup=True, history=chat())
        self.assertEqual(self.path.read_bytes(), before); self.assertEqual(len(list(self.path.parent.iterdir())), 1)

    def test_the_first_question_is_unchanged(self):
        self.run_worker('Who manages the Pune branch?')
        self.assertEqual([m['role'] for m in self.requests[0]], ['system', 'user'])


class AppRouting(unittest.TestCase):
    def window(self, rows, voice=False):
        window = SimpleNamespace(store=SimpleNamespace(messages=lambda chat: rows + [('user', 'now', '', {})]), current='c', busy=True, stopping=False,
                                 voice_mode_active=voice, answer=MagicMock(), document=MagicMock(), document_turn_worker=None)
        return window

    def test_a_chat_without_a_document_goes_straight_on(self):
        window = self.window([('user', 'hi', '', {})]); app.App._answer_or_document(window, 'And you?')
        window.answer.assert_called_once_with('And you?')

    def test_the_result_is_dropped_when_the_chat_changed_or_was_stopped(self):
        for change in ({'current': 'other'}, {'busy': False}, {'stopping': True}):
            window = self.window([]); worker = window.document_turn_worker = object(); window.set_busy = MagicMock(); vars(window).update(change)
            app.App._document_turn_done(window, worker, 'c', 'And Pune?', ['a.txt'], True)
            window.document.assert_not_called(); window.answer.assert_not_called()
            # Stopped while deciding: the window must be ready again, nothing else would reset it.
            self.assertEqual(window.set_busy.called, 'stopping' in change)

    def test_yes_reads_the_document_and_no_answers_from_the_chat(self):
        window = self.window([]); worker = window.document_turn_worker = object()
        app.App._document_turn_done(window, worker, 'c', 'And Pune?', ['a.txt', 'b.txt'], True)
        window.document.assert_called_once_with('And Pune?', 'a.txt', 'b.txt', followup=True)
        window = self.window([]); worker = window.document_turn_worker = object()
        app.App._document_turn_done(window, worker, 'c', 'Thanks', ['a.txt'], False); window.answer.assert_called_once_with('Thanks')


if __name__ == '__main__': unittest.main()
