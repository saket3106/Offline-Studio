"""Desktop preferences (2026-11-29): summon shortcut, start at sign-in (opt-in), long-reply notification switch.
No test registers a real hotkey, writes the registry or presses keys: Win32 and winreg are replaced."""
import io
import json
import re
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

import app

SRC = Path(__file__).resolve().parents[1]


class FakeRegistry:
    HKEY_CURRENT_USER, KEY_SET_VALUE, REG_SZ = 1, 2, 1

    def __init__(self):
        self.values = {}

    class _Key:
        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

    def OpenKey(self, *_):
        return self._Key()

    def CreateKey(self, *_):
        return self._Key()

    def QueryValueEx(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        return self.values[name], self.REG_SZ

    def SetValueEx(self, _key, name, _reserved, _kind, value):
        self.values[name] = value

    def DeleteValue(self, _key, name):
        if name not in self.values:
            raise FileNotFoundError(name)
        del self.values[name]


class DesktopPreferenceTests(unittest.TestCase):
    def setUp(self):
        self.config = {}
        patches = [mock.patch.object(app, 'load_config', lambda: dict(self.config)),
                   mock.patch.object(app, 'save_config', lambda c: self.config.update(c)),
                   mock.patch.object(app, '_summon_shortcut', None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def test_shortcut_only_reacts_to_its_own_hotkey(self):
        shortcut = app.GlobalShortcut(lambda: None)
        self.assertFalse(shortcut.handles(0x0312, shortcut.HOTKEY_ID))  # not registered yet
        shortcut.registered = True
        self.assertTrue(shortcut.handles(0x0312, shortcut.HOTKEY_ID))
        self.assertFalse(shortcut.handles(0x0312, 1))
        self.assertFalse(shortcut.handles(0x0100, shortcut.HOTKEY_ID))

    def test_failed_registration_is_reported_not_forced(self):
        user32 = types.SimpleNamespace(RegisterHotKey=lambda *a: 0, UnregisterHotKey=mock.Mock())
        fake_ctypes = types.SimpleNamespace(windll=types.SimpleNamespace(user32=user32))
        with mock.patch.object(sys, 'platform', 'win32'), mock.patch.dict(sys.modules, {'ctypes': fake_ctypes}):
            shortcut = app.GlobalShortcut(lambda: None)
            self.assertFalse(shortcut.register())
            self.assertIn('Ctrl+Alt+Space', shortcut.error)
            # Ctrl+Alt+Space taken (as on the owner's PC): the first free fallback is used and shown in Settings.
            user32.RegisterHotKey = lambda _hwnd, _id, _mods, key: key != 0x20 or _mods & shortcut.MOD_SHIFT
            self.assertTrue(shortcut.register())
            self.assertEqual((shortcut.label, shortcut.error), ('Alt+Shift+Space', ''))
            shortcut.unregister()
            user32.UnregisterHotKey.assert_called_once()
            self.assertFalse(shortcut.registered)

    def test_saving_the_shortcut_switch_registers_and_persists(self):
        shortcut = mock.Mock(registered=True, error='')
        with mock.patch.object(app, '_summon_shortcut', shortcut), mock.patch.object(app, 'start_at_login_enabled', lambda: False):
            prefs = app.save_desktop_preferences({'summon_shortcut': False})
            shortcut.unregister.assert_called_once()
            self.assertIs(self.config['summon_shortcut'], False)
            self.assertFalse(prefs['summon_shortcut'])
            app.save_desktop_preferences({'summon_shortcut': True})
            shortcut.register.assert_called_once()
        for bad in ({'summon_shortcut': 'yes'}, {'other': True}, [], {'start_at_login': 1}):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                app.save_desktop_preferences(bad)

    def test_start_at_login_writes_only_its_own_entry_and_only_when_installed(self):
        registry = FakeRegistry()
        registry.values['SomethingElse'] = 'x.exe'
        with mock.patch.dict(sys.modules, {'winreg': registry}), mock.patch.object(sys, 'platform', 'win32'):
            with mock.patch.object(sys, 'frozen', False, create=True):
                with self.assertRaises(ValueError):
                    app.set_start_at_login(True)
                self.assertFalse(app.start_at_login_enabled())
            with mock.patch.object(sys, 'frozen', True, create=True):
                app.set_start_at_login(True)
                self.assertTrue(registry.values['Offline Studio'].endswith('" --minimized'))
                self.assertTrue(app.start_at_login_enabled())
                app.set_start_at_login(False)
                app.set_start_at_login(False)  # already off: no error
            self.assertNotIn('Offline Studio', registry.values)
            self.assertEqual(registry.values['SomethingElse'], 'x.exe')

    def _opener(self, payload=None, fail=None):
        calls = []

        class Response(io.BytesIO):
            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

        def opener(request, timeout):
            calls.append((request.full_url, dict(request.header_items()), timeout))
            if fail:
                raise fail
            return Response(json.dumps(payload).encode())
        return opener, calls

    def test_update_check_reports_newer_versions_and_only_links_this_project(self):
        from integrated_runtime import APP_VERSION, RELEASES_API, RELEASES_PAGE
        self.assertEqual(app.version_key('v1.2.10'), (1, 2, 10))
        self.assertEqual(app.version_key('1.3.0-beta'), (1, 3, 0))
        self.assertIsNone(app.version_key('latest'))
        self.assertGreater(app.version_key('v1.10.0'), app.version_key('1.9.9'))
        major = app.version_key(APP_VERSION)[0]
        opener, calls = self._opener({'tag_name': f'v{major + 1}.0.0', 'html_url': RELEASES_PAGE + f'tag/v{major + 1}.0.0'})
        result = app.check_for_update(opener=opener)
        self.assertTrue(result['ok'] and result['newer'])
        self.assertEqual(result['url'], RELEASES_PAGE + f'tag/v{major + 1}.0.0')
        url, headers, _ = calls[0]
        self.assertEqual(url, RELEASES_API)
        self.assertEqual(headers['User-agent'], 'OfflineStudio-update-check')  # nothing about this PC
        self.assertEqual(self.config['update_last_result']['latest'], f'{major + 1}.0.0')
        opener, _ = self._opener({'tag_name': 'v' + APP_VERSION, 'html_url': 'https://example.com/evil'})
        result = app.check_for_update(opener=opener)
        self.assertFalse(result['newer'])
        self.assertEqual(result['url'], RELEASES_PAGE + 'latest')  # a foreign link is never shown
        opener, _ = self._opener(fail=OSError('offline'))
        result = app.check_for_update(opener=opener)
        self.assertFalse(result['ok'])
        self.assertIn('Could not reach GitHub', result['error'])

    def test_update_check_is_opt_in_daily_and_never_runs_when_internet_is_never(self):
        self.assertFalse(app.update_check_due({}))  # off by default
        self.assertTrue(app.update_check_due({'update_check': True}))
        recent = {'update_check': True, 'update_last_result': {'checked': 1000}}
        self.assertFalse(app.update_check_due(recent, now=1000 + 3600))
        self.assertTrue(app.update_check_due(recent, now=1000 + 25 * 3600))
        self.assertFalse(app.update_check_due({'update_check': True, 'intelligence_mode': 'offline'}))
        self.config.update(intelligence_mode='offline')
        opener, calls = self._opener({'tag_name': 'v99.0.0'})
        result = app.check_for_update(opener=opener)
        self.assertEqual(calls, [])  # no connection at all
        self.assertFalse(result['ok'])
        self.assertEqual(result['error'], app.INTERNET_NEVER_TEXT)
        with mock.patch.object(app, 'start_at_login_enabled', lambda: False):
            prefs = app.desktop_preferences()
        self.assertTrue(prefs['internet_never'])
        self.assertFalse(prefs['update_check'])
        with mock.patch.object(app, 'start_at_login_enabled', lambda: False):
            self.assertTrue(app.save_desktop_preferences({'update_check': True})['update_check'])
        self.assertIs(self.config['update_check'], True)
        with self.assertRaises(ValueError):
            app.save_desktop_preferences({'update_check': 'daily'})

    def test_bridge_and_page_are_wired(self):
        source = (SRC / 'app.py').read_text(encoding='utf-8')
        self.assertIn('def getDesktopPreferences(self):', source)
        self.assertIn('def saveDesktopPreferences(self,raw):', source)
        self.assertIn("app.installNativeEventFilter(_summon_shortcut)", source)
        self.assertIn("'--minimized' in sys.argv", source)
        self.assertIn('AllowSetForegroundWindow(-1)', source)
        main = (SRC / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')
        self.assertIn('event.type === "summon"', main)
        self.assertRegex(main, r'activeSection === "Desktop" && <DesktopPreferences')
        self.assertNotIn('setNotifyDone', main)  # the switch lives in Settings now, read when a reply ends
        product = (SRC / 'frontend-source' / 'src' / 'product.jsx').read_text(encoding='utf-8')
        self.assertIn('export function DesktopPreferences', product)
        self.assertIn("bridge.checkForUpdates()", product)
        self.assertIn('event.type === "updateCheck"', main)
        self.assertIn("QTimer.singleShot(60000,self._automatic_update_check)", source)
        self.assertEqual(json.loads(json.dumps(app.SUMMON_SHORTCUT_LABEL)), 'Ctrl+Alt+Space')


if __name__ == '__main__':
    unittest.main()
