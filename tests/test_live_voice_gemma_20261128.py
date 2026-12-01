"""Live Voice with a chat model that hears the turn itself (Gemma 4 E4B + its speech projector, 2026-11-28).

- The speech projector is found next to a gemma4 chat model and loaded with it; the vision-job marker
  (projector_path) stays empty, so everything that asks "is the chat model loaded?" still works.
- A Live Voice turn's WAV is staged with its transcript and attached to that user message only;
  stale, mismatched or cut-off audio is never attached, and a refused audio request is resent as text.
- Gemma 4 thinks unless told not to: thinking is off except Deep/high.
"""
import struct
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import integrated_runtime as ir
from model_runtime import GIB, ModelBehavior, ModelInfo

SRC = Path(__file__).resolve().parents[1]


def info(arch, **overrides):
    metadata = {'general.architecture': arch, 'general.name': 'Model metadata name', arch + '.context_length': 8192,
                'tokenizer.chat_template': {'sha256': 'a' * 64, 'characters': 14}, 'general.file_type': 15}
    metadata.update(overrides)
    return ModelInfo.from_inspection({'metadata': metadata, 'fileSizeBytes': 2 * GIB, 'headerMetadataSha256': 'b' * 64,
                                      'fileObservation': (1, 2, 3, 4, 5), 'warnings': []})


def wav(seconds):
    data = b'\x00\x00' * int(16000 * seconds)
    return b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVE' + b'\x00' * 32 + data


class GemmaBehaviorTests(unittest.TestCase):
    def test_gemma4_thinks_only_on_deep(self):
        b = ModelBehavior.from_model(info('gemma4'))
        self.assertEqual(b.template_kwargs('low'), {'enable_thinking': False})
        self.assertEqual(b.template_kwargs(None), {'enable_thinking': False})
        self.assertEqual(b.template_kwargs('high'), {'enable_thinking': True})
        self.assertEqual(b.generation_options('low', 600), {'chat_template_kwargs': {'enable_thinking': False}})
        self.assertEqual(ModelBehavior.from_model(info('gemma3')).template_kwargs('low'), {}, 'older Gemma unchanged')

    def test_placeholder_name_is_replaced(self):
        self.assertEqual(info('gemma4', **{'general.name': 'Source', 'general.size_label': '7.5B'}).display_name.split()[:2], ['gemma4', '7.5B'])
        self.assertTrue(info('qwen3').display_name.startswith('Model metadata name'))


class StagedAudioTests(unittest.TestCase):
    def tearDown(self):
        ir.clear_voice_audio()

    def msgs(self, user):
        return [{'role': 'system', 'content': 'sys'}, {'role': 'user', 'content': 'earlier'},
                {'role': 'assistant', 'content': 'reply'}, {'role': 'user', 'content': user}]

    def test_attached_to_the_matching_last_user_message(self):
        ir.stage_voice_audio(wav(2), 'set a timer for ten minutes')
        m = self.msgs('set a timer for ten minutes\n\n(Offline Studio note, not written by the user: x)')
        staged = ir.staged_voice_audio(m)
        self.assertIsNotNone(staged)
        out = ir.with_voice_audio(m, staged)
        parts = out[-1]['content']
        self.assertEqual(parts[0]['type'], 'input_audio')
        self.assertEqual(parts[0]['input_audio']['format'], 'wav')
        self.assertTrue(parts[1]['text'].startswith(m[-1]['content']), 'the original text stays intact')
        self.assertIn('set a timer for ten minutes', parts[1]['text'])
        self.assertEqual(out[:-1], m[:-1], 'history untouched')
        self.assertIsInstance(m[-1]['content'], str, 'the caller\'s messages are not modified')

    def test_never_attached_to_another_message(self):
        ir.stage_voice_audio(wav(2), 'set a timer for ten minutes')
        self.assertIsNone(ir.staged_voice_audio(self.msgs('what is the weather')))
        self.assertIsNone(ir.staged_voice_audio([{'role': 'user', 'content': 'set a timer for ten minutes'},
                                                 {'role': 'user', 'content': 'typed later'}]), 'only the last user message')
        self.assertIsNone(ir.with_voice_audio(self.msgs('cut by the fitter'), ('set a timer for ten minutes', wav(1))))

    def test_stale_or_empty_audio_is_dropped(self):
        ir.stage_voice_audio(wav(2), 'hello there')
        with patch.object(ir.time, 'monotonic', return_value=time.monotonic() + ir.VOICE_AUDIO_MAX_AGE_S + 1):
            self.assertIsNone(ir.staged_voice_audio(self.msgs('hello there')))
        ir.stage_voice_audio(None, 'hello there')
        self.assertIsNone(ir.staged_voice_audio(self.msgs('hello there')))
        ir.stage_voice_audio(wav(1), 'first')
        ir.stage_voice_audio(wav(1), 'second')
        self.assertIsNone(ir.staged_voice_audio(self.msgs('first')), 'a new turn replaces the old audio')

    def test_audio_tokens_are_reserved(self):
        self.assertEqual(ir.voice_audio_tokens(wav(10)), 10 * ir.VOICE_AUDIO_TOKENS_PER_S + 32)
        self.assertEqual(ir.voice_audio_tokens(b''), 32)


class ProjectorDiscoveryTests(unittest.TestCase):
    def test_finds_the_speech_projector_for_gemma4_only(self):
        import tempfile
        from model_inspection import inspect_gguf  # noqa: F401  (patched below)
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            model = d / 'gemma-4-e4b-it-Q4_K_M.gguf'; model.write_bytes(b'x')
            (d / 'mmproj-gemma-4-e4b-it-F16.gguf').write_bytes(b'x')
            (d / 'mmproj-other-model-F16.gguf').write_bytes(b'x')
            meta = {model.name: {'general.architecture': 'gemma4'},
                    'mmproj-gemma-4-e4b-it-F16.gguf': {'general.architecture': 'clip', 'clip.audio.block_count': 12},
                    'mmproj-other-model-F16.gguf': {'general.architecture': 'clip', 'clip.audio.block_count': 12}}
            ir._AUDIO_PROJECTOR_CACHE.clear()
            with patch('model_inspection.inspect_gguf', side_effect=lambda p: {'metadata': meta[Path(p).name]}):
                self.assertEqual(Path(ir.audio_projector_for(model)).name, 'mmproj-gemma-4-e4b-it-F16.gguf')
                meta['mmproj-gemma-4-e4b-it-F16.gguf'] = {'general.architecture': 'clip', 'clip.vision.block_count': 16}
                ir._AUDIO_PROJECTOR_CACHE.clear()  # metadata changed without the files changing
                self.assertEqual(ir.audio_projector_for(model), '', 'vision-only projector cannot hear')
                meta[model.name] = {'general.architecture': 'qwen35'}
                ir._AUDIO_PROJECTOR_CACHE.clear()  # metadata changed without the files changing
                self.assertEqual(ir.audio_projector_for(model), '', 'only gemma4 is paired by name')


class VoiceModelRoutingTests(unittest.TestCase):
    """Owner 2026-11-29: Gemma 4 E4B for the Assistant and Live Voice, Qwen3.5-9B for typed chat."""

    def engine(self, active, assistant='C:/m/gemma.gguf'):
        from types import SimpleNamespace
        paths = {None: 'C:/m/qwen.gguf', 'Qwen3.5-9B': 'C:/m/qwen.gguf', 'C:/m/other.gguf': 'C:/m/other.gguf'}
        e = SimpleNamespace(voice_session_active=active, resolve_model_path=lambda m=None: paths.get(m, m))
        e.voice_chat_model = lambda: assistant
        return e

    def route(self, engine, model):
        return ir.EngineManager._voice_model_for(engine, model)

    def test_live_voice_uses_the_voice_model_for_default_requests(self):
        e = self.engine(True)
        self.assertEqual(self.route(e, None), 'C:/m/gemma.gguf')
        self.assertEqual(self.route(e, 'Qwen3.5-9B'), 'C:/m/gemma.gguf', 'the chat default by name')
        self.assertEqual(self.route(e, 'C:/m/other.gguf'), 'C:/m/other.gguf', 'an explicit other model stays')

    def test_typed_chat_keeps_the_chat_model(self):
        self.assertIsNone(self.route(self.engine(False), None))
        self.assertEqual(self.route(self.engine(False), 'Qwen3.5-9B'), 'Qwen3.5-9B')
        self.assertIsNone(self.route(self.engine(True, assistant=None), None), 'no voice model set: unchanged')

    def test_assistant_requests_name_their_model_and_helpers_never_swap(self):
        import tempfile
        import assistant_actions as aa
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as d:
            model = Path(d) / 'gemma.gguf'; model.write_bytes(b'x')
            e = SimpleNamespace(cfg={'assistant_model': str(model)}, resolve_model_path=lambda v: v,
                                runtime=SimpleNamespace(model_path='C:/m/qwen.gguf'))
            self.assertEqual(aa.assistant_model_kw(e), {'model': str(model)})
            self.assertEqual(aa.loaded_model_kw(e), {'model': 'C:/m/qwen.gguf'})
            e.cfg = {}
            self.assertEqual(aa.assistant_model_kw(e), {})
            e.cfg = {'assistant_model': str(Path(d) / 'missing.gguf')}
            self.assertEqual(aa.assistant_model_kw(e), {}, 'a missing file falls back to the chat model')
        self.assertEqual(aa.loaded_model_kw(SimpleNamespace(runtime=None)), {})


class VoiceSessionWiringTests(unittest.TestCase):
    def test_live_voice_session_flags_the_engine_and_preloads_gemma(self):
        app = (SRC / 'app.py').read_text(encoding='utf-8')
        self.assertIn('engines.voice_vram_reserve_mb=0;engines.voice_session_active=True', app)
        self.assertIn('engines.voice_vram_reserve_mb=0;engines.voice_session_active=False', app)
        self.assertIn("voice==getattr(runtime,'model_path','')):", app)
        self.assertIn("if getattr(self,'voice_mode_active',False):self.prefill_voice_head()\n            return False", app.replace('\r\n', '\n'))
        self.assertIn('model = self._voice_model_for(model)', (SRC / 'integrated_runtime.py').read_text(encoding='utf-8'))

    rt = (SRC / 'integrated_runtime.py').read_text(encoding='utf-8')
    app = (SRC / 'app.py').read_text(encoding='utf-8')

    def test_runtime_loads_the_speech_projector_beside_the_chat_model(self):
        self.assertIn('projector_path=None, audio_projector_path=None):', self.rt)
        self.assertIn('audio = "" if projector or not audio_projector_path else', self.rt)
        self.assertIn('command.extend(["--mmproj", projector or audio])', self.rt)
        self.assertIn("getattr(self,'audio_projector_path','') == audio", self.rt)
        self.assertIn("audio_projector_path=audio_projector or None)", self.rt)
        self.assertIn("self.cfg.get('voice_engine', 'auto') == 'whisper_chat'", self.rt)

    def test_refused_audio_is_resent_as_text(self):
        self.assertIn('payload.get("messages") is not fitted', self.rt)
        self.assertIn('diagnostics["voice_audio_fallback"]', self.rt)

    def test_app_stages_the_turn_audio_before_sending(self):
        self.assertIn('wav_data=self.wav_data=pcm_to_wav_16k(self.pcm,self.sample_rate,enhance=True)', self.app)
        self.assertIn("stage_voice_audio(staged[1] if staged and staged[0]==turn else None,text)", self.app)


class SnappyTurnTests(unittest.TestCase):
    """2026-11-29: turns waited 2.6-7.4 s for the model lock while a warm Whisper needed no memory."""
    app = (SRC / 'app.py').read_text(encoding='utf-8')

    def test_warm_whisper_does_not_wait_for_the_model_lock(self):
        self.assertIn('if self.engine and not self._warm_server_ready():', self.app)
        self.assertIn("if getattr(self,'prewarm_only',False):return False", self.app)

    def test_warm_check_follows_the_running_server(self):
        import app as app_module
        from types import SimpleNamespace
        w = SimpleNamespace(prewarm_only=False, cfg={'voice_backend': 'auto'}, _path=lambda k: 'C:/x/' + k)
        ready = app_module.WhisperTranscriptionWorker._warm_server_ready
        with patch.object(app_module, 'reuse_warm_cuda_whisper', return_value=('cuda', 'warm', 4)):
            self.assertTrue(ready(w))
            w.prewarm_only = True
            self.assertFalse(ready(w), 'the prewarm itself loads, so it takes the lock')
        w.prewarm_only = False
        with patch.object(app_module, 'reuse_warm_cuda_whisper', return_value=(None, 'cold', 0)):
            self.assertFalse(ready(w))
        with patch.object(app_module, 'reuse_warm_cuda_whisper', side_effect=RuntimeError('x')):
            self.assertFalse(ready(w))


if __name__ == '__main__':
    unittest.main()
