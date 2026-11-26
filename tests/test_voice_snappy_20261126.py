"""Live Voice and dictation fixes from the 2026-11-26 screen recording.

- Read-aloud echo reached Whisper as "Thank you." / "I'm sorry." turns that cut answers off.
- Dictation ran on the CPU (7-13 s) with 1.1 GB of free VRAM; Whisper needs ~0.9 GB.
- An automatic GPU start that dies must retry on the CPU instead of failing the recording.
"""
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import app
import integrated_runtime
from app import WHISPER_CUDA_MIN_VRAM, WhisperTranscriptionWorker, _WARM_WHISPER, select_whisper_backend
from live_voice import phantom_transcript


class PhantomTranscriptTests(unittest.TestCase):
    def test_fillers_without_live_speech_are_dropped(self):
        for text in ('Thank you.', "I'm sorry.", 'I don\u2019t know how to do this.', 'Okay.', 'You', 'Thank you. Thank you.', 'Okay, thanks and bye.'):
            with self.subTest(text=text):
                self.assertTrue(phantom_transcript(text, live_speech=False))

    def test_fillers_the_person_actually_said_are_kept(self):
        for text in ('Thank you.', 'Okay.', "I'm sorry."):
            with self.subTest(text=text):
                self.assertFalse(phantom_transcript(text, live_speech=True))

    def test_whisper_tags_and_classic_hallucinations_are_always_dropped(self):
        for text in ('[BLANK_AUDIO]', ' (music) ', '\u266a\u266a', 'Thanks for watching!', 'Please subscribe to my channel.', 'Subtitles by the Amara.org community', ''):
            with self.subTest(text=text):
                self.assertTrue(phantom_transcript(text, live_speech=True))

    def test_real_requests_are_never_dropped(self):
        for text in ('What is the weather today?', 'So what about tomorrow', 'Stop.', 'Thank you, now explain the second step.', 'Sorry, I meant Tuesday.'):
            with self.subTest(text=text):
                self.assertFalse(phantom_transcript(text, live_speech=False))


class WhisperGpuThresholdTests(unittest.TestCase):
    def test_threshold_fits_whisper_next_to_the_chat_model(self):
        self.assertEqual(WHISPER_CUDA_MIN_VRAM, 1100 * 1024**2)
        self.assertEqual(select_whisper_backend('auto', 1136 * 1024**2)[0], 'cuda')
        self.assertEqual(select_whisper_backend('auto', 1000 * 1024**2)[0], 'cpu')

    def test_no_whisper_call_site_keeps_the_old_rule(self):
        source = Path(app.__file__).read_text(encoding='utf-8')
        self.assertNotIn('1400 * 1024**2', source)
        self.assertNotIn('1400 * 1024 * 1024', source)


class CudaStartFailureRetriesOnCpuTests(unittest.TestCase):
    def test_dead_gpu_server_relaunches_on_cpu(self):
        worker = WhisperTranscriptionWorker(pcm=b'\x00' * 16000, sample_rate=16000,
                                            cfg={'voice_server_path': 'fake.exe', 'voice_model_path': 'fake.bin', 'voice_backend': 'auto', 'voice_threads': 4},
                                            parent=None, prewarm_only=True)
        engine = MagicMock(); engine.resource_lock.acquire.return_value = True; worker.engine = engine
        model = MagicMock(); model.is_file.return_value = True; model.stat.return_value.st_size = 500 * 1024**2
        server = MagicMock(); server.is_file.return_value = True; server.parent = Path(r'C:\fake')
        worker._path = lambda key: server if 'server' in key else model
        dead = MagicMock(); dead.poll.return_value = 1; dead.pid = 1
        alive = MagicMock(); alive.poll.return_value = None; alive.pid = 2
        popen = MagicMock(side_effect=[dead, alive])
        free = 4000 * 1024**2
        with patch.object(app, 'available_cuda_memory', return_value=free), \
             patch.object(integrated_runtime, 'available_cuda_memory', return_value=free), \
             patch.object(app, 'physical_memory_status', return_value={'available': 16 * 1024**3}), \
             patch.object(app, 'stop_warm_whisper'), patch.object(app, 'tie_child_to_app'), \
             patch.object(app.subprocess, 'Popen', popen), \
             patch.object(app.socket, 'create_connection', side_effect=lambda *a, **k: MagicMock(__enter__=lambda s: s, __exit__=lambda *x: False)), \
             patch.dict(_WARM_WHISPER, {'process': None, 'key': None, 'lock': MagicMock()}):
            worker.run()
            self.assertEqual(popen.call_count, 2)
            first, second = popen.call_args_list[0].args[0], popen.call_args_list[1].args[0]
            self.assertIn('--flash-attn', first)
            self.assertIn('--no-gpu', second); self.assertNotIn('--flash-attn', second); self.assertNotIn('--no-fallback', second)
            self.assertEqual(worker.metrics.get('selectedBackend'), 'cpu')
            self.assertEqual(worker.metrics.get('backendReason'), 'cuda_start_failed_cpu')
            self.assertEqual(_WARM_WHISPER['key'][3], 'cpu')
            self.assertTrue(worker.succeeded)


if __name__ == '__main__':
    unittest.main()
