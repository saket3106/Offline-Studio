import json, tempfile, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app


class MessageFeedbackTests(unittest.TestCase):
    """👍 / 👎 are saved in the app database: the web view's localStorage is not kept between launches."""

    def test_saved_ratings_survive_a_new_store_on_the_same_database(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DB_PATH', Path(folder) / 'history.db'):
            store = app.Store()
            bridge = SimpleNamespace(backend=SimpleNamespace(store=store))
            self.assertEqual(json.loads(app.DesktopBridge.setMessageFeedback(bridge, '41', 'up')), {'ok': True, 'value': 'up'})
            self.assertEqual(json.loads(app.DesktopBridge.setMessageFeedback(bridge, '42', 'DOWN'))['value'], 'down')
            self.assertEqual(json.loads(app.DesktopBridge.setMessageFeedback(bridge, '43', 'up'))['value'], 'up')
            self.assertEqual(json.loads(app.DesktopBridge.setMessageFeedback(bridge, '43', ''))['value'], '')
            store.con.close()

            restarted = SimpleNamespace(backend=SimpleNamespace(store=app.Store()))
            self.assertEqual(json.loads(app.DesktopBridge.getMessageFeedback(restarted)), {'ok': True, 'feedback': {'41': 'up', '42': 'down'}})
            restarted.backend.store.con.close()

    def test_rejects_unknown_values_and_ids(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(app, 'DB_PATH', Path(folder) / 'history.db'):
            store = app.Store()
            bridge = SimpleNamespace(backend=SimpleNamespace(store=store))
            self.assertFalse(json.loads(app.DesktopBridge.setMessageFeedback(bridge, '41', 'love'))['ok'])
            self.assertFalse(json.loads(app.DesktopBridge.setMessageFeedback(bridge, '', 'up'))['ok'])
            self.assertEqual(json.loads(app.DesktopBridge.getMessageFeedback(bridge))['feedback'], {})
            store.con.close()


class StatusBarPreferenceTests(unittest.TestCase):
    """View > Toggle Status Bar is saved with the appearance preferences, so it survives a restart."""

    def test_status_bar_choice_is_validated_and_defaults_to_shown(self):
        import ui_preferences
        self.assertEqual(ui_preferences.read({})['ui_status_bar'], 'shown')
        self.assertEqual(ui_preferences.read({'ui_status_bar': 'hidden'})['ui_status_bar'], 'hidden')
        with self.assertRaises(ValueError):
            ui_preferences.validate({'ui_status_bar': 'maybe'})


if __name__ == '__main__':
    unittest.main()
