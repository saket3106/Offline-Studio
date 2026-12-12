"""Snappier Live Voice (owner video 2026-11-29: live words like dictation, faster replies, working interrupt).

- audio_projector_for is cached: it read the whole model metadata (~1.1 s for Gemma 4) before every chat
  request (turn_trace ensureMs ~1000 ms on each Live Voice turn).
- The final transcript starts speculatively after a short pause and is used only if nothing more was said.
"""
import math
import os
import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import live_voice as lv

SRC = Path(__file__).resolve().parents[1]


def tone(seconds, amp, rate=16000):
    return b''.join(struct.pack('<h', int(amp * math.sin(i * .2))) for i in range(int(seconds * rate)))


class ProjectorCacheTests(unittest.TestCase):
    def test_metadata_is_read_once_until_a_file_changes(self):
        import integrated_runtime as ir
        with tempfile.TemporaryDirectory() as d:
            model = Path(d) / 'gemma-4-test-Q4_K_M.gguf'; model.write_bytes(b'x')
            proj = Path(d) / 'mmproj-gemma-4-test-F16.gguf'; proj.write_bytes(b'y')
            calls = []

            def fake(path, **_):
                calls.append(Path(path).name)
                if Path(path) == model:
                    return {'metadata': {'general.architecture': 'gemma4'}}
                return {'metadata': {'general.architecture': 'clip', 'clip.audio.x': 1}}
            ir._AUDIO_PROJECTOR_CACHE.clear()
            with mock.patch('model_inspection.inspect_gguf', fake):
                first = ir.audio_projector_for(model)
                self.assertEqual(first, str(proj.resolve()))
                n = len(calls)
                self.assertEqual(ir.audio_projector_for(model), first)
                self.assertEqual(len(calls), n, 'second request reads nothing')
                proj.write_bytes(b'yy')
                ir.audio_projector_for(model)
                self.assertGreater(len(calls), n, 'a changed projector is read again')
            ir._AUDIO_PROJECTOR_CACHE.clear()


class VoicedAfterTests(unittest.TestCase):
    def test_detects_speech_only_after_the_offset(self):
        speech = tone(1.0, 6000); quiet = tone(.5, 60)
        audio = speech + quiet
        self.assertFalse(lv.voiced_after(audio, 16000, len(speech)), 'only a quiet tail after the offset')
        self.assertTrue(lv.voiced_after(audio + tone(.3, 6000), 16000, len(speech)), 'the user spoke again')
        self.assertTrue(lv.voiced_after(audio, 16000, 0))
        self.assertFalse(lv.voiced_after(tone(1.0, 60), 16000, 0), 'room noise only')
        self.assertFalse(lv.voiced_after(audio, 16000, len(audio) + 10))

    def test_pause_shorter_than_the_end_of_turn_pause(self):
        self.assertLess(lv.SPECULATIVE_QUIET_S * 1000, min(lv.END_SILENCE_MS.values()))


class SpeculativeWiringTests(unittest.TestCase):
    app = (SRC / 'app.py').read_text(encoding='utf-8')

    def test_started_from_audio_and_adopted_at_stop(self):
        self.assertIn('speculative=self._speculative_snapshot(rate)', self.app)
        self.assertIn('if self._adopt_spec(pcm,rate):return', self.app)

    def test_only_live_voice_and_only_on_the_warm_gpu_server(self):
        body = self.app.split('def _speculative_snapshot', 1)[1].split('def _start_speculative_final', 1)[0]
        self.assertIn("_spec_enabled", body)
        self.assertIn("key[3]!='cuda'", body)
        start = self.app.split('def _start_speculative_final', 1)[1].split('def _discard_spec', 1)[0]
        self.assertIn('if not worker._warm_server_ready():', start, 'never loads a model or takes the resource lock')

    def test_used_only_when_nothing_was_said_after_it(self):
        body = self.app.split('def _adopt_spec', 1)[1].split('@Slot', 1)[0]
        self.assertIn('not voiced_after(pcm,rate,spec[\'bytes\'])', body)
        self.assertIn("spec['turn']==self.voice_turn_id", body)
        self.assertIn("spec['result'][0]=='ok'", body)
        self.assertIn('speculativeFinal=True', body)

    def test_new_turn_and_cancel_drop_it(self):
        self.assertIn("App._discard_spec(self);self._spec_enabled=bool(live)", self.app)
        cancel = self.app.split('def cancel_voice_input', 1)[1].split('def start_voice_input', 1)[0]
        self.assertIn('App._discard_spec(self)', cancel)

    def test_speculative_workers_are_never_cancelled(self):
        # WhisperTranscriptionWorker.cancel() stops the warm server it uses; a dropped decode just finishes.
        body = self.app.split('def _discard_spec', 1)[1].split('def _adopt_spec', 1)[0]
        self.assertNotIn('.cancel()', body)


class AssistantTranscriptTests(unittest.TestCase):
    def test_the_assistant_page_and_its_voice_bar_are_gone(self):
        # Merged into chat and Live Voice (owner pick 2026-12-13); chat Live Voice shows the live words itself.
        ws = (SRC / 'frontend-source/src/assistantWorkspace.jsx').read_text(encoding='utf-8')
        main = (SRC / 'frontend-source/src/main.jsx').read_text(encoding='utf-8')
        self.assertNotIn('export function AssistantWorkspace', ws)
        self.assertNotIn('<AssistantWorkspace', main)


if __name__ == '__main__':
    unittest.main()
