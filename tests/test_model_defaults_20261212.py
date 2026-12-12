"""Built-in defaults name models Offline Studio installs; older gpt-oss profiles keep their model name (2026-12-12)."""
import unittest
from unittest import mock

import integrated_runtime as ir
from app import flux_step_distilled


class ModelDefaults(unittest.TestCase):
    def load(self, saved):
        with mock.patch.object(ir, '_saved_config', return_value=saved):
            return ir.load_config()

    def test_defaults_name_installed_models(self):
        self.assertEqual(ir.DEFAULT_CONFIG['chat_model'], 'Qwen3.5-9B')
        self.assertEqual(ir.DEFAULT_CONFIG['gpt_oss_gguf'], 'Qwen3.5-9B-Q4_K_M.gguf')
        self.assertEqual(ir.DEFAULT_CONFIG['flux_model'], 'flux-2-klein-9b-Q4_K_M.gguf')
        self.assertTrue(flux_step_distilled(ir.DEFAULT_CONFIG['flux_model']))

    def test_empty_profile_takes_defaults(self):
        cfg = self.load({})
        self.assertEqual((cfg['chat_model'], cfg['gpt_oss_gguf']), ('Qwen3.5-9B', 'Qwen3.5-9B-Q4_K_M.gguf'))

    def test_old_gpt_oss_profile_keeps_its_name(self):
        cfg = self.load({'chat_model': 'gpt-oss-20b-local', 'gpt_oss_gguf': r'C:\Models\Chat\gpt-oss-20b-MXFP4.gguf'})
        self.assertEqual(cfg['chat_model'], 'openai/gpt-oss-20b')

    def test_old_profile_without_gpt_oss_file_takes_default_name(self):
        cfg = self.load({'chat_model': 'gpt-oss-20b-local'})
        self.assertEqual(cfg['chat_model'], 'Qwen3.5-9B')

    def test_saved_choice_wins(self):
        cfg = self.load({'chat_model': 'Gemma 4 E4B', 'gpt_oss_gguf': 'gemma-4-e4b-it-Q4_K_M.gguf'})
        self.assertEqual((cfg['chat_model'], cfg['gpt_oss_gguf']), ('Gemma 4 E4B', 'gemma-4-e4b-it-Q4_K_M.gguf'))


if __name__ == '__main__':
    unittest.main()
