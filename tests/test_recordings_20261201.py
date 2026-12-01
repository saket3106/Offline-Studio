"""Recordings (2026-12-01): attached audio/video becomes a timestamped transcript on this PC, then a normal document
answer. Pure helpers are tested directly; decoding uses a WAV written by the test (no microphone, no speakers)."""
import array
import math
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

from recordings.transcript import (DEFAULT_PROMPT, RATE, chunk_bounds, clock, is_audio, recording_prompt,
                                   timed_lines, transcript_markdown, transcript_path)

SOURCE = Path(__file__).resolve().parents[1]


def tone_with_gaps(seconds, gaps, rate=RATE):
    """A loud tone with silent stretches at the given (start, end) seconds."""
    samples = array.array('h')
    for i in range(int(seconds * rate)):
        t = i / rate
        quiet = any(a <= t < b for a, b in gaps)
        samples.append(0 if quiet else int(12000 * math.sin(2 * math.pi * 220 * t)))
    return samples.tobytes()


class TranscriptHelperTests(unittest.TestCase):
    def test_audio_and_video_files_count_as_recordings(self):
        for name in ('memo.mp3', 'Lecture.M4A', 'call.wav', 'talk.mp4', 'clip.webm', 'notes.flac'):
            self.assertTrue(is_audio(name), name)
        for name in ('report.pdf', 'photo.png', 'data.csv', '', None):
            self.assertFalse(is_audio(name), name)

    def test_long_audio_is_cut_at_a_pause_and_covers_everything(self):
        pcm = tone_with_gaps(25, [(8.0, 8.6), (17.2, 17.8)])
        bounds = chunk_bounds(pcm, target=10, search=4)
        self.assertEqual(bounds[0][0], 0)
        self.assertEqual(bounds[-1][1], len(pcm) // 2)
        for (_, end), (start, _) in zip(bounds, bounds[1:]):
            self.assertEqual(end, start)  # no gap, no overlap
        self.assertTrue(8.0 <= bounds[0][1] / RATE <= 8.6, bounds[0][1] / RATE)  # cut inside the silence
        self.assertEqual(chunk_bounds(tone_with_gaps(3, []), target=10), [(0, 3 * RATE)])
        self.assertEqual(chunk_bounds(b''), [])

    def test_transcript_has_timestamped_paragraphs(self):
        pieces = [(0.0, 'ignored', [{'start': 0.0, 'text': ' Hello  team.'}, {'start': 50.0, 'text': 'Budget next.'}]),
                  (120.0, 'Second chunk without segments.', [])]
        self.assertEqual(timed_lines(pieces), [(0.0, 'Hello team.'), (50.0, 'Budget next.'), (120.0, 'Second chunk without segments.')])
        text = transcript_markdown('call.mp3', pieces, 3725)
        self.assertIn('# Transcript: call.mp3', text)
        self.assertIn('Length: 1:02:05.', text)
        self.assertIn('[00:00] Hello team.', text)
        self.assertIn('[00:50] Budget next.', text)
        self.assertIn('[02:00] Second chunk without segments.', text)
        self.assertIn('No speech was found', transcript_markdown('x.wav', [(0, '', [])], 3))
        self.assertEqual(clock(59.9), '00:59')
        whisper_cpp = [(10.0, '', [{'offsets': {'from': 2500}, 'text': 'Offsets work.'}])]
        self.assertEqual(timed_lines(whisper_cpp), [(12.5, 'Offsets work.')])

    def test_prompt_and_file_names(self):
        self.assertEqual(recording_prompt('  '), DEFAULT_PROMPT)
        self.assertEqual(recording_prompt('What did Tom agree to?'), 'What did Tom agree to?')
        with tempfile.TemporaryDirectory() as folder:
            first = transcript_path(folder, r'C:\x\Team call: 1-12?.mp3')
            self.assertEqual(first.name, 'Team call 1-12 transcript.md')
            first.write_text('x', encoding='utf-8')
            self.assertEqual(transcript_path(folder, 'Team call: 1-12?.mp3').name, 'Team call 1-12 transcript 2.md')


@unittest.skipUnless(sys.platform == 'win32', 'Qt Multimedia FFmpeg backend check runs on Windows')
class DecodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtCore import QCoreApplication
        cls.qt = QCoreApplication.instance() or QCoreApplication([])

    def test_stereo_44k_wav_decodes_to_16k_mono(self):
        from recordings.decode import decode_audio
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'stereo.wav'
            frames = array.array('h')
            for i in range(44100 * 2):
                value = int(8000 * math.sin(2 * math.pi * 440 * i / 44100))
                frames.extend((value, value))
            with wave.open(str(path), 'wb') as out:
                out.setnchannels(2); out.setsampwidth(2); out.setframerate(44100); out.writeframes(frames.tobytes())
            pcm = decode_audio(path)
            self.assertAlmostEqual(len(pcm) / 2 / RATE, 2.0, delta=0.05)
            with self.assertRaises(RuntimeError):
                decode_audio(Path(folder) / 'missing.mp3')
            broken = Path(folder) / 'broken.mp3'
            broken.write_bytes(b'not audio at all' * 100)
            with mock.patch('recordings.decode.FIRST_AUDIO_SECONDS', 2), self.assertRaises(RuntimeError):
                decode_audio(broken)  # the decoder may stay silent on garbage: the watchdog ends it


class WiringTests(unittest.TestCase):
    def test_recordings_are_routed_transcribed_and_packaged(self):
        source = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn('if att and is_audio(att):self.recording(text,att);return', source)
        self.assertIn("worker.keep_segments=True", source)
        self.assertIn("'response_format':'verbose_json' if auto_language or keep else 'json'", source)
        self.assertIn("attachment=transcript if transcript and Path(transcript).is_file() else ''", source)
        spec = (SOURCE / 'Offline GPT.spec').read_text(encoding='utf-8')
        self.assertIn("'recordings', 'recordings.transcript', 'recordings.decode'", spec)
        release = (SOURCE / 'tools' / 'release_inplace.py').read_text(encoding='utf-8')
        self.assertIn('recordings/decode.py', release)


if __name__ == '__main__':
    unittest.main()
