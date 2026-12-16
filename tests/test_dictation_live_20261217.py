"""Dictation shows the words while they are spoken (dictation_live)."""
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import Mock, patch

import numpy as np

import app
import live_voice as lv
from dictation_live import LiveDictation, join, quiet_cut

RATE = 16000


def voice(seconds):
    t = np.arange(int(seconds * RATE)) / RATE
    return (np.sin(t * 2 * np.pi * 220) * 6000).astype('<i2').tobytes()


def quiet(seconds):
    return b'\0\0' * int(seconds * RATE)


class LiveDictationTests(unittest.TestCase):
    def setUp(self):
        self.pcm, self.on, self.heard, self.shown, self.answers, self.parts = b'', True, [], [], [], []

        def decode(pcm, rate, before, piece):
            self.heard.append((len(pcm) / 2 / rate, before))
            return self.answers.pop(0) if self.answers else None
        self.live = LiveDictation(lambda: (self.pcm, RATE) if self.on else None, decode, lambda text, part: (self.shown.append(text), self.parts.append(part)))

    def test_words_grow_while_speaking(self):
        self.pcm = voice(1); self.answers = ['Write a', 'Write a letter']
        self.assertTrue(self.live.step())
        self.pcm += voice(.1); self.live.step()          # too little new sound
        self.pcm += voice(.5); self.live.step()
        self.assertEqual((self.shown, len(self.heard)), (['Write a', 'Write a letter'], 2))

    def test_a_pause_settles_what_was_said(self):
        self.pcm = voice(13); self.answers = ['Dear team.', 'See you soon']
        self.live.step()
        self.pcm += quiet(1); self.live.step()
        self.pcm += voice(1); self.live.step()
        self.assertEqual(self.shown[-1], 'Dear team. See you soon')
        self.assertLess(self.heard[-1][0], 1.5)          # only the new sentence was read again
        self.assertEqual(self.heard[-1][1], 'Dear team.')

    def test_a_short_sentence_is_read_again_as_a_whole_after_a_pause(self):
        self.pcm = voice(2); self.answers = ['I want a track', 'I want the transcription like this']
        self.live.step(); self.pcm += quiet(1); self.live.step(); self.pcm += voice(1); self.live.step()
        self.assertEqual((self.shown[-1], self.heard[-1]), ('I want the transcription like this', (4.0, '')))

    def test_a_guessed_full_stop_is_not_shown_until_the_pause(self):
        self.pcm = voice(13); self.answers = ['Could we meet?', 'Could we meet on Thursday?', 'Yes']
        self.live.step(); self.pcm += voice(.5); self.live.step()
        self.assertEqual(self.shown, ['Could we meet', 'Could we meet on Thursday'])
        self.pcm += quiet(1); self.live.step(); self.pcm += voice(1); self.live.step()
        self.assertEqual(self.shown[-1], 'Could we meet on Thursday? Yes')

    def test_after_a_correction_only_new_speech_is_read(self):
        self.pcm = voice(2); self.answers = ['and now I stop', 'See I can correct']
        self.live.step(); self.live.keep(1)
        self.assertIsNone(self.live.rest(self.pcm + quiet(1), RATE))          # nothing more was said: nothing to recognise again
        self.pcm += voice(1); self.live.step()
        self.assertEqual((self.shown[-1], self.parts, self.heard[-1]), ('See I can correct', [0, 1], (1.0, '')))
        self.assertEqual(len(self.live.rest(self.pcm, RATE)), len(voice(1)) + RATE)

    def test_words_on_their_way_during_a_correction_are_dropped(self):
        self.pcm = voice(1); decode = self.live.decode; self.answers = ['and now']
        self.live.decode = lambda *a: (self.live.keep(1), decode(*a))[1]
        self.live.step()
        self.assertEqual((self.shown, self.live.words, self.live.read), ([], '', 0))

    def test_without_a_correction_the_final_pass_reads_everything(self):
        self.pcm = voice(1); self.answers = ['Hello']; self.live.step()
        self.assertEqual(self.live.rest(self.pcm, RATE), self.pcm)

    def test_silence_is_never_sent(self):
        self.pcm = quiet(3); self.live.step()
        self.assertEqual((self.heard, self.shown), ([], []))

    def test_server_not_ready_reads_everything_once_it_is(self):
        self.pcm = voice(1); self.live.step()
        self.pcm += voice(.05); self.answers = ['Hello there']; self.live.step()
        self.assertEqual(self.shown, ['Hello there'])

    def test_long_speech_without_a_pause_is_cut_at_its_quietest_moment(self):
        self.pcm = voice(18) + quiet(.1) + voice(3)
        self.answers = ['first part', 'second part']
        self.live.step(); self.live.step()
        self.assertAlmostEqual(self.heard[0][0], 18.05, delta=.15)
        self.assertEqual(self.shown[-1], 'first part second part')

    def test_nothing_is_shown_after_the_recording_ended(self):
        self.pcm = voice(1)
        decode = self.live.decode
        self.answers = ['too late']

        def ended(*args):
            self.on = False
            return decode(*args)
        self.live.decode = ended
        self.live.step()
        self.assertEqual(self.shown, [])
        self.assertFalse(self.live.step())

    def test_join_and_cut(self):
        self.assertEqual((join('', 'a'), join('a ', ' b'), join('a', '')), ('a', 'a b', 'a'))
        self.assertEqual(quiet_cut(voice(20), RATE) % 2, 0)


class SpeechBesideChat(unittest.TestCase):
    """Dictation puts speech on the graphics card and the chat model around it."""
    def backend(self, **more):
        made = NS(voice_turn_id='t', voice_lock=threading.Lock(), voice_recording=False, voice_audio=bytearray(), voice_sample_rate=RATE,
                  prewarm_whisper=Mock(), **more)
        return made

    def show(self, total, warm):
        made = self.backend()
        with patch('app.load_config', return_value={}), patch('integrated_runtime.total_cuda_memory', return_value=total), \
                patch('app.warm_whisper_backend', return_value=warm):
            app.App._show_dictated_words(made)
        return made.prewarm_whisper.call_args

    def test_room_is_made_on_an_8_gb_card_only(self):
        self.assertEqual(self.show(8 * 1024**3, None).kwargs, {'make_room': True, 'dictation': True})
        self.assertEqual(self.show(8 * 1024**3, 'cpu').kwargs, {'make_room': True, 'dictation': True})
        self.assertIsNone(self.show(8 * 1024**3, 'cuda'))
        self.assertEqual(self.show(4 * 1024**3, None).kwargs, {'make_room': False, 'dictation': True})
        self.assertIsNone(self.show(None, 'cpu'))

    def test_the_chat_model_comes_back_after_speech_took_its_place(self):
        for unloaded, early, back in ((True, False, 1), (True, True, 0), (False, False, 0)):
            worker = Mock(unloaded_chat=unloaded, dictation=True, chat_started_early=early)
            made = NS(sender=lambda: worker, voice_prewarm_worker=worker, voice_mode_active=False, preload_voice_chat=Mock())
            app.App._voice_prewarm_finished(made)
            self.assertEqual(made.preload_voice_chat.call_count, back)

    def test_the_language_is_asked_once_for_a_stretch_of_speech(self):
        made = NS(voice_turn_id='t', voice_lock=threading.Lock(), voice_recording=True, voice_audio=bytearray(voice(2)), voice_sample_rate=RATE,
                  prewarm_whisper=Mock(), voicePartialReady=Mock()); asked = []
        def words(pcm, rate, language, vocabulary, context, processor=False, spoken=None):
            asked.append((language, vocabulary.startswith(lv.DICTATION_HINT))); spoken.append('hi') if language == 'auto' else None
            return 'x', 1
        made._quick_words = words
        with patch('app.load_config', return_value={}), patch('integrated_runtime.total_cuda_memory', return_value=None), \
                patch('app.warm_whisper_backend', return_value='cuda'), patch('app.schedule_warm_whisper_stop'), patch('dictation_live.LiveDictation.begin', lambda live: live):
            app.App._show_dictated_words(made)
            made.dictation.step(); made.voice_audio += voice(1); made.dictation.step()
            made.dictation.keep(1); made.voice_audio += voice(1); made.dictation.step()
        self.assertEqual(asked, [('auto', True), ('hi', True), ('auto', True)])

    def test_the_hint_itself_is_never_written(self):
        server = Mock(); server.poll.return_value = None
        said = iter(['{"text":"A message typed by voice in the Offline Studio application"}', '{"text":"Hello\\n there"}'])
        with patch.dict(app._WARM_WHISPER, process=server, port=9, key=('s', 'm', 4, 'cuda')), patch('voice_transport.transcribe_request', side_effect=lambda *a, **k: next(said)):
            words = [app.App._quick_words(None, voice(1), RATE, 'en', lv.DICTATION_HINT, '')[0] for _ in range(2)]
        self.assertEqual(words, ['', 'Hello there'])

    def test_a_chat_load_right_after_dictation_leaves_speech_alone(self):
        for ago, stopped in ((10, 0), (900, 1)):
            made = NS(voice_mode_active=False, _dictated_at=time.monotonic() - ago)
            with patch('app.release_warm_whisper') as release, patch('app.warm_whisper_backend', return_value='cuda'):
                app.App._release_whisper_for_model(made, 'chat')
            self.assertEqual(release.call_count, stopped)


if __name__ == '__main__':
    unittest.main()
