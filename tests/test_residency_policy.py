"""A5: one residency policy for chat, vision and image models."""
import os
import tempfile
import unittest
from pathlib import Path

from imaging.residency import (GiB, HEADROOM, FLUX_WARM_SECONDS, keep_chat_for_image, after_heavy_job,
                               brief_planner_model, resident_rows)
from contracts.bridge import METHOD_BY_NAME

ROOT = Path(__file__).resolve().parents[1]
FLUX = int(9.6 * GiB)  # FLUX.2 Klein 9B diffusion + encoder + VAE on this PC


class KeepChatForImage(unittest.TestCase):
    def test_8gb_gpu_with_chat_loaded_unloads_chat(self):
        self.assertFalse(keep_chat_for_image(1.6 * GiB, 9 * GiB, FLUX))

    def test_both_fit_only_with_3gib_headroom_on_gpu_and_ram(self):
        self.assertTrue(keep_chat_for_image(FLUX + HEADROOM, FLUX + HEADROOM, FLUX))
        self.assertFalse(keep_chat_for_image(FLUX + HEADROOM - 1, 64 * GiB, FLUX))
        self.assertFalse(keep_chat_for_image(64 * GiB, FLUX + HEADROOM - 1, FLUX))

    def test_unknown_memory_means_one_model(self):
        self.assertFalse(keep_chat_for_image(None, 64 * GiB, FLUX))


class AfterHeavyJob(unittest.TestCase):
    def test_restores_chat_in_background_after_image_and_vision(self):
        for kind in ('image', 'vision'):
            plan = after_heavy_job(kind, 9 * GiB, flux_bytes=FLUX)
            self.assertEqual(plan['action'], 'restore')
            self.assertLessEqual(plan['delay_ms'], 1500)

    def test_flux_warm_window_on_image_screens_whatever_the_free_ram(self):
        # 2026-12-13: waiting holds no memory, so it no longer needs FLUX + 6 GiB free (never true on a 15.7 GB PC).
        for free in (FLUX + 2 * HEADROOM, 9 * GiB, 4 * GiB):
            plan = after_heavy_job('image', free, flux_bytes=FLUX, on_images_page=True)
            self.assertEqual((plan['action'], plan['delay_ms']), ('wait', FLUX_WARM_SECONDS * 1000))
        self.assertEqual(after_heavy_job('vision', 9 * GiB, flux_bytes=FLUX, on_images_page=True)['action'], 'restore')

    def test_skips(self):
        self.assertEqual(after_heavy_job('image', 9 * GiB, queued_images=1)['action'], 'skip')
        self.assertEqual(after_heavy_job('image', 2 * GiB)['action'], 'skip')
        self.assertEqual(after_heavy_job('vision', 9 * GiB, chat_resident=True)['action'], 'skip')
        self.assertEqual(after_heavy_job('vision', 9 * GiB, low_ram_mode=True)['action'], 'skip')


class BriefPlanner(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp()
        for name in ('Qwen3.5-9B-Q4_K_M.gguf', 'Qwen3-4B-Q4_K_M.gguf', 'gpt-oss-20b-MXFP4.gguf'):
            Path(self.folder, name).write_bytes(b'x')

    def test_resident_chat_model_is_reused(self):
        self.assertEqual(brief_planner_model('C:/m/Qwen3.5-9B-Q4_K_M.gguf', False, self.folder), 'C:/m/Qwen3.5-9B-Q4_K_M.gguf')

    def test_never_loads_the_9b_when_nothing_is_resident(self):
        chosen = brief_planner_model('', False, self.folder)
        self.assertEqual(Path(chosen).name, 'Qwen3-4B-Q4_K_M.gguf')

    def test_vision_model_is_not_a_planner(self):
        self.assertEqual(Path(brief_planner_model('C:/m/Qwen3VL-8B.gguf', True, self.folder)).name, 'Qwen3-4B-Q4_K_M.gguf')

    def test_rule_parser_without_a_small_model(self):
        empty = tempfile.mkdtemp()
        self.assertIsNone(brief_planner_model('', False, empty))


class ResidentRows(unittest.TestCase):
    def test_rows_and_vram_estimate(self):
        rows = resident_rows(runtime_path='C:/m/Qwen3.5-9B-Q4_K_M.gguf', runtime_ready=True, runtime_ram=GiB,
                             vram_used=7 * GiB, vram_idle=1 * GiB, speech_backend='cuda', speech_ram=GiB // 4)
        self.assertEqual([r['id'] for r in rows], ['chat', 'speech'])
        self.assertEqual(rows[0]['vramBytes'], 6 * GiB)
        self.assertTrue(rows[0]['vramEstimated'])
        self.assertEqual(rows[1]['name'], 'Whisper (CUDA)')

    def test_vision_runtime_row(self):
        rows = resident_rows(runtime_path='C:/m/Qwen3VL-8B.gguf', runtime_projector='C:/m/mmproj.gguf', runtime_ready=True)
        self.assertEqual(rows[0]['kind'], 'vision')
        self.assertIsNone(rows[0]['vramBytes'])

    def test_running_flux_is_listed_but_not_unloadable(self):
        rows = resident_rows(image_running=True, vram_used=7 * GiB, vram_idle=GiB)
        self.assertEqual(rows[0]['id'], 'image')
        self.assertFalse(rows[0]['unloadable'])


class Wiring(unittest.TestCase):
    def test_unload_model_is_in_the_contract(self):
        self.assertIn('unloadModel', METHOD_BY_NAME)

    def test_app_and_runtime_use_the_policy(self):
        app = (ROOT / 'app.py').read_text(encoding='utf-8')
        runtime = (ROOT / 'integrated_runtime.py').read_text(encoding='utf-8')
        self.assertIn("ImagePromptWorker(self._brief_planner_model() or self.model", app)
        for handler in ('image_done', 'image_failed', 'vision_done', 'vision_failed'):
            self.assertRegex(app, rf"def {handler}\([^)]*\):\s*\n\s*QTimer\.singleShot\(0,lambda:self\._after_heavy_job")
        self.assertIn('if not self._keep_chat_for_image():self._unload_chat_cancellable', runtime)
        self.assertIn('"residentModels": self.resident_models() if diagnostics else [],', runtime)

    def test_working_set_of_this_process(self):
        from integrated_runtime import process_working_set
        value = process_working_set(os.getpid())
        if os.name == 'nt':
            self.assertGreater(value, 1024 * 1024)


if __name__ == '__main__':
    unittest.main()
