"""Regression tests for review findings BUG-013/014/015a/041/059 (voice_runtime, voice_transport).

No audio is produced: Windows SAPI and the Kokoro worker are replaced by fakes.
"""
import http.client
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtWidgets import QApplication

import voice_runtime
import voice_transport


class FakeVoice:
    def name(self):
        return 'Fake'


class FakeSapi:
    def __init__(self):
        self.spoken = []
        self.error = 'boom'

    def availableVoices(self):
        return [FakeVoice()]

    def voice(self):
        return FakeVoice()

    def setRate(self, rate):
        pass

    def enqueue(self, text):
        self.spoken.append(text)

    def say(self, text):
        self.spoken.append(text)

    def stop(self):
        pass

    def errorString(self):
        return self.error


class ControllerCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def make(self, cfg=None, cfg_getter=None):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.saved = []
        self.cfg = dict(cfg or {'speech_engine': 'kokoro', 'speech_speed': 1})
        kwargs = {'cfg_getter': cfg_getter} if cfg_getter else {}
        controller = voice_runtime.make_controller(None, tmp.name, self.cfg, lambda c: self.saved.append(dict(c)),
                                                   cache_dir=tmp.name, **kwargs)
        controller.pressure_timer.stop()
        controller.idle.stop()
        controller.sapi = FakeSapi()
        controller._start_worker = MagicMock(side_effect=AssertionError('Kokoro worker must not start'))
        self.addCleanup(controller.idle.stop)
        self.tmp = Path(tmp.name)
        return controller


class SapiStreamTests(ControllerCase):
    def test_streamed_chunks_use_sapi_not_kokoro_worker(self):
        c = self.make()
        c.start_stream('m1')
        self.assertEqual(c.provider, 'sapi')
        c.push_stream_chunk('Hello there, this is the first sentence. Second one follows here. Tail')
        c.finish_stream()
        c._start_worker.assert_not_called()
        self.assertEqual(c.sapi.spoken, ['Hello there, this is the first sentence.', 'Second one follows here.', 'Tail'])
        self.assertEqual(c.state, 'loading')  # SAPI state signals own the state; no premature 'ready'

    def test_long_token_does_not_stall_stream(self):
        c = self.make()
        c.start_stream('m1')
        c.push_stream_chunk('x' * 40 + ' and then')
        self.assertEqual(c.sapi.spoken, ['x' * 40])

    def test_text_before_code_fence_is_sanitized(self):
        c = self.make()
        c.start_stream('m1')
        c.push_stream_chunk('See https://example.com/page now ```code```')
        self.assertTrue(c.sapi.spoken)
        self.assertNotIn('https', c.sapi.spoken[0])
        self.assertNotIn('example.com', c.sapi.spoken[0])

    def test_sapi_error_state_keeps_detail(self):
        c = self.make()

        class State:
            name = 'Error'
        c._sapi_state(State())
        self.assertEqual(c.state, 'error')
        self.assertEqual(c.error, 'boom')


class ConfigPersistenceTests(ControllerCase):
    def test_settings_merge_voice_keys_into_fresh_config(self):
        fresh = {'speech_engine': 'kokoro', 'speech_speed': 1, 'model': 'new-model', 'smtp_host': 'mail.example'}
        c = self.make({'speech_engine': 'kokoro', 'speech_speed': 1, 'model': 'stale'}, cfg_getter=lambda: dict(fresh))
        c.settings({'speed': 1.25})
        self.assertEqual(self.saved[-1]['model'], 'new-model')
        self.assertEqual(self.saved[-1]['smtp_host'], 'mail.example')
        self.assertEqual(self.saved[-1]['speech_speed'], 1.25)

    def test_without_getter_behaviour_is_unchanged(self):
        c = self.make({'speech_engine': 'kokoro', 'speech_speed': 1, 'model': 'x'})
        c.settings({'speed': 1.25})
        self.assertEqual(self.saved[-1]['model'], 'x')
        self.assertEqual(self.saved[-1]['speech_speed'], 1.25)

    def test_failing_getter_falls_back_to_snapshot(self):
        def boom():
            raise RuntimeError('x')
        c = self.make(cfg_getter=boom)
        c.settings({'speed': 1.25})
        self.assertEqual(self.saved[-1]['speech_speed'], 1.25)


class PlaybackAndWorkerTests(ControllerCase):
    def test_end_of_media_while_paused_keeps_buffered_chunks(self):
        c = self.make()
        c.token = 'tok'
        c.chunks = ['one', 'two']
        c.next_index = 2
        c.streaming = False
        c.current = {'index': 0, 'path': 'a.wav', 'audio_ms': 10}
        c.ready = [{'index': 1, 'path': 'b.wav', 'audio_ms': 10}]
        c.paused = True
        c.state = 'paused'
        c._media_status(QMediaPlayer.MediaStatus.EndOfMedia)
        self.assertEqual(len(c.ready), 1)
        self.assertEqual(c.state, 'paused')

    def test_failed_worker_write_fails_instead_of_sticking_inflight(self):
        c = self.make()
        c._start_worker = MagicMock()
        c.provider = 'kokoro'
        c.token = 'tok'
        c.chunks = ['hello world']
        c.process = MagicMock()
        c.process.write.return_value = -1
        c._request_next()
        self.assertFalse(c.inflight)
        self.assertEqual(c.state, 'error')

    def test_release_clears_warmup_id(self):
        c = self.make()
        c.process = MagicMock()
        c.warmup_id = 'abc'
        c.state = 'warming'
        c._release()
        self.assertEqual(c.warmup_id, '')
        self.assertEqual(c.state, 'ready')


class PruneTests(unittest.TestCase):
    def test_stale_partial_files_are_pruned_fresh_ones_kept(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            stale = Path(tmp) / 'a.partial'
            fresh = Path(tmp) / 'b.partial'
            stale.write_bytes(b'x')
            fresh.write_bytes(b'x')
            old = time.time() - voice_runtime.PARTIAL_MAX_AGE_SECONDS - 60
            os.utime(stale, (old, old))
            voice_runtime.prune_voice_cache(tmp)
            self.assertFalse(stale.exists())
            self.assertTrue(fresh.exists())


class TransportCancelTests(unittest.TestCase):
    def test_cancel_during_connect_never_posts(self):
        cancel = threading.Event()
        calls = []

        class FakeConnection:
            sock = None

            def __init__(self, *a, **k):
                pass

            def connect(self):
                cancel.set()
                time.sleep(.05)

            def request(self, *a, **k):
                calls.append('request')

            def close(self):
                pass

        original = http.client.HTTPConnection
        http.client.HTTPConnection = FakeConnection
        try:
            with self.assertRaises(InterruptedError):
                voice_transport.transcribe_request(1, b'x', 'audio/wav', cancel, timeout=5)
            time.sleep(.15)
        finally:
            http.client.HTTPConnection = original
        self.assertEqual(calls, [])


if __name__ == '__main__':
    unittest.main()
