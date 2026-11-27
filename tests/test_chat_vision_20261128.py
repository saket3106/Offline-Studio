"""The chat model sees for itself (2026-11-28): when the selected chat model is natively multimodal (Qwen3.5-9B) and the
projector made for it is installed, image questions load that model with its projector instead of swapping in the
separate Qwen3-VL model, which needs ~6.6 GB of free RAM this PC rarely has."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import integrated_runtime as ir

NAMES = {'mmproj-F16.gguf': 'Qwen3.5-9B', 'mmproj-Qwen3VL-8B-Instruct-F16.gguf': 'Qwen3Vl 8b Instruct'}


def fake_inspect(path):
    return {'metadata': {'general.name': NAMES.get(Path(path).name, '')}}


class OwnVisionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); root = Path(self.tmp.name)
        (root / 'Chat').mkdir(); (root / 'Vision').mkdir()
        for name in ('Chat/Qwen3.5-9B-Q4_K_M.gguf', 'Chat/gpt-oss-20b-MXFP4.gguf', 'Vision/mmproj-F16.gguf',
                     'Vision/mmproj-Qwen3VL-8B-Instruct-F16.gguf'):
            (root / name).write_bytes(b'GGUF')
        self.root = root

    def tearDown(self):
        self.tmp.cleanup()

    def engine(self, chat_model, **cfg):
        files = {'Qwen3.5-9B': 'Qwen3.5-9B-Q4_K_M.gguf', 'openai/gpt-oss-20b': 'gpt-oss-20b-MXFP4.gguf'}
        return SimpleNamespace(
            cfg={'chat_model': chat_model, 'chat_backend': 'bundled',
                 'vision_projector': str(self.root / 'Vision' / 'mmproj-Qwen3VL-8B-Instruct-F16.gguf'), **cfg},
            resolve_model_path=lambda key: str(self.root / 'Chat' / files[key]),
            _vision_pair_review=lambda model, projector: {'conflict': ''})

    def own(self, engine):
        with patch('model_inspection.inspect_gguf', fake_inspect):
            return ir.EngineManager._chat_own_vision(engine)

    def test_qwen35_uses_its_own_projector(self):
        model, projector = self.own(self.engine('Qwen3.5-9B'))
        self.assertEqual((Path(model).name, Path(projector).name), ('Qwen3.5-9B-Q4_K_M.gguf', 'mmproj-F16.gguf'))

    def test_a_projector_never_pairs_with_another_model(self):
        # GPT-OSS passed the family check but llama-server rejected the pair (n_embd 2880 vs 4096).
        self.assertIsNone(self.own(self.engine('openai/gpt-oss-20b')))

    def test_opt_out_and_other_backends_keep_the_separate_vision_model(self):
        self.assertIsNone(self.own(self.engine('Qwen3.5-9B', vision_use_chat_model=False)))
        self.assertIsNone(self.own(self.engine('Qwen3.5-9B', chat_backend='lmstudio')))
        self.assertIsNone(self.own(self.engine('')))

    def test_a_conflicting_pair_is_refused(self):
        engine = self.engine('Qwen3.5-9B'); engine._vision_pair_review = lambda m, p: {'conflict': 'wrong family'}
        self.assertIsNone(self.own(engine))


class SourceContractTests(unittest.TestCase):
    """The vision path's wiring, checked in the source (the native load is verified on hardware)."""
    src = Path(ir.__file__).read_text(encoding='utf-8')

    def test_own_vision_is_tried_first_and_needs_only_projector_ram(self):
        self.assertIn('model, projector = own or self._resolve_vision_model(refresh=True)', self.src)
        self.assertIn('required_ram=projector_bytes+512*1024**2', self.src)

    def test_image_answers_skip_hybrid_thinking(self):
        self.assertIn('"chat_template_kwargs": {"enable_thinking": False}', self.src)


if __name__ == '__main__':
    unittest.main()
