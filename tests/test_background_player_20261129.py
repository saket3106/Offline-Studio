"""Songs play in the background: the player window is minimized once YouTube has loaded the video,
and "show the video" brings it back (2026-11-29)."""
import unittest

import pc_control as pc


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class BackgroundPlayerTests(unittest.TestCase):
    def make(self, titles, background=True):
        """titles: the player window's title on each successive look after it appears."""
        self.windows, self.minimized, self.focused, self.closed = [], [], [], []
        self.titles = list(titles)
        clock = FakeClock()

        def launch(argv):
            self.windows.append({"handle": 501, "process": "chrome", "title": ""})

        def windows():
            for w in self.windows:
                if w["handle"] == 501 and self.titles:
                    w["title"] = self.titles.pop(0)
            return [dict(w) for w in self.windows]

        return pc.PlayerWindow(browser_fn=lambda: r"C:\Browser\chrome.exe", launch=launch, windows=windows,
                               close=self.closed.append, fallback=lambda url: None, sleep=clock.sleep, clock=clock,
                               minimize=self.minimized.append, focus=self.focused.append, background=background)

    def test_minimized_only_after_the_video_page_has_loaded(self):
        player = self.make(["", "YouTube", "YouTube", "Wiggle - YouTube"])
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.assertEqual(self.minimized, [501])
        self.assertEqual(self.titles, [], "it waited for the loaded title instead of minimizing at once")

    def test_a_page_that_never_loads_stays_on_screen(self):
        player = self.make(["YouTube"] * 500)
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.assertEqual(self.minimized, [])
        self.assertEqual(player.handle, 501)

    def test_foreground_mode_never_minimizes(self):
        player = self.make(["Wiggle - YouTube"], background=False)
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.assertEqual(self.minimized, [])

    def test_show_brings_back_only_our_window(self):
        player = self.make(["Wiggle - YouTube"])
        self.assertFalse(player.show())
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.assertTrue(player.show())
        self.assertEqual(self.focused, [501])
        self.windows[0]["process"] = "notepad"  # the handle now belongs to another app
        self.assertFalse(player.show())
        self.assertEqual(self.focused, [501])

    def test_show_player_command(self):
        for phrase in ("show the video", "show me the video", "bring up the player", "bring back the music player", "video dikhao"):
            self.assertEqual(pc.quick_command(phrase), [{"tool": "show_player", "args": {}}], phrase)
        self.assertEqual(pc.quick_command("bring up chrome"), [{"tool": "switch_window", "args": {"name": "chrome"}}])
        control = pc.PCControl(keypress=lambda vk: None, starter=lambda target: None)
        with self.assertRaises(RuntimeError):
            control.run("show_player")
        player = self.make(["Wiggle - YouTube"])
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        control.player = player
        self.assertEqual(control.run("show_player")["message"], "Here's the video.")


if __name__ == "__main__":
    unittest.main()
