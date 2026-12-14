"""Optimize for this PC, the launch self-check and the run advisor (owner idea 2026-12-13, DECISIONS 2026-12-13).

Every test builds its own test profile in a temporary folder; nothing reads or writes the real UserData."""
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import system_optimizer as so

SOURCE = Path(__file__).resolve().parents[1]
GIB = 1024 ** 3


def hardware(*, vram_gb=8, ram_gb=15.7, cores=16, threads=24, nvidia=True, cuda_driver=True, pack=True):
    gpus = [{'name': 'NVIDIA GeForce RTX 4060 Laptop GPU', 'vendor': 'NVIDIA', 'vramBytes': int(vram_gb * GIB), 'integrated': False}] if nvidia else []
    return {'cpu': {'name': 'Test CPU', 'cores': cores, 'threads': threads, 'avx2': True}, 'gpus': gpus,
            'cudaDriver': cuda_driver and nvidia, 'vulkanDriver': True, 'nvidiaPack': pack,
            'ram': {'total': int(ram_gb * GIB), 'available': int(ram_gb * GIB / 2)}, 'disk': {'free': 100 * GIB}}


def profile(driver='566.36', read=1800, best=12, **kw):
    hw = hardware(**kw)
    nv = {'name': 'NVIDIA GeForce RTX 4060 Laptop GPU', 'driver': driver, 'totalMb': int(kw.get('vram_gb', 8) * 1024), 'usedMb': 900} if kw.get('nvidia', True) else None
    return so.build_profile(hw, nv, {'singleMBs': 1100, 'multiMBs': 12000, 'bestThreads': best}, {'readMBs': read, 'writeMBs': 900})


class RecommendTests(unittest.TestCase):
    def test_rtx_4060_laptop_keeps_gpu_chat_and_full_window(self):
        out, why = so.recommend(profile(), {})
        self.assertEqual((out['chat_gpu'], out['chat_gpu_layers'], out['chat_context']), ('auto', -1, 16384))
        self.assertEqual(out['hardware_profile'], 'performance')
        self.assertEqual((out['voice_backend'], out['flux_backend']), ('auto', 'auto'))
        self.assertEqual(out['flux_memory'], 'low')  # 8 GB card: memory-safe image profile (measured, DECISIONS)
        self.assertEqual((out['flux_width'], out['flux_height'], out['flux_steps']), (1024, 576, 20))
        self.assertEqual(out['voice_threads'], 12)
        self.assertTrue(all(isinstance(v, str) and v for v in why.values()))

    def test_processor_only_pc_gets_shorter_window_and_fast_images(self):
        out, _ = so.recommend(profile(nvidia=False, ram_gb=8, cores=4, threads=8, best=4), {})
        self.assertEqual((out['chat_gpu'], out['chat_gpu_layers']), ('cpu', 0))
        self.assertEqual(out['chat_context'], 2048)
        self.assertEqual(out['hardware_profile'], 'balanced')
        self.assertEqual((out['flux_backend'], out['flux_quality_preset'], out['flux_steps']), ('cpu', 'fast', 14))
        self.assertEqual((out['flux_width'], out['flux_height']), (768, 432))

    def test_old_driver_moves_work_to_the_processor(self):
        p = profile(driver='537.58')
        self.assertFalse(p['gpu']['driverOk'])
        out, why = so.recommend(p, {})
        self.assertEqual(out['chat_gpu'], 'cpu')
        self.assertIn('too old', why['chat_gpu'])

    def test_low_memory_pc_uses_eco_and_low_ram(self):
        out, _ = so.recommend(profile(nvidia=False, ram_gb=6, cores=2, threads=4, best=2), {})
        self.assertEqual(out['hardware_profile'], 'eco')
        self.assertEqual(out['model_lifecycle_mode'], 'low_ram')
        self.assertEqual(out['model_warm_start'], 'off')

    def test_owner_choices_are_respected(self):
        out, _ = so.recommend(profile(), {'hardware_profile': 'custom', 'model_keepalive_seconds': 0})
        self.assertNotIn('hardware_profile', out)
        self.assertNotIn('model_keepalive_seconds', out)

    def test_slow_disk_keeps_models_loaded_longer(self):
        out, why = so.recommend(profile(read=120), {})
        self.assertEqual(out['model_keepalive_seconds'], 300)
        self.assertIn('120 MB/s', why['model_keepalive_seconds'])

    def test_every_recommended_key_is_an_existing_setting(self):
        from integrated_runtime import DEFAULT_CONFIG
        out, _ = so.recommend(profile(), {})
        known = set(DEFAULT_CONFIG) | set(so.EFFECTIVE_DEFAULTS)
        self.assertLessEqual(set(out), known)
        self.assertLessEqual(set(out), set(so.OPTIMIZED_KEYS))

    def test_summary_is_plain_words(self):
        before = so.effective({'voice_threads': 4, 'flux_width': 1280, 'flux_height': 720, 'chat_context': 8192})
        out, why = so.recommend(profile(), before)
        rows = so.describe_changes(before, out, why)
        by_key = {r['key']: r for r in rows}
        self.assertEqual(by_key['chat_context']['after'], '16,384 tokens')
        self.assertEqual(by_key['flux_size']['before'], '1280 × 720')
        self.assertEqual(by_key['hardware_profile']['before'], 'Balanced')  # never saved: what the engines use
        self.assertNotIn('voice_backend', by_key)  # auto already, though the profile never saved it
        self.assertNotIn('chat_gpu_layers', by_key)

    def test_fingerprint_follows_driver_and_card(self):
        self.assertEqual(so.fingerprint(profile()), so.fingerprint(profile()))
        self.assertNotEqual(so.fingerprint(profile()), so.fingerprint(profile(driver='572.16')))
        self.assertNotEqual(so.fingerprint(profile()), so.fingerprint(profile(vram_gb=12)))

    def test_nvidia_smi_parse_and_missing(self):
        run = lambda *a, **k: SimpleNamespace(stdout='NVIDIA GeForce RTX 4060 Laptop GPU, 566.36, 8188, 1200\n')
        self.assertEqual(so.nvidia_info(run=run, which=lambda name: 'nvidia-smi.exe'),
                         {'name': 'NVIDIA GeForce RTX 4060 Laptop GPU', 'driver': '566.36', 'totalMb': 8188, 'usedMb': 1200})
        self.assertIsNone(so.nvidia_info(which=lambda name: None))


class BenchmarkTests(unittest.TestCase):
    def test_cpu_speed_picks_fewest_threads_near_the_top(self):
        rates = {1: 100, 8: 700, 16: 790, 24: 800}
        found = so.cpu_speed(16, 24, rate=lambda seconds, threads, block: rates[threads])
        self.assertEqual(found, {'singleMBs': 100, 'multiMBs': 800, 'bestThreads': 16})

    def test_disk_speed_measures_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            model = Path(tmp) / 'model.gguf'
            model.write_bytes(b'GGUF' + b'\0' * (4 * 1024 * 1024))
            found = so.disk_speed(Path(tmp) / 'cache', [model], write_mb=8, read_mb=8)
            self.assertGreater(found['writeMBs'], 0)
            self.assertGreater(found['readMBs'], 0)
            self.assertEqual(found['readSource'], 'model')
            self.assertEqual(list((Path(tmp) / 'cache').iterdir()), [])

    def test_timing_threads_step_back_for_the_window(self):
        # 2026-12-14: the timing threads, never the caller's thread, drop to the lowest priority before they work.
        seen = []
        with patch.object(so, '_background_thread', lambda: seen.append(threading.current_thread()) or True):
            so._hash_rate(0.01, 3, b'x' * 4096)
        self.assertEqual(len(seen), 3)
        self.assertNotIn(threading.current_thread(), seen)

    @unittest.skipUnless(sys.platform == 'win32', 'Windows thread priority')
    def test_background_thread_runs_at_the_lowest_priority(self):
        kernel32 = so._kernel32()
        got = []

        def run():
            got.append(so._background_thread())
            got.append(kernel32.GetThreadPriority(kernel32.GetCurrentThread()))
        worker = threading.Thread(target=run)
        worker.start()
        worker.join()
        self.assertEqual(got, [True, so.THREAD_PRIORITY_LOWEST])
        self.assertEqual(kernel32.GetThreadPriority(kernel32.GetCurrentThread()), 0)

    def test_real_cpu_timing_is_short(self):
        start = time.perf_counter()
        so.cpu_speed(2, 4, seconds=0.05)
        self.assertLess(time.perf_counter() - start, 3)


class TestProfile:
    """A throwaway UserData + app folder."""

    def __init__(self, installed=True):
        self.installed = installed
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.data, self.app, self.models = root / 'UserData', root / 'Application', root / 'Models'
        for folder in (self.data / 'logs', self.data / 'thumbnails', self.data / 'diagnostics' / 'runs', self.app / 'whisper',
                       self.app / 'stable-diffusion', self.models):
            folder.mkdir(parents=True)
        if installed:
            for name in ('llama-server.exe', 'whisper/whisper-server.exe', 'stable-diffusion/sd-cli.exe', *so.VC_RUNTIME):
                (self.app / name).write_bytes(b'MZ')
        (self.models / 'chat.gguf').write_bytes(b'GGUF' + b'\0' * 64)
        (self.models / 'voice.bin').write_bytes(b'lmgg' + b'\0' * 64)
        con = sqlite3.connect(self.data / 'offline_gpt.sqlite3'); con.execute('create table t(x)'); con.commit(); con.close()
        self.cfg = {'gpt_oss_gguf': 'chat.gguf', 'voice_model_path': 'voice.bin', 'chat_context': 16384, 'voice_threads': 4,
                    'flux_threads': 4, 'model_keepalive_seconds': 90, 'chat_gpu': 'auto', 'chat_gpu_layers': -1}
        self.applied = []
        self.previews = 0
        self.hw = hardware()
        self.session = ''

    def apply(self, settings):
        self.applied.append(dict(settings)); self.cfg.update(settings)

    def optimizer(self, **extra):
        def rebuild():
            self.previews += 1
        return so.SystemOptimizer(
            data_dir=self.data, app_dir=self.app, load_config=lambda: dict(self.cfg), apply_settings=self.apply,
            resolve=lambda name: self.models / name, hardware=lambda refresh: self.hw,
            nvidia=lambda: {'name': 'NVIDIA GeForce RTX 4060 Laptop GPU', 'driver': '566.36', 'totalMb': 8188, 'usedMb': 900},
            current_session=lambda: self.session, rebuild_previews=rebuild, installed=self.installed, **extra)

    def run(self, name, events, status='normal exit'):
        folder = self.data / 'diagnostics' / 'runs' / name
        folder.mkdir()
        (folder / 'run.json').write_text(json.dumps({'session_id': name.split('_')[-1], 'status': status}), encoding='utf-8')
        (folder / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events), encoding='utf-8')
        return folder

    def close(self):
        self.tmp.cleanup()


class OptimizeFlowTests(unittest.TestCase):
    def setUp(self):
        self.p = TestProfile()
        self.addCleanup(self.p.close)
        self.fast = patch.object(so, 'cpu_speed', lambda cores, threads, cancel=None: {'singleMBs': 1000, 'multiMBs': 9000, 'bestThreads': 12})
        self.fast.start(); self.addCleanup(self.fast.stop)

    def test_optimize_saves_changes_reports_and_undoes(self):
        opt = self.p.optimizer()
        steps = []
        result = opt.optimize(progress=lambda message, fraction: steps.append(fraction))
        self.assertEqual(steps[0], 0.05); self.assertEqual(steps[-1], 1.0)
        self.assertEqual(self.p.applied[0]['voice_threads'], 12)
        self.assertIn('hardware_profile', self.p.applied[0])
        self.assertGreaterEqual(result['changed'], 2)
        status = opt.status()
        self.assertTrue(status['canUndo'])
        self.assertTrue(any('RTX 4060' in line for line in status['hardware']))
        self.assertTrue(any(row['label'] == 'Speech processor threads' and row['before'] == '4' and row['after'] == '12' for row in status['changes']))
        opt.undo()
        self.assertEqual(self.p.cfg['voice_threads'], 4)
        self.assertFalse(opt.status()['canUndo'])

    def test_second_run_changes_nothing(self):
        opt = self.p.optimizer()
        opt.optimize()
        count = len(self.p.applied)
        result = opt.optimize()
        self.assertEqual(result['changed'], 0)
        self.assertEqual(len(self.p.applied), count)

    def test_undo_keeps_settings_the_owner_changed_since(self):
        opt = self.p.optimizer()
        opt.optimize()
        self.p.cfg['voice_threads'] = 6  # changed by hand afterwards
        opt.undo()
        self.assertEqual(self.p.cfg['voice_threads'], 6)

    def test_busy_app_refuses_without_saving_state(self):
        def busy(settings):
            raise RuntimeError('Finish the running task first')
        opt = self.p.optimizer()
        opt.apply_settings = busy
        with self.assertRaises(RuntimeError):
            opt.optimize()
        self.assertFalse(opt.status()['optimizedAt'])

    def test_cancel_changes_nothing(self):
        cancel = threading.Event(); cancel.set()
        with self.assertRaises(RuntimeError):
            self.p.optimizer().optimize(cancel=cancel)
        self.assertEqual(self.p.applied, [])

    def test_hardware_change_reoptimizes_but_keeps_own_edits(self):
        opt = self.p.optimizer()
        opt.optimize()
        self.p.cfg['flux_threads'] = 3  # the owner's own edit
        self.p.hw = hardware(vram_gb=16, ram_gb=32)
        opt.nvidia = lambda: {'name': 'NVIDIA GeForce RTX 5080', 'driver': '572.16', 'totalMb': 16384, 'usedMb': 900}
        review = opt.review()
        self.assertTrue(review['cards'][0]['id'].startswith('rehw:'))
        self.assertEqual(self.p.cfg['flux_threads'], 3)
        self.assertEqual(self.p.cfg['flux_width'], 1280)  # was set by the optimizer before, so it follows the new card

    def test_no_reoptimize_before_the_first_optimize(self):
        self.p.hw = hardware(vram_gb=16)
        review = self.p.optimizer().review()
        self.assertFalse(any(c['id'].startswith('rehw:') for c in review['cards']))
        self.assertEqual(self.p.applied, [])


class SelfCheckTests(unittest.TestCase):
    def setUp(self):
        self.p = TestProfile()
        self.addCleanup(self.p.close)

    def checks(self, **extra):
        rows, _ = self.p.optimizer(**extra).check()
        return {r['id']: r for r in rows}

    def test_healthy_install_passes_every_check(self):
        rows = self.checks()
        self.assertEqual({k: v['state'] for k, v in rows.items()}, {k: 'ok' for k in rows})
        self.assertEqual(set(rows), {'models', 'engines', 'driver', 'disk', 'database', 'runtimes', 'housekeeping'})

    def test_missing_and_damaged_models(self):
        (self.p.models / 'chat.gguf').write_bytes(b'XXXX')
        (self.p.models / 'voice.bin').unlink()
        row = self.checks()['models']
        self.assertEqual(row['state'], 'fail')
        self.assertIn('damaged', row['detail']); self.assertIn('missing', row['detail'])
        self.assertEqual(row['open'], 'Model Manager')

    def test_optional_model_missing_is_only_a_warning(self):
        self.p.cfg['flux_model'] = 'flux.gguf'
        self.assertEqual(self.checks()['models']['state'], 'warn')

    def test_missing_engine_and_failed_start(self):
        (self.p.app / 'llama-server.exe').unlink()
        self.assertEqual(self.checks()['engines']['state'], 'fail')
        (self.p.app / 'llama-server.exe').write_bytes(b'MZ')
        row = self.checks(engine_status=lambda: {'state': 'error', 'error': 'CUDA error: out of memory\nmore'})['engines']
        self.assertEqual(row['state'], 'warn'); self.assertIn('out of memory', row['detail']); self.assertNotIn('more', row['detail'])

    def test_driver_missing_or_old_links_to_the_official_page(self):
        self.p.hw = hardware(cuda_driver=False)
        row = self.checks()['driver']
        self.assertEqual((row['state'], row['link']), ('fail', so.NVIDIA_DRIVER_PAGE))
        self.p.hw = hardware()
        opt = self.p.optimizer()
        opt.nvidia = lambda: {'name': 'RTX', 'driver': '537.58', 'totalMb': 8188, 'usedMb': 0}
        row = {r['id']: r for r in opt.check()[0]}['driver']
        self.assertEqual(row['state'], 'warn'); self.assertIn('551.61', row['detail']); self.assertTrue(row['link'].startswith('https://www.nvidia.com/'))

    def test_low_disk_offers_trim_when_logs_are_big(self):
        (self.p.data / 'logs' / 'big.log').write_bytes(b'x' * (21 * 1024 * 1024))
        usage = lambda path: SimpleNamespace(free=1 * GIB)
        row = self.checks(disk_usage=usage)['disk']
        self.assertEqual(row['state'], 'fail')
        self.assertEqual(row['repair']['id'], 'trim_logs')

    def test_damaged_database_points_to_backups(self):
        db = self.p.data / 'offline_gpt.sqlite3'
        db.write_bytes(b'SQLite format 3\0' + b'\xff' * 4096)
        row = self.checks()['database']
        self.assertIn(row['state'], ('fail', 'warn'))
        if row['state'] == 'fail':
            self.assertEqual(row['open'], 'Backup & Diagnostics')

    def test_missing_vc_runtime_links_to_microsoft(self):
        for name in so.VC_RUNTIME:
            (self.p.app / name).unlink()
        with patch.dict('os.environ', {'SystemRoot': str(self.p.app / 'nowhere')}):
            row = self.checks()['runtimes']
        self.assertEqual((row['state'], row['link']), ('fail', so.VC_REDIST_PAGE))

    def test_missing_nvidia_files_say_download_again(self):
        row = self.checks(pack_ok=lambda: False)['runtimes']
        self.assertEqual(row['state'], 'warn'); self.assertIn('Download Offline Studio again', row['detail'])
        self.assertNotIn('link', row)

    def test_development_copy_skips_install_checks(self):
        dev = TestProfile(installed=False); self.addCleanup(dev.close)
        rows = {r['id']: r for r in dev.optimizer().check()[0]}
        self.assertEqual(rows['engines']['state'], 'ok'); self.assertEqual(rows['runtimes']['state'], 'ok')

    def test_broken_previews_are_rebuilt(self):
        thumbs = self.p.data / 'thumbnails'
        (thumbs / 'a_1_thumb.jpg').write_bytes(b'')
        (thumbs / 'b_1_thumb.jpg').write_bytes(b'notjpeg')
        (thumbs / 'c_1_thumb.jpg').write_bytes(b'\xff\xd8\xff\xe0ok')
        opt = self.p.optimizer()
        row = {r['id']: r for r in opt.check()[0]}['housekeeping']
        self.assertEqual(row['repair']['id'], 'thumbnails')
        opt._save(lastCheck={'checks': [row], 'cards': []})
        opt.repair('housekeeping')
        self.assertEqual(sorted(p.name for p in thumbs.iterdir()), ['c_1_thumb.jpg'])
        self.assertEqual(self.p.previews, 1)
        self.assertEqual(opt.status()['checks'][-1]['state'], 'ok')

    def test_trim_logs_rotates_only_big_logs(self):
        logs = self.p.data / 'logs'
        (logs / 'big.log').write_bytes(b'x' * (6 * 1024 * 1024))
        (logs / 'small.log').write_bytes(b'y')
        (logs / 'picture.png').write_bytes(b'z' * (6 * 1024 * 1024))
        self.assertEqual(so.log_bytes(logs), 6 * 1024 * 1024 + 1)  # the picture is not counted as a log
        result = so.trim_logs(logs)
        self.assertEqual(result['trimmed'], 1)
        self.assertEqual(sorted(p.name for p in logs.iterdir()), ['big.log.1', 'picture.png', 'small.log'])

    def test_repair_only_runs_fixes_the_report_offered(self):
        opt = self.p.optimizer()
        opt._save(lastCheck={'checks': [], 'cards': []})
        with self.assertRaises(ValueError):
            opt.repair('anything')
        with self.assertRaises(ValueError):
            opt.apply_fix({'id': 'settings', 'settings': {'research_provider': 'web'}})  # not an optimizer key


class AdvisorTests(unittest.TestCase):
    def setUp(self):
        self.p = TestProfile()
        self.addCleanup(self.p.close)

    def review(self):
        return self.p.optimizer().review(auto_optimize=False)

    def test_reads_last_finished_run_not_the_current_one(self):
        self.p.run('20261213-100000_old', [{'type': 'ui_freeze', 'screen': 'view:library', 'duration_ms': 2500}])
        self.p.run('20261213-110000_now', [], status='running')
        self.p.session = 'now'
        review = self.review()
        self.assertEqual(review['run'], '20261213-100000_old')
        self.assertTrue(any(c['id'].startswith('freeze:') and 'Images' in c['title'] for c in review['cards']))
        self.assertFalse(any(c['id'].startswith('crash:') for c in review['cards']))

    def test_cards_about_code_fixed_by_an_update_are_left_out(self):
        events = [{'type': 'ui_block', 'screen': 'view:library', 'duration_ms': 1500}] + [{'type': 'resource_spike', 'avail_mb': 600}] * 6
        folder = self.p.run('20261213-100000_old', events)
        info = json.loads((folder / 'run.json').read_text(encoding='utf-8'))
        info['app_version'] = 'installed build of 2026-12-13 11:50'
        (folder / 'run.json').write_text(json.dumps(info), encoding='utf-8')
        same = self.p.optimizer(current_build=lambda: 'installed build of 2026-12-13 11:50').review(auto_optimize=False)
        self.assertTrue(any(c['id'].startswith('library') for c in same['cards']))
        newer = self.p.optimizer(current_build=lambda: 'installed build of 2026-12-13 15:05').review(auto_optimize=False)
        kinds = {c['id'].split(':')[0] for c in newer['cards']}
        self.assertNotIn('library', kinds)
        self.assertIn('low_ram', kinds)  # memory advice still applies after an update

    def test_crashed_previous_run(self):
        self.p.run('20261213-100000_dead', [], status='running')
        cards = self.review()['cards']
        self.assertEqual(cards[0]['id'], 'crash:dead')
        self.assertEqual(cards[0]['open'], 'Backup & Diagnostics')

    def test_owner_run_patterns_offer_fixes(self):
        events = [{'type': 'resource_spike', 'avail_mb': 700 + i} for i in range(27)]
        events += [{'type': 'ui_block', 'screen': 'view:library', 'name': 'bridge.workspaceRequest', 'duration_ms': 1024}]
        events += [{'type': 'slow_op', 'name': 'EngineManager.ensure_chat', 'duration_ms': 4000} for _ in range(5)]
        events += [{'type': 'error', 'error_type': 'OSError', 'place': 'app.py:10 in f', 'count': 6, 'message': 'SECRET USER TEXT'}]
        self.p.run('20261213-115647_4a59a55b', events)
        review = self.review()
        cards = {c['id'].split(':')[0]: c for c in review['cards']}
        self.assertEqual(cards['low_ram']['fix']['settings'], {'model_lifecycle_mode': 'low_ram'})  # GPU chat: offered, not automatic
        self.assertFalse(cards['low_ram'].get('applied'))
        self.assertEqual(cards['library']['fix']['id'], 'thumbnails')
        self.assertEqual(cards['reloads']['fix']['settings'], {'model_keepalive_seconds': 300})
        self.assertIn('OSError', cards['errors']['detail'])
        self.assertNotIn('SECRET', json.dumps(review))  # never quotes message text
        self.assertTrue(cards['library']['title'].startswith('This made the app slower'))
        self.assertGreaterEqual(review['attention'], 4)

    def test_low_ram_on_processor_lowers_context_automatically_once_with_undo(self):
        self.p.cfg['chat_gpu'] = 'cpu'
        self.p.run('20261213-100000_ram', [{'type': 'resource_spike', 'avail_mb': 600} for _ in range(6)])
        opt = self.p.optimizer()
        first = opt.review(auto_optimize=False)
        card = next(c for c in first['cards'] if c['id'].startswith('low_ram'))
        self.assertTrue(card['applied'])
        self.assertEqual(self.p.cfg['chat_context'], 8192)
        opt.review(auto_optimize=False)
        self.assertEqual(self.p.cfg['chat_context'], 8192)  # not halved again on the next start
        self.assertTrue(opt.status()['canUndo'])
        opt.undo()
        self.assertEqual(self.p.cfg['chat_context'], 16384)

    def test_card_fix_and_dismiss(self):
        self.p.run('20261213-100000_lib', [{'type': 'ui_block', 'screen': 'view:library', 'duration_ms': 1500}])
        opt = self.p.optimizer()
        review = opt.review(auto_optimize=False)
        card = next(c for c in review['cards'] if c['id'].startswith('library'))
        opt.repair(card['id'])
        self.assertEqual(self.p.previews, 1)
        self.assertFalse(any(c['id'] == card['id'] for c in opt.status()['cards']))

    def test_big_logs_are_trimmed_at_launch(self):
        logs = self.p.data / 'logs'
        for i in range(11):
            (logs / f'part{i}.log').write_bytes(b'x' * (10 * 1024 * 1024))
        review = self.review()
        self.assertTrue(review['notes'])
        self.assertTrue((logs / 'part0.log.1').exists())


class AppWiringTests(unittest.TestCase):
    def test_bridge_slot_contract_and_launch_review(self):
        from contracts.bridge import METHOD_BY_NAME, EVENT_BY_TYPE
        self.assertIn('optimizerRequest', METHOD_BY_NAME)
        self.assertIn('optimizer', EVENT_BY_TYPE)
        text = (SOURCE / 'app.py').read_text(encoding='utf-8')
        start = text.index("w=DesktopWindow(backend)")
        self.assertIn("QTimer.singleShot(20000,lambda:DesktopBridge._optimizer_launch_review(w.bridge))", text[start:])
        self.assertNotIn("_optimizer_launch_review(self))", text)  # a bridge built by a test never schedules it
        self.assertIn("update_config(**settings);bridge.optimizerApplied.emit()", text)

    def test_slot_answers_status_and_runs_jobs_off_the_ui_thread(self):
        import app
        p = TestProfile(); self.addCleanup(p.close)
        events = []
        backend = SimpleNamespace(busy=False, voice_mode_active=False)
        bridge = SimpleNamespace(backend=backend, event=SimpleNamespace(emit=events.append), workspace_finished_ids=set(), workspace_jobs={},
                                 optimizer_job=None, optimizer_cancel=None, _system_optimizer=p.optimizer())
        status = json.loads(app.DesktopBridge.optimizerRequest.__wrapped__(bridge, json.dumps({'op': 'status'})))
        self.assertTrue(status['ok']); self.assertFalse(status['status']['running'])
        started = json.loads(app.DesktopBridge.optimizerRequest.__wrapped__(bridge, json.dumps({'op': 'check'})))
        self.assertEqual(started, {'ok': True, 'started': 'check'})
        bridge.optimizer_job.join(10)
        done = json.loads(events[-1])
        self.assertEqual((done['type'], done['op'], done['state']), ('optimizer', 'check', 'done'))
        self.assertEqual(len(done['status']['checks']), 7)
        backend.busy = True
        refused = json.loads(app.DesktopBridge.optimizerRequest.__wrapped__(bridge, json.dumps({'op': 'optimize'})))
        self.assertFalse(refused['ok']); self.assertIn('Finish', refused['error'])
        unknown = json.loads(app.DesktopBridge.optimizerRequest.__wrapped__(bridge, json.dumps({'op': 'install'})))
        self.assertFalse(unknown['ok'])

    def test_never_downloads_or_runs_installers(self):
        text = (SOURCE / 'system_optimizer.py').read_text(encoding='utf-8')
        for word in ('urlopen', 'urllib', 'requests', 'http.client', 'socket', 'msiexec', 'Popen', 'startfile', 'os.system'):
            self.assertNotIn(word, text)


if __name__ == '__main__':
    unittest.main()
