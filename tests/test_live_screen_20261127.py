"""Live Screen (owner request 2026-11-27): the Assistant can look at the screen when asked.

Owner conditions: an on/off switch, a visible indicator, local only, nothing saved. Frames live in memory (one only),
are dropped when switched off, and are never taken of Offline Studio itself.
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pc_control as pc
from tool_registry import CapabilityRegistry


class Clock:
    def __init__(self): self.now = 100.0
    def __call__(self): return self.now


class LiveScreenTests(unittest.TestCase):
    def test_frames_only_while_on_and_dropped_when_off(self):
        clock = Clock(); screen = pc.LiveScreen(clock)
        self.assertFalse(screen.offer(b"jpeg"))
        self.assertEqual(screen.latest(), (None, None))
        screen.start(); self.assertTrue(screen.offer(b"one")); self.assertTrue(screen.offer(b"two"))
        clock.now += 3
        self.assertEqual(screen.latest(), (b"two", 3.0))
        screen.stop()
        self.assertEqual(screen.latest(), (None, None)); self.assertIsNone(screen._frame)

    def test_old_frame_is_not_used(self):
        clock = Clock(); screen = pc.LiveScreen(clock); screen.start(); screen.offer(b"x")
        clock.now += pc.LiveScreen.MAX_AGE + 1
        self.assertEqual(screen.latest(), (None, None))


class ScreenRequestTests(unittest.TestCase):
    def test_questions_about_the_screen(self):
        for text in ("What is on my screen?", "what am I looking at", "Explain this error", "read this page to me",
                     "Summarize this page.", "which button do I press on this page", "screen pe kya hai",
                     "ye error kya hai batao", "स्क्रीन पर क्या है?", "what do you see"):
            self.assertEqual(pc.quick_command(text), [{"tool": "look_at_screen", "args": {"question": text}}], text)

    def test_other_screen_commands_keep_their_tools(self):
        self.assertEqual(pc.quick_command("lock my screen")[0]["tool"], "lock_pc")
        self.assertEqual(pc.quick_command("take a screenshot")[0]["tool"], "screenshot")
        self.assertEqual(pc.quick_command("dim the screen")[0]["tool"], "brightness")
        self.assertIsNone(pc.quick_command("what is python"))
        self.assertFalse(pc.screen_question("share my screen on the call"))

    def test_switch_by_voice(self):
        for text, state in (("start live screen", "on"), ("Turn on Live Screen mode.", "on"), ("live screen chalu karo", "on"),
                            ("Turn off live screen", "off"), ("stop live screen", "off"), ("live screen band karo", "off")):
            self.assertEqual(pc.quick_command(text), [{"tool": "live_screen", "args": {"state": state}}], text)


class ToolTests(unittest.TestCase):
    def test_look_and_switch_go_to_the_app(self):
        asked, switched = [], []
        control = pc.PCControl(starter=lambda u: None, screen_look=lambda q: asked.append(q) or "A Python error on line 3.",
                               screen_switch=lambda on: switched.append(on) or ("on" if on else "off"))
        self.assertEqual(control.run("look_at_screen", {"question": "Explain this error"})["message"], "A Python error on line 3.")
        self.assertEqual(asked, ["Explain this error"])
        control.run("live_screen", {"state": "off"}); control.run("live_screen", {"state": "on"})
        self.assertEqual(switched, [False, True])

    def test_without_the_app_it_says_so(self):
        control = pc.PCControl(starter=lambda u: None)
        with self.assertRaisesRegex(RuntimeError, "Live Screen"):
            control.run("look_at_screen", {"question": "what is on my screen"})

    def test_vision_look_gets_time_for_the_model_swap(self):
        control = pc.PCControl(starter=lambda u: None, screen_look=lambda q: "ok", screen_switch=lambda on: "ok")
        registry = CapabilityRegistry.build(agent=False, specialists=False, assistant_control=control)
        look = registry.find("assistant", "look_at_screen")
        self.assertEqual(look.timeout_seconds, 180); self.assertEqual(look.approval, "none" if look.permission == "read" else look.approval)
        self.assertEqual(registry.find("assistant", "volume").timeout_seconds, 30)


class BridgeTests(unittest.TestCase):
    def test_setLiveScreen_switches_tells_the_ui_and_never_captures_offline_studio(self):
        import json
        from unittest.mock import patch
        import app

        class Timer:
            def __init__(self): self.running = False
            def start(self): self.running = True
            def stop(self): self.running = False

        class Event:
            def __init__(self): self.sent = []
            def emit(self, payload): self.sent.append(json.loads(payload))

        class FakeBridge:
            pass
        bridge = FakeBridge(); bridge._live_screen_timer = Timer(); bridge.event = Event(); trays = []
        with patch.object(app.DesktopBridge, "_live_screen_tray", lambda self, on: trays.append(on)), \
                patch.object(pc, "foreground_pid", return_value=os.getpid()):
            on = json.loads(app.DesktopBridge.setLiveScreen(bridge, True))
            self.assertEqual(on, {"ok": True, "enabled": True})
            self.assertTrue(bridge.live_screen.enabled); self.assertTrue(bridge._live_screen_timer.running)
            self.assertEqual(bridge.live_screen.latest(), (None, None))  # Offline Studio in front: no frame taken
            off = json.loads(app.DesktopBridge.setLiveScreen(bridge, False))
        self.assertEqual(off["enabled"], False); self.assertFalse(bridge._live_screen_timer.running)
        self.assertEqual(trays, [True, False])
        self.assertEqual(bridge.event.sent, [{"type": "liveScreen", "enabled": True}, {"type": "liveScreen", "enabled": False}])


if __name__ == "__main__":
    unittest.main()
