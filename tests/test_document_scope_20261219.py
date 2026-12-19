"""A question about a file stays with the file when the file has no answer, and the answer says where it comes from."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import app
import document_followup as df
import intelligence_host as host

ROWS = [('user', 'When does it open?', 'C:/a.txt', {}), ('assistant', 'At nine.', '', {'document_total_ms': 5})]


class Parsing(unittest.TestCase):
    def test_only_clean_decisions_count(self):
        self.assertIs(df.parse_file_judgement('{"needs":"particular"}'), True)
        for other in ('common', 'person'): self.assertIs(df.parse_file_judgement('{"needs":"%s"}' % other), False)
        for raw in ('', 'file', '[]', '{"needs":"x"}', None): self.assertIsNone(df.parse_file_judgement(raw))
        self.assertEqual(df.parse_scope('{"state":"partly"}'), 'partly')
        for raw in ('', '{"state":"maybe"}', None): self.assertIsNone(df.parse_scope(raw))

    def test_the_decision_sees_the_last_exchange_in_a_bounded_size(self):
        seen = df.judge_context('Who is it?' * 500, ROWS + [('user', 'x' * 9000, '', {}), ('assistant', 'y' * 9000, '', {})])
        self.assertIn('Who is it?', seen); self.assertIn('yyy', seen); self.assertLess(len(seen), 1500)
        self.assertEqual(df.judge_context('Who?', []), 'Message: Who?')


class Waiting(unittest.TestCase):
    def test_a_busy_model_is_waited_for_and_a_stop_ends_the_wait(self):
        lock = threading.Lock(); lock.acquire()
        threading.Timer(.2, lock.release).start()
        self.assertTrue(host._wait_for(lock, threading.Event(), 3)); lock.release()
        lock.acquire(); stop = threading.Event(); stop.set()
        self.assertFalse(host._wait_for(lock, stop, 3)); lock.release()

    def test_the_lock_is_given_back(self):
        engines = SimpleNamespace(resource_lock=threading.Lock(), runtime=None)
        self.assertIsNone(host.judge_about_file(engines, 'q', ROWS, threading.Event()))
        self.assertIsNone(host.document_scope(engines, 'q', 'a', 'f', threading.Event()))
        self.assertFalse(engines.resource_lock.locked())


class Turn(unittest.TestCase):
    def decide(self, text, verdict, rows=ROWS):
        out = []; worker = app.DocumentTurnWorker(text, ['C:/a.txt'], rows, None, MagicMock()); worker.result.connect(out.append)
        with patch.object(app, 'extract_document_cached', return_value=('The shop opens at nine.', {})), \
             patch.object(host, 'judge_about_file', return_value=verdict) as judge: worker.run()
        return out, judge.called

    def test_the_model_decides_when_words_do_not(self):
        self.assertEqual(self.decide('Who is the treasurer?', True), ([True], True))
        self.assertEqual(self.decide('Who wrote Hamlet?', False), ([False], True))

    def test_without_a_decision_the_file_is_kept_right_after_an_answer_from_it(self):
        self.assertEqual(self.decide('Who is the treasurer?', None)[0], [True])
        other = ROWS + [('user', 'Hello', '', {}), ('assistant', 'Hello.', '', {})]
        self.assertEqual(self.decide('Who is the treasurer?', None, other)[0], [False])

    def test_a_pronoun_after_other_talk_belongs_to_that_talk(self):
        other = ROWS + [('user', 'Who was Curie?', '', {}), ('assistant', 'A physicist.', '', {})]
        self.assertEqual(self.decide('When did she die?', True, other), ([False], False))

    def test_a_request_for_the_web_is_never_taken_by_the_file(self):
        self.assertEqual(self.decide('Search the web: who is the treasurer?', True), ([False], False))


class Searches(unittest.TestCase):
    """A file too long to read whole is also searched with words in its own language."""
    LONG = 'यह समिति की पुस्तिका है और नियम यहाँ दिए गए हैं। ' * 400

    def test_the_language_of_a_file(self):
        self.assertEqual(df.written_in(self.LONG), 'Hindi')
        self.assertEqual(df.written_in('समितीने नियम कायम ठेवला आहे आणि तो येथे दिला आहे. ' * 50), 'Marathi')
        self.assertEqual(df.written_in('The committee kept the rule and it is listed here. ' * 50), 'English')
        for unknown in ('Der Vertrag und die Miete sind fest. ' * 50, '', '12 34 56 ' * 50): self.assertEqual(df.written_in(unknown), '')

    def test_only_usable_searches_are_kept(self):
        self.assertEqual(df.parse_file_searches('{"language":"Hindi","message":"a  b","searches":["c","a b","",5]}'), ['a b', 'c'])
        for raw in ('', '[]', None, '{"searches":3}'): self.assertEqual(df.parse_file_searches(raw), [])

    def test_each_language_is_asked_once_and_the_lock_is_given_back(self):
        engines = SimpleNamespace(resource_lock=threading.Lock())
        files = [('a', self.LONG), ('b', self.LONG), ('c', 'The rule is in the book and it is kept. ' * 400)]
        with patch.object(host, 'ask_resident', side_effect=[['x', 'y'], ['y', 'z']]) as ask:
            self.assertEqual(host.file_searches(engines, 'q', files, '', threading.Event()), ['x', 'y', 'z'])
        self.assertEqual(ask.call_count, 2); self.assertFalse(engines.resource_lock.locked())

    def worker(self, text='What is the fee?'):
        return app.DocumentWorker('m', text, 'C:/a.pdf', '', MagicMock())

    def test_the_model_is_asked_only_for_a_long_file_and_a_question_to_look_up(self):
        long, short = [('a.pdf', self.LONG, {})], [('a.pdf', 'short', {})]
        with patch.object(host, 'file_searches', return_value=['x']) as found:
            self.assertEqual(self.worker()._file_searches(short, 5000, []), [])
            self.assertEqual(self.worker('Summarize this document')._file_searches(long, 5000, []), [])
            found.assert_not_called()
            self.assertEqual(self.worker()._file_searches(long, 5000, [('user', 'Before?', '', {})]), ['x'])
            self.assertEqual(found.call_args.args[3], 'Before?')
        with patch.object(host, 'file_searches', side_effect=RuntimeError): self.assertEqual(self.worker()._file_searches(long, 5000, []), [])


class OtherLanguages(unittest.TestCase):
    """The figure check reads digits of every script and finds the page of an answer in another language than the file."""
    ONE, TWO = 'The garden has 3475 mango trees. ', 'The gate cost 2701 rupees and opens at 10. '
    META = {'page_map': [{'page': 1, 'start': 0, 'end': len(ONE)}, {'page': 2, 'start': len(ONE), 'end': len(ONE + TWO)}]}

    def check(self, answer):
        from document_check import check_answer
        return check_answer(answer, [('a.pdf', self.ONE + self.TWO, self.META)], 'q')

    def test_digits_of_another_script_are_the_same_figure(self):
        found = self.check('बागेत ३४७५ आंब्याची झाडे आहेत.')
        self.assertEqual((found['missing'], found['pages']), ([], {'a.pdf': [1]}))
        self.assertEqual(self.check('बागेत ३४७६ झाडे आहेत.')['missing'], ['3476'])

    def test_a_short_figure_does_not_name_a_page(self):
        self.assertEqual(self.check('द्वार 10 बजे खुलता है।')['pages'], {})


if __name__ == '__main__': unittest.main()
