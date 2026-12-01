"""UI-thread stalls found by the first run-diagnostics report (DECISIONS 2026-12-01 "UI-thread stalls").

Image discovery compared every file with every Library row (8 s at startup); model and agent
status re-read GGUF headers (~0.6 s per model) and ran nvidia-smi twice on the UI thread."""
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import app
import integrated_runtime
import model_inspection as m

try:
    from test_model_inspection import fixture
except ModuleNotFoundError:
    from tests.test_model_inspection import fixture


class InspectionCacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='offlinegpt-gguf-cache-')
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.path = self.root / 'model.gguf'
        self.path.write_bytes(fixture([('general.name', 8, 'Cached'), ('general.architecture', 8, 'qwen3')]))
        self.cache_file = self.root / 'cache' / 'gguf_inspection.json'
        saved = (dict(m._cache), m._cache_file, m._cache_loaded)
        def restore():
            m._cache.clear(); m._cache.update(saved[0]); m._cache_file, m._cache_loaded = saved[1], saved[2]
        self.addCleanup(restore)
        m._cache.clear(); m.configure_cache(self.cache_file)
        limit = patch.object(m, 'CACHE_MIN_BYTES', 0); limit.start(); self.addCleanup(limit.stop)

    def test_second_read_and_next_launch_reuse_the_header_review(self):
        with patch.object(m, '_inspect_gguf', wraps=m._inspect_gguf) as read:
            first = m.inspect_gguf(self.path)
            second = m.inspect_gguf(self.path)
            self.assertEqual(read.call_count, 1)
            self.assertEqual(second['metadata']['general.name'], 'Cached')
            self.assertEqual(second['fileObservation'], first['fileObservation'])
            m._cache.clear(); m.configure_cache(self.cache_file)  # a new launch
            third = m.inspect_gguf(self.path)
            self.assertEqual(read.call_count, 1)
        self.assertIsInstance(third['fileObservation'], tuple)
        self.assertEqual(tuple(third['fileObservation']), m.identity(self.path.stat()))
        # Keys carry a format version ('v2|', 2026-12-02: sliding-window metadata kept) so older entries are read again.
        self.assertIn(m._cache_key(self.path), json.loads(self.cache_file.read_text(encoding='utf-8')))
        self.assertTrue(m._cache_key(self.path).endswith(str(self.path).lower()))

    def test_a_changed_file_is_read_again(self):
        m.inspect_gguf(self.path)
        time.sleep(0.02)
        self.path.write_bytes(fixture([('general.name', 8, 'Replaced'), ('general.architecture', 8, 'qwen3')], tail=2048))
        self.assertEqual(m.inspect_gguf(self.path)['metadata']['general.name'], 'Replaced')

    def test_callers_cannot_change_the_remembered_result(self):
        m.inspect_gguf(self.path)['metadata']['general.name'] = 'mutated'
        self.assertEqual(m.inspect_gguf(self.path)['metadata']['general.name'], 'Cached')

    def test_cancel_still_wins_over_a_cached_result(self):
        m.inspect_gguf(self.path)
        event = threading.Event(); event.set()
        with self.assertRaisesRegex(m.InspectionError, 'cancelled'):
            m.inspect_gguf(self.path, cancel_event=event)

    def test_small_files_are_never_remembered(self):
        with patch.object(m, 'CACHE_MIN_BYTES', 64 * 1024 ** 2), patch.object(m, '_inspect_gguf', wraps=m._inspect_gguf) as read:
            m.inspect_gguf(self.path); m.inspect_gguf(self.path)
        self.assertEqual(read.call_count, 2)
        self.assertFalse(self.cache_file.exists())

    def test_a_damaged_cache_file_is_ignored(self):
        self.cache_file.parent.mkdir(parents=True); self.cache_file.write_text('{not json', encoding='utf-8')
        m.configure_cache(self.cache_file)
        self.assertEqual(m.inspect_gguf(self.path)['metadata']['general.name'], 'Cached')

    def test_launch_warmup_reads_the_selected_models(self):
        cfg = {'chat_backend': 'bundled', 'gpt_oss_gguf': str(self.path), 'vision_model': str(self.root / 'absent.gguf'),
               'vision_projector': str(self.path)}
        with patch.object(m, '_inspect_gguf', wraps=m._inspect_gguf) as read:
            self.assertEqual(app.warm_model_inspections(cfg), 2)
            self.assertEqual(read.call_count, 1)  # the second name is the same file: already remembered


class LaunchWarmupTests(unittest.TestCase):
    def test_warmup_reads_headers_imports_status_modules_and_sd_cli_flags(self):
        import sys
        with tempfile.TemporaryDirectory() as folder:
            cli = Path(folder) / 'sd-cli.exe'; cli.write_bytes(b'x')
            with patch.object(app, 'warm_model_inspections') as headers, \
                 patch.object(app, 'load_config', return_value={'sd_cli': str(cli)}), \
                 patch.object(integrated_runtime, 'sd_cli_capabilities') as flags:
                app.warm_status_calls()
        headers.assert_called_once_with()
        flags.assert_called_once()
        self.assertIn('agent_mcp', sys.modules); self.assertIn('intelligence_host', sys.modules)

    def test_sd_cli_flags_are_shared_by_every_engine_manager(self):
        with tempfile.TemporaryDirectory() as folder:
            cli = Path(folder) / 'sd-cli.exe'; cli.write_bytes(b'x')
            done = type('R', (), {'returncode': 0, 'stdout': 'usage --ref-image -r', 'stderr': ''})()
            with patch.object(integrated_runtime.subprocess, 'run', return_value=done) as run:
                first = integrated_runtime.sd_cli_capabilities(cli)
                second = integrated_runtime.EngineManager.image_capabilities(None, cli)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(first, {'--ref-image', '-r'}); self.assertEqual(second, first)
            second.add('mutated')
            self.assertNotIn('mutated', integrated_runtime.sd_cli_capabilities(cli))
        source = Path(app.__file__).read_text(encoding='utf-8')
        self.assertIn("threading.Thread(target=warm_status_calls,name='status-warmup',daemon=True).start()", source)

    def test_sd_cli_flags_are_remembered_across_launches(self):
        # Live diagnostics 2026-12-02: the first getAgentStatus waited 1.7 s on the UI thread for `sd-cli --help`.
        import model_library
        with tempfile.TemporaryDirectory() as folder:
            cli = Path(folder) / 'sd-cli.exe'; cli.write_bytes(b'x'); store = Path(folder) / 'cache' / 'sd_cli_flags.json'
            done = type('R', (), {'returncode': 0, 'stdout': 'usage --ref-image -r', 'stderr': ''})()
            try:
                integrated_runtime.configure_sd_cli_cache(store)
                with patch.object(model_library, 'nvidia_pack_installed', return_value=True), \
                     patch.object(integrated_runtime.subprocess, 'run', return_value=done) as run:
                    integrated_runtime._SD_CLI_CAPABILITIES.clear()
                    self.assertEqual(integrated_runtime.sd_cli_capabilities(cli), {'--ref-image', '-r'})
                    integrated_runtime._SD_CLI_CAPABILITIES.clear()  # next launch
                    self.assertEqual(integrated_runtime.sd_cli_capabilities(cli), {'--ref-image', '-r'})
                    self.assertEqual(run.call_count, 1)
                    cli.write_bytes(b'xy')  # a new sd-cli build is probed again
                    integrated_runtime._SD_CLI_CAPABILITIES.clear()
                    integrated_runtime.sd_cli_capabilities(cli)
                    self.assertEqual(run.call_count, 2)
                    store.write_text('{damaged', encoding='utf-8'); integrated_runtime._SD_CLI_CAPABILITIES.clear()
                    self.assertEqual(integrated_runtime.sd_cli_capabilities(cli), {'--ref-image', '-r'})
                    self.assertEqual(run.call_count, 3)
                failed = type('R', (), {'returncode': 1, 'stdout': '', 'stderr': 'missing dll'})()
                store.unlink(); cli.write_bytes(b'xyz'); integrated_runtime._SD_CLI_CAPABILITIES.clear()
                with patch.object(model_library, 'nvidia_pack_installed', return_value=True), \
                     patch.object(integrated_runtime.subprocess, 'run', return_value=failed):
                    self.assertEqual(integrated_runtime.sd_cli_capabilities(cli), set())
                self.assertFalse(store.exists())  # a failed start is not remembered
            finally:
                integrated_runtime.configure_sd_cli_cache(None); integrated_runtime._SD_CLI_CAPABILITIES.clear()
        self.assertIn("configure_sd_cli_cache(DATA_DIR/'cache'/'sd_cli_flags.json')", Path(app.__file__).read_text(encoding='utf-8'))


class GpuStatusSnapshotTests(unittest.TestCase):
    def setUp(self):
        saved = dict(integrated_runtime._GPU_STATUS)
        self.addCleanup(lambda: integrated_runtime._GPU_STATUS.update(saved))
        integrated_runtime._GPU_STATUS.update(at=None, used=None, free=None, busy=False)

    def test_nvidia_smi_never_runs_on_the_calling_thread(self):
        callers = []
        def slow(value):
            def read():
                callers.append(threading.current_thread()); time.sleep(0.3); return value
            return read
        with patch.object(integrated_runtime, 'gpu_memory_used', slow(1)), patch.object(integrated_runtime, 'available_cuda_memory', slow(2)):
            started = time.perf_counter()
            first = integrated_runtime.gpu_status_snapshot()
            self.assertLess(time.perf_counter() - started, 0.1)
            self.assertIsNone(first['free'])
            self.assertTrue(integrated_runtime.gpu_status_snapshot() is not None)  # no second refresh while one runs
            deadline = time.monotonic() + 3
            while integrated_runtime._GPU_STATUS['busy'] and time.monotonic() < deadline:
                time.sleep(0.02)
            self.assertEqual(integrated_runtime.gpu_status_snapshot()['free'], 2)
        self.assertEqual(len(callers), 2)
        self.assertNotIn(threading.current_thread(), callers)


class HistoricalImageDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        for item in (patch.object(app, 'DB_PATH', self.root / 'offline_gpt.sqlite3'), patch.object(app, 'DATA_DIR', self.root),
                     patch.object(app, 'ensure_thumbnail', return_value='')):
            item.start(); self.addCleanup(item.stop)
        generated = self.root / 'generated'; generated.mkdir()
        for n in range(30):
            (generated / f'flux_{n}.png').write_bytes(b'png')
        self.store = app.Store()
        self.addCleanup(self.store.con.close)

    def rows(self):
        return self.store.con.execute('SELECT COUNT(*) FROM library_images').fetchone()[0]

    def test_each_file_is_added_once_with_linear_key_work(self):
        self.assertEqual(self.rows(), 30)
        import workspace_services
        with patch.object(workspace_services, 'library_asset_key', wraps=workspace_services.library_asset_key) as key:
            self.store.auto_discover_historical_images()
        self.assertEqual(self.rows(), 30)
        self.assertLessEqual(key.call_count, 2 * 30)  # one key per row plus one per file, not rows x files

    def test_background_discovery_does_file_work_without_the_store_lock(self):
        (self.root / 'generated' / 'flux_new.png').write_bytes(b'png')
        held = []
        def thumb(path, thumb_dir=None):
            held.append(self.store.lock._is_owned()); return ''
        with patch.object(app, 'ensure_thumbnail', side_effect=thumb):
            thread = self.store.start_background_discovery(); thread.join(10)
        self.assertNotEqual(thread, threading.current_thread())
        self.assertEqual(self.rows(), 31)
        self.assertTrue(held); self.assertFalse(any(held))

    def test_chat_images_keep_the_asking_prompt_and_known_images_keep_their_thumbnail(self):
        image = self.root / 'generated' / 'flux_chat.png'
        with self.store.lock:
            self.store.con.execute("INSERT INTO chats(id,title,updated) VALUES('c1','t',1)")
            self.store.con.execute("INSERT INTO messages(chat_id,role,content,attachment,created) VALUES('c1','user','draw a fox','',1)")
            self.store.con.execute("INSERT INTO messages(chat_id,role,content,attachment,created) VALUES('c1','assistant','done 512x512',?,2)", (str(image),))
            self.store.con.commit()
        image.write_bytes(b'png')
        with patch.object(app, 'ensure_thumbnail', return_value='') as thumb:
            self.assertEqual(self.store.auto_discover_historical_images(), 1)
            row = self.store.con.execute('SELECT user_prompt,chat_id,final_dimensions FROM library_images WHERE path=?', (str(image),)).fetchone()
            self.assertEqual(row, ('draw a fox', 'c1', '512 × 512'))
            thumb.reset_mock()
            self.assertEqual(self.store.auto_discover_historical_images(), 0)
            self.assertIn(str(image), [str(c.args[0]) for c in thumb.call_args_list])  # thumbnail restored if deleted

    def test_the_app_store_discovers_in_the_background(self):
        source = Path(app.__file__).read_text(encoding='utf-8')
        self.assertIn("self.store=startup_step('store',lambda:Store(background_discovery=True))", source)


if __name__ == '__main__':
    unittest.main()
