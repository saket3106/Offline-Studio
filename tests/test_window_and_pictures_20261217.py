"""The window keeps its own graphics chip, survives losing it, and chats show right-sized photos (owner video 2026-12-17)."""
import json
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import chat_pictures
import window_graphics as wg

ROOT = Path(__file__).resolve().parents[1]
NVIDIA = {'index': 0, 'name': 'NVIDIA GeForce RTX 4060 Laptop GPU', 'vendor': 0x10DE, 'video_mb': 7956, 'software': False}
INTEL = {'index': 1, 'name': 'Intel(R) UHD Graphics', 'vendor': 0x8086, 'video_mb': 128, 'software': False}
BASIC = {'index': 2, 'name': 'Microsoft Basic Render Driver', 'vendor': 0x1414, 'video_mb': 0, 'software': True}


class WhichChip(unittest.TestCase):
    def setUp(self):
        self.state = dict(wg._state)
        self.addCleanup(lambda: wg._state.update(self.state))

    def test_the_window_takes_the_chip_the_models_do_not_use(self):
        self.assertEqual(wg.choose([NVIDIA, INTEL, BASIC]), 1)
        self.assertEqual(wg.choose([dict(INTEL, index=0), dict(NVIDIA, index=1), BASIC]), 0)

    def test_one_chip_or_a_small_card_is_left_to_windows(self):
        self.assertIsNone(wg.choose([NVIDIA, BASIC]))
        self.assertIsNone(wg.choose([INTEL, dict(NVIDIA, video_mb=2000)]))
        self.assertIsNone(wg.choose([]))
        self.assertIsNone(wg.choose([NVIDIA, dict(NVIDIA, index=1)]))  # the same card listed twice

    def test_prepare_sets_qt_before_it_starts_and_respects_a_choice(self):
        env = {}
        self.assertEqual(wg.prepare(env, lambda: [NVIDIA, INTEL, BASIC], ['app']), 1)
        self.assertEqual(env[wg.ADAPTER_ENV], '1')
        self.assertEqual(wg.reserve_mb(), 0)
        env = {wg.ADAPTER_ENV: '0'}
        self.assertIsNone(wg.prepare(env, lambda: [NVIDIA, INTEL], ['app']))
        self.assertEqual(env[wg.ADAPTER_ENV], '0')

    def test_with_one_chip_the_models_leave_the_window_more_room(self):
        from integrated_runtime import chat_fit_target_mb
        wg._state['own_chip'] = None
        before = chat_fit_target_mb()
        env = {}
        wg.prepare(env, lambda: [NVIDIA, BASIC], ['app'])
        self.assertNotIn(wg.ADAPTER_ENV, env)
        self.assertEqual(chat_fit_target_mb(), before + wg.SHARED_RESERVE_MB)

    def test_a_failure_to_list_chips_never_stops_the_start(self):
        def broken():
            raise OSError('no dxgi')
        self.assertIsNone(wg.prepare({}, broken, ['app']))

    def test_prepare_runs_before_qt_in_the_app(self):
        text = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertLess(text.index('window_graphics.prepare()'), text.index('app=QApplication(sys.argv)'))
        self.assertLess(text.index('window_graphics.wait_for_previous()'), text.index('try:_single_instance='))


class LostChip(unittest.TestCase):
    def test_the_messages_of_the_real_crash_are_recognised(self):
        for text in ('Device loss detected in Present()', 'Device loss detected in ResizeBuffers()',
                     'Failed to create 2D texture: COM error 0x887a0005: The GPU device instance has been suspended.'):
            self.assertTrue(wg.is_loss(text), text)
        self.assertFalse(wg.is_loss('QQuickWidget: something else'))

    def test_the_new_window_waits_for_the_old_one(self):
        command = wg.restart_command(['app.py', '--minimized', '--x'], False, 'python.exe', 41, 1000)
        self.assertEqual(command, ['python.exe', 'app.py', '--x', '--after-window-loss=41,1000'])

    def test_a_second_loss_soon_after_draws_without_a_chip(self):
        first = wg.restart_command(['app.exe'], True, 'app.exe', 41, 1000)
        second = wg.restart_command(first, True, 'app.exe', 42, 1100)
        self.assertIn(wg.SOFTWARE_ARG, second)
        self.assertEqual(sum(a.startswith(wg.WAIT_ARG) for a in second), 1)
        self.assertNotIn(wg.SOFTWARE_ARG, wg.restart_command(first, True, 'app.exe', 42, 9000))
        env = {}
        state = dict(wg._state)
        try:
            wg.prepare(env, lambda: [NVIDIA, INTEL], second)
        finally:
            wg._state.update(state)
        self.assertEqual(env['QT_QUICK_BACKEND'], 'software')

    def test_waiting_for_a_process_that_is_gone_returns_at_once(self):
        started = time.monotonic()
        self.assertTrue(wg.wait_for_previous(['app', '--after-window-loss=999999,1'], 5))
        self.assertTrue(wg.wait_for_previous(['app'], 5))
        self.assertLess(time.monotonic() - started, 2)

    def test_the_app_saves_its_place_starts_again_and_closes(self):
        import app
        from types import SimpleNamespace
        window = SimpleNamespace()
        calls = []
        with patch.object(app, 'save_window_geometry', lambda w: calls.append('place')), \
                patch.object(wg, 'start_again', lambda: calls.append('again')), \
                patch.object(app, 'close_for_session_end', lambda w: calls.append('close')), \
                patch.object(app.threading, 'Timer', lambda *a: SimpleNamespace(daemon=False, start=lambda: calls.append('limit'))):
            app.reopen_lost_window(window)
        self.assertEqual(calls, ['place', 'again', 'limit', 'close'])


class ChatPictures(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cache = self.root / 'small'

    def photo(self, name, size, **kw):
        from PIL import Image
        path = self.root / name
        Image.new('RGB', size, (200, 80, 40)).save(path, **kw)
        return str(path)

    def test_a_phone_photo_gets_a_small_copy_once(self):
        path = self.photo('phone.jpg', (4000, 3000))
        answers, ready = [], threading.Event()
        found = chat_pictures.request(path, self.cache, lambda a: (answers.append(a), ready.set()))
        self.assertEqual(found['state'], 'making')
        self.assertTrue(ready.wait(10))
        from PIL import Image
        with Image.open(answers[0]['src']) as small:
            self.assertEqual(small.size, (1280, 960))
        self.assertEqual((answers[0]['state'], answers[0]['width'], answers[0]['height']), ('ready', 4000, 3000))
        again = chat_pictures.request(path, self.cache, lambda a: self.fail('made twice'))
        self.assertEqual((again['state'], again['src']), ('ready', answers[0]['src']))

    def test_the_window_never_waits_for_a_photo_to_be_read(self):
        path, ready = self.photo('first.jpg', (800, 600)), threading.Event()
        with patch.object(chat_pictures, 'make', side_effect=lambda p, f: (time.sleep(.3), {'state': 'ready', 'path': p, 'src': p})[1]):
            started = time.perf_counter()
            self.assertEqual(chat_pictures.request(path, self.cache, lambda a: ready.set())['state'], 'making')
            self.assertLess(time.perf_counter() - started, .1)
            self.assertTrue(ready.wait(5))
        self.assertEqual(chat_pictures.request(str(self.root / 'gone.jpg'), self.cache, self.fail)['state'], 'missing')

    def test_a_photo_stored_on_its_side_stands_upright(self):
        from PIL import Image
        turned = Image.Exif()
        turned[0x0112] = 6
        answer = chat_pictures.make(self.photo('side.jpg', (4000, 3000), exif=turned), self.cache)
        self.assertEqual((answer['width'], answer['height']), (3000, 4000))
        with Image.open(answer['src']) as small:
            self.assertEqual(small.size, (960, 1280))

    def test_a_small_picture_is_shown_as_it_is(self):
        path = self.photo('small.png', (1024, 1024))
        self.assertEqual(chat_pictures.look(path, self.cache)['src'], path)
        self.assertFalse(self.cache.exists())

    def test_gone_damaged_and_other_files_are_missing(self):
        bad = self.root / 'bad.png'
        bad.write_bytes(b'not a picture')
        text = self.root / 'note.txt'
        text.write_text('x')
        for path in (str(self.root / 'gone.png'), str(bad), str(text), ''):
            self.assertEqual(chat_pictures.look(path, self.cache)['state'], 'missing', path)


class NothingWithoutStyles(unittest.TestCase):
    """Message photos had no CSS rule from 1.0 to 1.5. A part on screen either has a rule or is named here as layout-free."""
    PLAIN = set('''agent-artifact-journal agent-command-preview agent-disable approval-card archived-chats assistant-message-origin
        assistant-response-heading assistant-run-state context-fit-note diag-counts diag-export diag-open diagram-loading diagram-pending
        effort-menu-default email-connected email-dot email-status image-result-frame image-result-gallery knowledge-section
        library-empty-trash library-head lightbox-close mcp-loading-state message-bubble message-more-trigger mode-chip
        model-health-section model-manager-discovery my-images my-images-count nav-label project-assign-btn project-chats-pane
        project-delete-btn project-files-pane project-notes-pane project-reminder-form project-reminders-pane rail-expand regenerate-menu
        settings-diagnostics settings-field sidebar-project sidebar-project-list storage-usage this-pc-optimize ui-kit update-progress
        user-message-body workspace-error-banner dg-block dg-edge-labels dg-edges dg-nodes dg-row-wrap dg-shape'''.split())

    def test_every_class_on_screen_has_a_rule(self):
        source = ROOT / 'frontend-source' / 'src'
        css = ' '.join(p.read_text(encoding='utf-8') for p in source.glob('*.css'))
        have = set(re.findall(r'\.([A-Za-z_][\w-]*)', css))
        missing = {}
        for page in source.glob('*.jsx'):
            if 'vitest' in page.name:
                continue
            for found in re.findall(r'className=(?:"([^"]+)"|\{"([^"]+)"|\{`([^`]+)`)', page.read_text(encoding='utf-8')):
                for name in re.sub(r'\S*\$\{[^}]*\}\S*', ' ', ' '.join(found)).split():
                    if re.fullmatch(r'[A-Za-z_][\w-]*[A-Za-z0-9]', name) and name not in have and name not in self.PLAIN and '-' in name:
                        missing.setdefault(name, page.name)
        self.assertEqual(missing, {})


if __name__ == '__main__':
    unittest.main()
