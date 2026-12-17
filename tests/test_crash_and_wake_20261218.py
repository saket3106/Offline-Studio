"""Lost model, page and graphics chip; sleep and wake (2026-12-18). The same cases are run with real processes by
benchmarks/release_check.py; here the rules are checked without them."""
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import app
import integrated_runtime
import resource_manager
from intelligence import analyze_request
import window_graphics as wg
from PySide6.QtCore import QCoreApplication
from PySide6.QtWebEngineCore import QWebEnginePage

qt = QCoreApplication.instance() or QCoreApplication([])
Ended = QWebEnginePage.RenderProcessTerminationStatus


def engine(code=None, answers=True):
    e = integrated_runtime.EngineManager.__new__(integrated_runtime.EngineManager)
    e.lock = e.resource_lock = threading.RLock(); e._active_inference_count = 0; e.loaded_model = 'm'; e.chat_load_state = 'ready'
    process = Mock(); process.poll.return_value = code
    e.runtime = SimpleNamespace(process=process, model_path='m.gguf', stop=Mock(), answers_one_word=lambda: answers, last_stream_at=0)
    e._unload_chat = Mock()
    return e


class LostEngineTests(unittest.TestCase):
    def test_it_starts_again_but_not_for_ever(self):
        e = engine(code=3221225477)
        for _ in range(3):
            e._note_engine_loss()
        with self.assertRaisesRegex(RuntimeError, '4 times in ten minutes'):
            e._note_engine_loss()
        e._engine_losses = [time.monotonic() - 700] * 4; e.runtime.process.poll.return_value = None
        e._note_engine_loss()  # later it may start again

    def test_an_ordinary_load_is_no_loss(self):
        e = engine(code=None); e._note_engine_loss(); e.runtime.stop.assert_not_called(); self.assertEqual(e._engine_losses, [])


class WakeTests(unittest.TestCase):
    def test_an_engine_that_answers_stays(self):
        e = engine(); self.assertEqual(e.after_wake(), 'fine'); e._unload_chat.assert_not_called()

    def test_an_engine_that_lost_its_card_is_replaced(self):
        e = engine(answers=False); self.assertEqual(e.after_wake(), 'restarted'); e._unload_chat.assert_called_once()

    def test_a_running_answer_that_goes_on_is_left_alone(self):
        e = engine(); e._active_inference_count = 1; e.runtime.last_stream_at = time.monotonic() + 60
        self.assertEqual(e.after_wake(), 'fine'); e.runtime.stop.assert_not_called()

    def test_a_running_answer_that_hangs_is_ended(self):
        e = engine(); e._active_inference_count = 1
        self.assertEqual(e.after_wake(wait_s=.2), 'restarted'); e.runtime.stop.assert_called_once()

    def test_both_wake_messages_count_once(self):
        calls = []
        power = app.PowerFilter(lambda: calls.append('sleep'), lambda: calls.append('wake'))
        for code in (0x0004, 0x0004, 0x0012, 0x0007, 0x000A):
            power.handles(0x0218, code)
        power.handles(0x0010, 0x0004)
        self.assertEqual(calls, ['sleep', 'wake', 'wake'])
        window = SimpleNamespace(backend=SimpleNamespace(engines=SimpleNamespace(after_wake=Mock(return_value='fine'))))
        with patch.object(app, '_woke', [-1e9]), patch.object(app, 'stop_warm_whisper'):
            first = app.after_wake(window, delay_s=0); self.assertIsNone(app.after_wake(window, delay_s=0)); first.join(5)
        window.backend.engines.after_wake.assert_called_once()

    def test_the_missing_time_is_noticed_without_a_message(self):
        now = iter([0, 5, 400, 405, 410]); woke = []
        watch = resource_manager.PressureWatch(dict, None, lambda: False, clock=lambda: next(now)); watch.EVERY_S = 0; watch.on_gap = lambda: woke.append(1)
        looks = []
        watch.look = lambda: (looks.append(1), len(looks) == 3 and watch.stop())
        watch._run(); self.assertEqual(woke, [1])


class LostPageTests(unittest.TestCase):
    def window(self):
        w = SimpleNamespace(_page_losses=[], _leaving=False, _allow_close=False, view=SimpleNamespace(reload=Mock()),
                            PAGE_LOSS_LIMIT=3, PAGE_LOSS_WINDOW_S=300)
        w._leaving_now = lambda: app.DesktopWindow._leaving_now(w); return w

    def test_the_page_is_loaded_again_three_times_then_the_user_is_told(self):
        w = self.window()
        with patch.object(app.QTimer, 'singleShot', lambda ms, f: f()), patch.object(app.QMessageBox, 'warning') as told:
            for _ in range(3): app.DesktopWindow._page_lost(w, Ended.CrashedTerminationStatus, 1)
            self.assertEqual(w.view.reload.call_count, 3); told.assert_not_called()
            app.DesktopWindow._page_lost(w, Ended.CrashedTerminationStatus, 1)
            self.assertEqual(w.view.reload.call_count, 3); told.assert_called_once(); self.assertTrue(w._draft_close_done)

    def test_closing_is_no_loss(self):
        w = self.window(); w._leaving = True; app.DesktopWindow._page_lost(w, Ended.CrashedTerminationStatus, 1); self.assertEqual(w._page_losses, [])


class LostGraphicsTests(unittest.TestCase):
    def test_the_new_copy_is_started_before_qt_can_crash(self):
        """2026-12-17: the access violation came in the call that printed the message, so a timer would never have run."""
        order = []; taken = []
        with patch.dict(wg._state, recovering=False), patch.object(wg, 'start_again', lambda: order.append('started')), \
                patch('PySide6.QtCore.qInstallMessageHandler', lambda f: taken.append(f)):
            messages = wg.watch(lambda: order.append('closing'))
            with patch('sys.stderr', None):
                messages(None, None, 'Graphics device lost: Device loss detected in ResizeBuffers()')
                self.assertEqual(order, ['started'])
                messages(None, None, 'Device loss detected in Present()')
            qt.processEvents()
        self.assertEqual(order, ['started', 'closing'])


class CutOffAnswerTests(unittest.TestCase):
    """The model process ended in the middle of an answer: the half text used to be stored as a finished answer."""
    def ask(self, pieces):
        calls = []
        class Engine:
            cfg = {}
            runtime = SimpleNamespace(last_generation_diagnostics={})
            def ensure_chat(self, *a, **k): return 'local'
            def chat_completion(self, messages, **kwargs):
                calls.append(messages); text, error = pieces[min(len(calls), len(pieces)) - 1]
                self.runtime.last_generation_diagnostics = {'generated_token_count': 30, 'finish_reason': 'error' if error else 'stop', **({'stream_error': error} if error else {})}
                return text
        worker = app.ChatWorker('local', [{'role': 'system', 'content': 'Answer directly.'}, {'role': 'user', 'content': 'How does a lighthouse work?'}], Engine(),
                                {**analyze_request('How does a lighthouse work?'), 'reasoning_effort': 'low', 'selective_review': False})
        done, failed = [], []
        worker.done.connect(done.append); worker.failed.connect(failed.append); worker.run()
        self.assertFalse(failed); return done[-1], calls, worker.analysis

    def test_it_goes_on_once_from_the_last_words(self):
        text, calls, analysis = self.ask([('A lamp turns behind a lens and', 'ConnectionResetError'), ('its beam sweeps over the sea.', '')])
        self.assertEqual(len(calls), 2); self.assertIn('A lamp turns behind a lens and', calls[1][-1]['content'])
        self.assertIn('A lamp turns behind a lens and', str(text)); self.assertIn('sweeps over the sea.', str(text))
        self.assertFalse(analysis.get('response_incomplete'))

    def test_a_second_loss_is_marked_and_the_text_is_kept(self):
        text, calls, analysis = self.ask([('A lamp turns behind a lens and', 'ConnectionResetError'), ('its beam sweeps', 'ConnectionResetError')])
        self.assertEqual(len(calls), 2); self.assertTrue(analysis.get('response_incomplete'))
        self.assertIn('A lamp turns', str(text)); self.assertIn('Response incomplete', str(text))


class LostWhileLoadingTests(unittest.TestCase):
    """One loss while loading put the model on the Vulkan engine until the app was restarted: 3 words a second."""
    def server(self, results, worked=()):
        s = object.__new__(integrated_runtime._LocalLlamaServer); s.routes = []; s.wait_for_stop = lambda: None; s.engine_worked = set(worked)
        def once(*a, route=None, **k):
            s.routes.append(route); outcome = results.pop(0)
            if outcome != 'ok': raise RuntimeError(s.ENGINE_STOPPED)
            return outcome
        s._start_once = once; s._next_engine_route = lambda multimodal: ('vulkan', 'auto'); return s

    def load(self, s):
        gone = threading.Event(); gone.wait = lambda seconds=None: False
        return s.start('model.gguf', 4096, 'auto', lambda text: None, gone)

    KEY = str(Path('model.gguf').resolve())

    def test_an_engine_that_worked_is_tried_again(self):
        s = self.server(['lost', 'ok'], [self.KEY]); self.load(s)
        self.assertEqual(s.routes, [None, None]); self.assertEqual(s.engine_routes, {})

    def test_a_pc_that_cannot_do_it_still_falls_back_at_once(self):
        s = self.server(['lost', 'ok', 'ok']); self.load(s); self.load(s)
        self.assertEqual(s.routes, [None, ('vulkan', 'auto'), ('vulkan', 'auto')])

    def test_the_slow_engine_is_left_after_ten_minutes(self):
        s = self.server(['lost', 'lost', 'ok', 'ok', 'ok'], [self.KEY]); self.load(s); self.load(s)
        self.assertEqual(s.routes[-1], ('vulkan', 'auto')); s.engine_route_since[self.KEY] -= 601; self.load(s)
        self.assertIsNone(s.routes[-1]); self.assertEqual(s.engine_routes, {})


if __name__ == '__main__':
    unittest.main()
