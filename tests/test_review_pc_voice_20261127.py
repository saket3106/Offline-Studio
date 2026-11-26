"""BUG-038 (pc_control) and BUG-040 (live_voice) regressions. Everything OS-facing is mocked."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pc_control
from live_voice import (LiveVoiceSession, SpeechPreview, echoes_prompt, voice_intent_candidate, wake_match)

WIN = lambda process, title, handle=1: {"handle": handle, "process": process, "title": title, "class": "X"}


class PcControlReview(unittest.TestCase):
    def make(self, **kw):
        return pc_control.PCControl(keypress=lambda k: None, starter=lambda t: None, runner=lambda c: None, **kw)

    def test_win32_signatures_use_private_dll(self):
        calls = {}

        class Fn:
            def __init__(self): self.argtypes = None; self.restype = None

        class Dll:
            def __init__(self, name, use_last_error=False): calls[name] = self
            def __getattr__(self, item):
                fn = Fn(); object.__setattr__(self, item, fn); return fn

        with mock.patch.object(pc_control.ctypes, "WinDLL", Dll, create=True):
            u, _ = pc_control._win32()
        for name in ("PostMessageW", "IsWindow", "GetClassNameW", "EnumWindows", "keybd_event"):
            self.assertIsNotNone(getattr(u, name).argtypes, name)

    def test_close_matching_not_overbroad(self):
        wins = [WIN("chrome", "Inbox - Google Chrome"), WIN("notepad", "Untitled - Notepad", 2), WIN("code", "main.py - Visual Studio Code", 3)]
        r = pc_control.PCControl.resolve_windows_to_close
        self.assertEqual(r(wins, "c"), [])
        self.assertEqual(r(wins, "ch"), [])
        self.assertEqual(r(wins, "no"), [])
        self.assertEqual([w["process"] for w in r(wins, "close chrome".replace("close ", ""))], ["chrome"])
        self.assertEqual([w["process"] for w in r(wins, "notepad")], ["notepad"])

    def test_timer_ids_unique(self):
        pc = self.make()
        with mock.patch.object(pc_control.time, "time", return_value=1000.0):
            a = pc.timer(30, "a")["timerId"]; b = pc.timer(30, "b")["timerId"]
        try:
            self.assertNotEqual(a, b)
            self.assertEqual(len(pc.timers), 2)
        finally:
            for t in list(pc.timers.values()): t.cancel()

    def test_sleep_is_cancellable_and_mocked(self):
        pc = self.make()
        created = []

        class FakeTimer:
            def __init__(self, delay, fn): self.fn = fn; self.cancelled = False; self.daemon = False; created.append(self)
            def start(self): pass
            def cancel(self): self.cancelled = True

        with mock.patch.object(pc_control.threading, "Timer", FakeTimer):
            res = pc.sleep()
        self.assertTrue(pc.cancel_timer(res["timerId"]))
        self.assertTrue(created[0].cancelled)
        self.assertFalse(pc.cancel_timer(res["timerId"]))

    def test_screenshot_uses_known_folders(self):
        with tempfile.TemporaryDirectory() as d:
            saved = []
            pc = self.make(screenshot=lambda p: saved.append(p), known_folders=lambda: {"pictures": Path(d)})
            res = pc.screenshot()
            self.assertTrue(res["path"].startswith(str(Path(d))))
            self.assertTrue((Path(d) / "Offline Studio").is_dir())

    def test_recent_downloads_survives_vanished_file(self):
        with tempfile.TemporaryDirectory() as d:
            keep = Path(d) / "keep.txt"; keep.write_text("x")
            (Path(d) / "gone.txt").write_text("y")
            real = Path.stat

            def flaky(self, *a, **k):
                if self.name == "gone.txt" and not getattr(flaky, "armed", False):
                    flaky.armed = True
                    raise FileNotFoundError(str(self))
                return real(self, *a, **k)

            ran = []
            pc = pc_control.PCControl(runner=lambda c: ran.append(c), known_folders=lambda: {"downloads": Path(d)})
            with mock.patch.object(Path, "stat", flaky):
                res = pc.open_recent_downloads()
            self.assertTrue(res["ok"])


class LiveVoiceReview(unittest.TestCase):
    def test_intent_candidate_unicode(self):
        self.assertTrue(voice_intent_candidate("I’m done"))
        self.assertFalse(voice_intent_candidate("he said “stop listening”"))
        self.assertTrue(voice_intent_candidate("it costs 5€, bye"))

    def test_wake_keeps_command(self):
        self.assertEqual(wake_match("Hey, Studio—open Notepad"), (True, "open Notepad"))
        self.assertEqual(wake_match("Hey Studio, what time is it?"), (True, "what time is it"))
        self.assertEqual(wake_match("Hey Studio."), (True, ""))

    def test_echo_whole_word(self):
        prompt = "YouTube, Notepad, Steam, Shubh, Sonu Nigam."
        self.assertFalse(echoes_prompt("No, go.", prompt))
        self.assertTrue(echoes_prompt("Notepad, Steam.", prompt))
        self.assertTrue(echoes_prompt("Shubh, Sonu Nig", prompt))

    def test_speech_preview_decimals_and_long_sentence(self):
        g = SpeechPreview(1000)
        self.assertEqual(g.push("Pi is 3."), "")
        self.assertEqual(g.push("14 roughly. Next"), "Pi is 3.14 roughly. ")
        g = SpeechPreview(100)
        out = g.push("word " * 60) + g.finish()
        self.assertTrue(out.startswith("word word"))
        self.assertIn("full answer", out)
        self.assertLessEqual(len(out), 100 + len(SpeechPreview.notice))

    def test_capture_ready_cleared_on_resets(self):
        for action in (lambda s: s.retry(), lambda s: s.mute(True), lambda s: s.interrupt(), lambda s: s.close()):
            s = LiveVoiceSession(lambda e: None)
            s.start("chat"); s.capture_ready = True
            action(s)
            self.assertFalse(s.capture_ready)


if __name__ == "__main__":
    unittest.main()
