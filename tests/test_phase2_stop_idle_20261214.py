"""Phase 2 (2026-12-14): Stop keeps the model loaded, helpers die with the app, and an idle app stays quiet.

Measured on the owner's PC (Qwen3.5 9B, RTX 4060 8 GB, benchmarks/run_benchmarks.py engine):
- Stop mid-answer returned in 50-90 ms and the engine was idle 65-105 ms after the click; mid-prompt (9k tokens)
  ~1 s. The old rule stopped the server on every cancel, so the next message reloaded the model (2.5-10 s).
- With no app engine running, diagnostics still ran nvidia-smi every 30 s and the heartbeat asked Windows for 1 ms
  timer precision.
"""
import os, sys, threading, unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import integrated_runtime
from integrated_runtime import _LocalLlamaServer


class FakeProcess:
    def __init__(self, alive=True): self.alive = alive
    def poll(self): return None if self.alive else 0


def server(busy_answers, alive=True):
    s = _LocalLlamaServer.__new__(_LocalLlamaServer)
    s.process = FakeProcess(alive); s.port = 5555; s.api_key = 'k'
    s.stop = Mock()
    answers = iter(busy_answers)
    s._slot_busy = lambda: next(answers, busy_answers[-1] if busy_answers else None)
    return s


class StopKeepsTheModel(unittest.TestCase):
    def test_engine_that_lets_the_task_go_stays_loaded(self):
        s = server([True, True, False])
        self.assertTrue(s._free_after_cancel())
        s.stop.assert_not_called()

    def test_engine_still_busy_after_the_grace_period_is_stopped(self):
        s = server([True]); s.CANCEL_RELEASE_SECONDS = 0.1
        self.assertFalse(s._free_after_cancel())
        s.stop.assert_called_once_with(graceful=False)

    def test_engine_that_cannot_answer_is_stopped_at_once(self):
        s = server([None])
        self.assertFalse(s._free_after_cancel())
        s.stop.assert_called_once_with(graceful=False)

    def test_dead_engine_is_left_alone(self):
        s = server([False], alive=False)
        self.assertFalse(s._free_after_cancel())
        s.stop.assert_not_called()

    def test_stop_mid_prompt_frees_the_app_at_once_and_asks_the_engine_nothing(self):
        # 2026-12-18: the engine notices a closed connection 0.5-1 s after a Stop mid-prompt, but read the whole prompt
        # (4.6 s for 10k tokens) when it was asked anything meanwhile. The app no longer waits that second.
        import time
        s = server([True, False]); asked = []
        real = s._slot_busy; s._slot_busy = lambda: asked.append(1) or real()
        s.CANCEL_QUIET_SECONDS = 0.2; started = time.monotonic()
        self.assertIsNone(s._release_later())
        self.assertLess(time.monotonic() - started, 0.05); self.assertEqual(asked, [])
        s.settle_after_cancel()  # the next use: quiet first, then the engine has let go and stays loaded
        self.assertGreaterEqual(time.monotonic() - started, 0.2); s.stop.assert_not_called()
        self.assertNotIn('_release_due', s.__dict__)

    def test_an_engine_still_busy_at_its_next_use_is_stopped_once(self):
        s = server([True]); s.CANCEL_QUIET_SECONDS = 0; s.CANCEL_RELEASE_SECONDS = 0.1
        s._release_later(); s.settle_after_cancel(); s.stop.assert_called_once_with(graceful=False)
        s.settle_after_cancel(); s.stop.assert_called_once_with(graceful=False)

    def test_nothing_pending_costs_nothing(self):
        import time
        s = server([True]); started = time.monotonic(); s.settle_after_cancel()
        self.assertLess(time.monotonic() - started, 0.05); s.stop.assert_not_called()

    def test_stop_mid_answer_keeps_the_quick_check_and_the_next_load_and_chat_settle_first(self):
        import inspect
        source = inspect.getsource(_LocalLlamaServer._complete_once)
        self.assertIn('self._free_after_cancel() if heard[0] else self._release_later()', source)
        self.assertIn('self.settle_after_cancel()', inspect.getsource(_LocalLlamaServer.start))
        self.assertIn('settle_after_cancel()', inspect.getsource(integrated_runtime.EngineManager.ensure_chat))

    def test_slot_reader_handles_answers_and_failures(self):
        s = _LocalLlamaServer.__new__(_LocalLlamaServer); s.port = 5555; s.api_key = 'k'
        class Response:
            def __init__(self, body): self.body = body
            def read(self): return self.body
            def __enter__(self): return self
            def __exit__(self, *a): return False
        s._local_opener = SimpleNamespace(open=lambda *a, **k: Response(b'[{"is_processing": false}, {"is_processing": true}]'))
        self.assertTrue(s._slot_busy())
        s._local_opener = SimpleNamespace(open=lambda *a, **k: Response(b'[{"is_processing": false}]'))
        self.assertFalse(s._slot_busy())
        def boom(*a, **k): raise OSError('refused')
        s._local_opener = SimpleNamespace(open=boom)
        self.assertIsNone(s._slot_busy())

    def test_cancel_path_uses_the_release_check_not_an_unconditional_kill(self):
        import inspect
        source = inspect.getsource(_LocalLlamaServer._complete_once)
        self.assertIn('self._free_after_cancel()', source)
        self.assertNotIn('self.stop(graceful=False)', source)
        self.assertIn('events.get(timeout=0.05)', source, 'Stop is noticed within 50 ms, also while the prompt is read')


class HelpersDieWithTheApp(unittest.TestCase):
    def test_picture_engine_is_tied_to_the_app(self):
        import app
        with open(app.__file__, encoding='utf-8') as f:
            run_cli = f.read().split('def _run_cli', 1)[1].split('\n    def ', 1)[0]
        self.assertIn('tie_child_to_app(process)', run_cli)

    def test_voice_process_is_tied_to_the_app(self):
        import inspect, voice_runtime
        self.assertIn('tie_child_to_app(popen)', inspect.getsource(voice_runtime))


class QuietWhileIdle(unittest.TestCase):
    def test_heartbeat_is_a_coarse_timer(self):
        import inspect, thread_diagnostics
        source = inspect.getsource(thread_diagnostics.RunDiagnostics.attach_qt)
        self.assertIn('Qt.CoarseTimer', source); self.assertNotIn('setTimerType(Qt.PreciseTimer)', source)

    def test_gpu_is_polled_only_while_an_engine_runs(self):
        import thread_diagnostics
        d = thread_diagnostics.RunDiagnostics.__new__(thread_diagnostics.RunDiagnostics)
        d.stop_event = threading.Event(); d.waiting = False; d.last_beat = None; d.gpu = {'name': 'x'}
        d.helpers_running = False
        calls = []
        d._sample = lambda proc, now: None
        d._sample_gpu = lambda: calls.append(1)
        waits = iter([False, False, True])
        d.stop_event.wait = lambda _t: next(waits)
        with patch.dict(sys.modules, {'psutil': None}):
            thread_diagnostics.RunDiagnostics._watchdog_loop(d)
        self.assertEqual(calls, [], 'no nvidia-smi while no engine of the app is running')
        d.helpers_running = True; waits = iter([False, True]); d.stop_event.wait = lambda _t: next(waits)
        with patch.dict(sys.modules, {'psutil': None}):
            thread_diagnostics.RunDiagnostics._watchdog_loop(d)
        self.assertEqual(calls, [1])

    def test_whisper_rewarm_timer_runs_only_while_pending(self):
        import app
        timer = Mock(); timer.isActive.return_value = False
        owner = SimpleNamespace(voice_mode_active=True, _whisper_rewarm=False, whisper_rewarm_timer=timer)
        with patch.object(app, 'warm_whisper_backend', return_value='cpu'), patch.object(app, 'stop_warm_whisper'):
            app.App._release_whisper_for_model(owner, purpose='')
        self.assertTrue(owner._whisper_rewarm); timer.start.assert_called_once()
        owner.voice_mode_active = False
        app.App._maybe_rewarm_whisper(owner)
        self.assertFalse(owner._whisper_rewarm); timer.stop.assert_called_once()


class SpeculativeDecoding(unittest.TestCase):
    """ngram-mod measured 2026-12-14: code edits 2.4-3.1x faster on all three chat models, free writing unchanged."""
    def test_text_loads_of_the_bundled_engine_draft_from_the_conversation(self):
        s = _LocalLlamaServer.__new__(_LocalLlamaServer)
        self.assertEqual(s._speculative_args('', True), ['--spec-type', 'ngram-mod']); self.assertEqual(s.speculative, 'ngram-mod')

    def test_vision_audio_and_other_engine_builds_are_left_alone(self):
        s = _LocalLlamaServer.__new__(_LocalLlamaServer)
        self.assertEqual(s._speculative_args('mmproj.gguf', True), []); self.assertEqual(s.speculative, '')
        self.assertEqual(s._speculative_args('', False), [])

    def test_it_can_be_switched_off_for_a_comparison(self):
        s = _LocalLlamaServer.__new__(_LocalLlamaServer)
        with patch.dict(os.environ, {'OFFLINE_STUDIO_SPECULATIVE': 'off'}):
            self.assertEqual(s._speculative_args('', True), [])

    def test_launch_command_uses_it(self):
        import inspect
        self.assertIn("self._speculative_args(projector or audio and not getattr(self, 'companion_sees', False), not alternate)", inspect.getsource(_LocalLlamaServer._start_once))


if __name__ == '__main__':
    unittest.main()
