import json
import os
import sys
import tempfile
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pc_control as pc
from assistant_agent import AssistantAgent
from assistant_host import AssistantHost


class AssistantWindowCloseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.closed_handles = []
        self.active_handles = {101, 102, 201, 301, 401}
        self.killed_images = []

        self.mock_windows = [
            {"handle": 101, "title": "Application", "process": "explorer", "class": "CabinetWClass"},
            {"handle": 102, "title": "Downloads", "process": "explorer", "class": "CabinetWClass"},
            {"handle": 201, "title": "Settings", "process": "SystemSettings", "class": "ApplicationFrameWindow"},
            {"handle": 301, "title": "Lenovo Vantage", "process": "LenovoVantage", "class": "ApplicationFrameWindow"},
            {"handle": 401, "title": "Document - Notepad", "process": "notepad", "class": "Notepad"},
        ]

        def fake_close(h):
            self.closed_handles.append(h)
            self.active_handles.discard(h)
            return True

        def fake_is_window(h):
            return h in self.active_handles

        def fake_runner(cmd):
            # Record taskkill calls
            if cmd and cmd[0] == "taskkill":
                self.killed_images.append(cmd[2] if len(cmd) > 2 else "")
            class R:
                returncode = 0
                stdout = ""
            return R()

        self.fake_close = fake_close
        self.fake_is_window = fake_is_window
        self.control = pc.PCControl(
            windows=lambda: list(self.mock_windows),
            close_window=self.fake_close,
            is_window=self.fake_is_window,
            runner=fake_runner,
        )
        self.events = []
        self.host = AssistantHost(self.tmp.name, lambda: {}, self.events.append)
        self.agent = AssistantAgent(self.host, self.control, self.events.append, lambda: {})

    def test_phrasings_quick_command_routing(self):
        """All Section A.2 phrasings route directly to close_app."""
        cases = [
            ("close the two open file explorers", "two open file explorers"),
            ("close the application folder which is opened", "application folder which is opened"),
            ("close settings", "settings"),
            ("close the settings which is opened in taskbar", "settings which is opened in taskbar"),
            ("close Lenovo Vantage", "lenovo vantage"),
            ("close this window", "current window"),
            ("close current window", "current window"),
            ("close active window", "current window"),
        ]
        for phrase, expected_arg in cases:
            steps = pc.quick_command(phrase)
            self.assertIsNotNone(steps, f"Failed to match: {phrase}")
            self.assertEqual(steps[0]["tool"], "close_app", f"Tool mismatch for: {phrase}")
            self.assertEqual(steps[0]["args"]["name"].lower(), expected_arg.lower(), f"Arg mismatch for: {phrase}")

    def test_close_the_two_open_file_explorers(self):
        """Closes both Explorer handles gracefully and never calls taskkill explorer.exe."""
        res = self.control.close_app("the two open file explorers")
        self.assertTrue(res["ok"])
        self.assertTrue(res["closed"])
        self.assertEqual(self.closed_handles, [101, 102])
        self.assertNotIn("explorer.exe", self.killed_images)
        self.assertIn("Closed the two open file explorers", res["message"])

    def test_close_application_folder_opened(self):
        """Matches specific Explorer folder by title word 'application'."""
        res = self.control.close_app("the application folder which is opened")
        self.assertTrue(res["ok"])
        self.assertTrue(res["closed"])
        self.assertEqual(self.closed_handles, [101])
        self.assertNotIn("explorer.exe", self.killed_images)

    def test_close_settings_variants(self):
        """Matches Windows Settings window."""
        res = self.control.close_app("settings")
        self.assertTrue(res["ok"])
        self.assertEqual(self.closed_handles, [201])

        self.closed_handles.clear()
        self.active_handles.add(201)
        res2 = self.control.close_app("the settings which is opened in taskbar")
        self.assertTrue(res2["ok"])
        self.assertEqual(self.closed_handles, [201])

    def test_close_lenovo_vantage(self):
        """Matches app window by process or title."""
        res = self.control.close_app("Lenovo Vantage")
        self.assertTrue(res["ok"])
        self.assertEqual(self.closed_handles, [301])

    def test_close_current_or_active_window(self):
        """Matches active foreground window (index 0)."""
        res = self.control.close_app("current window")
        self.assertTrue(res["ok"])
        self.assertEqual(self.closed_handles, [101])

    def test_window_still_open_reporting(self):
        """When window ignores WM_CLOSE (e.g. unsaved changes dialog), reports still open."""
        # Override is_window to simulate window staying alive
        self.control.is_window_fn = lambda h: True
        res = self.control.close_app("notepad")
        self.assertTrue(res["ok"])
        self.assertFalse(res["closed"])
        self.assertIn("still open — it may be asking to save", res["message"])

    def test_never_kill_explorer_with_taskkill(self):
        """Explicitly forbidding killing explorer.exe or system processes."""
        with self.assertRaises(RuntimeError):
            self.control.close_app("explorer.exe")
        with self.assertRaises(RuntimeError):
            self.control.close_app("Offline Studio")

    def test_private_window_titles_masked_in_audit_log(self):
        """Window titles and switch_window names must never be saved to disk."""
        self.agent._audit("list_windows", {}, "low", "done", "5 window(s) open: Secret Financial Report - Excel; Private Doc.txt")
        self.agent._audit("switch_window", {"name": "Secret Financial Report - Excel"}, "low", "done", "Switched to Secret Financial Report - Excel.")

        audit_path = os.path.join(self.tmp.name, "assistant_audit.jsonl")
        self.assertTrue(os.path.exists(audit_path))
        with open(audit_path, "r", encoding="utf-8") as f:
            lines = [json.loads(line) for line in f]

        self.assertEqual(len(lines), 2)
        # Verify secret string never appears in audit log
        with open(audit_path, "r", encoding="utf-8") as f:
            raw_log = f.read()
        self.assertNotIn("Secret Financial Report", raw_log)
        self.assertNotIn("Private Doc.txt", raw_log)
        self.assertIn("<window title masked>", raw_log)


if __name__ == "__main__":
    unittest.main()
