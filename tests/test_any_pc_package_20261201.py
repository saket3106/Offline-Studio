"""U4 and U8 of docs/UNIVERSAL_PC_PLAN_20261201.md: a smaller download for every PC.

U4: the NVIDIA-only libraries (1.8 GB of the 2.8 GB install). Owner, same day: one download for every PC, no optional
packs, so the package always carries them and the Vulkan engine; an install missing them runs on the processor and says
to reinstall.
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
        self.assertIn('NVIDIA files are missing', without['image']['reason'])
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

    def test_one_download_carries_nvidia_vulkan_and_the_image_runtime(self):
        tool = release_tool()
        if not (tool.APP / 'llama-server.exe').is_file() or not (tool.VULKAN / 'llama-server.exe').is_file():
            self.skipTest('needs the installed Application and the Vulkan engine')
        names = {name.lower() for _, name in tool.files()[0]}
        for name in ml.NVIDIA_PACK:
            self.assertIn('application/' + name.lower(), names)
        self.assertIn('application/stable-diffusion/msvcp140_codecvt_ids.dll', names)
        engine = 'models/engines/' + ml.catalog_entry('llama-vulkan')['folder'] + '/'
        for name in ('llama-server.exe', 'llama-server-impl.dll', 'ggml-vulkan.dll', 'ggml-cpu-sse42.dll', 'mtmd.dll'):
            self.assertIn(engine + name, names)
        self.assertNotIn(engine + 'llama-bench.exe', names)  # demo tools stay out
        for name in ('ch_pp-ocrv4_det_infer.onnx', 'ch_pp-ocrv4_rec_infer.onnx'):  # scanned PDF pages (1.4)
            self.assertIn('models/ocr/' + name, names)
        self.assertNotIn('nvidia-pack.zip', (SOURCE / 'tools' / 'make_release_zip.py').read_text(encoding='utf-8'))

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



class MissingDllTests(unittest.TestCase):
    """2026-12-01, owner saw it: "cudart64_12.dll" box from sd-cli.exe on the core package (no NVIDIA pack); the status
    probe waited 10 s for it on the UI thread."""

    def test_engines_started_by_the_app_never_show_windows_error_boxes(self):
        import os
        import app
        if os.name != 'nt':
            self.skipTest('Windows only')
        import ctypes
        mode = ctypes.windll.kernel32.GetErrorMode()
        self.assertTrue(mode & 0x0001 and mode & 0x8000, hex(mode))
        self.assertEqual(app.quiet_child_errors() & 0x8001, 0x8001)

    def test_sd_cli_is_not_started_without_the_pack_and_only_once_with_it(self):
        from unittest.mock import patch
        import integrated_runtime as ir
        with tempfile.TemporaryDirectory() as folder:
            cli = Path(folder) / 'sd-cli.exe'; cli.write_bytes(b'x')
            ir._SD_CLI_CAPABILITIES.clear()
            with patch.object(ml, 'nvidia_pack_installed', return_value=False), patch.object(ir.subprocess, 'run') as run:
                self.assertEqual(ir.sd_cli_capabilities(cli), set())
            run.assert_not_called()
            ir._SD_CLI_CAPABILITIES.clear()
            done = ir.subprocess.CompletedProcess([], 0, '--auto-fit --init-img', '')
            with patch.object(ml, 'nvidia_pack_installed', return_value=True), patch.object(ir.subprocess, 'run', return_value=done) as run:
                import threading
                threads = [threading.Thread(target=ir.sd_cli_capabilities, args=(cli,)) for _ in range(4)]
                [t.start() for t in threads]; [t.join() for t in threads]
                self.assertEqual(ir.sd_cli_capabilities(cli), {'--auto-fit', '--init-img'})
            self.assertEqual(run.call_count, 1)
            ir._SD_CLI_CAPABILITIES.clear()

    def test_making_an_image_without_the_pack_explains_before_unloading_chat(self):
        source = (SOURCE / 'app.py').read_text(encoding='utf-8')
        gate = source.index("raise RuntimeError('Making images needs Offline Studio’s NVIDIA files")
        self.assertLess(gate, source.index("self.progress.emit('Freeing memory · releasing chat engine…')"))


if __name__ == '__main__':
    unittest.main()
