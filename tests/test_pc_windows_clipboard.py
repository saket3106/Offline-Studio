"""Window switching and clipboard tools (fakes only: never touches the real clipboard or windows)."""
import unittest

import pc_control as pc

WINDOWS = [
    {"handle": 11, "title": "Inbox - Outlook", "process": "OUTLOOK", "minimized": False},
    {"handle": 22, "title": "Budget 2026.xlsx - Excel", "process": "EXCEL", "minimized": True},
    {"handle": 33, "title": "Python docs - Google Chrome", "process": "chrome", "minimized": False},
    {"handle": 44, "title": "Untitled - Notepad", "process": "notepad", "minimized": False},
]


class Fake:
    def __init__(self, clip="", focus_ok=True):
        self.clip, self.focused, self.focus_ok = clip, [], focus_ok

    def control(self):
        return pc.PCControl(windows=lambda: list(WINDOWS), focus=lambda h: (self.focused.append(h), self.focus_ok)[1],
                            clipboard_get=lambda: self.clip, clipboard_set=lambda text: setattr(self, "clip", text))


class WindowTests(unittest.TestCase):
    def test_match_prefers_process_then_title(self):
        self.assertEqual(pc.match_window(WINDOWS, "chrome")["handle"], 33)
        self.assertEqual(pc.match_window(WINDOWS, "Google Chrome")["handle"], 33)
        self.assertEqual(pc.match_window(WINDOWS, "the excel window")["handle"], 22)
        self.assertEqual(pc.match_window(WINDOWS, "budget")["handle"], 22)
        self.assertEqual(pc.match_window(WINDOWS, "note pad")["handle"], 44)
        self.assertIsNone(pc.match_window(WINDOWS, "spotify"))
        self.assertIsNone(pc.match_window(WINDOWS, "  "))

    def test_switch_focuses_the_match_and_reports_failures_plainly(self):
        fake = Fake(); result = fake.control().run("switch_window", {"name": "outlook"})
        self.assertEqual(fake.focused, [11]); self.assertIn("Inbox - Outlook", result["message"])
        with self.assertRaisesRegex(RuntimeError, "No open window matches"):
            fake.control().run("switch_window", {"name": "spotify"})
        with self.assertRaisesRegex(RuntimeError, "taskbar"):
            Fake(focus_ok=False).control().run("switch_window", {"name": "chrome"})

    def test_list_windows_marks_minimized(self):
        message = Fake().control().run("list_windows")["message"]
        self.assertTrue(message.startswith("4 window(s) open"))
        self.assertIn("Budget 2026.xlsx - Excel (minimized)", message)
        empty = pc.PCControl(windows=lambda: []).run("list_windows")
        self.assertEqual(empty["message"], "No app windows are open.")


class ClipboardTests(unittest.TestCase):
    def test_read_shows_text_and_truncates_long_text(self):
        self.assertEqual(Fake("hello world").control().run("read_clipboard")["message"], "Clipboard: hello world")
        long = Fake("x" * 2000).control().run("read_clipboard")
        self.assertIn("2,000 characters in total", long["message"]); self.assertEqual(len(long["text"]), 2000)
        self.assertIn("no text", Fake("   ").control().run("read_clipboard")["message"])

    def test_copy_keeps_exact_text_and_rejects_empty_or_huge(self):
        fake = Fake(); fake.control().run("copy_to_clipboard", {"text": "Ref: AB-12/x"})
        self.assertEqual(fake.clip, "Ref: AB-12/x")
        with self.assertRaises(ValueError):
            fake.control().run("copy_to_clipboard", {"text": "  "})
        with self.assertRaises(ValueError):
            fake.control().run("copy_to_clipboard", {"text": "y" * (pc.CLIPBOARD_MAX_CHARS + 1)})

    def test_new_tools_are_everyday_risk(self):
        tools = pc.PCControl().tools
        for name in ("list_windows", "switch_window", "read_clipboard", "copy_to_clipboard"):
            self.assertEqual(tools[name].risk, "low", name)


class QuickCommandTests(unittest.TestCase):
    def steps(self, text):
        return pc.quick_command(text)

    def test_window_phrases(self):
        self.assertEqual(self.steps("switch to chrome"), [{"tool": "switch_window", "args": {"name": "chrome"}}])
        self.assertEqual(self.steps("Switch to the Excel window."), [{"tool": "switch_window", "args": {"name": "excel"}}])
        self.assertEqual(self.steps("bring notepad to the front"), [{"tool": "switch_window", "args": {"name": "notepad"}}])
        self.assertEqual(self.steps("bring up the outlook window"), [{"tool": "switch_window", "args": {"name": "outlook"}}])
        self.assertEqual(self.steps("what windows are open"), [{"tool": "list_windows", "args": {}}])
        self.assertEqual(self.steps("list open windows"), [{"tool": "list_windows", "args": {}}])

    def test_chat_phrasing_is_not_a_window_command(self):
        for text in ("switch to dark mode", "switch to gaming mode", "switch to hindi", "focus on the main points",
                     "change to celsius", "go back to the previous topic", "switch to a healthier diet plan for my family"):
            steps = self.steps(text) or []
            self.assertNotIn("switch_window", [s["tool"] for s in steps], text)

    def test_clipboard_phrases(self):
        self.assertEqual(self.steps("what's on my clipboard"), [{"tool": "read_clipboard", "args": {}}])
        self.assertEqual(self.steps("read the clipboard"), [{"tool": "read_clipboard", "args": {}}])
        self.assertEqual(self.steps("what did I just copy?"), [{"tool": "read_clipboard", "args": {}}])
        self.assertEqual(self.steps('Copy "Meeting at 5 PM, Room B" to my clipboard'),
                         [{"tool": "copy_to_clipboard", "args": {"text": "Meeting at 5 PM, Room B"}}])
        self.assertEqual(self.steps("please copy TX-4471 to the clipboard"), [{"tool": "copy_to_clipboard", "args": {"text": "TX-4471"}}])
        # "copy this/it" has nothing to copy without context: left to the chat flow.
        self.assertIsNone(self.steps("copy this to clipboard"))
        self.assertIsNone(self.steps("copy the answer to my clipboard"))

    def test_hints_do_not_capture_general_questions(self):
        self.assertTrue(pc.action_candidate("switch to spotify"))
        self.assertTrue(pc.action_candidate("put this on the clipboard"))
        self.assertFalse(pc.action_candidate("what are the new features in Windows 11"))
        self.assertFalse(pc.action_candidate("write a python script to copy files"))


if __name__ == "__main__":
    unittest.main()
