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


if __name__ == '__main__':
    unittest.main()
