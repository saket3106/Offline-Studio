"""Review findings BUG-025 / BUG-045 / BUG-057 (model parts). No network, no engine: urllib/http/subprocess are faked."""
import hashlib
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import model_inspection as mi
import model_library as ml
import model_runtime as mr

GIB = 1024 ** 3


def gstr(text):
    raw = text.encode()
    return struct.pack('<Q', len(raw)) + raw


def gguf(rows, tail=1024):
    raw = b'GGUF' + struct.pack('<IQQ', 3, 1, len(rows))
    for key, tag, payload in rows:
        raw += gstr(key) + struct.pack('<I', tag) + payload
    raw += gstr('w') + struct.pack('<IQIQ', 1, 1, 0, 0)
    return raw + b'\0' * ((-len(raw)) % 32) + b'\0' * tail


def inspect(raw):
    with tempfile.TemporaryDirectory(prefix='offlinegpt-review-models-') as tmp:
        path = Path(tmp).resolve() / 'm.gguf'
        path.write_bytes(raw)
        return mi.inspect_gguf(path)


class InspectionTests(unittest.TestCase):
    def test_large_vocabulary_arrays_exceed_one_million_items_in_total(self):
        arrays = b''.join(gstr(k) + struct.pack('<I', 9) + struct.pack('<IQ', 0, 400000) + b'\1' * 400000
                          for k in ('a.one', 'a.two', 'a.three'))
        raw = b'GGUF' + struct.pack('<IQQ', 3, 1, 4)
        raw += gstr('general.architecture') + struct.pack('<I', 8) + gstr('llama') + arrays
        raw += gstr('w') + struct.pack('<IQIQ', 1, 1, 0, 0)
        raw += b'\0' * ((-len(raw)) % 32) + b'\0' * 1024
        self.assertEqual(inspect(raw)['status'], 'STATIC_METADATA_INSPECTED')

    def test_single_array_beyond_the_per_array_cap_is_still_rejected(self):
        raw = gguf([('a.big', 9, struct.pack('<IQ', 0, 4000001))])
        with self.assertRaises(mi.InspectionError):
            inspect(raw)

    def test_empty_chat_template_has_no_identity_hash(self):
        result = inspect(gguf([('general.architecture', 8, gstr('llama')), ('tokenizer.chat_template', 8, gstr('  '))]))
        template = result['metadata']['tokenizer.chat_template']
        self.assertIsNone(template['sha256'])
        self.assertTrue(any('Chat template absent' in w for w in result['warnings']))
        info = mr.ModelInfo.from_inspection(result)
        self.assertIsNone(info.template_sha256)

    def test_empty_general_name_falls_back_to_architecture(self):
        result = inspect(gguf([('general.architecture', 8, gstr('llama')), ('general.name', 8, gstr(''))]))
        self.assertEqual(mr.ModelInfo.from_inspection(result).display_name, 'llama')


class RuntimeTests(unittest.TestCase):
    def test_reasoning_cap_never_exceeds_the_request(self):
        self.assertLess(mr.reasoning_cap('low', 100), 100)
        self.assertLess(mr.reasoning_cap('high', 10), 10)
        self.assertGreaterEqual(mr.reasoning_cap('high', 0), 1)
        self.assertEqual(mr.reasoning_cap('high', 4096), 1280)
        self.assertLessEqual(mr.reasoning_cap('high', 900), 900 - 64)
        self.assertIsNone(mr.reasoning_cap('off', 100))

    def info(self):
        meta = {'general.architecture': 'llama', 'llama.block_count': 8, 'llama.embedding_length': 512,
                'llama.attention.head_count': 8, 'llama.attention.head_count_kv': 8, 'llama.context_length': 8192}
        return mr.ModelInfo('llama', 'x', GIB, 8192, None, 'h', (), meta, ())

    def test_estimate_accepts_unknown_ram(self):
        result = mr.estimate_memory(self.info(), 2048, available_ram=None)
        self.assertIsNone(result['cpuLikelyFits'])
        self.assertIsNone(result['hybrid_likely_fits'])
        with self.assertRaises(ValueError):
            mr.estimate_memory(self.info(), None, available_ram=GIB)
        with self.assertRaises(ValueError):
            mr.estimate_memory(self.info(), 2048, available_ram=-1)

    def test_custom_profile_clamps_context_threads_and_layers(self):
        for ctx in (0, -5, 'auto', None, 1.5):
            with self.subTest(ctx=ctx):
                r = mr.estimate_memory(self.info(), 4096, available_ram=8 * GIB, profile='custom', custom_options={'context': ctx, 'threads': 'x', 'batch': 0, 'gpu_layers': 'many'})
                self.assertEqual(r['context'], 4096)
                self.assertGreaterEqual(r['threads'], 1)
                self.assertGreaterEqual(r['batch'], 1)
        r = mr.estimate_memory(self.info(), 4096, available_ram=8 * GIB, profile='custom', custom_options={'context': 1024})
        self.assertEqual(r['context'], 1024)


class DeviceAndFlagTests(unittest.TestCase):
    def setUp(self):
        ml._DEVICE_CACHE.clear()
        ml._FLAG_CACHE.clear()
        self.addCleanup(ml._DEVICE_CACHE.clear)
        self.addCleanup(ml._FLAG_CACHE.clear)

    @staticmethod
    def hw():
        gpus = [dict(name='Intel(R) UHD Graphics', vendor='Intel', vramBytes=128 * 1024 ** 2, integrated=True),
                dict(name='NVIDIA GeForce RTX 4060 Laptop GPU', vendor='NVIDIA', vramBytes=8 * GIB, integrated=False)]
        return {'gpus': gpus}

    def test_names_keep_trademark_parentheses_and_pick_the_discrete_card(self):
        listing = ('Available devices:\n  Vulkan0: Intel(R) UHD Graphics (128 MiB, 100 MiB free)\n'
                   '  Vulkan1: NVIDIA GeForce RTX 4060 Laptop GPU (8188 MiB, 7000 MiB free)\n')
        with patch('subprocess.run', return_value=MagicMock(stdout=listing, stderr='', returncode=0)):
            self.assertEqual(ml.vulkan_device('srv.exe', self.hw()), 'Vulkan1')
        self.assertEqual(ml._DEVICE_CACHE['srv.exe'], [('Vulkan0', 'Intel(R) UHD Graphics'),
                                                       ('Vulkan1', 'NVIDIA GeForce RTX 4060 Laptop GPU')])

    def test_amd_tm_names(self):
        listing = '  Vulkan0: AMD Radeon(TM) Graphics (512 MiB, 400 MiB free)\n  Vulkan1: AMD Radeon(TM) RX 7800 XT (16368 MiB, 1 MiB free)\n'
        hw = {'gpus': [dict(name='AMD Radeon(TM) RX 7800 XT', vendor='AMD', vramBytes=16 * GIB, integrated=False)]}
        with patch('subprocess.run', return_value=MagicMock(stdout=listing, stderr='', returncode=0)):
            self.assertEqual(ml.vulkan_device('srv2.exe', hw), 'Vulkan1')

    def test_failures_are_not_cached(self):
        bad = MagicMock(stdout='', stderr='boom', returncode=1)
        good = MagicMock(stdout='  Vulkan0: X GPU (8188 MiB, 1 MiB free)\n', stderr='', returncode=0)
        hw = {'gpus': [dict(name='X GPU', vendor='AMD', vramBytes=8 * GIB, integrated=False)]}
        import subprocess
        with patch('subprocess.run', side_effect=[subprocess.TimeoutExpired('s', 60), bad, good]) as run:
            self.assertIsNone(ml.vulkan_device('s3.exe', hw))
            self.assertIsNone(ml.vulkan_device('s3.exe', hw))
            self.assertEqual(ml.vulkan_device('s3.exe', hw), 'Vulkan0')
            self.assertEqual(ml.vulkan_device('s3.exe', hw), 'Vulkan0')
            self.assertEqual(run.call_count, 3)

    def test_server_flags_cache_only_successes(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'llama-server.exe'
            exe.write_bytes(b'x')
            outs = [MagicMock(stdout='', stderr='', returncode=0), MagicMock(stdout='--bad', stderr='', returncode=1),
                    MagicMock(stdout='--port --device', stderr='', returncode=0)]
            with patch('subprocess.run', side_effect=outs) as run:
                self.assertEqual(ml.server_flags(exe), set())
                self.assertEqual(ml.server_flags(exe), {'--bad'})
                self.assertEqual(ml.server_flags(exe), {'--port', '--device'})
                self.assertEqual(ml.server_flags(exe), {'--port', '--device'})
                self.assertEqual(run.call_count, 3)


class ReferenceTests(unittest.TestCase):
    def test_same_path_resolves_relative_and_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            os.chdir(tmp)
            try:
                Path('m.gguf').write_bytes(b'x')
                self.assertTrue(ml._same_path('m.gguf', str(Path(tmp).resolve() / 'm.gguf')))
                self.assertTrue(ml._same_path('./sub/../m.gguf', str(Path(tmp).resolve() / 'm.gguf')))
                self.assertFalse(ml._same_path('m.gguf', str(Path(tmp).resolve() / 'other.gguf')))
                if os.name == 'nt':
                    self.assertTrue(ml._same_path('M.GGUF', str(Path(tmp).resolve() / 'm.gguf')))
            finally:
                os.chdir(old)

    def test_remove_refuses_relative_active_path(self):
        ws = MagicMock()
        ws.con.in_transaction = False
        ws.con.execute.return_value.fetchone.side_effect = [('x', 'y'), ('local_model_references',), ]
        lib = ml.ModelLibrary(ws)
        with tempfile.TemporaryDirectory() as tmp:
            old = os.getcwd()
            os.chdir(tmp)
            try:
                target = str(Path(tmp).resolve() / 'm.gguf')
                with patch.object(ml.ModelLibrary, '_exists', return_value=True):
                    ws.con.execute.return_value.fetchone.side_effect = None
                    ws.con.execute.return_value.fetchone.return_value = (target, '{}')
                    with self.assertRaises(ValueError):
                        lib.remove_reference('id', 'm.gguf')
                    with self.assertRaises(ValueError):
                        lib.remove_reference('id', '', loaded_path='M.gguf' if os.name == 'nt' else 'm.gguf')
            finally:
                os.chdir(old)


@unittest.skipUnless(os.name == 'nt', 'pinned discovery uses the Windows handle adapter')
class DiscoveryTests(unittest.TestCase):
    def test_private_subfolders_are_skipped_and_missing_root_is_a_value_error(self):
        with tempfile.TemporaryDirectory(prefix='offlinegpt-discover-') as tmp:
            root = Path(tmp).resolve()
            (root / 'models').mkdir()
            (root / 'models' / 'hidden.gguf').write_bytes(b'x')
            (root / '.cache').mkdir()
            (root / 'ok').mkdir()
            (root / 'ok' / 'a.gguf').write_bytes(b'x')
            (root / 'top.gguf').write_bytes(b'x')
            names = sorted(Path(p).name for p in ml.discover_models(str(root))['paths'])
            self.assertEqual(names, ['a.gguf', 'top.gguf'])
            with self.assertRaises(ValueError):
                ml.discover_models(str(root / 'missing'))
            with self.assertRaises(ValueError):
                ml.discover_models(str(root / 'top.gguf'))


class FakeResponse:
    def __init__(self, status, body=b'', headers=None):
        self.status, self.body, self.headers = status, body, headers or {}
        self.pos = 0

    def getheader(self, name, default=None):
        return self.headers.get(name, default)

    def read(self, n=-1):
        n = len(self.body) - self.pos if n is None or n < 0 else n
        chunk = self.body[self.pos:self.pos + n]
        self.pos += len(chunk)
        return chunk


class FakeConn:
    def __init__(self, script, log):
        self.script, self.log, self.closed = script, log, False

    def request(self, method, path, headers=None):
        self.log.append(dict(headers or {}))
        if isinstance(self.script[0], BaseException):
            raise self.script[0]

    def getresponse(self):
        return self.script.pop(0)

    def close(self):
        self.closed = True


def connector(responses, conns):
    queue = list(responses)

    def connect(host):
        conn = FakeConn([queue.pop(0)], conns.setdefault('log', []))
        conns.setdefault('all', []).append(conn)
        return conn
    return connect


URL = 'https://huggingface.co/x/y/resolve/main/f.bin'


class OpenDownloadTests(unittest.TestCase):
    def test_connection_closed_on_every_failure(self):
        for script in (OSError('reset'), FakeResponse(500), FakeResponse(416), FakeResponse(206, headers={'Content-Range': 'bytes 0-9/100'}),
                       FakeResponse(206, headers={'Content-Range': 'garbage'})):
            with self.subTest(script=getattr(script, 'status', script)):
                conns = {}
                with self.assertRaises((OSError, RuntimeError)):
                    ml._open_download(URL, 10, connector([script], conns), 100)
                self.assertTrue(conns['all'][0].closed)

    def test_416_is_distinct_and_valid_206_is_accepted(self):
        with self.assertRaises(ml.RangeNotSatisfiable):
            ml._open_download(URL, 10, connector([FakeResponse(416)], {}), 100)
        conns = {}
        response, conn = ml._open_download(URL, 10, connector([FakeResponse(206, headers={'Content-Range': 'bytes 10-99/100'})], conns), 100)
        self.assertEqual(response.status, 206)
        self.assertFalse(conn.closed)
        with self.assertRaises(RuntimeError):
            ml._open_download(URL, 10, connector([FakeResponse(206, headers={'Content-Range': 'bytes 10-99/999'})], {}), 100)

    def test_ports_other_than_443_and_foreign_hosts_are_refused(self):
        for url in ('https://huggingface.co:8443/f', 'https://evil.example/f', 'http://huggingface.co/f'):
            with self.assertRaises(ValueError):
                ml._open_download(url, 0, connector([], {}))

    def test_redirect_to_foreign_host_closes_first_connection(self):
        conns = {}
        redirect = FakeResponse(302, headers={'Location': 'https://evil.example/x'})
        with self.assertRaises(ValueError):
            ml._open_download(URL, 0, connector([redirect], conns))
        self.assertTrue(conns['all'][0].closed)


class DownloadEntryTests(unittest.TestCase):
    def test_416_restarts_from_scratch_and_still_verifies_the_hash(self):
        data = b'a' * 100
        entry = {'id': 't', 'kind': 'voice', 'name': 'T', 'file': 'f.bin', 'url': URL, 'bytes': 100, 'sha256': hashlib.sha256(data).hexdigest()}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / 'Whisper'
            folder.mkdir()
            (folder / 'f.bin.part').write_bytes(b'z' * 40)
            conns = {}
            connect = connector([FakeResponse(416), FakeResponse(200, data)], conns)
            result = ml.download_entry(entry, root=root, connect=connect, disk_fn=lambda p: MagicMock(free=10 * GIB))
            self.assertTrue(result['verified'])
            self.assertEqual((folder / 'f.bin').read_bytes(), data)
            self.assertEqual(conns['log'][0].get('Range'), 'bytes=40-')
            self.assertNotIn('Range', conns['log'][1])
            self.assertTrue(all(c.closed for c in conns['all']))

    def test_wrong_content_is_never_marked_verified(self):
        entry = {'id': 't', 'kind': 'voice', 'name': 'T', 'file': 'f.bin', 'url': URL, 'bytes': 100, 'sha256': '0' * 64}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(RuntimeError):
                ml.download_entry(entry, root=root, connect=connector([FakeResponse(200, b'b' * 100)], {}), disk_fn=lambda p: MagicMock(free=10 * GIB))
            self.assertFalse((root / 'Whisper' / 'f.bin').exists())


class InstallEngineTests(unittest.TestCase):
    def make_zip(self, path, with_server=True):
        with zipfile.ZipFile(path, 'w') as z:
            if with_server:
                z.writestr('llama-server.exe', b'MZ')
            z.writestr('ggml.dll', b'x')

    def test_leftover_staging_tree_and_unique_incomplete_names(self):
        entry = {'folder': 'eng'}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / 'eng.staging' / 'sub').mkdir(parents=True)
            (folder / 'eng.staging' / 'sub' / 'junk.txt').write_text('x')
            (folder / 'eng').mkdir()
            (folder / 'eng' / 'partial.dll').write_bytes(b'x')
            archive = folder / 'a.zip'
            self.make_zip(archive)
            (folder / 'eng.incomplete-1000').mkdir()
            with patch.object(ml.time, 'time', return_value=1000.0):
                path = ml._install_engine(entry, archive, folder)
            self.assertTrue(Path(path).is_file())
            self.assertFalse((folder / 'eng.staging').exists())
            self.assertTrue((folder / 'eng.incomplete-1000').is_dir())
            self.assertTrue((folder / 'eng.incomplete-1000-1' / 'partial.dll').is_file())

    def test_staging_removed_when_package_has_no_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            archive = folder / 'a.zip'
            self.make_zip(archive, with_server=False)
            with self.assertRaises(RuntimeError):
                ml._install_engine({'folder': 'eng'}, archive, folder)
            self.assertFalse((folder / 'eng.staging').exists())


if __name__ == '__main__':
    unittest.main()
