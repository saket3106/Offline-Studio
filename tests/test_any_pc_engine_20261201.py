"""U2 of docs/UNIVERSAL_PC_PLAN_20261201.md: processors without AVX2.

The bundled chat engine's single CPU library needs AVX2/FMA/F16C (ggml_cpu_has_* of Application/ggml-cpu.dll); many
Celeron, Pentium and Atom laptops lack AVX2 and would crash. The official engine picks among 15 CPU builds."""
import unittest
from pathlib import Path
from unittest.mock import patch

import integrated_runtime
import model_library as ml

GIB = 1024 ** 3


def pc(avx2, gpus=()):
    return {'ram': {'total': 8 * GIB}, 'gpus': list(gpus), 'cuda': False, 'vulkanDriver': False,
            'cpu': {'name': 'Celeron N4500', 'cores': 2, 'threads': 2, 'avx2': avx2}, 'disk': {'free': 100 * GIB}}


class OlderProcessorTests(unittest.TestCase):
    def test_no_avx2_always_uses_the_official_engine_when_installed(self):
        with patch.object(ml, 'vulkan_engine_path', return_value=Path('V/llama-server.exe')):
            for choice, layers, multimodal in (('auto', 'auto', False), ('bundled', 'auto', False), ('auto', '0', False), ('auto', 'auto', True)):
                self.assertEqual(ml.chosen_chat_engine(choice, layers, pc(False), multimodal=multimodal, avx2=False),
                                 str(Path('V/llama-server.exe')), (choice, layers, multimodal))

    def test_no_avx2_without_the_engine_gives_none_and_the_engine_is_recommended(self):
        with patch.object(ml, 'vulkan_engine_path', return_value=None):
            self.assertIsNone(ml.chosen_chat_engine('auto', 'auto', pc(False), avx2=False))
        tier = ml.hardware_tier(pc(False))
        self.assertTrue(tier['needsCpuEngine']); self.assertEqual(tier['accelerator'], 'cpu')
        with patch.object(ml, 'installed_path', return_value=None), patch.object(ml, 'extra_installed', return_value=False):
            rows = {r['id']: r for r in ml.recommendations(pc(False), root=Path('nowhere'))['models']}
        self.assertTrue(rows['llama-vulkan']['recommended'])
        self.assertIn('without AVX2', rows['llama-vulkan']['blurb'])

    def test_with_avx2_images_and_audio_keep_the_bundled_engine(self):
        with patch.object(ml, 'vulkan_engine_path', return_value=Path('V/llama-server.exe')):
            self.assertIsNone(ml.chosen_chat_engine('vulkan', 'auto', pc(True), multimodal=True, avx2=True))
        self.assertFalse(ml.hardware_tier(pc(True))['needsCpuEngine'])
        with patch.object(ml, 'installed_path', return_value=None), patch.object(ml, 'extra_installed', return_value=False):
            ids = {r['id'] for r in ml.recommendations(pc(True), root=Path('nowhere'))['models']}
        self.assertNotIn('llama-vulkan', ids)

    def test_detection_reports_avx2(self):
        self.assertIn('avx2', ml._cpu())
        self.assertIsInstance(ml.cpu_has_avx2(), bool)

    def test_engine_start_explains_instead_of_crashing(self):
        source = Path(integrated_runtime.__file__).read_text(encoding='utf-8')
        self.assertIn('This processor has no AVX2, which the built-in chat engine needs.', source)
        self.assertIn('multimodal=bool(projector or audio)', source)



class EngineFallbackTests(unittest.TestCase):
    """2026-12-01, owner: "it should itself configure in what system it is installed". A crash while loading on the
    graphics card retries on the Vulkan engine, then on the processor, and the working route is kept per model."""

    def server(self, outcomes):
        s = integrated_runtime._LocalLlamaServer(Path('logs'))
        s.routes = []
        bundled = Path('A/llama-server.exe')
        def once(model, *a, route=None):
            s.routes.append(route)
            s.engine_path = str(bundled if not route or route[0] == 'bundled' else Path(route[0]))
            s.loaded_gpu_layers = route[1] if route and route[1] == '0' else 'auto'
            outcome = outcomes.pop(0)
            if outcome: raise RuntimeError(outcome)
        s._start_once = once
        s._server_binary = lambda: bundled
        return s

    def test_gpu_crash_moves_to_vulkan_then_processor_and_is_remembered_per_model(self):
        stopped = integrated_runtime._LocalLlamaServer.ENGINE_STOPPED + ' ggml_cuda_init: failed'
        s = self.server([stopped, stopped, None, None, None]); notes = []
        with patch.object(ml, 'vulkan_engine_path', return_value=Path('V/llama-server.exe')):
            s.start('m.gguf', 4096, 'auto', notes.append)
            self.assertEqual(s.routes, [None, (str(Path('V/llama-server.exe')), 'auto'), (str(Path('V/llama-server.exe')), '0')])
            self.assertIn('processor', notes[-1])
            s.start('m.gguf', 4096, 'auto', notes.append)  # same model: straight to what worked
            self.assertEqual(s.routes[-1], (str(Path('V/llama-server.exe')), '0'))
            s.start('other.gguf', 4096, 'auto', notes.append)  # another model still tries the GPU first
            self.assertIsNone(s.routes[-1])

    def test_images_and_audio_fall_back_on_the_bundled_engine_and_other_errors_are_not_retried(self):
        stopped = integrated_runtime._LocalLlamaServer.ENGINE_STOPPED
        s = self.server([stopped, None])
        with patch.object(ml, 'vulkan_engine_path', return_value=Path('V/llama-server.exe')):
            s.start('m.gguf', 4096, 'auto', lambda _: None, projector_path='mm.gguf')
        self.assertEqual(s.routes, [None, ('bundled', '0')])
        s = self.server(['The chat model x was not found'])
        with self.assertRaises(RuntimeError):
            s.start('m.gguf', 4096, 'auto', lambda _: None)
        self.assertEqual(s.routes, [None])
        s = self.server([stopped, stopped])  # nothing left after the processor
        with patch.object(ml, 'vulkan_engine_path', return_value=None):
            with self.assertRaises(RuntimeError):
                s.start('m.gguf', 4096, 'auto', lambda _: None)
        self.assertEqual(s.routes, [None, ('bundled', '0')])


if __name__ == '__main__':
    unittest.main()
