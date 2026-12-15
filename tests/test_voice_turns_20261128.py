"""Live voice turn-taking 2026-11-28: the pause choice and sensitivity are real settings with safe defaults."""
from tests.page_source import page_source
import sys, unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))


class VoiceTurnSettingsTests(unittest.TestCase):
    def test_defaults(self):
        from integrated_runtime import DEFAULT_CONFIG
        self.assertEqual(DEFAULT_CONFIG['voice_end_silence'], 'balanced')
        self.assertEqual(DEFAULT_CONFIG['voice_vad_sensitivity'], 'medium')

    def test_save_settings_normalizes_unknown_values(self):
        text = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("if merged.get('voice_end_silence') not in ('quick','balanced','patient'):merged['voice_end_silence']='balanced'", text)
        self.assertIn("if merged.get('voice_vad_sensitivity') not in ('low','medium','high'):merged['voice_vad_sensitivity']='medium'", text)

    def test_frontend_reads_both_settings(self):
        src = SOURCE / 'frontend-source' / 'src'
        capture = (src / 'voiceCapture.js').read_text(encoding='utf-8')
        self.assertIn('cfg.voice_end_silence', capture)
        self.assertIn('cfg.voice_vad_sensitivity', capture)
        main = page_source()
        self.assertIn('session.endpoint.configure(endpointOptions(cfg))', main)
        self.assertNotIn('a turn ends after 1.5 seconds of silence', main)


if __name__ == '__main__':
    unittest.main()
