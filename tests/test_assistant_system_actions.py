import datetime as dt
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pc_control as pc


class TestSystemActions(unittest.TestCase):
    """Unit tests for time/date, power, battery, and shutdown/restart controls.

    Strict safety rule: Every shutdown/restart execution MUST be mocked with a custom runner.
    Never run the real shutdown command during testing.
    """

    def test_get_time_frozen_clock(self):
        frozen = dt.datetime(2026, 11, 19, 10, 30, 0)
        c = pc.PCControl(now_fn=lambda: frozen)
        res = c.get_time()
        self.assertTrue(res["ok"])
        self.assertEqual(res["time"], "10:30 AM")
        self.assertEqual(res["message"], "It is 10:30 AM.")

    def test_get_date_frozen_clock(self):
        frozen = dt.datetime(2026, 11, 19, 10, 30, 0)  # Thursday
        c = pc.PCControl(now_fn=lambda: frozen)
        res = c.get_date()
        self.assertTrue(res["ok"])
        self.assertEqual(res["date"], "Thursday, November 19, 2026")
        self.assertEqual(res["message"], "Today is Thursday, November 19, 2026.")

    def test_system_status_mocked_battery(self):
        frozen = dt.datetime(2026, 11, 19, 14, 15, 0)
        # 1. Charging laptop at 85%
        c1 = pc.PCControl(now_fn=lambda: frozen, power_status_fn=lambda: (1, 85))
        res1 = c1.system_status()
        self.assertTrue(res1["ok"])
        self.assertIn("85% battery, charging", res1["message"])

        # 2. On battery laptop at 42%
        c2 = pc.PCControl(now_fn=lambda: frozen, power_status_fn=lambda: (0, 42))
        res2 = c2.system_status()
        self.assertTrue(res2["ok"])
        self.assertIn("42% battery, on battery", res2["message"])

    def test_shutdown_pc_strictly_mocked(self):
        calls = []
        c = pc.PCControl(runner=calls.append)
        res = c.shutdown_pc()
        self.assertTrue(res["ok"])
        self.assertEqual(calls[-1], ["shutdown", "/s", "/t", "60"])
        self.assertIn("60 seconds", res["message"])
        self.assertIn("cancel", res["message"].lower())
        # Check risk tier
        self.assertEqual(c.tools["shutdown_pc"].risk, "confirm")

    def test_restart_pc_strictly_mocked(self):
        calls = []
        c = pc.PCControl(runner=calls.append)
        res = c.restart_pc()
        self.assertTrue(res["ok"])
        self.assertEqual(calls[-1], ["shutdown", "/r", "/t", "60"])
        self.assertIn("60 seconds", res["message"])
        self.assertIn("cancel", res["message"].lower())
        # Check risk tier
        self.assertEqual(c.tools["restart_pc"].risk, "confirm")

    def test_abort_shutdown_strictly_mocked(self):
        calls = []
        c = pc.PCControl(runner=calls.append)
        res = c.abort_shutdown()
        self.assertTrue(res["ok"])
        self.assertEqual(calls[-1], ["shutdown", "/a"])
        self.assertIn("cancelled", res["message"].lower())
        # Check risk tier
        self.assertEqual(c.tools["abort_shutdown"].risk, "low")

    def test_quick_command_system_routes(self):
        expected = {
            "shut down the pc": "shutdown_pc",
            "shutdown computer": "shutdown_pc",
            "pc band karo": "shutdown_pc",
            "restart the pc": "restart_pc",
            "reboot computer": "restart_pc",
            "pc restart karo": "restart_pc",
            "abort shutdown": "abort_shutdown",
            "what's the time": "get_time",
            "kitne baje hai": "get_time",
            "what's the date": "get_date",
            "aaj konsa din hai": "get_date",
            "what's my battery": "system_status",
            "battery kitni hai": "system_status",
        }
        for phrase, tool in expected.items():
            steps = pc.quick_command(phrase)
            self.assertIsNotNone(steps, f"Failed to match: {phrase}")
            self.assertEqual(steps[0]["tool"], tool, f"Mismatch for: {phrase}")


if __name__ == "__main__":
    unittest.main()
