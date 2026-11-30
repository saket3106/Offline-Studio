"""Live Voice start loads the chat model while Whisper loads (owner 2026-11-30: fastest possible live voice).

Measured on the 8 GB RTX 4060: in order (Qwen stop, then Whisper ~2.5 s, then Gemma 5.5-8 s) the first turn waited
about 8 s. Gemma 4 E4B needs a --fit-device-limit of about 4.4 GB to stay fully on the GPU (4.2 GB already slows it),
and loading after Whisper gives it about 4.7 GB, so an overlapped load must get the same budget: the free memory
before Whisper minus Whisper's measured size minus the base margin. Until Whisper has been measured once on this PC
the start keeps the old order and measures it.
"""
import os, sys, tempfile, threading, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app
from integrated_runtime import _LocalLlamaServer

MIB = 1024 * 1024


class FitLimitArgsTests(unittest.TestCase):
    def test_limit_is_passed_only_when_set(self):
        server = _LocalLlamaServer(Path.cwd())
        server.fit_device_limit_mb = 4806
        self.assertEqual(server._fit_limit_args(), ['--fit-device-limit', '4806'])
        self.assertEqual(server.loaded_fit_limit, 4806)
        for value in (None, 0, Mock(), '4806'):
            server.fit_device_limit_mb = value
            self.assertEqual(server._fit_limit_args(), [])
            self.assertIsNone(server.loaded_fit_limit)


class WhisperVramStoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.model = Path(self.tmp.name, 'ggml-large-v3-q5_0.bin'); self.model.write_bytes(b'x' * 10)
        self.patch = patch.object(app, 'DATA_DIR', Path(self.tmp.name)); self.patch.start()

    def tearDown(self):
        self.patch.stop(); self.tmp.cleanup()

    def test_round_trip_and_bounds(self):
        self.assertIsNone(app.whisper_vram_mb(self.model))
        self.assertTrue(app.record_whisper_vram(self.model, 1682))
        self.assertEqual(app.whisper_vram_mb(self.model), 1682)
        self.assertFalse(app.record_whisper_vram(self.model, 120))   # a driver glitch, not Whisper
        self.assertFalse(app.record_whisper_vram(self.model, 9000))
        self.assertEqual(app.whisper_vram_mb(self.model), 1682)

    def test_a_changed_model_file_is_measured_again(self):
        app.record_whisper_vram(self.model, 1682)
        self.model.write_bytes(b'x' * 11)
        self.assertIsNone(app.whisper_vram_mb(self.model))

    def test_damaged_file_reads_as_unmeasured(self):
        Path(self.tmp.name, app.WHISPER_VRAM_FILE).write_text('{not json', encoding='utf-8')
        self.assertIsNone(app.whisper_vram_mb(self.model))
        self.assertTrue(app.record_whisper_vram(self.model, 1700))
        self.assertEqual(app.whisper_vram_mb(self.model), 1700)


class OverlapDecisionTests(unittest.TestCase):
    def worker(self, free_mib=7000, ready=False):
        lock = threading.RLock(); lock.acquire()
        engine = SimpleNamespace(runtime=SimpleNamespace(ready=ready), resource_lock=lock)
        return SimpleNamespace(early_chat=Mock(return_value=True), settled_free=free_mib * MIB, engine=engine,
                               metrics={}, vram_before=None, chat_started_early=False), lock

    def run_overlap(self, worker, measured):
        with patch.object(app, 'whisper_vram_mb', return_value=measured):
            return app.WhisperTranscriptionWorker._overlap_chat_load(worker, 'model.bin', True)

    def test_measured_whisper_starts_chat_with_the_sequential_budget(self):
        worker, lock = self.worker()
        held = self.run_overlap(worker, 1682)
        worker.early_chat.assert_called_once_with(7000 - 1682 - 512)
        self.assertFalse(held); self.assertTrue(worker.chat_started_early)
        self.assertTrue(lock.acquire(blocking=False), 'the chat load must be able to take the resource lock')

    def test_first_start_keeps_the_old_order_and_measures(self):
        worker, _ = self.worker()
        self.assertTrue(self.run_overlap(worker, None))
        worker.early_chat.assert_not_called()
        self.assertEqual(worker.vram_before, 7000 * MIB)

    def test_no_overlap_while_a_model_is_loaded_or_memory_is_short_or_unknown(self):
        for kwargs, measured in (({'ready': True}, 1682), ({'free_mib': 2500}, 1682)):
            worker, _ = self.worker(**kwargs)
            self.assertTrue(self.run_overlap(worker, measured))
            worker.early_chat.assert_not_called()
        worker, _ = self.worker(); worker.settled_free = None   # not exactly one GPU
        self.assertTrue(self.run_overlap(worker, 1682)); worker.early_chat.assert_not_called()

    def test_record_uses_the_settled_difference(self):
        worker = SimpleNamespace(vram_before=7000 * MIB)
        with patch.object(app, 'settled_gpu_free', return_value=5318 * MIB), patch.object(app, 'record_whisper_vram') as record:
            app.WhisperTranscriptionWorker._record_whisper_vram(worker, 'model.bin')
        record.assert_called_once_with('model.bin', 1682)
        self.assertIsNone(worker.vram_before)


class PreloadTests(unittest.TestCase):
    def test_finished_warmup_does_not_load_the_chat_model_twice(self):
        worker = Mock(chat_started_early=True, unloaded_chat=True)
        host = SimpleNamespace(sender=lambda: worker, voice_prewarm_worker=worker, voice_mode_active=True,
                               voice_chat_after_whisper=True, preload_voice_chat=Mock())
        app.App._voice_prewarm_finished(host)
        host.preload_voice_chat.assert_not_called()
        worker.chat_started_early = False; host.voice_chat_after_whisper = True; host.voice_prewarm_worker = worker
        app.App._voice_prewarm_finished(host)
        host.preload_voice_chat.assert_called_once()

    def test_preload_applies_the_limit_to_that_load_only(self):
        seen = []
        engines = SimpleNamespace(runtime=SimpleNamespace(ready=False, model_path=''), voice_session_active=True,
                                  voice_chat_model=lambda: 'gemma.gguf', voice_fit_limit_mb=None)
        engines.ensure_chat = lambda: seen.append(engines.voice_fit_limit_mb)

        class Inline:
            def __init__(self, target=None, **_): self.target = target
            def start(self): self.target()
        with patch.object(app.threading, 'Thread', Inline):
            self.assertTrue(app.App.preload_voice_chat(SimpleNamespace(engines=engines), fit_limit_mb=4806))
        self.assertEqual(seen, [4806]); self.assertIsNone(engines.voice_fit_limit_mb)

    def test_loaded_voice_model_reads_the_prompt_opening_unless_a_turn_is_running(self):
        class Inline:
            def __init__(self, target=None, **_): self.target = target
            def start(self): self.target()
        for busy, active, expected in ((False, True, 1), (True, True, 0), (False, False, 0)):
            engines = SimpleNamespace(runtime=SimpleNamespace(ready=False, model_path=''), voice_session_active=True,
                                      voice_chat_model=lambda: 'gemma.gguf', ensure_chat=lambda: None)
            host = SimpleNamespace(engines=engines, busy=busy, voice_mode_active=active)
            with patch.object(app.threading, 'Thread', Inline), patch.object(app, 'prefill_prompt_head', return_value=900) as prefill:
                app.App.preload_voice_chat(host)
            self.assertEqual(prefill.call_count, expected, (busy, active))

    def test_failed_load_does_not_prefill(self):
        class Inline:
            def __init__(self, target=None, **_): self.target = target
            def start(self): self.target()
        def fail(): raise RuntimeError('no memory')
        engines = SimpleNamespace(runtime=SimpleNamespace(ready=False, model_path=''), voice_session_active=True,
                                  voice_chat_model=lambda: 'gemma.gguf', ensure_chat=fail, voice_fit_limit_mb=None)
        host = SimpleNamespace(engines=engines, busy=False, voice_mode_active=True)
        with patch.object(app.threading, 'Thread', Inline), patch.object(app, 'prefill_prompt_head') as prefill:
            app.App.preload_voice_chat(host, fit_limit_mb=4806)
        prefill.assert_not_called(); self.assertIsNone(engines.voice_fit_limit_mb)


if __name__ == '__main__':
    unittest.main()
