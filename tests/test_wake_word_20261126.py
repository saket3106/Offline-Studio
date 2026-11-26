"""Phase 1 wake word: "Hey Studio" starts an Assistant voice session, "stop" ends it."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import app
from app import _WARM_WHISPER, schedule_warm_whisper_stop, wake_model_path
from live_voice import LiveVoiceSession, strip_wake_phrase, wake_exit_command, wake_match, wake_veto


class WakeMatchTests(unittest.TestCase):
    def test_wake_phrase_variants_are_heard(self):
        for text in ('Hey Studio.', 'Hey, Studio!', 'hey studio', 'Hi Studio', 'Okay Studio', 'Hey Stereo.', 'Studio?', 'Um, hey Studio.', 'High Studio.', 'HeyStudio OpenChrome.', 'iStudio.', 'A studio.', 'Yes Studio.', 'His studio, his studio.', 'In studio'):
            with self.subTest(text=text):
                self.assertTrue(wake_match(text)[0])

    def test_command_in_the_same_breath_is_kept(self):
        self.assertEqual(wake_match('Hi Studio, what time is it?'), (True, 'what time is it'))
        self.assertEqual(wake_match('Hey Studio. Open Notepad.')[1], 'Open Notepad')
        self.assertEqual(wake_match('Hey Studio. Hey Studio.'), (True, ''))
        self.assertEqual(wake_match('Hey Studio, hey studio, open notepad')[1], 'open notepad')

    def test_ordinary_speech_does_not_wake(self):
        for text in ('The studio is closed today.', 'Hey Siri', 'I went to the studio', 'Hey there', 'Thanks for watching!', '', '[BLANK_AUDIO]', 'Visual Studio Code is open', 'A studio apartment is cheaper', 'I studio hard', 'Hey, Sudo.', 'Yes, studio time is booked', 'This studio is great', 'Peace to you.', '(coughing)'):
            with self.subTest(text=text):
                self.assertFalse(wake_match(text)[0])

    def test_second_listen_vetoes_greetings_to_someone_else(self):
        for text in ('Hey Siri.', 'Hey Stewart.', 'Hey, pseudo!', 'Hey, Sudong.', 'Hey, Silhouee!'):
            with self.subTest(text=text):
                self.assertTrue(wake_veto(text))
        # The owner's own "Hey Studio" heard without the prompt, and studio-like spellings, never veto.
        for text in ('Peace to you.', 'Yes, Goodio.', 'His studio, his studio.', 'Hey Stoodyo', 'Hey Studio.', '(coughing)', ''):
            with self.subTest(text=text):
                self.assertFalse(wake_veto(text))

    def test_strip_wake_phrase(self):
        self.assertEqual(strip_wake_phrase('Hey Studio, what is the weather?').strip(' ,.?'), 'what is the weather')
        self.assertEqual(strip_wake_phrase('What is the weather?'), 'What is the weather?')
        self.assertEqual(strip_wake_phrase('Hey Studio.').strip(' ,.?!'), '')

    def test_exit_words(self):
        for text in ('Stop.', 'stop', "That's all.", 'Thank you.', 'Never mind', 'Goodbye.'):
            with self.subTest(text=text):
                self.assertTrue(wake_exit_command(text))
        for text in ('Stop the music', 'Thank you, now explain step two', 'What time is it?'):
            with self.subTest(text=text):
                self.assertFalse(wake_exit_command(text))

    def test_session_carries_the_wake_flag_and_resets_on_close(self):
        live = LiveVoiceSession(lambda *_: None)
        live.start('chat-1')
        live.wake = True
        self.assertTrue(live.snapshot()['wake'])
        live.close()
        self.assertFalse(live.wake)
        self.assertFalse(live.snapshot()['wake'])

    def test_a_manual_session_never_inherits_the_wake_flag(self):
        live = LiveVoiceSession(lambda *_: None)
        live.wake = True
        live.start('chat-1')
        self.assertFalse(live.snapshot()['wake'])


class WakeModelTests(unittest.TestCase):
    def test_small_model_next_to_the_main_model_is_found(self):
        with tempfile.TemporaryDirectory() as folder:
            main = Path(folder, 'ggml-large-v3-turbo-q5_0.bin'); main.write_bytes(b'x')
            self.assertIsNone(wake_model_path({'voice_model_path': str(main)}) if not any((app.APP_DIR.parent / 'Models' / 'Whisper' / n).is_file() for n in app.WAKE_MODEL_NAMES) else None)
            small = Path(folder, 'ggml-tiny.en-q8_0.bin'); small.write_bytes(b'x')
            self.assertEqual(wake_model_path({'voice_model_path': str(main)}), small)

    def test_explicit_wake_model_wins(self):
        with tempfile.TemporaryDirectory() as folder:
            chosen = Path(folder, 'my-wake.bin'); chosen.write_bytes(b'x')
            self.assertEqual(wake_model_path({'wake_model_path': str(chosen)}), chosen)

    def test_pinned_whisper_is_not_stopped(self):
        with patch.dict(_WARM_WHISPER, {'pinned': True, 'process': MagicMock(), 'timer': None, 'lock': threading.RLock()}):
            self.assertFalse(schedule_warm_whisper_stop(60))


class WakeCheckTests(unittest.TestCase):
    def _backend(self):
        backend = MagicMock(); backend.voice_mode_active = False; backend.frontend_bridge = MagicMock()
        backend.emit_frontend = MagicMock()
        return backend

    def test_wake_check_reports_heard_and_command_without_keeping_audio(self):
        backend = self._backend(); done = MagicMock()
        server = MagicMock(); server.is_file.return_value = True
        with patch.object(app.WhisperTranscriptionWorker, '_path', return_value=server), \
             patch.object(app, 'ensure_wake_whisper', return_value=4321), \
             patch.object(app, 'load_config', return_value={}), \
             patch('voice_transport.transcribe_request', return_value=json.dumps({'text': 'Hey Studio, what time is it?'})) as request:
            event = app.App.wake_check(backend, 'wake-1', b'\x00\x00' * 16000, 16000, done)
        self.assertEqual((event['wake'], event['command'], event['engine'], event['id']), (True, 'what time is it', 'small', 'wake-1'))
        bodies = [c.args[1] for c in request.call_args_list]
        self.assertEqual(len(bodies), 2)  # prompted listen, then the confirming listen without the prompt
        self.assertIn(b'Hey Studio.', bodies[0]); self.assertNotIn(b'name="prompt"', bodies[1])
        done.assert_called_once()
        backend.emit_frontend.assert_called_once_with(event)

    def test_a_sound_alike_is_cancelled_by_the_second_listen(self):
        backend = self._backend(); server = MagicMock(); server.is_file.return_value = True
        answers = iter([json.dumps({'text': 'Hey, Studio E!'}), json.dumps({'text': 'Hey Siri.'})])
        with patch.object(app.WhisperTranscriptionWorker, '_path', return_value=server),              patch.object(app, 'ensure_wake_whisper', return_value=4321),              patch.object(app, 'load_config', return_value={}),              patch('voice_transport.transcribe_request', side_effect=lambda *a, **k: next(answers)):
            event = app.App.wake_check(backend, 'wake-4', b'\x00\x00' * 16000, 16000)
        self.assertFalse(event['wake']); self.assertEqual(event['command'], '')

    def test_no_second_listen_when_the_first_did_not_wake(self):
        backend = self._backend(); server = MagicMock(); server.is_file.return_value = True
        with patch.object(app.WhisperTranscriptionWorker, '_path', return_value=server),              patch.object(app, 'ensure_wake_whisper', return_value=4321),              patch.object(app, 'load_config', return_value={}),              patch('voice_transport.transcribe_request', return_value=json.dumps({'text': 'What is for dinner?'})) as request:
            event = app.App.wake_check(backend, 'wake-5', b'\x00\x00' * 16000, 16000)
        self.assertFalse(event['wake']); self.assertEqual(request.call_count, 1)

    def test_without_any_whisper_it_asks_for_a_prewarm_and_reports_not_ready(self):
        backend = self._backend(); server = MagicMock(); server.is_file.return_value = True
        with patch.object(app.WhisperTranscriptionWorker, '_path', return_value=server), \
             patch.object(app, 'ensure_wake_whisper', return_value=None), \
             patch.object(app, 'load_config', return_value={}), \
             patch.dict(_WARM_WHISPER, {'process': None, 'port': None, 'timer': None, 'pinned': False, 'lock': threading.RLock()}):
            event = app.App.wake_check(backend, 'wake-2', b'\x00\x00' * 1600, 16000)
            self.assertTrue(_WARM_WHISPER['pinned'])
        self.assertFalse(event['ready']); self.assertFalse(event['wake']); self.assertEqual(event['engine'], '')
        backend.frontend_bridge.assistantMainCall.emit.assert_called_once()

    def test_errors_are_reported_not_raised(self):
        backend = self._backend()
        with patch.object(app, 'load_config', side_effect=OSError('disk')):
            event = app.App.wake_check(backend, 'wake-3', b'\x00\x00', 16000)
        self.assertFalse(event['ready']); self.assertIn('disk', event['error'])


class WakeContractTests(unittest.TestCase):
    def test_bridge_contract_lists_the_wake_methods_and_events(self):
        source = (Path(app.__file__).parent / 'contracts' / 'bridge.py').read_text(encoding='utf-8')
        for name in ("M('startWakeVoice'", "M('setWakeWord'", "M('checkWakeWord'", "E('wakeResult'", "E('wakeWord'"):
            self.assertIn(name, source)


if __name__ == '__main__':
    unittest.main()
