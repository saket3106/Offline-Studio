"""One set of memory rules for every heavy model, promised memory, and idle models given back in time (2026-12-18)."""
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import integrated_runtime
import resource_manager as rm
from resource_manager import CRITICAL, ELEVATED, GiB, HIGH, MiB, NORMAL

TOTAL = int(15.7 * GiB)


def memory(free, commit=20 * GiB):
    return {'available': int(free), 'total': TOTAL, 'pagefile_available': int(commit), 'pagefile_total': 30 * GiB}


class RuleTests(unittest.TestCase):
    def setUp(self):
        self.ledger = rm.Ledger(); p = patch.object(rm, 'LEDGER', self.ledger); p.start(); self.addCleanup(p.stop)

    def test_the_three_answers(self):
        self.assertEqual(rm.verdict('speech', 3 * GiB), 'ok')
        self.assertEqual(rm.verdict('speech', 1 * GiB), 'tight')
        self.assertEqual(rm.verdict('speech', 600 * MiB), 'short')
        self.assertEqual(rm.verdict('whisper', 900 * MiB, size=574 * MiB), 'short')
        self.assertEqual(rm.verdict('embedding', None), 'ok')
        self.assertEqual(rm.verdict('embedding', 1 * GiB), 'ok')  # 130 MB at its peak: usual beside a loaded chat model
        self.assertEqual(rm.verdict('embedding', 400 * MiB), 'short')

    def test_memory_promised_to_another_load_is_not_given_twice(self):
        promised = self.ledger.reserve('chat', 2 * GiB)
        self.assertEqual(rm.verdict('upscale', 3 * GiB), 'short')
        self.assertEqual(rm.verdict('chat', 3 * GiB), 'ok')  # its own promise is not counted against it
        promised.release()
        self.assertEqual(rm.verdict('upscale', 3 * GiB), 'ok')

    def test_a_promise_lapses(self):
        now = [0]; ledger = rm.Ledger(clock=lambda: now[0]); ledger.reserve('speech', GiB, 10)
        self.assertEqual(ledger.promised(), GiB); now[0] = 11
        self.assertEqual(ledger.promised(), 0)

    def test_the_chat_model_counts_only_what_stays_in_ram(self):
        on_card = rm.chat_plan(5.7 * GiB, .5 * GiB, 7.8 * GiB, .5 * GiB, .9 * GiB)
        self.assertEqual((on_card['host'], on_card['verdict']), (0, 'tight'))
        self.assertEqual(rm.chat_plan(5.7 * GiB, 0, None, 0, 2 * GiB)['verdict'], 'short')       # no card, 2 GB free
        self.assertEqual(rm.chat_plan(5.7 * GiB, 0, None, 0, 5.5 * GiB)['verdict'], 'tight')
        self.assertEqual(rm.chat_plan(5.7 * GiB, 0, 4 * GiB, .5 * GiB, 4 * GiB)['verdict'], 'ok')  # part on the card
        self.assertEqual(rm.chat_plan(5.7 * GiB, 0, 8 * GiB, .5 * GiB, 2 * GiB, processor_only=True)['verdict'], 'short')


class PressureTests(unittest.TestCase):
    def test_levels_and_no_flicker(self):
        self.assertEqual([rm.pressure(memory(f * GiB)) for f in (4, 1.6, .7, .3)], [NORMAL, ELEVATED, HIGH, CRITICAL])
        self.assertEqual(rm.pressure(memory(1.05 * GiB), before=HIGH), HIGH)
        self.assertEqual(rm.pressure(memory(1.3 * GiB), before=HIGH), ELEVATED)
        self.assertEqual(rm.pressure(memory(6 * GiB, commit=300 * MiB)), CRITICAL)

    def watch(self, free, **engine):
        self.now = [1000.0]; self.free = [free]; self.events = []
        self.engine = SimpleNamespace(**{'loaded_model': 'm', '_active_inference_count': 0, '_last_request_time': 0, 'chat_loaded_at': 0,
                                         'resource_lock': threading.RLock(), '_unload_chat': Mock(), **engine})
        self.helpers = Mock(return_value=False)
        return rm.PressureWatch(lambda: memory(self.free[0]), self.engine, self.helpers, tell=self.events.append, clock=lambda: self.now[0])

    def looks(self, watch, n):
        for _ in range(n):
            watch.look(); self.now[0] += 5

    def test_an_idle_model_goes_when_memory_is_critical(self):
        watch = self.watch(200 * MiB); self.looks(watch, 1); self.engine._unload_chat.assert_not_called()
        self.looks(watch, 1); self.engine._unload_chat.assert_called_once()
        self.assertEqual(self.events[-1]['released'], 'chat')
        self.looks(watch, 20); self.engine._unload_chat.assert_called_once()  # not again and again

    def test_an_answering_or_just_used_model_stays(self):
        watch = self.watch(200 * MiB, _active_inference_count=1); self.looks(watch, 10); self.engine._unload_chat.assert_not_called()
        watch = self.watch(200 * MiB, _last_request_time=995); self.looks(watch, 4); self.engine._unload_chat.assert_not_called()

    def test_a_model_that_is_being_prepared_stays(self):
        watch = self.watch(200 * MiB); taken, done = threading.Event(), threading.Event()

        def hold():
            with self.engine.resource_lock: taken.set(); done.wait(5)
        threading.Thread(target=hold, daemon=True).start(); taken.wait(5)
        self.looks(watch, 5); done.set(); self.engine._unload_chat.assert_not_called()

    def test_helpers_go_first_and_the_chat_model_stays_at_high(self):
        watch = self.watch(700 * MiB); self.looks(watch, 10)
        self.helpers.assert_called_once(); self.engine._unload_chat.assert_not_called()


class EngineTests(unittest.TestCase):
    def engine(self):
        engine = integrated_runtime.EngineManager.__new__(integrated_runtime.EngineManager)
        engine.lock = engine.resource_lock = threading.RLock(); engine._active_inference_count = 0
        return engine

    def test_a_model_too_big_for_this_pc_is_refused_with_the_numbers(self):
        engine = self.engine(); path = Mock(stem='Big 30B'); steps = []
        with patch.object(integrated_runtime, 'physical_memory_status', return_value=memory(3 * GiB)), \
                patch.object(integrated_runtime, 'available_cuda_memory', return_value=None), \
                patch.object(integrated_runtime, 'Path', return_value=Mock(is_file=lambda: True, stat=lambda: SimpleNamespace(st_size=18 * GiB))), \
                self.assertRaisesRegex(RuntimeError, r'Big 30B needs about 18\.5 GB .* 3\.0 GB is free'):
            engine._admit_chat(path, '', 4096, 0, 'auto', 0, steps.append)

    def test_the_button_changes_only_this_chat_and_asks_again(self):
        """retryLastMessageLighter"""
        import json
        from pathlib import Path
        import app
        store = Mock(); store.get_chat_model.return_value = ''
        backend = SimpleNamespace(busy=False, current='c1', store=store, engines=Mock())
        bridge = SimpleNamespace(backend=backend, historyChanged=Mock())
        press = lambda: json.loads(app.DesktopBridge.retryLastMessageLighter(bridge))
        with patch.object(app, 'load_config', return_value={'gpt_oss_gguf': 'C:/m/Big.gguf'}), patch.object(app.DesktopBridge, '_retry_last', return_value=True) as again:
            backend.engines.fitting_chat_model.return_value = Path('C:/m/Small.gguf')
            self.assertEqual(press(), {'ok': True, 'model': 'Small.gguf'})
            store.set_chat_model.assert_called_once_with('c1', str(Path('C:/m/Small.gguf'))); again.assert_called_once()
            backend.engines.fitting_chat_model.return_value = None
            self.assertFalse(press()['ok']); store.set_chat_model.assert_called_once()

    def test_memory_that_is_really_taken_gets_no_discount(self):
        """Measured: 3.2 GB beside the card with 3.8 GB free left the PC 20 MB; with 5.6 GB free it was fine."""
        plan = lambda free, **how: rm.chat_plan(5.3 * GiB, .5 * GiB, 5 * GiB, 2.4 * GiB, free * GiB, mapped=False, **how)['verdict']
        self.assertEqual((plan(3.8), plan(5.6)), ('short', 'ok'))
        self.assertEqual(rm.chat_plan(5.3 * GiB, .5 * GiB, 5 * GiB, 2.4 * GiB, 3.6 * GiB)['verdict'], 'tight')  # mapped, as before
        self.assertEqual(rm.chat_plan(2.3 * GiB, .5 * GiB, None, 0, 3.6 * GiB, processor_only=True, mapped=False)['verdict'], 'tight')  # 4B on the processor ran with .5 GB left

    def test_an_installed_model_that_fits_is_offered(self):
        import tempfile
        from pathlib import Path
        sizes = {'Big-9B.gguf': 5.3, 'Other-8B.gguf': 5.0, 'Small-4B.gguf': 2.3, 'Tiny-1B.gguf': .9, 'mmproj-x.gguf': .4}
        with tempfile.TemporaryDirectory() as folder:
            for name, size in sizes.items(): (Path(folder) / name).write_bytes(b'x' * int(size * 1000))
            engine = self.engine(); engine.cfg = {}
            def fitting(ram, card):
                with patch.object(integrated_runtime, 'physical_memory_status', return_value=memory(ram * GiB)), patch.object(integrated_runtime, 'available_cuda_memory', return_value=card and int(card * GiB)), \
                        patch.object(integrated_runtime, 'model_chat_context', return_value=(4096, 0)), patch('model_library.models_root', return_value=Path(folder)), \
                        patch.object(rm, 'chat_plan', side_effect=lambda weights, *rest, **how: plan(int(weights / 1000 * GiB), *rest, **how)):
                    found = engine.fitting_chat_model(Path(folder) / 'Big-9B.gguf'); return found and found.stem
            plan = rm.chat_plan
            self.assertEqual(fitting(4, None), 'Small-4B')   # 2.3 GB beside 1 GB of room
            self.assertEqual(fitting(2.2, None), 'Tiny-1B')  # the 4B would only just fit, the 1B fits well
            self.assertIsNone(fitting(.6, None))
        text = rm.refusal('Big-9B', 4 * GiB, 2 * GiB, 'Small-4B')
        self.assertIn('is free. Small-4B is installed and fits now. Close other', text)  # the page reads this sentence (uiLogic.js)

    def test_speech_never_unloads_a_model_that_answers(self):
        engine = self.engine(); engine._active_inference_count = 1; engine._unload_chat = Mock()
        with patch.object(integrated_runtime, 'physical_memory_status', return_value=memory(1 * GiB)):
            engine.prepare_speech()
        engine._unload_chat.assert_not_called()


if __name__ == '__main__':
    unittest.main()
