"""Spoken replies that failed without a word, and model questions asked on the window's thread (2026-12-18)."""
import json
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PySide6.QtCore import QProcess
from PySide6.QtWidgets import QApplication

import app
import voice_runtime
from assistant_host import AssistantHost

qt = QApplication.instance() or QApplication([])
B = app.DesktopBridge


def pump(until, limit=10):
    end = time.monotonic() + limit
    while not until() and time.monotonic() < end:
        qt.processEvents(); time.sleep(.005)
    return until()


class HandOverTests(unittest.TestCase):
    """21 failed calls in 3 s on 2026-12-17: a new reply was refused while the last memory hand-over was still ending."""

    def bridge(self, prepare):
        b = SimpleNamespace(speech=Mock(), speech_pending=None, speech_prepare_thread=None, speechPrepared=Mock(), event=Mock(),
                            workspace_jobs={}, backend=SimpleNamespace(busy=False, engines=SimpleNamespace(prepare_speech=prepare), store=Mock()))
        b.speech.snapshot.side_effect = lambda: {}
        b._speech_snapshot = lambda: B._speech_snapshot(b)
        b._cancel_pending_speech = lambda: B._cancel_pending_speech(b)
        return b

    def test_a_second_reply_waits_for_the_first_hand_over(self):
        running, most, order, go = [], [], [], threading.Event()

        def prepare(cancel):
            running.append(1); most.append(len(running)); go.wait(5); time.sleep(.05); running.pop(); order.append(cancel.is_set())
        b = self.bridge(prepare)
        with patch.object(app, 'physical_memory_status', return_value={'available': 1024**3}), \
                patch.object(app, 'workspace_task_running', return_value=False):
            B._start_speech_request(b, 'one', 'First.')
            first = b.speech_pending['id']
            B._start_speech_request(b, 'two', 'Second.')  # was: ValueError "The previous voice handoff is stopping"
            go.set(); b.speech_prepare_thread.join(10)
        self.assertEqual(most, [1, 1])  # one at a time
        self.assertEqual(order, [True, False])
        B._speech_prepared(b, first, '')  # the cancelled one says nothing
        b.speech.speak.assert_not_called()
        B._speech_prepared(b, b.speech_pending['id'], '')
        b.speech.speak.assert_called_once_with('two', 'Second.', preview=False)

    def test_a_refused_hand_over_is_reported(self):
        b = self.bridge(lambda cancel: None)
        b.speech_pending = {'id': 'x', 'messageId': '1', 'text': 't', 'preview': False, 'cancel': threading.Event(), 'started': 0}
        B._speech_prepared(b, 'x', 'Not enough memory')
        b.speech._fail.assert_called_once_with('Not enough memory')


class LostWorkerTests(unittest.TestCase):
    def controller(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        c = voice_runtime.make_controller(None, folder.name, {'speech_engine': 'kokoro'}, lambda cfg: None, cache_dir=folder.name)
        c.provider = 'kokoro'; self.started = []

        def start():
            if c.process is None:
                c.process = Mock(); c.process.state.return_value = QProcess.ProcessState.Running
                c.process.write.return_value = 1; self.started.append(c.process)
        c._start_worker = start
        c.token = 't'; c.chunks = ['one', 'two', 'three']; c.metrics = {'chunks_cached': 0}
        c._request_next()
        return c

    def test_the_missing_sentences_go_to_a_new_worker_once(self):
        c = self.controller(); first = c.process
        self.assertEqual(sorted(c.requests), [0, 1])
        c._process_exit(first, 1)
        self.assertIsNot(c.process, first)
        self.assertEqual([json.loads(w.args[0])['text'] for w in c.process.write.call_args_list], ['one', 'two'])
        self.assertNotEqual(c.state, 'error')
        c.process.readAllStandardError.return_value = b'gone'
        c._process_exit(c.process, 1)
        self.assertEqual(c.state, 'error'); self.assertIn('gone', c.error)
        self.assertEqual(len(self.started), 2)

    def test_a_worker_that_never_answers_is_replaced_then_reported(self):
        c = self.controller()
        self.assertTrue(c.answer_clock.isActive())
        c._no_answer(); self.assertEqual(len(self.started), 2); self.assertNotEqual(c.state, 'error')
        c._no_answer(); self.assertEqual(c.state, 'error'); self.assertIn('did not answer', c.error)

    def test_stopping_ends_the_clock(self):
        c = self.controller(); c.stop()
        self.assertFalse(c.answer_clock.isActive()); self.assertEqual(c.requests, {})


class WindowThreadTests(unittest.TestCase):
    def bridge(self, engine):
        sent = []
        b = SimpleNamespace(agent=SimpleNamespace(root='C:/work'), backend=SimpleNamespace(engines=engine), sent=sent,
                            event=SimpleNamespace(emit=lambda raw: sent.append(json.loads(raw))))
        return b

    def test_the_model_question_leaves_the_window_free(self):
        seen = []

        def slow(*a, **k):
            seen.append(threading.current_thread()); time.sleep(.6); return '{"route": "agent"}'
        b = self.bridge(SimpleNamespace(runtime=SimpleNamespace(ready=True), chat_completion=slow))
        started = time.monotonic()
        self.assertTrue(json.loads(B.askInBackground(b, 'r1', 'routeMessage', json.dumps(['how do I rename files in python', False])))['ok'])
        self.assertLess(time.monotonic() - started, .2)
        self.assertTrue(pump(lambda: b.sent))
        self.assertIsNot(seen[0], threading.main_thread())
        self.assertEqual(b.sent[0]['id'], 'r1')
        self.assertEqual(json.loads(b.sent[0]['reply'])['route'], 'agent')

    def test_the_status_after_an_answer_leaves_the_window_free(self):
        # 2026-12-18: getAgentStatus waited 10-180 ms on the window's thread for the knowledge lock.
        seen, b = [], self.bridge(None)

        def status():
            seen.append(threading.current_thread()); time.sleep(.4); return {'available': True}
        b.agent = SimpleNamespace(status=status)
        started = time.monotonic()
        self.assertTrue(json.loads(B.askInBackground(b, 's1', 'getAgentStatus', '[]'))['ok'])
        self.assertLess(time.monotonic() - started, .2)
        self.assertTrue(pump(lambda: b.sent))
        self.assertIsNot(seen[0], threading.main_thread())
        self.assertEqual(json.loads(b.sent[0]['reply']), {'available': True})

    def test_only_the_two_known_questions_are_taken(self):
        self.assertFalse(json.loads(B.askInBackground(self.bridge(None), 'r', 'deleteChat', '["1"]'))['ok'])

    def test_a_question_to_a_busy_model_is_given_up(self):
        host = AssistantHost.__new__(AssistantHost)

        def waits(*a, cancel_event=None, **k):
            if not cancel_event.wait(5): self.fail('never given up')
            raise RuntimeError('Cancelled')
        host.engine_getter = lambda: SimpleNamespace(runtime=SimpleNamespace(ready=True), chat_completion=waits)
        with patch('assistant_host.CLASSIFY_LIMIT_S', .1), self.assertRaises(RuntimeError):
            host._model_classify('open the thing')


class WindowInFrontTests(unittest.TestCase):
    """Live Voice read the window in front on the window's own thread: 0.35-1 s without drawing (2026-12-17)."""
    def say(self, found, allowed=True):
        import threading as th
        reads, back, chat = [], [], []
        agent = Mock(); agent.control.desktop.allowed.return_value = allowed
        agent.desktop_steps.side_effect = lambda text: (reads.append(th.current_thread() is th.main_thread()), found)[1]
        agent.look_before_guessing.return_value = agent.contextual_media.return_value = agent.contextual_radio.return_value = None
        agent.start.return_value = {'id': 'r1'}; agent.desktop_request.return_value = False; agent.runs = {}
        host = Mock(); host.pending_voice_card.return_value = None; host.plan.return_value = None; host.needs_model = None
        me = SimpleNamespace(current='c', voice_profiles={}, live_voice_session=SimpleNamespace(matches=lambda *a, **k: True, early=None),
                             frontend_bridge=SimpleNamespace(_assistant_host=lambda: host, _assistant_agent=lambda: agent, assistantMainCall=SimpleNamespace(emit=back.append)))
        with patch.object(app.App, '_voice_assistant_follow'), patch.object(app.App, '_voice_to_chat', lambda *a: chat.append(a[4])):
            handled = app.App._voice_assistant(me, 't', 'c', 's', 'the sentence in question')
            for t in th.enumerate():
                if t.name == 'voice-look': t.join(5)
            for job in back: job()
        return handled, reads, agent, chat

    def test_it_is_read_on_another_thread_and_then_carried_out(self):
        steps = [{'tool': 'click_control', 'args': {'name': 'Save'}}]
        handled, reads, agent, chat = self.say(steps)
        self.assertTrue(handled); self.assertEqual(reads, [False]); self.assertEqual(chat, [])
        self.assertEqual(agent.start.call_args.kwargs['planned'][0], steps)

    def test_what_is_no_command_still_reaches_the_chat_once(self):
        handled, reads, agent, chat = self.say(None)
        self.assertTrue(handled); self.assertNotIn(True, reads); self.assertEqual(chat, ['the sentence in question']); agent.start.assert_not_called()

    def test_switched_off_nothing_changes(self):
        handled, reads, agent, chat = self.say(None, allowed=False)
        self.assertFalse(handled); self.assertNotIn(False, reads)


class SleepIsNoFreezeTests(unittest.TestCase):
    def test_nine_hours_of_sleep_are_not_reported(self):
        import thread_diagnostics as td
        d = td.RunDiagnostics.__new__(td.RunDiagnostics); now = [100.0]; looks = [0]
        d.last_beat, d.waiting, d.gpu, d.helpers_running, d.main_ident, d.source_root = 99.9, 0, {}, False, 0, ''
        d._sample = d._sample_gpu = lambda *a: None; d._record_freeze = Mock()
        def wait(_s):
            looks[0] += 1; now[0] += 32400 if looks[0] == 5 else .1
            if looks[0] in (2, 8): d.last_beat = now[0]
            return looks[0] > 12
        d.stop_event = SimpleNamespace(wait=wait)
        with patch.object(td.time, 'monotonic', lambda: now[0]): d._watchdog_loop()
        d._record_freeze.assert_not_called()


class ResearchHostThread(unittest.TestCase):
    """The status is asked on a worker thread (cd4b841). It made the research host there, and a web request then hung."""
    def test_the_research_host_lives_on_the_windows_thread_whoever_asks_first(self):
        import threading, types
        from PySide6.QtCore import QCoreApplication, QObject, QTimer
        from PySide6.QtWidgets import QApplication
        import intelligence_host
        self.qt = QApplication.instance() or QApplication([])
        class Bridge(QObject): pass
        bridge = Bridge(); backend = types.SimpleNamespace(frontend_bridge=bridge); bridge.backend = backend
        made = []
        threads = [threading.Thread(target=lambda: made.append(intelligence_host.host(backend))) for _ in range(4)]
        for t in threads: t.start()
        for t in threads: t.join(20)
        self.assertEqual(len({id(h) for h in made}), 1)
        self.assertIs(made[0].thread(), bridge.thread())
        # Events sent to it are delivered, as a finished research must be.
        heard = []
        QTimer.singleShot(0, made[0], lambda: heard.append('turn'))
        for _ in range(50):
            QCoreApplication.processEvents()
            if 'turn' in heard: break
        self.assertIn('turn', heard)


if __name__ == '__main__':
    unittest.main()
