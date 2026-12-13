"""Phase 2 (owner 2026-11-26, "any PC"): hardware detection, tiers, recommended models and approved, verified downloads."""
import hashlib
import io
import os
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import model_library as ml

GIB = 1024 ** 3


def pc(ram, gpus=(), cores=8, cuda=None, vulkan=True):
    gpus = [dict(name=n, vendor=v, vramBytes=int(g * GIB), sharedBytes=0, integrated=g < 2) for n, v, g in gpus]
    return {'cpu': {'name': 'CPU', 'cores': cores, 'threads': cores * 2}, 'gpus': gpus, 'ram': {'total': int(ram * GIB), 'available': int(ram * GIB / 2)},
            'cuda': any(g['vendor'] == 'NVIDIA' for g in gpus) if cuda is None else cuda, 'vulkanDriver': vulkan, 'cudaDriver': True, 'disk': {'free': 500 * GIB}}


class TierTests(unittest.TestCase):
    def test_simulated_pcs(self):
        cases = [
            ('owner RTX 4060 laptop', pc(15.7, [('RTX 4060', 'NVIDIA', 7.77), ('UHD', 'Intel', 0.125)], 16), 'gpu-mid', 'cuda', 'qwen3.5-9b', 'whisper-large-v3', True),
            ('no graphics card, 8 GB', pc(8, [('UHD', 'Intel', 0.125)], 4), 'cpu-low', 'cpu', 'qwen3.5-4b', 'whisper-base-en', False),
            ('no graphics card, 32 GB', pc(32, [], 8), 'cpu', 'cpu', 'gpt-oss-20b', 'whisper-small-en', False),
            ('no graphics card, 16 GB', pc(16, [], 8), 'cpu', 'cpu', 'qwen3.5-4b', 'whisper-small-en', False),
            ('AMD 16 GB card', pc(32, [('RX 7800 XT', 'AMD', 16)], 8), 'gpu-high', 'vulkan', 'gpt-oss-20b', 'whisper-small-en', False),
            ('Intel Arc 8 GB, 12 GB RAM', pc(12, [('Arc A750', 'Intel', 8)], 6), 'gpu-mid', 'vulkan', 'qwen3.5-9b', 'whisper-small-en', False),
            ('NVIDIA 4 GB, 8 GB RAM', pc(8, [('GTX 1650', 'NVIDIA', 4)], 4), 'gpu-small', 'cuda', 'qwen3.5-4b', 'whisper-large-v3-turbo', False),
            ('old PC, 4 GB', pc(4, [], 2), 'minimal', 'cpu', 'qwen3.5-2b', 'whisper-base-en', False),
            ('AMD card without a Vulkan driver', pc(16, [('RX 6600', 'AMD', 8)], 6, vulkan=False), 'cpu', 'cpu', 'qwen3.5-4b', 'whisper-small-en', False),
        ]
        for label, hw, tier, accel, chat, voice, image in cases:
            with self.subTest(label):
                t = ml.hardware_tier(hw)
                self.assertEqual((t['tier'], t['accelerator'], t['chat'], t['voice'], t['image']['ok']), (tier, accel, chat, voice, image))
                self.assertEqual(t['needsVulkanEngine'], accel == 'vulkan')

    def test_recommendations_mark_installed_files_and_only_offer_the_engine_when_needed(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / 'Chat').mkdir(); (root / 'Whisper').mkdir()
            (root / 'Chat' / 'GPT-OSS-20B-mxfp4.gguf').write_bytes(b'x')
            rec = ml.recommendations(pc(15.7, [('RTX', 'NVIDIA', 8)]), root)
            rows = {m['id']: m for m in rec['models']}
            self.assertTrue(rows['gpt-oss-20b']['installed'] and not rows['gpt-oss-20b']['recommended'])
            self.assertTrue(rows['qwen3.5-9b']['recommended'] and rows['gemma-4-e4b']['recommended'])
            self.assertEqual(rows['qwen3.5-9b']['fit']['level'], 'gpu')
            self.assertEqual((rows['gpt-oss-20b']['fit']['level'], rows['gpt-oss-20b']['fit']['speed']), ('hybrid', 'Good speed'))
            self.assertEqual(rows['qwen3.5-35b-a3b']['fit']['level'], 'too-large')
            self.assertEqual(rows['qwen3.5-9b']['extrasMissing'], ['vision'])
            self.assertEqual(rows['qwen3.5-9b']['downloadBytes'], ml.catalog_entry('qwen3.5-9b')['bytes'] + 918166080)
            self.assertFalse(rows['whisper-large-v3-turbo']['installed'])
            self.assertNotIn('llama-vulkan', rows)
            amd = {m['id']: m for m in ml.recommendations(pc(32, [('RX', 'AMD', 16)]), root)['models']}
            self.assertTrue(amd['llama-vulkan']['recommended'])
            self.assertEqual(rows['qwen3.5-9b']['source'], 'huggingface.co')

    def test_catalog_is_pinned(self):
        for entry in ml.CATALOG:
            with self.subTest(entry['id']):
                self.assertRegex(entry['sha256'], r'^[0-9a-f]{64}$')
                self.assertGreater(entry['bytes'], 10 ** 6)
                self.assertTrue(entry['url'].startswith('https://') and ml._allowed_host(ml.urlsplit(entry['url']).hostname))
                self.assertTrue(entry['url'].endswith(entry['file']))
                for extra in entry.get('extras', ()):
                    self.assertRegex(extra['sha256'], r'^[0-9a-f]{64}$')
                    self.assertTrue(ml._allowed_host(ml.urlsplit(extra['url']).hostname))
                    # The runtime pairs a projector whose name contains the model's stem (integrated_runtime).
                    stem = ml.re.sub(r'[^a-z0-9]', '', Path(entry['file']).stem.lower().split('-q')[0])
                    self.assertIn(stem, ml.re.sub(r'[^a-z0-9]', '', extra['file'].lower()))
        self.assertEqual(len({e['id'] for e in ml.CATALOG}), len(ml.CATALOG))

    def test_projector_already_installed_under_another_name_counts(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / 'Chat').mkdir(); (root / 'Vision').mkdir()
            extra = ml.extra_entries(ml.catalog_entry('qwen3.5-9b'))[0]
            self.assertEqual(ml.extra_installed(extra, root), '')
            with open(root / 'Vision' / 'mmproj-F16.gguf', 'wb') as f:
                f.truncate(extra['bytes'])
            self.assertTrue(ml.extra_installed(extra, root).endswith('mmproj-F16.gguf'))
            (root / 'Chat' / 'mmproj-other.gguf').write_bytes(b'x')
            other = ml.extra_entries(ml.catalog_entry('qwen3.5-4b'))[0]
            self.assertEqual(ml.extra_installed(other, root), '')

    def test_fit_levels(self):
        tier = {'ramBytes': 16 * GIB, 'vramBytes': 8 * GIB}
        fit = lambda i, t=tier: ml.fit_for(ml.catalog_entry(i), t)['level']
        self.assertEqual([fit('qwen3.5-4b'), fit('gpt-oss-20b'), fit('qwen3.5-27b')], ['gpu', 'hybrid', 'too-large'])
        cpu = {'ramBytes': 16 * GIB, 'vramBytes': 0}
        self.assertEqual(ml.fit_for(ml.catalog_entry('qwen3.5-4b'), cpu)['speed'], 'Usable speed')
        self.assertEqual(ml.fit_for(ml.catalog_entry('qwen3.5-9b'), cpu)['speed'], 'Slow')
        self.assertIsNone(ml.fit_for(ml.catalog_entry('whisper-small-en'), cpu))

    def test_download_fetches_the_missing_vision_part_and_imports_the_model(self):
        library = ml.ModelLibrary(MagicMock())
        entry = ml.catalog_entry('qwen3.5-4b')
        with patch.object(ml, 'installed_path', return_value='C:/M/Chat/Qwen3.5-4B-Q4_K_M.gguf'), \
                patch.object(ml, 'extra_installed', return_value=''), \
                patch.object(ml, 'download_entry', return_value={'path': 'C:/M/Chat/mmproj-Qwen3.5-4B-F16.gguf', 'verified': True}) as download, \
                patch.object(library, 'import_file', return_value={'id': 'r'}):
            result = library.action({'operation': 'download', 'id': 'qwen3.5-4b', 'downloadApproved': entry['sha256']}, MagicMock(), None, None)
        download.assert_called_once()
        self.assertEqual(download.call_args[0][0]['file'], 'mmproj-Qwen3.5-4B-F16.gguf')
        self.assertEqual(result['extras'], ['C:/M/Chat/mmproj-Qwen3.5-4B-F16.gguf'])
        self.assertEqual(result['reference'], {'id': 'r'})

    def test_progress_has_speed_and_time_left(self):
        self.assertEqual(ml._rate_text(50 * 1024 ** 2, 1, GIB), '')
        self.assertEqual(ml._rate_text(40 * 1024 ** 2, 2, 3 * GIB), ' · 20 MB/s · about 3 min left')

    @unittest.skipUnless(os.name == 'nt', 'Windows interfaces')
    def test_this_pc_is_read(self):
        hw = ml.detect_hardware(cuda_free_fn=lambda: None, refresh=True)
        self.assertGreater(hw['ram']['total'], GIB)
        self.assertGreaterEqual(hw['cpu']['threads'], hw['cpu']['cores'])
        self.assertIsInstance(hw['gpus'], list)
        for gpu in hw['gpus']:
            self.assertNotEqual(gpu['vendor'], 'Microsoft')


class FakeResponse:
    def __init__(self, status, body=b'', headers=None):
        self.status = status; self.body = io.BytesIO(body); self.headers = headers or {}
    def read(self, n=-1): return self.body.read(n)
    def getheader(self, k, default=''): return self.headers.get(k, default)


class FakeServer:
    """Plays the publisher: optional redirect, Range support, optionally wrong bytes."""
    def __init__(self, data, redirect=None, ranges=True):
        self.data = data; self.redirect = redirect; self.ranges = ranges; self.requests = []
    def __call__(self, host):
        server = self
        class Conn:
            def request(self, method, path, headers=None):
                server.requests.append((host, path, dict(headers or {})))
                self.headers = headers or {}; self.path = path
            def getresponse(self):
                if server.redirect and host == 'huggingface.co':
                    return FakeResponse(302, headers={'Location': server.redirect})
                start = int(self.headers.get('Range', 'bytes=0-')[6:-1]) if 'Range' in self.headers and server.ranges else 0
                return FakeResponse(206 if start else 200, server.data[start:])
            def close(self): pass
        return Conn()


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.root = Path(self.tmp.name)
        self.data = os.urandom(3 * 1024 * 1024 + 17)
        self.entry = {'id': 't', 'kind': 'chat', 'name': 'Test model', 'file': 'test.gguf', 'url': 'https://huggingface.co/x/resolve/main/test.gguf',
                      'bytes': len(self.data), 'sha256': hashlib.sha256(self.data).hexdigest()}
    def tearDown(self): self.tmp.cleanup()
    def disk(self, free=100 * GIB): return lambda p: MagicMock(free=free)

    def test_verified_download_through_a_cdn_redirect(self):
        server = FakeServer(self.data, redirect='https://cas-bridge.xethub.hf.co/signed?x=1')
        messages = []
        result = ml.download_entry(self.entry, None, messages.append, root=self.root, connect=server, disk_fn=self.disk())
        self.assertEqual(Path(result['path']).read_bytes(), self.data)
        self.assertFalse((self.root / 'Chat' / 'test.gguf.part').exists())
        self.assertEqual([r[0] for r in server.requests], ['huggingface.co', 'cas-bridge.xethub.hf.co'])

    def test_wrong_bytes_are_deleted_and_nothing_is_installed(self):
        server = FakeServer(self.data[:-1] + b'!')
        with self.assertRaisesRegex(RuntimeError, 'checksum'):
            ml.download_entry(self.entry, None, None, root=self.root, connect=server, disk_fn=self.disk())
        self.assertEqual(list((self.root / 'Chat').iterdir()), [])

    def test_pause_keeps_the_part_and_resume_uses_range(self):
        cancel = threading.Event()
        def stop_after_first(_msg): cancel.set()
        server = FakeServer(self.data)
        with patch.object(ml.time, 'monotonic', side_effect=[1000.0 + i for i in range(100)]):
            with self.assertRaisesRegex(RuntimeError, 'paused'):
                ml.download_entry(self.entry, cancel, stop_after_first, root=self.root, connect=server, disk_fn=self.disk())
        part = self.root / 'Chat' / 'test.gguf.part'
        self.assertTrue(0 < part.stat().st_size < len(self.data))
        result = ml.download_entry(self.entry, None, None, root=self.root, connect=server, disk_fn=self.disk())
        self.assertEqual(Path(result['path']).read_bytes(), self.data)
        self.assertTrue(server.requests[-1][2]['Range'].startswith('bytes='))

    def test_a_dropped_connection_keeps_the_part_for_resume(self):
        with self.assertRaisesRegex(RuntimeError, 'interrupted'):
            ml.download_entry(self.entry, None, None, root=self.root, connect=FakeServer(self.data[:2000000]), disk_fn=self.disk())
        self.assertEqual((self.root / 'Chat' / 'test.gguf.part').stat().st_size, 2000000)
        result = ml.download_entry(self.entry, None, None, root=self.root, connect=FakeServer(self.data), disk_fn=self.disk())
        self.assertEqual(Path(result['path']).read_bytes(), self.data)

    def test_a_server_ignoring_range_restarts_cleanly(self):
        part = self.root / 'Chat'; part.mkdir(); (part / 'test.gguf.part').write_bytes(self.data[:1000])
        result = ml.download_entry(self.entry, None, None, root=self.root, connect=FakeServer(self.data, ranges=False), disk_fn=self.disk())
        self.assertEqual(Path(result['path']).read_bytes(), self.data)

    def test_unexpected_hosts_low_disk_and_existing_files_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'unexpected address'):
            ml.download_entry(self.entry, None, None, root=self.root, connect=FakeServer(self.data, redirect='https://evil.example/x'), disk_fn=self.disk())
        with self.assertRaisesRegex(ValueError, 'unexpected address'):
            ml.download_entry(self.entry, None, None, root=self.root, connect=FakeServer(self.data, redirect='http://cdn-lfs.huggingface.co/x'), disk_fn=self.disk())
        with self.assertRaisesRegex(RuntimeError, 'disk space'):
            ml.download_entry(self.entry, None, None, root=self.root, connect=FakeServer(self.data), disk_fn=self.disk(GIB // 4))
        (self.root / 'Chat' / 'test.gguf').write_bytes(b'mine')
        with self.assertRaisesRegex(ValueError, 'already installed'):
            ml.download_entry(self.entry, None, None, root=self.root, connect=FakeServer(self.data), disk_fn=self.disk())
        self.assertEqual((self.root / 'Chat' / 'test.gguf').read_bytes(), b'mine')

    def test_engine_zip_installs_only_top_level_programs(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as z:
            z.writestr('llama-server.exe', b'MZ'); z.writestr('ggml-vulkan.dll', b'MZ'); z.writestr('../evil.dll', b'x'); z.writestr('llama-bench.exe', b'MZ')
            z.writestr('sub/inner.dll', b'x'); z.writestr('readme.txt', b'x')
        data = buf.getvalue()
        entry = {**ml.catalog_entry('llama-vulkan'), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
        result = ml.download_entry(entry, None, None, root=self.root, connect=FakeServer(data), disk_fn=self.disk())
        folder = self.root / 'Engines' / entry['folder']
        self.assertEqual(Path(result['path']), folder / 'llama-server.exe')
        self.assertEqual(sorted(p.name for p in folder.iterdir()), ['ggml-vulkan.dll', 'llama-server.exe'])
        self.assertEqual(sorted(p.name for p in (self.root / 'Engines').iterdir()), [entry['folder']])
        self.assertFalse((self.root / 'evil.dll').exists())


class ApprovalTests(unittest.TestCase):
    def test_download_needs_the_bridge_approval_for_that_exact_file(self):
        library = ml.ModelLibrary(MagicMock())
        with patch.object(ml, 'download_entry') as download:
            with self.assertRaisesRegex(ValueError, 'Approve'):
                library.action({'operation': 'download', 'id': 'qwen3.5-9b'}, MagicMock(), None, None)
            with self.assertRaisesRegex(ValueError, 'Approve'):
                library.action({'operation': 'download', 'id': 'qwen3.5-9b', 'downloadApproved': ml.catalog_entry('qwen3.5-4b')['sha256']}, MagicMock(), None, None)
            download.assert_not_called()

    def test_bridge_asks_with_name_source_and_size(self):
        source = (Path(ml.__file__).parent / 'app.py').read_text(encoding='utf-8')
        self.assertIn("args.pop('downloadApproved',None)", source)
        self.assertIn("QMessageBox.question(self.window,'Download model',download_prompt(entry)", source)
        text = ml.download_prompt(ml.catalog_entry('whisper-small-en'))
        for part in ('ggml-small.en-q5_1.bin', 'huggingface.co', '181 MB'):
            self.assertIn(part, text)

    def test_use_voice_sets_only_the_voice_model(self):
        saved = {}
        with patch.object(ml, 'installed_path', return_value='x'):
            ml.ModelLibrary(MagicMock()).action({'operation': 'useVoice', 'id': 'whisper-small-en'}, MagicMock(), None, None, save_settings=saved.update)
        self.assertEqual(saved, {'voice_model_path': 'ggml-small.en-q5_1.bin'})

    def test_use_assistant_sets_the_live_voice_model_only_for_models_that_hear(self):
        # U6 (2026-12-01): the welcome's "This PC" step points Live Voice at the downloaded Gemma 4.
        saved = {}
        with patch.object(ml, 'installed_path', return_value='M/gemma-4-E4B-it-Q4_K_M.gguf'), patch.object(ml, 'extra_installed', return_value=True):
            ml.ModelLibrary(MagicMock()).action({'operation': 'useAssistant', 'id': 'gemma-4-e4b'}, MagicMock(), None, None, save_settings=saved.update)
            self.assertEqual(saved, {'assistant_model': 'M/gemma-4-E4B-it-Q4_K_M.gguf'})
            with self.assertRaises(ValueError):
                ml.ModelLibrary(MagicMock()).action({'operation': 'useAssistant', 'id': 'qwen3.5-9b'}, MagicMock(), None, None, save_settings=saved.update)
        with patch.object(ml, 'installed_path', return_value='M/gemma.gguf'), patch.object(ml, 'extra_installed', return_value=False):
            with self.assertRaises(ValueError):
                ml.ModelLibrary(MagicMock()).action({'operation': 'useAssistant', 'id': 'gemma-4-e4b'}, MagicMock(), None, None, save_settings=saved.update)


class EngineChoiceTests(unittest.TestCase):
    def test_vulkan_only_on_amd_or_intel_unless_forced(self):
        with patch.object(ml, 'vulkan_engine_path', return_value=Path('V/llama-server.exe')):
            self.assertIsNone(ml.chosen_chat_engine('auto', 'auto', pc(16, [('RTX', 'NVIDIA', 8)])))
            self.assertEqual(ml.chosen_chat_engine('auto', 'auto', pc(16, [('RX', 'AMD', 8)])), str(Path('V/llama-server.exe')))
            self.assertEqual(ml.chosen_chat_engine('vulkan', 'auto', pc(16, [('RTX', 'NVIDIA', 8)])), str(Path('V/llama-server.exe')))
            self.assertIsNone(ml.chosen_chat_engine('bundled', 'auto', pc(16, [('RX', 'AMD', 8)])))
            self.assertIsNone(ml.chosen_chat_engine('vulkan', '0', pc(16, [('RX', 'AMD', 8)])))
        with patch.object(ml, 'vulkan_engine_path', return_value=None):
            self.assertIsNone(ml.chosen_chat_engine('vulkan', 'auto', pc(16, [('RX', 'AMD', 8)])))

    def test_vulkan_uses_the_main_graphics_card_not_built_in_graphics(self):
        listing = ('Available devices:\n  Vulkan0: Intel(R) RaptorLake-S Mobile Graphics Controller (8053 MiB, 7395 MiB free)\n'
                   '  Vulkan1: AMD Radeon RX 7800 XT (16368 MiB, 15000 MiB free)\n')
        hw = pc(32, [('AMD Radeon RX 7800 XT', 'AMD', 16), ('Intel(R) UHD Graphics', 'Intel', 0.125)])
        ml._DEVICE_CACHE.clear()
        with patch('subprocess.run', return_value=MagicMock(stdout=listing, stderr='')):
            self.assertEqual(ml.vulkan_device('srv.exe', hw), 'Vulkan1')
            self.assertIsNone(ml.vulkan_device('srv.exe', pc(32, [('Intel(R) UHD Graphics', 'Intel', 0.125)])))
        ml._DEVICE_CACHE.clear()
        source = (Path(ml.__file__).parent / 'integrated_runtime.py').read_text(encoding='utf-8')
        self.assertIn('command[1:1] = ["--device", device]', source)

    def test_unknown_options_are_dropped_with_their_values(self):
        command = ['srv', '-m', 'a.gguf', '-ngl', 'auto', '--load-mode', 'mmap', '--jinja', '--reasoning-effort', 'low', '--no-ui', '--api-key', 'k', '-t', '8']
        flags = {'-m', '-ngl', '--jinja', '--no-webui', '--api-key', '-t'}
        self.assertEqual(ml.adapt_server_command(command, flags), ['srv', '-m', 'a.gguf', '-ngl', 'auto', '--jinja', '--no-webui', '--api-key', 'k', '-t', '8'])
        self.assertEqual(ml.adapt_server_command(command, set()), command)
        # Review: a generated API key can start with '-'.
        keyed = ['srv', '--api-key', '-abcDEF_x', '--host', '127.0.0.1', '--port', '9']
        self.assertEqual(ml.adapt_server_command(keyed, {'--api-key', '--host', '--port'}), keyed)

    def test_engine_change_restarts_the_model_and_uses_its_own_folder(self):
        import integrated_runtime
        source = Path(integrated_runtime.__file__).read_text(encoding='utf-8')
        self.assertIn("self.cfg.get('chat_gpu_layers',-1),self.cfg.get('chat_engine','auto'))", source)
        self.assertIn('cwd=str(server.parent if alternate else APP_DIR)', source)
        app_source = (Path(ml.__file__).parent / 'app.py').read_text(encoding='utf-8')
        self.assertIn("args.get('operation') in {'list','hardware','externalScan'}", app_source)

    def test_runtime_uses_the_choice(self):
        import integrated_runtime
        source = Path(integrated_runtime.__file__).read_text(encoding='utf-8')
        self.assertIn('chosen_chat_engine(load_config().get("chat_engine", "auto"), layers, multimodal=bool(projector or audio))', source)
        self.assertIn('command = adapt_server_command(command, server_flags(server))', source)
        self.assertEqual(integrated_runtime.load_config().get('chat_engine') in {'auto', 'bundled', 'vulkan'}, True)


if __name__ == '__main__':
    unittest.main()
