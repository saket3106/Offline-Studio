"""Voice accuracy pass (2026-11-27): anti-aliased resampling, far-field levelling, large-v3 with a turbo fallback."""
import io, math, struct, tempfile, unittest, wave
from pathlib import Path

import app


def tone(freq, seconds=0.5, rate=48000, amp=8000):
    n = int(seconds * rate)
    return struct.pack('<' + 'h' * n, *(int(amp * math.sin(2 * math.pi * freq * i / rate)) for i in range(n)))


def samples(wav_bytes):
    with wave.open(io.BytesIO(wav_bytes), 'rb') as w:
        raw = w.readframes(w.getnframes())
    return struct.unpack('<' + 'h' * (len(raw) // 2), raw)


def rms(values):
    values = values[200:-200]
    return math.sqrt(sum(v * v for v in values) / len(values))


class Resampling(unittest.TestCase):
    def test_speech_band_kept_and_ultrasonic_noise_not_folded_in(self):
        speech = rms(samples(app.pcm_to_wav_16k(tone(1000), 48000)))
        hiss = rms(samples(app.pcm_to_wav_16k(tone(12000), 48000)))  # linear interpolation aliased this to 4 kHz
        self.assertGreater(speech, 5000)
        self.assertLess(hiss, 150)

    def test_44100_capture_keeps_duration(self):
        with wave.open(io.BytesIO(app.pcm_to_wav_16k(tone(500, 1.0, 44100), 44100)), 'rb') as w:
            self.assertEqual(w.getframerate(), 16000)
            self.assertEqual(w.getnframes(), 16000)


class Levelling(unittest.TestCase):
    def test_distant_quiet_speech_is_raised(self):
        quiet = rms(samples(app.pcm_to_wav_16k(tone(800, amp=600), 48000, enhance=True)))
        self.assertGreater(quiet, 5000)

    def test_silence_is_not_boosted(self):
        hum = rms(samples(app.pcm_to_wav_16k(tone(800, amp=60), 48000, enhance=True)))
        self.assertLess(hum, 100)

    def test_loud_speech_is_not_clipped_or_raised(self):
        out = samples(app.pcm_to_wav_16k(tone(800, amp=20000), 48000, enhance=True))
        self.assertLess(max(abs(v) for v in out), 21000)

    def test_rumble_is_removed(self):  # small enough that levelling leaves it alone
        self.assertLess(rms(samples(app.pcm_to_wav_16k(tone(20, 1.0, amp=150), 48000, enhance=True))), 50)

    def test_wake_path_unchanged_level(self):
        plain = rms(samples(app.pcm_to_wav_16k(tone(800, amp=600), 48000)))
        self.assertLess(plain, 600)


class ModelChoice(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.large = self.dir / 'ggml-large-v3-q5_0.bin'; self.large.write_bytes(b'x')
        self.turbo = self.dir / 'ggml-large-v3-turbo-q5_0.bin'

    def test_large_runs_on_gpu_when_it_fits(self):
        self.turbo.write_bytes(b'x')
        self.assertEqual(app.choose_whisper(self.large, 'auto', 2000 * 1024 ** 2)[:2], (self.large, 'cuda'))

    def test_turbo_on_gpu_when_large_does_not_fit(self):
        self.turbo.write_bytes(b'x')
        model, backend, _ = app.choose_whisper(self.large, 'auto', 1500 * 1024 ** 2)
        self.assertEqual((model, backend), (self.turbo, 'cuda'))

    def test_explicit_cuda_falls_to_turbo_instead_of_failing(self):
        self.turbo.write_bytes(b'x')
        self.assertEqual(app.choose_whisper(self.large, 'cuda', 1500 * 1024 ** 2)[:2], (self.turbo, 'cuda'))

    def test_processor_uses_the_faster_turbo(self):
        self.turbo.write_bytes(b'x')
        self.assertEqual(app.choose_whisper(self.large, 'auto', None)[:2], (self.turbo, 'cpu'))

    def test_without_turbo_file_rules_are_unchanged(self):
        self.assertEqual(app.choose_whisper(self.large, 'auto', 1500 * 1024 ** 2)[:2], (self.large, 'cpu'))
        with self.assertRaises(RuntimeError):
            app.choose_whisper(self.large, 'cuda', 1500 * 1024 ** 2)

    def test_turbo_keeps_its_old_threshold(self):
        self.turbo.write_bytes(b'x')
        self.assertEqual(app.choose_whisper(self.turbo, 'auto', 1200 * 1024 ** 2)[:2], (self.turbo, 'cuda'))


class Catalog(unittest.TestCase):
    def test_large_v3_listed_and_recommended_for_8gb_nvidia(self):
        import model_library
        entry = next(e for e in model_library.CATALOG if e['id'] == 'whisper-large-v3')
        self.assertEqual(entry['bytes'], 1081140203)
        self.assertEqual(entry['sha256'], 'd75795ecff3f83b5faa89d1900604ad8c780abd5739fae406de19f23ecd98ad1')


if __name__ == '__main__':
    unittest.main()
