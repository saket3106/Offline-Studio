"""Live Voice keeps listening after a sound without words, and "Hey, Studio" is not mistaken for Whisper's own hint."""
import types
import unittest
from unittest import mock

import app
from live_voice import DICTATION_HINT, LIVE_HINT, echoes_prompt

NOTHING = 'Whisper did not detect speech. Try speaking closer to the microphone.'


class Live:
    active = True

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        return lambda *a: self.calls.append(name)


def window(live):
    sent = []
    worker = types.SimpleNamespace(metrics={'stages': {'STT_INFERENCE_MS': 5}})
    me = types.SimpleNamespace(
        live_voice_session=live, voice_turn_id='t', voice_profiles={'t': {'stages': {}}}, emit_frontend=sent.append,
        store=types.SimpleNamespace(workspace=mock.Mock()), _save_voice_profile=lambda t: None, _voice_sender_active=lambda w=None: worker)
    for name in ('voice_transcription_failed', '_voice_nothing_heard'):
        setattr(me, name, types.MethodType(getattr(app.App, name), me))
    return me, sent


class NothingHeard(unittest.TestCase):
    def test_a_call_listens_again_without_an_error(self):
        live = Live()
        me, sent = window(live)
        app.App._voice_error_received(me, NOTHING)
        self.assertEqual((live.calls, sent), (['retry'], []))
        self.assertEqual(me.voice_profiles['t']['status'], 'no_speech')
        me.store.workspace.finish.assert_called_once_with('t', 'cancelled', 'NO_SPEECH')

    def test_a_broken_speech_engine_is_still_reported(self):
        live = Live()
        me, _ = window(live)
        app.App._voice_error_received(me, 'The bundled Whisper runtime stopped')
        self.assertEqual(live.calls, ['turn_failed'])
        me.store.workspace.finish.assert_called_once_with('t', 'failure', 'TRANSCRIPTION_FAILED')

    def test_a_short_tap_on_the_microphone_says_what_to_do(self):
        me, sent = window(None)
        app.App._voice_error_received(me, NOTHING)
        self.assertIn('Click the microphone, speak', sent[-1]['message'])


class TheHintIsNotAnEcho(unittest.TestCase):
    def test_the_wake_phrase_is_heard(self):
        for hint in (LIVE_HINT, DICTATION_HINT):
            prompt = hint + 'Chrome, WhatsApp, Karan Aujla.'
            for said in ('Hey, Studio.', 'Hey, Offline Studio.', 'Hey Studio, Hey Studio.', 'Hey, Studio, application.'):
                self.assertFalse(echoes_prompt(said, prompt), said)
            self.assertTrue(echoes_prompt('WhatsApp, Karan Aujla.', prompt))
        self.assertFalse(echoes_prompt('Hey, Studio.', LIVE_HINT))


if __name__ == '__main__':
    unittest.main()
