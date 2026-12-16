"""Studio Live against a real window and the real Windows UI Automation, on a hidden desktop: nothing shows on the screen
and the user's mouse and keyboard are not used."""
import ctypes
import json
import os
import subprocess
import sys
import unittest
from ctypes import wintypes as w
from pathlib import Path

HERE = Path(__file__).resolve().parent


def run_hidden(script, *args, timeout=100):
    """Run a Python script on its own hidden desktop and return its last output line."""
    user = ctypes.WinDLL("user32", use_last_error=True)
    user.CreateDesktopW.restype = w.HANDLE
    user.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]
    name = f"StudioLiveTest{os.getpid()}"
    desk = user.CreateDesktopW(name, None, None, 0, 0x10000000, None)
    if not desk:
        raise unittest.SkipTest("no hidden desktop here")
    try:
        info = subprocess.STARTUPINFO()
        env = {**os.environ, "PYTHONUTF8": "1", "QT_ACCESSIBILITY": "1"}
        env.pop("QT_QPA_PLATFORM", None)
        start = [sys.executable, "-B", str(HERE / "fixtures" / "on_desktop.py"), name, str(script), *args]
        done = subprocess.run(start, capture_output=True, text=True, timeout=timeout, env=env, startupinfo=info, creationflags=0x08000000)
        lines = [line for line in done.stdout.splitlines() if line.startswith("{")]
        if not lines:
            raise AssertionError("the hidden window test printed nothing: " + done.stderr[-1500:])
        return json.loads(lines[-1])
    finally:
        user.CloseDesktop(w.HANDLE(desk))


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class RealWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = run_hidden(HERE / "fixtures" / "desktop_probe.py")

    def said(self, key):
        value = self.r[key]
        return value.get("message") or "ERROR " + value.get("error", "")

    def test_it_knows_the_app_and_its_controls_quickly(self):
        self.assertIn("Budget plan", self.said("app"))
        self.assertLess(self.r["look_ms"], 400)
        self.assertIn('button "Save"', " ".join(self.r["controls"]))

    def test_a_press_is_real_and_checked(self):
        self.assertEqual((self.said("save"), self.r["after_save"]), ("Pressed Save.", "Save was pressed"))
        self.assertFalse(self.r["nothing"]["confirmed"])
        self.assertIn("don't see a change", self.said("nothing"))
        self.assertIn("is now on", self.said("tick")); self.assertIn("is now off", self.said("untick"))
        self.assertEqual((self.said("tab"), self.said("item")), ("Lists is selected.", "Food is selected."))

    def test_sensitive_buttons_need_a_yes_for_exactly_that_button(self):
        self.assertIn("needs your yes", self.said("delete")); self.assertEqual(self.r["after_delete"], "Save was pressed")
        self.assertIn("did nothing", self.said("delete_yes_wrong"))
        self.assertEqual(self.r["after_delete_yes"], "Delete was pressed")
        self.assertIn("needs your yes", self.said("send"))
        self.assertTrue(self.r["dialog_seen"])
        self.assertIn("needs your yes", self.said("ok"))  # "OK" under "Permanently delete 3 files?"

    def test_what_cannot_be_done_is_said(self):
        self.assertIn("greyed out", self.said("export")); self.assertIn("can't find", self.said("missing")); self.assertIn("can't find", self.said("gone"))

    def test_typing_lands_in_the_named_field_and_is_checked(self):
        self.assertEqual((self.said("type"), self.r["name_value"]), ("Typed it.", "Asha Rao 😀 हिन्दी"))
        self.assertEqual(self.r["search_value"], "old and new")

    def test_secrets_are_neither_read_nor_filled_in(self):
        self.assertTrue(self.r["has_password"]); self.assertFalse(self.r["password_listed"]); self.assertFalse(self.r["password_in_text"])
        self.assertIn("ERROR", self.said("type_password")); self.assertIn("passwords, codes", self.said("type_code"))
        self.assertEqual(self.r["read_password"]["kind"], "Excluded")

    def test_reading_and_scrolling(self):
        self.assertIn("quarterly budget", self.said("read"))
        self.assertEqual((self.said("scroll"), self.said("scroll_end"), self.said("scroll_end2")), ("Scrolled.", "Scrolled.", "Scrolled."))  # Qt has no scroll support: keys are used

    def test_a_press_is_quick(self):
        self.assertLess(sorted(self.r["times"])[len(self.r["times"]) * 3 // 4], 900)  # checking included; "no change" waits 1.6 s

    def test_a_picture_of_the_window_is_read_without_its_password(self):
        self.assertTrue(self.r["secret_grey"]); self.assertGreater(self.r["picture"][1], 200)
        self.assertIn("Save", self.said("picture_text")); self.assertIn("quarterly budget", self.said("picture_text"))
        self.assertLess(self.r["picture_ms"], 3000)

    def test_switches_and_the_private_list(self):
        self.assertEqual((self.r["off"]["kind"], self.r["off_see"]["kind"], self.r["excluded"]["kind"]), ("DesktopOff", "DesktopOff", "Excluded"))


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class NativeWindow(unittest.TestCase):
    """A classic Windows program: real scroll support, and a message box that holds the button until it is answered."""
    @classmethod
    def setUpClass(cls):
        cls.r = run_hidden(HERE / "fixtures" / "desktop_probe.py", "native")

    said = RealWindow.said

    def test_typing_scrolling_and_choosing(self):
        self.assertEqual((self.said("type"), self.r["name_value"]), ("Typed it.", "hello there"))
        self.assertEqual([self.said(k) for k in ("scroll", "scroll_end", "scroll_end2", "scroll_top")], ["Scrolled.", "Scrolled.", "That's the end.", "Scrolled."])
        self.assertEqual(self.said("item"), "Row 3 is selected.")

    def test_a_message_box_is_found_and_its_yes_needs_a_yes(self):
        self.assertEqual(self.said("erase"), "Pressed Clean up.")
        self.assertTrue(self.r["dialog_is_other"]); self.assertEqual(self.r["dialog_title"], "Clean up")
        self.assertIn("needs your yes", self.said("yes"))
        self.assertIn("All rows deleted", self.r["after_yes"])


if __name__ == "__main__":
    unittest.main()
