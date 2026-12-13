"""Memory and speed round (owner "Memory and speed first", 2026-12-13; DECISIONS 2026-12-13).

Measured on the owner's PC: one image session on 2026-12-12 reloaded the 5.7 GB chat model 16 times (4-7 s each)
because the "stay warm on Images" rule never ran (the screen was never passed in, and its RAM condition needed
FLUX + 6 GiB free, more than a 15.7 GB PC has)."""
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import app
from imaging.residency import (FLUX_WARM_SECONDS, GiB, WAIT_POLL_MS, after_heavy_job, after_wait, on_image_screen)

FLUX = int(10.8 * GiB)


class ImageScreenPolicy(unittest.TestCase):
    def test_image_screens(self):
        for screen in ('view:images', 'view:studio', 'view:library'):
            self.assertTrue(on_image_screen(screen))
        for screen in ('view:chat', 'settings/This PC', '', None):
            self.assertFalse(on_image_screen(screen))

    def test_waits_while_on_images_then_restores_on_leaving(self):
        self.assertEqual(after_wait(True), {'action': 'wait', 'delay_ms': WAIT_POLL_MS, 'reason': 'still on an image screen'})
        self.assertEqual(after_wait(False)['action'], 'restore')
        self.assertEqual(after_wait(False, superseded=True)['action'], 'skip')

    def test_image_made_from_chat_still_restores_quickly(self):
        plan = after_heavy_job('image', 9 * GiB, flux_bytes=FLUX, on_images_page=False)
        self.assertEqual(plan['action'], 'restore')


class AppWiring(unittest.TestCase):
    def backend(self, screen):
        timers = []
        fake = SimpleNamespace(engines=SimpleNamespace(runtime=None, last_image_residency={'fluxBytes': FLUX}), busy=False,
                               restored=[], voice_mode_active=False)
        fake._restore_chat_model = lambda kind: fake.restored.append(kind)
        fake._restore_after_wait = lambda kind, stamp: app.App._restore_after_wait(fake, kind, stamp)
        return fake, timers

    def run_job(self, screen):
        fake, timers = self.backend(screen)
        diag = SimpleNamespace(enabled=True, screen=screen)
        with patch.object(app.QTimer, 'singleShot', lambda ms, fn: timers.append((ms, fn))), \
             patch('thread_diagnostics.DIAG', diag), \
             patch.object(app, 'physical_memory_status', lambda: {'available': 9 * GiB}), \
             patch.object(app, 'load_config', lambda: {'model_warm_start': 'on'}):
            plan = app.App._after_heavy_job(fake, 'image')
            return fake, timers, diag, plan

    def test_on_images_no_reload_until_the_user_leaves(self):
        fake, timers, diag, plan = self.run_job('view:images')
        self.assertEqual(plan['action'], 'wait')
        self.assertEqual(timers[0][0], FLUX_WARM_SECONDS * 1000)
        with patch.object(app.QTimer, 'singleShot', lambda ms, fn: timers.append((ms, fn))), patch('thread_diagnostics.DIAG', diag):
            timers.pop(0)[1]()                      # warm window over, still on Images
            self.assertEqual(fake.restored, [])
            self.assertEqual(timers[-1][0], WAIT_POLL_MS)
            diag.screen = 'view:chat'               # the user goes back to chat
            timers.pop()[1]()
        self.assertEqual(fake.restored, ['image'])

    def test_a_newer_image_supersedes_the_old_wait(self):
        fake, timers, diag, plan = self.run_job('view:studio')
        old = timers.pop(0)[1]
        fake.heavy_job_stamp = time.monotonic() + 1  # another picture finished since
        diag.screen = 'view:chat'
        with patch('thread_diagnostics.DIAG', diag):
            old()
        self.assertEqual(fake.restored, [])

    def test_from_chat_restores_after_a_short_delay(self):
        fake, timers, diag, plan = self.run_job('view:chat')
        self.assertEqual(plan['action'], 'restore')
        timers.pop(0)[1]()
        self.assertEqual(fake.restored, ['image'])



class LoadMode(unittest.TestCase):
    """Measured 2026-12-13 on the RTX 4060 laptop (synthetic prompt, test llama-server, owner's app closed):
    Qwen3.5 9B mmap: free RAM 7.6 -> 1.0-2.3 GB during load, 5.3 GB working set, 2.9-4.5 s;
    DirectIO: free RAM stays 6.1-6.7 GB, 1.0 GB peak, 2.5 s; prompt 2,000 t/s and 41 t/s generation in both.
    Gemma 4 E4B DirectIO: +2.7 GB private memory and a slower load, so it stays mapped."""
    def mode(self, projector='', layers='auto', architecture='qwen35', bundled=True, profile=None):
        from integrated_runtime import _LocalLlamaServer
        runtime = _LocalLlamaServer.__new__(_LocalLlamaServer)
        return runtime._load_mode_for(projector, layers, profile, architecture, bundled)

    def test_gpu_loads_of_qwen_use_direct_io(self):
        for arch in ('qwen35', 'qwen3', 'llama', 'gpt-oss'):
            self.assertEqual(self.mode(architecture=arch), 'dio')

    def test_gemma_vision_cpu_and_other_engines_keep_their_mode(self):
        self.assertEqual(self.mode(architecture='gemma4'), 'mmap')
        self.assertEqual(self.mode(architecture='Gemma3n'), 'mmap')
        self.assertEqual(self.mode(projector='mmproj.gguf'), 'mmap')
        self.assertEqual(self.mode(bundled=False), 'mmap')  # a Vulkan build may not know "dio"
        self.assertEqual(self.mode(layers='0', profile={'load_mode': 'none'}), 'none')
        self.assertEqual(self.mode(layers='0'), 'mmap')

    def test_launch_passes_the_model_architecture(self):
        import inspect
        import integrated_runtime
        source = inspect.getsource(integrated_runtime._LocalLlamaServer._start_once)
        self.assertIn('self._load_mode_for(projector, layers, memory_profile, getattr(descriptor, "architecture", ""), not alternate)', source)


if __name__ == '__main__':
    unittest.main()
