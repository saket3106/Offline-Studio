"""E1: the greeting name is a validated appearance preference (never taken from the Windows account)."""
import unittest

import ui_preferences


class UserNamePreference(unittest.TestCase):
    def test_default_is_empty(self):
        self.assertEqual(ui_preferences.read({})['ui_user_name'], '')

    def test_cleaned_and_bounded(self):
        self.assertEqual(ui_preferences.validate({'ui_user_name': '  Saket\x07  K '})['ui_user_name'], 'Saket K')
        self.assertEqual(len(ui_preferences.validate({'ui_user_name': 'x' * 90})['ui_user_name']), 40)

    def test_must_be_text(self):
        with self.assertRaises(ValueError):
            ui_preferences.validate({'ui_user_name': 5})

    def test_readback_matches_saved_value(self):
        saved = ui_preferences.validate({'ui_user_name': 'Saket'})
        self.assertEqual(ui_preferences.read(saved)['ui_user_name'], 'Saket')


if __name__ == '__main__':
    unittest.main()
