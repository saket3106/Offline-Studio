"""Live Voice accuracy and partial transcripts (2026-11-28).

- The chat model is told its input is a speech transcript that may contain misheard words.
- The final Whisper decode uses beam search 5 and the end of the previous reply as context
  (measured on 162 synthetic clips: English WER 2.95% -> 2.01%, about +60 ms).
- Partial transcripts may delay the final by at most OVERLAP_MS (owner 2026-11-29: live words like dictation).
"""
import struct
import unittest
from pathlib import Path

import live_voice as lv

SRC = Path(__file__).resolve().parents[1]


def tone(seconds, amp, rate=16000):
    import math
    return b''.join(struct.pack('<h', int(amp * math.sin(i * .2))) for i in range(int(seconds * rate)))


class PolicyTests(unittest.TestCase):
    def policy(self, **cfg):
        p = lv.PartialTranscriptPolicy(cfg)
        p.note_latency(300)
        return p

    def test_budget_follows_the_pause_setting(self):
        self.assertEqual(lv.PartialTranscriptPolicy({'voice_end_silence': 'balanced'}).budget_ms, 700 - 150 - 60)
        self.assertEqual(lv.PartialTranscriptPolicy({'voice_end_silence': 'patient'}).budget_ms, 1100 - 150 - 60)
        self.assertEqual(lv.PartialTranscriptPolicy({'voice_end_silence': 'quick'}).budget_ms, 500 - 150 - 60)

    def test_starts_only_while_speaking_with_enough_audio(self):
        p = self.policy()
        self.assertTrue(p.should_start(10, 2.0, True))
        self.assertFalse(p.should_start(10, 2.0, False), 'quiet tail: the final may be about to start')
        self.assertFalse(p.should_start(10, 0.4, True), 'too little audio')
        self.assertTrue(p.should_start(10, 0.7, True), 'words show from the first second')
        self.assertFalse(p.should_start(10, 25, True), 'too long')
        self.assertFalse(p.should_start(10, 2.0, True, final_pending=True))

    def test_one_at_a_time_and_spaced(self):
        p = self.policy()
        p.started(10)
        self.assertFalse(p.should_start(11, 3, True), 'one partial in flight')
        p.finished(250)
        self.assertFalse(p.should_start(10.3, 3, True), 'too soon after the last one')
        self.assertTrue(p.should_start(11, 3, True))

    def test_never_without_timing_evidence_or_when_too_slow(self):
        p = lv.PartialTranscriptPolicy({})
        self.assertTrue(p.should_start(10, 2, True), 'no timing yet: the first partial measures it')
        p.note_latency(800)
        self.assertTrue(p.should_start(10, 2, True), 'large-v3 partials (800 ms) overrun the 490 ms budget by < OVERLAP_MS')
        p.note_latency(900)
        self.assertFalse(p.should_start(10, 2, True), 'too slow: would hold the final back too long')
        q = lv.PartialTranscriptPolicy({'voice_end_silence': 'patient'})
        q.note_latency(1200)
        self.assertTrue(q.should_start(10, 2, True))

    def test_final_timing_seeds_the_estimate_until_partials_are_timed(self):
        p = lv.PartialTranscriptPolicy({})
        p.note_final_latency(600)
        self.assertAlmostEqual(p.expected_ms(), 360)
        self.assertTrue(p.should_start(10, 2, True), 'a 600 ms beam final means a ~360 ms partial')
        p.note_final_latency(1600)
        self.assertFalse(p.should_start(10, 2, True))
        p.note_latency(300)
        self.assertEqual(p.expected_ms(), 300, 'real partial timings win')

    def test_off_in_final_only_mode(self):
        p = self.policy(voice_transcription_mode='final')
        self.assertFalse(p.enabled)
        self.assertFalse(p.should_start(10, 2, True))

    def test_overlap_with_the_final_stops_partials_only_when_they_keep_delaying_it(self):
        p = self.policy()
        p.started(10)
        self.assertTrue(p.final_started())
        p.finished(300)
        self.assertTrue(p.should_start(20, 3, True), 'fast partials: an overlap costs nothing worth stopping for')
        slow = lv.PartialTranscriptPolicy({})
        slow.note_latency(800)
        for i in range(slow.MAX_OVERLAPS):
            self.assertTrue(slow.should_start(20 + i, 3, True))
            slow.started(20 + i); slow.final_started(); slow.finished(800)
        self.assertFalse(slow.should_start(40, 3, True))
        self.assertTrue(slow.stopped)
        q = self.policy()
        self.assertFalse(q.final_started())
        self.assertTrue(q.should_start(20, 3, True))

    def test_tail_is_voiced(self):
        speech = tone(1.5, 6000)
        self.assertTrue(lv.tail_is_voiced(speech, 16000))
        self.assertFalse(lv.tail_is_voiced(speech + tone(.3, 80), 16000))
        self.assertFalse(lv.tail_is_voiced(tone(1.5, 60), 16000), 'room noise only')
        self.assertFalse(lv.tail_is_voiced(b'', 16000))


class ContextTests(unittest.TestCase):
    def test_reply_context_is_plain_and_bounded(self):
        text = '**Sure.** See [docs](http://example.test/a) and ```print(1)``` use Postgres or SQLite.'
        self.assertEqual(lv.reply_context(text), 'Sure. See docs and use Postgres or SQLite.')
        long = ' '.join(['word%d' % i for i in range(200)])
        out = lv.reply_context(long)
        self.assertLessEqual(len(out), lv.REPLY_CONTEXT_CHARS)
        self.assertTrue(out.endswith('word199') and long.endswith(out), 'keeps the end, cut at a word')

    def test_decode_prompt_puts_context_first(self):
        self.assertEqual(lv.decode_prompt('You could use Postgres.', 'Spotify, Steam.'), 'You could use Postgres. Spotify, Steam.')
        self.assertEqual(lv.decode_prompt('', 'Spotify.'), 'Spotify.')

    def test_echoes_context(self):
        ctx = 'You could store this in SQLite or in Postgres.'
        self.assertTrue(lv.echoes_context('store this in SQLite', ctx))
        self.assertFalse(lv.echoes_context('the one with Postgres', ctx))
        self.assertFalse(lv.echoes_context('in Postgres', ctx), 'short answers are real answers')


class AppWiringTests(unittest.TestCase):
    app = (SRC / 'app.py').read_text(encoding='utf-8')

    def test_model_is_told_it_hears_speech(self):
        self.assertIn('misheard', lv.SPEECH_TRANSCRIPT_NOTE)
        self.assertIn("+SPEECH_TRANSCRIPT_NOTE+", self.app)

    def test_final_uses_beam_and_context_on_gpu(self):
        self.assertIn("if self.metrics.get('selectedBackend')=='cuda':fields.update(beam_size=str(DECODE_BEAM),best_of=str(DECODE_BEAM))", self.app)
        self.assertIn("worker.context=self._voice_reply_context()", self.app)
        self.assertEqual(lv.DECODE_BEAM, 5)

    def test_partials_never_start_a_server_and_report_overlap(self):
        self.assertIn("key[3]!='cuda':return", self.app)
        self.assertIn("partialOverlapped=overlapped", self.app)
        self.assertIn("self.voicePartialReady.connect(self._voice_partial_ready,Qt.QueuedConnection)", self.app)


if __name__ == '__main__':
    unittest.main()
