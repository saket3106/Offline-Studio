"""The download queue (download_manager.py) and the Hugging Face browser (hub_library.py), owner 2026-12-15: "the download
was not trackable ... pause it delete it stop it cancel it ... like ollama lm studio has a proper download manager"."""
import hashlib
import io
import json
import os
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import download_manager as dm
import hub_library as hub
import model_library as ml

GIB = 1024 ** 3
URL = 'https://huggingface.co/x/resolve/main/test.gguf'


class Response:
    def __init__(self, status, body=b'', headers=None, gate=None):
        self.status, self.body, self.headers, self.gate = status, io.BytesIO(body), headers or {}, gate

    def read(self, n=-1):
        if self.gate:
            self.gate()
        return self.body.read(n)

    def getheader(self, key, default=''):
        return self.headers.get(key, default)


class Server:
    """A publisher behind a CDN redirect, with ranges; `cut` drops each answer after so many bytes once per request."""

    def __init__(self, files, redirect=True, ranges=True, cut=None, gate=None, fail=0):
        self.files, self.redirect, self.ranges, self.cut, self.gate, self.fail = files, redirect, ranges, cut, gate, fail
        self.requests, self.lock = [], threading.Lock()

    def __call__(self, host):
        server = self

        class Connection:
            def request(self, method, path, headers=None):
                self.path, self.headers = path, headers or {}
                with server.lock:
                    server.requests.append((host, path, dict(self.headers)))

            def getresponse(self):
                if server.redirect and host == 'huggingface.co':
                    return Response(302, headers={'Location': 'https://cas-bridge.xethub.hf.co/' + self.path.split('/')[-1]})
                with server.lock:
                    if server.fail:
                        server.fail -= 1
                        return Response(503)
                data = server.files[self.path.split('/')[-1]]
                asked = self.headers.get('Range')
                if not asked or not server.ranges:
                    return Response(200, data, gate=server.gate)
                start, end = asked[6:].split('-')
                start, end = int(start), int(end) if end else len(data) - 1
                body = data[start:end + 1]
                if server.cut and len(body) > server.cut:
                    body = body[:server.cut]
                return Response(206, body, {'Content-Range': f'bytes {start}-{end}/{len(data)}'}, gate=server.gate)

            def close(self):
                pass
        return Connection()


def spec(data, name='test.gguf', **more):
    return {'file': name, 'url': URL.replace('test.gguf', name), 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest(), 'folder': 'Chat', **more}


def wait(condition, seconds=10):
    until = time.monotonic() + seconds
    while time.monotonic() < until:
        if condition():
            return True
        time.sleep(0.01)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / 'Models'
        self.folder = self.root / 'Chat'
        self.data = os.urandom(3 * 1024 * 1024 + 17)
        chunk = patch.object(dm, 'CHUNK', 512 * 1024)
        chunk.start()
        self.addCleanup(chunk.stop)


class FileTests(Base):
    def test_parts_from_several_connections_make_the_exact_file(self):
        server, got = Server({'test.gguf': self.data}), []
        path = dm.fetch_file(spec(self.data), self.folder, report=got.append, connect=server)
        self.assertEqual(Path(path).read_bytes(), self.data)
        self.assertEqual(sum(got), len(self.data))
        self.assertEqual([p.name for p in self.folder.iterdir()], ['test.gguf'])
        self.assertEqual({r[0] for r in server.requests}, {'huggingface.co', 'cas-bridge.xethub.hf.co'})
        self.assertEqual(len({r[2]['Range'] for r in server.requests}), 7)

    def test_short_answers_and_server_errors_are_retried_from_where_they_stopped(self):
        server = Server({'test.gguf': self.data}, cut=200_000, fail=3)
        path = dm.fetch_file(spec(self.data), self.folder, connect=server, waits=(0, 0, 0, 0))
        self.assertEqual(Path(path).read_bytes(), self.data)

    def test_a_server_without_ranges_is_read_in_one_piece(self):
        got = []
        path = dm.fetch_file(spec(self.data), self.folder, report=got.append, connect=Server({'test.gguf': self.data}, ranges=False))
        self.assertEqual(Path(path).read_bytes(), self.data)
        self.assertEqual(sum(got), len(self.data))

    def test_an_older_versions_part_file_is_continued(self):
        self.folder.mkdir(parents=True)
        (self.folder / 'test.gguf.part').write_bytes(self.data[:1_500_000])
        got = []
        dm.fetch_file(spec(self.data), self.folder, report=got.append, connect=Server({'test.gguf': self.data}))
        self.assertEqual(sum(got), len(self.data) - 1_500_000)
        self.assertEqual((self.folder / 'test.gguf').read_bytes(), self.data)

    def test_wrong_bytes_are_deleted_and_nothing_is_installed(self):
        with self.assertRaisesRegex(RuntimeError, 'checksum'):
            dm.fetch_file(spec(self.data), self.folder, connect=Server({'test.gguf': self.data[:-1] + b'!'}))
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_foreign_addresses_missing_files_and_existing_files_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'unexpected address'):
            dm.fetch_file({**spec(self.data), 'url': 'https://evil.example/x'}, self.folder, connect=Server({}))
        gone = lambda host: MagicMock(getresponse=lambda: Response(404))
        with self.assertRaisesRegex(RuntimeError, '404'):
            dm.fetch_file(spec(self.data), self.folder, connect=gone, waits=(0,))
        (self.folder / 'test.gguf').write_bytes(b'mine')
        with self.assertRaisesRegex(ValueError, 'already exists'):
            dm.fetch_file(spec(self.data), self.folder, connect=Server({}))
        self.assertEqual((self.folder / 'test.gguf').read_bytes(), b'mine')

    def test_engine_zip_installs_only_top_level_programs(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, 'w') as z:
            for name in ('llama-server.exe', 'ggml-vulkan.dll', '../evil.dll', 'llama-bench.exe', 'sub/inner.dll', 'readme.txt'):
                z.writestr(name, b'MZ')
        entry, data = ml.catalog_entry('llama-vulkan'), buffer.getvalue()
        row = {**spec(data, entry['file']), 'engine': entry}
        path = dm.fetch_file(row, self.root / 'Engines', connect=Server({entry['file']: data}))
        target = self.root / 'Engines' / entry['folder']
        self.assertEqual(Path(path), target / 'llama-server.exe')
        self.assertEqual(sorted(p.name for p in target.iterdir()), ['ggml-vulkan.dll', 'llama-server.exe'])
        self.assertEqual([p.name for p in (self.root / 'Engines').iterdir()], [entry['folder']])


class QueueTests(Base):
    def manager(self, server, free=100 * GIB, **more):
        self.events = []
        manager = dm.DownloadManager(self.tmp.name, lambda: self.root, emit=self.events.append, connect=server,
                                     disk_fn=lambda p: MagicMock(free=free), **more)
        self.addCleanup(manager.shutdown)
        return manager

    def add(self, manager, *files, key='m', kind='chat'):
        return manager.add(key=key, name='Test model', kind=kind, source='huggingface.co', files=list(files))['jobs'][-1]['id']

    def state(self, manager):
        return manager.snapshot()['jobs'][0]['state'] if manager.snapshot()['jobs'] else None

    def test_every_file_is_fetched_and_the_model_is_set_up(self):
        vision = os.urandom(900_000)
        seen = []
        manager = self.manager(Server({'test.gguf': self.data, 'mmproj.gguf': vision}), complete=lambda job, paths: seen.append(paths) or 'Ready.')
        self.add(manager, spec(self.data), spec(vision, 'mmproj.gguf'))
        self.assertTrue(wait(lambda: self.state(manager) == 'done'))
        job = manager.snapshot()['jobs'][0]
        self.assertEqual((job['done'], job['total'], job['note']), (len(self.data) + len(vision),) * 2 + ('Ready.',))
        self.assertEqual([Path(p).name for p in seen[0]], ['test.gguf', 'mmproj.gguf'])
        states = [e['jobs'][0]['state'] for e in self.events if e['jobs']]
        self.assertEqual(list(dict.fromkeys(states))[:3], ['queued', 'downloading', 'verifying'])

    def test_pause_keeps_what_is_there_and_resume_finishes(self):
        slow = threading.Event()
        server = Server({'test.gguf': self.data}, gate=lambda: slow.wait(0.05))
        manager = self.manager(server)
        job = self.add(manager, spec(self.data))
        self.assertTrue(wait(lambda: manager.snapshot()['jobs'][0]['done'] > 500_000))
        manager.pause(job)
        self.assertEqual(self.state(manager), 'paused')
        self.assertTrue(wait(lambda: manager.thread is None))
        kept = dm.PartFile(self.folder / 'test.gguf', len(self.data)).total()
        self.assertTrue(0 < kept < len(self.data))
        server.requests.clear(); slow.set()
        manager.resume(job)
        self.assertTrue(wait(lambda: self.state(manager) == 'done'))
        self.assertEqual((self.folder / 'test.gguf').read_bytes(), self.data)
        self.assertFalse(any(r[2].get('Range', '').startswith('bytes=0-') for r in server.requests))

    def test_a_restart_lists_the_download_as_paused_and_goes_online_only_when_asked(self):
        slow = threading.Event()
        first = self.manager(Server({'test.gguf': self.data}, gate=lambda: slow.wait(0.05)))
        self.add(first, spec(self.data))
        wait(lambda: first.snapshot()['jobs'][0]['done'] > 300_000)
        first.shutdown()
        server = Server({'test.gguf': self.data})
        second = self.manager(server)
        self.assertEqual((self.state(second), server.requests), ('paused', []))
        second.resume(second.snapshot()['jobs'][0]['id'])
        self.assertTrue(wait(lambda: self.state(second) == 'done'))
        self.assertEqual((self.folder / 'test.gguf').read_bytes(), self.data)

    def test_cancel_removes_the_job_and_its_unfinished_file(self):
        manager = self.manager(Server({'test.gguf': self.data}, gate=lambda: time.sleep(0.03)))
        job = self.add(manager, spec(self.data))
        wait(lambda: manager.snapshot()['jobs'][0]['done'] > 300_000)
        self.assertEqual(manager.cancel(job)['jobs'], [])
        self.assertTrue(wait(lambda: not list(self.folder.iterdir())))

    def test_downloads_run_one_after_another_and_a_second_click_adds_nothing(self):
        other = os.urandom(800_000)
        manager = self.manager(Server({'test.gguf': self.data, 'b.gguf': other}, gate=lambda: time.sleep(0.005)))
        self.add(manager, spec(self.data)); self.add(manager, spec(self.data)); self.add(manager, spec(other, 'b.gguf'), key='b')
        self.assertEqual([j['state'] for j in manager.snapshot()['jobs']][1], 'queued')
        self.assertEqual(len(manager.snapshot()['jobs']), 2)
        self.assertTrue(wait(lambda: all(j['state'] == 'done' for j in manager.snapshot()['jobs'])))
        self.assertEqual(manager.clear()['jobs'], [])

    def test_a_lost_connection_fails_with_a_way_to_continue(self):
        def broken(host):
            raise ConnectionResetError('reset')
        with patch.object(dm, 'fetch_file', side_effect=ConnectionResetError('reset')):
            manager = self.manager(broken)
            job = self.add(manager, spec(self.data))
            self.assertTrue(wait(lambda: self.state(manager) == 'failed'))
        self.assertIn('Resume continues', manager.snapshot()['jobs'][0]['error'])
        manager.connect = Server({'test.gguf': self.data})
        manager.resume(job)
        self.assertTrue(wait(lambda: self.state(manager) == 'done'))

    def test_internet_never_and_a_full_drive_refuse_before_going_online(self):
        server = Server({})
        with self.assertRaisesRegex(ValueError, 'Never'):
            self.add(self.manager(server, blocked=lambda: 'Internet access is Never'), spec(self.data))
        with self.assertRaisesRegex(ValueError, 'disk space'):
            self.add(self.manager(server, free=1024), spec(self.data))
        self.assertEqual(server.requests, [])


class SetUpTests(Base):
    def library(self, selectable=True):
        return MagicMock(import_file=MagicMock(return_value={'id': 'r', 'details': {'name': 'Gemma 4 E4B', 'selectable': selectable}}))

    def test_a_fresh_pc_uses_the_first_models_and_an_existing_choice_stays(self):
        path, saved = 'C:/M/Chat/gemma-4-E4B-it-Q4_K_M.gguf', {}
        with patch.object(ml, 'installed_path', return_value=path):
            note = ml.finish_download({'key': 'gemma-4-e4b', 'kind': 'chat'}, [path], self.library(), {}, saved.update)
            self.assertEqual((saved['gpt_oss_gguf'], saved['assistant_model'], saved['chat_model']), (path, path, 'Gemma 4 E4B'))
            self.assertIn('chat and Live Voice', note)
            saved.clear()
            config = {'gpt_oss_gguf': __file__, 'assistant_model': __file__}
            self.assertEqual(ml.finish_download({'key': 'gemma-4-e4b', 'kind': 'chat'}, [path], self.library(), config, saved.update), 'Ready to use.')
        self.assertEqual(saved, {})

    def test_an_image_model_sets_its_three_files_together(self):
        saved = {}
        ml.finish_download({'key': 'z-image-turbo', 'kind': 'image'}, ['x'], self.library(), {}, saved.update)
        self.assertEqual(saved, {'flux_model': 'z-image-turbo-Q4_K_M.gguf', 'flux_encoder': 'Qwen3-4B-Q4_K_M.gguf', 'flux_vae': 'z-image-ae.safetensors'})
        ml.finish_download({'key': 'unsloth/x/flux-2-klein-4b-Q6_K.gguf', 'kind': 'image', 'use': 'flux2-klein-4b'},
                           ['C:/M/Image/flux-2-klein-4b-Q6_K.gguf'], self.library(), {}, saved.update)
        self.assertEqual((saved['flux_model'], saved['flux_vae']), ('flux-2-klein-4b-Q6_K.gguf', 'flux2-vae.safetensors'))

    def test_deleting_takes_only_the_parts_nothing_else_needs(self):
        image = self.root / 'Image'; image.mkdir(parents=True)
        for name in ('flux-2-klein-4b-Q4_K_M.gguf', 'z-image-turbo-Q4_K_M.gguf', 'Qwen3-4B-Q4_K_M.gguf', 'flux2-vae.safetensors', 'z-image-ae.safetensors'):
            (image / name).write_bytes(b'x')
        gone = {p.name for p in ml.model_files(image / 'z-image-turbo-Q4_K_M.gguf', self.root)}
        self.assertEqual(gone, {'z-image-turbo-Q4_K_M.gguf', 'z-image-ae.safetensors'})
        self.folder.mkdir()
        for name in ('A-4B-Q4_K_M.gguf', 'A-4B-Q8_0.gguf', 'mmproj-A-4B-F16.gguf', 'mmproj-B-F16.gguf'):
            (self.folder / name).write_bytes(b'x')
        self.assertEqual([p.name for p in ml.model_files(self.folder / 'A-4B-Q8_0.gguf', self.root)], ['A-4B-Q8_0.gguf'])
        (self.folder / 'A-4B-Q4_K_M.gguf').unlink()
        self.assertEqual({p.name for p in ml.model_files(self.folder / 'A-4B-Q8_0.gguf', self.root)}, {'A-4B-Q8_0.gguf', 'mmproj-A-4B-F16.gguf'})
        with self.assertRaises(ValueError):
            ml.model_files(__file__, self.root)

    def test_the_installed_list_says_what_uses_each_file(self):
        for name in ('Chat/A-4B-Q4_K_M.gguf', 'Chat/mmproj-A-4B-F16.gguf', 'Image/flux-2-klein-4b-Q6_K.gguf', 'Image/Qwen3-4B-Q4_K_M.gguf', 'Whisper/v.bin'):
            path = self.root / name; path.parent.mkdir(parents=True, exist_ok=True); path.write_bytes(b'xx')
        rows = ml.installed_models({'gpt_oss_gguf': str(self.root / 'Chat/A-4B-Q4_K_M.gguf'), 'flux_model': ''}, self.root)
        self.assertEqual([(r['file'], r['kind'], r['uses'], r['bytes'], r['usable']) for r in rows],
                         [('A-4B-Q4_K_M.gguf', 'chat', ['chat'], 4, True), ('flux-2-klein-4b-Q6_K.gguf', 'image', [], 2, True), ('v.bin', 'voice', [], 2, True)])
        saved = {}
        library = ml.ModelLibrary(MagicMock())
        image = str(self.root / 'Image/flux-2-klein-4b-Q6_K.gguf')
        with self.assertRaisesRegex(ValueError, 'Download this image model first'):
            library.action({'operation': 'useImages', 'path': image}, MagicMock(cfg={}), None, None, save_settings=saved.update)
        with patch.object(ml, 'extra_installed', return_value='x'):
            library.action({'operation': 'useImages', 'path': image}, MagicMock(cfg={}), None, None, save_settings=saved.update)
        self.assertEqual((saved['flux_model'], saved['flux_encoder']), ('flux-2-klein-4b-Q6_K.gguf', 'Qwen3-4B-Q4_K_M.gguf'))


TIER = {'ramBytes': 16 * GIB, 'vramBytes': 6 * GIB, 'image': {'ok': True}}


def listing(repo, params=9e9, architecture='qwen35', tag='text-generation', **more):
    return {'id': repo, 'pipeline_tag': tag, 'downloads': 5, 'trendingScore': 1, 'gguf': {'total': params, 'architecture': architecture, 'chat_template': 't'}, **more}


class HubTests(unittest.TestCase):
    def setUp(self):
        self.asked = []
        offline = patch.object(hub, '_refuse_offline')
        self.refuse = offline.start(); self.addCleanup(offline.stop)
        knows = patch.object(ml, 'engine_knows', side_effect=lambda a: a != 'future')
        knows.start(); self.addCleanup(knows.stop)

    def answer(self, value):
        def get(url, connect=None):
            self.asked.append(url)
            return value
        return patch.object(hub, '_get', side_effect=get)

    def test_only_models_this_pc_can_run_are_listed(self):
        rows = [listing('unsloth/Good-9B-GGUF'), listing('unsloth/Huge-400B-GGUF', 4e11), listing('a/New-9B-GGUF', architecture='future'),
                listing('a/Voice-GGUF', tag='text-to-speech'), listing('a/Good-9B-uncensored-GGUF'), listing('a/Porn-9B-GGUF')]
        with self.answer(rows):
            found = hub.search({}, TIER)
            self.assertEqual([r['repo'] for r in found['results']], ['unsloth/Good-9B-GGUF'])
            self.assertEqual(found['results'][0]['fit']['level'], 'hybrid')
            everything = hub.search({'fits': False, 'query': 'nine'}, TIER)['results']
        self.assertEqual([(r['repo'].split('/')[1], r['usable']) for r in everything], [('Good-9B-GGUF', True), ('Huge-400B-GGUF', True), ('New-9B-GGUF', False)])
        self.assertTrue(all('author=' in u for u in self.asked[:3]) and 'search=nine' in self.asked[-1])

    def test_versions_have_exact_sizes_and_a_download_uses_only_what_was_listed(self):
        blob = lambda name, size: {'rfilename': name, 'size': size, 'lfs': {'sha256': hashlib.sha256(name.encode()).hexdigest()}}
        info = {'gguf': {'architecture': 'qwen35', 'chat_template': 't'}, 'siblings': [blob('M-4B-Q4_K_M.gguf', int(2.7e9)), blob('M-4B-Q8_0.gguf', int(4.6e9)),
                blob('M-4B-BF16.gguf', int(9e9)), blob('mmproj-F16.gguf', int(6e8)), blob('big/M-Q8_0-00001-of-00002.gguf', 5), {'rfilename': 'README.md'}]}
        with self.answer(info):
            found = hub.files({'repo': 'unsloth/M-4B-GGUF'}, TIER)
        self.assertEqual([(v['quant'], v['recommended']) for v in found['versions']], [('Q4_K_M', True), ('Q8_0', False), ('BF16', False)])
        self.assertTrue(found['usable'] and found['vision'])
        job = hub.job_for('unsloth/M-4B-GGUF', 'M-4B-Q4_K_M.gguf')
        self.assertEqual([f['file'] for f in job['files']], ['M-4B-Q4_K_M.gguf', 'mmproj-M-4B-F16.gguf'])
        self.assertTrue(all(f['url'].startswith('https://huggingface.co/unsloth/M-4B-GGUF/resolve/main/') for f in job['files']))
        for repo, name in (('unsloth/M-4B-GGUF', 'other.gguf'), ('evil/x', 'M-4B-Q4_K_M.gguf')):
            with self.assertRaises(ValueError):
                hub.job_for(repo, name)

    def test_names_gated_models_and_internet_never_are_refused(self):
        with self.assertRaises(ValueError):
            hub.files({'repo': '../../etc'}, TIER)
        with self.answer({'gated': 'manual', 'siblings': []}), self.assertRaisesRegex(ValueError, 'sign in'):
            hub.files({'repo': 'a/b'}, TIER)
        self.refuse.side_effect = ValueError('Never')
        with self.answer([]), self.assertRaisesRegex(ValueError, 'Never'):
            hub.search({}, TIER)

    def test_image_models_bring_their_encoder_and_decoder(self):
        self.assertEqual([hub.image_family(r) for r in ('unsloth/FLUX.2-klein-4B-GGUF', 'x/flux-2-klein-base-9b', 'unsloth/Z-Image-Turbo-GGUF', 'x/sdxl')],
                         ['flux2-klein-4b', 'flux2-klein-9b', 'z-image-turbo', None])


class CatalogTests(unittest.TestCase):
    def test_image_models_are_offered_where_the_card_can_draw(self):
        for vram, ram, pick in ((8, 16, 'flux2-klein-9b'), (6, 16, 'flux2-klein-4b')):
            hw = {'cpu': {'cores': 8}, 'gpus': [{'name': 'N', 'vendor': 'NVIDIA', 'vramBytes': vram * GIB, 'integrated': False}], 'ram': {'total': ram * GIB},
                  'cuda': True, 'vulkanDriver': True, 'disk': {'free': 500 * GIB}}
            with tempfile.TemporaryDirectory() as root:
                found = ml.recommendations(hw, Path(root))
            rows = {m['id']: m for m in found['models']}
            self.assertEqual(found['tier']['imageModel'], pick)
            self.assertTrue(rows[pick]['recommended'] and rows[pick]['fits'])
            self.assertEqual(rows[pick]['extrasMissing'], ['text encoder', 'picture decoder'])
        hw['gpus'] = []; hw['cuda'] = False
        with tempfile.TemporaryDirectory() as root:
            found = ml.recommendations(hw, Path(root))
        self.assertEqual(found['tier']['imageModel'], '')
        self.assertFalse(next(m for m in found['models'] if m['id'] == 'flux2-klein-4b')['fits'])

    def test_image_names_and_steps_follow_the_chosen_model(self):
        import app
        self.assertEqual([app.image_model_name(n) for n in ('C:/x/flux-2-klein-9b-Q4_K_M.gguf', 'flux-2-klein-base-4b-Q4_0.gguf', 'z-image-turbo-Q4_K_M.gguf')],
                         ['FLUX.2 Klein 9B', 'FLUX.2 Klein Base 4B', 'Z-Image Turbo'])
        self.assertEqual([app.flux_step_distilled(n) for n in ('flux-2-klein-4b.gguf', 'flux-2-klein-base-4b.gguf', 'z-image-turbo-Q4.gguf', 'z-image-Q4.gguf')],
                         [True, False, True, False])

    def test_the_page_cannot_name_an_address(self):
        source = (Path(ml.__file__).parent / 'app.py').read_text(encoding='utf-8')
        body = source[source.index('def downloadRequest'):source.index('def _downloads(self)')]
        self.assertNotIn("args['url']", body)
        self.assertNotIn("args.get('url'", body)
        self.assertNotIn('ollama', (Path(ml.__file__).parent / 'model_library.py').read_text(encoding='utf-8').lower())


if __name__ == '__main__':
    unittest.main()
