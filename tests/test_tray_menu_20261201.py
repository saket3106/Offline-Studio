"""Tray icon (2026-12-01): always there by default, with New chat, Voice conversation and Quit; a setting turns it off.
No real tray icon is shown: a stand-in window and bridge record what would happen."""
import json
import unittest
from pathlib import Path
from unittest import mock

import app

SOURCE = Path(__file__).resolve().parents[1]


class TrayPreferenceTests(unittest.TestCase):
    def test_on_by_default_and_switchable(self):
        config = {}
        calls = []
        with mock.patch.object(app, 'load_config', lambda: dict(config)), \
                mock.patch.object(app, 'save_config', lambda c: config.update(c)), \
                mock.patch.object(app, 'start_at_login_enabled', lambda: False), \
                mock.patch.object(app, '_tray_window', 'window'), \
                mock.patch.object(app, 'set_main_tray', lambda w, on: calls.append((w, on))):
            self.assertTrue(app.desktop_preferences()['tray_icon'])
            prefs = app.save_desktop_preferences({'tray_icon': False})
            self.assertFalse(prefs['tray_icon'])
            self.assertEqual(calls, [('window', False)])
            with self.assertRaises(ValueError):
                app.save_desktop_preferences({'tray_icon': 'off'})

    def test_tray_commands_reach_the_page_only_for_known_commands(self):
        emitted = []
        window = mock.Mock()
        window.bridge.event.emit = emitted.append
        with mock.patch.object(app, 'bring_window_forward') as forward:
            app.tray_command(window, 'newChat')
            app.tray_command(window, 'deleteEverything')
        self.assertEqual([json.loads(e) for e in emitted], [{'type': 'trayCommand', 'command': 'newChat'}])
        forward.assert_called_once_with(window)

    def test_wired_in_the_page_and_settings(self):
        main = (SOURCE / 'frontend-source' / 'src' / 'main.jsx').read_text(encoding='utf-8')
        self.assertIn('event.type === "trayCommand"', main)
        self.assertIn('voiceConversation:', main)
        product = (SOURCE / 'frontend-source' / 'src' / 'product.jsx').read_text(encoding='utf-8')
        self.assertIn('save({ tray_icon: on })', product)
        source = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertIn("set_main_tray(w,load_config().get('tray_icon',True) is not False)", source)


if __name__ == '__main__':
    unittest.main()
