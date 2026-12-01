"""Larger chat window per model (owner 2026-12-02 lifted the fixed 4096: "proceed with the second step").

The window is the largest step whose attention cache fits 640 MiB, read from the model file's own layout, and this
PC's free memory can still lower it. Web evidence grows with the window the answer will have."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import integrated_runtime as ir
from integrated_runtime import _local_memory_profile, model_chat_context
from intelligence_engine import citation_context, evidence_budget, evidence_scale
from model_runtime import chat_context_for, kv_bytes_per_token

GIB = 1024 ** 3
MODELS = Path(ir.__file__).resolve().parent.parent / 'Models' / 'Chat'

QWEN35_9B = {'general.architecture': 'qwen35', 'qwen35.block_count': 32, 'qwen35.context_length': 262144,
             'qwen35.attention.head_count': 16, 'qwen35.attention.head_count_kv': 4, 'qwen35.attention.key_length': 256,
             'qwen35.attention.value_length': 256, 'qwen35.full_attention_interval': 4}
GPT_OSS = {'general.architecture': 'gpt-oss', 'gpt-oss.block_count': 24, 'gpt-oss.context_length': 131072,
           'gpt-oss.attention.head_count': 64, 'gpt-oss.attention.head_count_kv': 8, 'gpt-oss.attention.key_length': 64,
           'gpt-oss.attention.value_length': 64, 'gpt-oss.attention.sliding_window': 128}
GEMMA4_E4B = {'general.architecture': 'gemma4', 'gemma4.block_count': 42, 'gemma4.context_length': 131072,
              'gemma4.attention.head_count': 8, 'gemma4.attention.head_count_kv': 2, 'gemma4.attention.key_length': 512,
              'gemma4.attention.value_length': 512, 'gemma4.attention.sliding_window': 512,
              'gemma4.attention.sliding_window_pattern': ([True] * 5 + [False]) * 7}
QWEN3_4B = {'general.architecture': 'qwen3', 'qwen3.block_count': 36, 'qwen3.context_length': 40960,
            'qwen3.attention.head_count': 32, 'qwen3.attention.head_count_kv': 8, 'qwen3.attention.key_length': 128,
            'qwen3.attention.value_length': 128}


class KvCostTests(unittest.TestCase):
    def test_cost_per_token_follows_the_layout(self):
        self.assertEqual(kv_bytes_per_token(QWEN35_9B), 32 * 1024)   # 8 of 32 layers keep attention memory
        self.assertEqual(kv_bytes_per_token(GPT_OSS), 24 * 1024)     # every other layer slides over 128 tokens
        self.assertEqual(kv_bytes_per_token(GEMMA4_E4B), 28 * 1024)  # 7 full-attention layers in the pattern
        self.assertEqual(kv_bytes_per_token(QWEN3_4B), 144 * 1024)   # dense: every layer
        self.assertIsNone(kv_bytes_per_token({}))
        self.assertIsNone(kv_bytes_per_token({'general.architecture': 'x', 'x.block_count': 4}))

    def test_window_is_the_largest_step_that_fits(self):
        self.assertEqual(chat_context_for(QWEN35_9B, 16384), 16384)
        self.assertEqual(chat_context_for(GPT_OSS, 16384), 16384)
        self.assertEqual(chat_context_for(GEMMA4_E4B, 16384), 16384)
        self.assertEqual(chat_context_for(QWEN3_4B, 16384), 4096)    # 16k would be 2.3 GB of cache
        self.assertEqual(chat_context_for(QWEN35_9B, 8192), 8192)    # the configured ceiling wins
        self.assertEqual(chat_context_for(QWEN35_9B, 999999), 16384)
        self.assertEqual(chat_context_for({**QWEN35_9B, 'qwen35.context_length': 8192}, 16384), 8192)
        self.assertEqual(chat_context_for({}, 16384), 4096)           # unknown layout: the verified 4096
        self.assertEqual(chat_context_for({}, 'junk'), 4096)
        self.assertEqual(chat_context_for(QWEN35_9B, 2048), 2048)

    def test_unreadable_model_keeps_4096(self):
        self.assertEqual(model_chat_context(Path(tempfile.gettempdir()) / 'missing-model.gguf', 16384), (4096, None))

    @unittest.skipUnless((MODELS / 'Qwen3.5-9B-Q4_K_M.gguf').is_file(), 'local model files only')
    def test_real_model_files(self):
        self.assertEqual(model_chat_context(MODELS / 'Qwen3.5-9B-Q4_K_M.gguf', 16384), (16384, 32 * 1024))
        if (MODELS / 'gemma-4-e4b-it-Q4_K_M.gguf').is_file():
            # The inspector keeps the per-layer pattern (a short boolean array) for this.
            self.assertEqual(model_chat_context(MODELS / 'gemma-4-e4b-it-Q4_K_M.gguf', 16384), (16384, 28 * 1024))
        if (MODELS / 'Qwen3-4B-Q4_K_M.gguf').is_file():
            self.assertEqual(model_chat_context(MODELS / 'Qwen3-4B-Q4_K_M.gguf', 16384)[0], 4096)


class MemoryProfileTests(unittest.TestCase):
    def profile(self, available, gpu_free=None, commit=40, kv=32 * 1024, profile='balanced'):
        memory = {'total': 16 * GIB, 'available': int(available * GIB), 'pagefile_available': int(commit * GIB)}
        return _local_memory_profile(memory, 16384, hardware_profile=profile, gpu_free=gpu_free, kv_bytes=kv)

    def test_graphics_card_with_room_gets_the_full_window(self):
        self.assertEqual(self.profile(3, gpu_free=6 * GIB)['context'], 16384)
        self.assertEqual(self.profile(3, gpu_free=int(1.5 * GIB))['context'], 4096)  # little VRAM left: as before
        self.assertEqual(self.profile(1, gpu_free=6 * GIB)['context'], 2048)         # almost no RAM: as before

    def test_processor_only_needs_free_ram(self):
        self.assertEqual(self.profile(10)['context'], 16384)
        self.assertEqual(self.profile(7)['context'], 4096)
        self.assertEqual(self.profile(2.5)['context'], 3072)

    def test_short_commit_headroom_falls_back_to_4096_instead_of_failing(self):
        # 16k needs 1.75 GiB + 12288 * 32 KiB = 2.125 GiB of commit; 2 GiB is enough for 4096 only.
        self.assertEqual(self.profile(3, gpu_free=6 * GIB, commit=2)['context'], 4096)
        with self.assertRaises(RuntimeError):
            self.profile(3, gpu_free=6 * GIB, commit=1)

    def test_eco_and_performance(self):
        self.assertEqual(self.profile(10, profile='eco')['context'], 2048)
        self.assertEqual(self.profile(10, profile='performance')['context'], 16384)


class ConfigTests(unittest.TestCase):
    def load(self, saved):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'offline_gpt_config.json'
            path.write_text(json.dumps(saved), encoding='utf-8')
            with mock.patch.object(ir, 'CONFIG_PATH', path):
                return ir.load_config()

    def test_the_old_fixed_4096_becomes_the_new_ceiling_once(self):
        self.assertEqual(self.load({'chat_context': 4096})['chat_context'], 16384)
        self.assertEqual(self.load({'chat_context': 4096, 'chat_context_v2': True})['chat_context'], 4096)
        self.assertEqual(self.load({'chat_context': 99999})['chat_context'], 16384)
        self.assertEqual(self.load({'chat_context': 8192})['chat_context'], 8192)
        self.assertEqual(self.load({})['chat_context'], 16384)


class ExpectedContextTests(unittest.TestCase):
    def manager(self, runtime):
        return SimpleNamespace(runtime=runtime, cfg={'chat_context': 16384},
                               resolve_model_path=lambda: Path(tempfile.gettempdir()) / 'missing-model.gguf')

    def test_loaded_engine_reports_its_own_window(self):
        loaded = SimpleNamespace(process=object(), projector_path='', context=16384)
        self.assertEqual(ir.EngineManager.expected_chat_context(self.manager(loaded)), 16384)
        vision = SimpleNamespace(process=object(), projector_path='mmproj.gguf', context=4096)
        self.assertEqual(ir.EngineManager.expected_chat_context(self.manager(vision)), 4096)  # unreadable model -> 4096
        self.assertEqual(ir.EngineManager.expected_chat_context(self.manager(None)), 4096)


class EvidenceTests(unittest.TestCase):
    def test_budget_grows_with_the_window(self):
        self.assertEqual(evidence_budget('standard', False, 4096), 5200)
        self.assertEqual(evidence_budget('deep', False, 4096), 5600)
        self.assertEqual(evidence_budget('deep', True, 4096), 6400)
        self.assertEqual(evidence_budget('standard', False, 16384), 16220)
        self.assertEqual(evidence_budget('deep', True, 16384), 21626)
        self.assertEqual(evidence_budget('standard', False, None), 5200)
        self.assertEqual((evidence_scale(4096), evidence_scale(8192), evidence_scale(16384)), (1.0, 1.5, 2.0))

    def test_pages_give_more_text_in_a_larger_window(self):
        sources = [{'id': f'K{n}', 'url': f'https://example.org/{n}', 'title': f'Page {n}', 'fetchStatus': 'FETCHED',
                    'excerpt': f'fact{n} ' * 600} for n in range(4)]
        small, _ = citation_context(sources, budget=5200, query='facts')
        large, used = citation_context(sources, budget=16220, query='facts', scale=2.0)
        self.assertEqual(len(used), 4)
        self.assertGreater(len(large), 2 * len(small) - 2000)
        self.assertLessEqual(len(large), 16220 + 3000)


if __name__ == '__main__':
    unittest.main()
