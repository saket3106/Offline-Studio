"""Voice works on every PC with the speech models that ship (owner 2026-12-15): turbo on an NVIDIA card, small elsewhere."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock

import app
import model_library as ml

MIB = 1024 ** 2
TURBO, SMALL, LARGE = 'ggml-large-v3-turbo-q5_0.bin', 'ggml-small-q5_1.bin', 'ggml-large-v3-q5_0.bin'


class SpeechModelChoice(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(); self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for name in (TURBO, SMALL): (self.root / name).write_bytes(b'x')

    def test_turbo_on_the_card_and_small_on_the_processor(self):
        turbo = self.root / TURBO
        self.assertEqual(app.choose_whisper(turbo, 'auto', 4000 * MIB)[:2], (turbo, 'cuda'))
        for free in (None, 300 * MIB):  # no NVIDIA card, or one that is full
            self.assertEqual(app.choose_whisper(turbo, 'auto', free)[:2], (self.root / SMALL, 'cpu'))
        self.assertEqual(app.choose_whisper(turbo, 'cpu', 4000 * MIB)[:2], (self.root / SMALL, 'cpu'))
        self.assertEqual(app.choose_whisper(self.root / LARGE, 'auto', None)[:2], (self.root / SMALL, 'cpu'))

    def test_a_model_the_person_chose_for_the_processor_stays(self):
        base = self.root / 'ggml-base.en-q5_1.bin'; base.write_bytes(b'x')
        self.assertEqual(app.choose_whisper(base, 'auto', None)[:2], (base, 'cpu'))
        self.assertEqual(app.present_whisper_model(self.root / 'missing.bin'), self.root / 'missing.bin')

    def test_the_portable_zip_without_turbo_still_hears_you(self):
        (self.root / TURBO).unlink()
        self.assertEqual(app.present_whisper_model(self.root / TURBO), self.root / SMALL)

    def test_only_small_on_the_processor_gets_a_shorter_window(self):
        self.assertEqual(app.whisper_audio_ctx(self.root / SMALL, 'cpu', 3), 768)
        self.assertGreaterEqual(app.whisper_audio_ctx(self.root / SMALL, 'cpu', 20), 20 * 50)
        self.assertIsNone(app.whisper_audio_ctx(self.root / SMALL, 'cpu', 29.5))
        self.assertIsNone(app.whisper_audio_ctx(self.root / SMALL, 'cuda', 3))
        self.assertIsNone(app.whisper_audio_ctx(self.root / TURBO, 'cpu', 3))  # turbo loops with a short window

    def test_live_voice_can_go_back_to_the_chat_model(self):
        saved = {}
        ml.ModelLibrary(MagicMock()).action({'operation': 'useAssistant', 'id': ''}, MagicMock(), None, None, save_settings=saved.update)
        self.assertEqual(saved, {'assistant_model': ''})


if __name__ == '__main__':
    unittest.main()
