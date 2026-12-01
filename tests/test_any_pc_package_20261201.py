"""U4 and U8 of docs/UNIVERSAL_PC_PLAN_20261201.md: a smaller download for every PC.

U4: the NVIDIA-only libraries (1.8 GB of the 2.8 GB install) ship as a separate pack; every engine loads its GPU backend
as a separate DLL, so without them chat, speech and images run on the processor, and the app says what to add.
U8: Qt parts the app never loads (debug .pak files, non-English Chromium locales, Qt translations, QML) are left out."""
import importlib.util
import tempfile
import unittest
from pathlib import Path

import model_library as ml

GIB = 1024 ** 3
SOURCE = Path(ml.__file__).resolve().parent


def release_tool():
    spec = importlib.util.spec_from_file_location('make_release_zip', SOURCE / 'tools' / 'make_release_zip.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    return module


def nvidia_pc(pack):
    return {'ram': {'total': 16 * GIB}, 'cuda': True, 'vulkanDriver': True, 'nvidiaPack': pack,
            'gpus': [{'name': 'RTX', 'vendor': 'NVIDIA', 'vramBytes': 8 * GIB, 'integrated': False}],
            'cpu': {'name': 'x', 'cores': 8, 'threads': 16, 'avx2': True}, 'disk': {'free': 100 * GIB}}


class NvidiaPackTests(unittest.TestCase):
    def test_pack_detection_only_judges_an_installed_app_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            app = Path(folder)
            self.assertTrue(ml.nvidia_pack_installed(app))  # a source checkout is not an install
            (app / 'llama-server.exe').write_bytes(b'')
            self.assertFalse(ml.nvidia_pack_installed(app))
            for name in ml.NVIDIA_PACK:
                (app / name).parent.mkdir(parents=True, exist_ok=True); (app / name).write_bytes(b'')
            self.assertTrue(ml.nvidia_pack_installed(app))

    def test_without_the_pack_an_nvidia_pc_is_recommended_for_the_processor(self):
        with_pack, without = ml.hardware_tier(nvidia_pc(True)), ml.hardware_tier(nvidia_pc(False))
        self.assertEqual(with_pack['accelerator'], 'cuda'); self.assertFalse(with_pack['needsNvidiaPack'])
        self.assertEqual(without['accelerator'], 'cpu'); self.assertTrue(without['needsNvidiaPack'])
        self.assertIn('NVIDIA pack', without['image']['reason'])
        # Older hardware reads without the key keep their meaning.
        legacy = nvidia_pc(True); del legacy['nvidiaPack']
        self.assertEqual(ml.hardware_tier(legacy)['accelerator'], 'cuda')

    def test_the_pages_explain_the_missing_pack(self):
        for name in ('models.jsx', 'welcome.jsx'):
            self.assertIn('tier.needsNvidiaPack', (SOURCE / 'frontend-source' / 'src' / name).read_text(encoding='utf-8'), name)


class ReleasePackageTests(unittest.TestCase):
    def test_pack_list_is_shared_with_the_package_builder(self):
        tool = release_tool()
        self.assertEqual(tool.PACK, {n.lower() for n in ml.NVIDIA_PACK})

    def test_unused_qt_parts_are_left_out_and_what_the_app_needs_stays(self):
        tool = release_tool(); P = Path
        for gone in ('PySide6/resources/qtwebengine_devtools_resources.debug.pak', 'PySide6/resources/v8_context_snapshot.debug.bin',
                     'PySide6/translations/qtbase_de.qm', 'PySide6/translations/qtwebengine_locales/de.pak',
                     'PySide6/qml/QtQuick/Controls/qmldir'):
            self.assertTrue(tool.skipped(P(gone)), gone)
        for kept in ('PySide6/resources/qtwebengine_resources.pak', 'PySide6/resources/qtwebengine_devtools_resources.pak',
                     'PySide6/resources/icudtl.dat', 'PySide6/translations/qtwebengine_locales/en-US.pak',
                     'PySide6/opengl32sw.dll', 'PySide6/Qt6WebEngineCore.dll', 'assistant_system_prompt.md',
                     'ui/index.html', 'Offline Studio.exe'):
            self.assertFalse(tool.skipped(P(kept)), kept)
        for private in ('chat.db', 'offline_gpt_config.json', 'notes.md', 'diagnostics/x.json'):
            self.assertTrue(tool.skipped(P(private)), private)


if __name__ == '__main__':
    unittest.main()
