"""The Reasoning summary preference (Thought for N s) is a strict presentation choice."""
import unittest

import ui_preferences


class ReasoningSummaryPreferenceTests(unittest.TestCase):
    def test_default_is_collapsed(self):
        self.assertEqual(ui_preferences.read({})["ui_reasoning_summary"], "collapsed")

    def test_accepts_the_three_choices(self):
        for value in ("collapsed", "expanded", "hidden"):
            self.assertEqual(ui_preferences.validate({"ui_reasoning_summary": value}), {"ui_reasoning_summary": value})

    def test_rejects_anything_else(self):
        for value in ("open", "", None, True):
            with self.assertRaises(ValueError):
                ui_preferences.validate({"ui_reasoning_summary": value})
        self.assertEqual(ui_preferences.read({"ui_reasoning_summary": "verbose"})["ui_reasoning_summary"], "collapsed")


if __name__ == "__main__":
    unittest.main()
