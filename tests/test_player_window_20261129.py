"""Songs play in a normal Chrome window that stays open (a minimized player did not start the song in the
owner's Chrome, 2026-11-29); "show the video" brings it to the front."""
import unittest

import pc_control as pc


class PlayerWindowStaysOpenTests(unittest.TestCase):
    def make(self):
        self.windows, self.focused, self.closed, self.launched = [], [], [], []

        def launch(argv):
            self.launched.append(argv)
            self.windows.append({"handle": 500 + len(self.launched), "process": "chrome",
                                 "title": "Wiggle - YouTube - Google Chrome"})

        return pc.PlayerWindow(browser_fn=lambda: r"C:\Browser\chrome.exe", launch=launch,
                               windows=lambda: [dict(w) for w in self.windows], close=self.closed.append,
                               fallback=lambda url: None, sleep=lambda s: None, focus=self.focused.append)

    def test_opens_a_normal_chrome_window(self):
        player = self.make()
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.assertEqual(self.launched, [[r"C:\Browser\chrome.exe", "--new-window", "https://www.youtube.com/watch?v=aaaaaaaaaaa"]])
        self.assertFalse(hasattr(player, "minimize_fn"), "the player is never minimized")

    def test_a_window_used_for_something_else_is_left_alone(self):
        player = self.make()
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.windows[0]["title"] = "Inbox - Gmail - Google Chrome"
        player.open("https://www.youtube.com/watch?v=bbbbbbbbbbb")
        self.assertEqual(self.closed, [])
        self.assertEqual(player.handle, 502)

    def test_player_title_pattern(self):
        for title in ("Wiggle - YouTube - Google Chrome", "Song - Artist - YouTube - Microsoft Edge", "YouTube", "Wiggle - YouTube"):
            self.assertTrue(pc._PLAYER_TITLE.search(title), title)
        for title in ("Inbox - Gmail - Google Chrome", "YouTube Studio notes - Notepad", "New Tab - Google Chrome"):
            self.assertFalse(pc._PLAYER_TITLE.search(title), title)

    def test_show_brings_back_only_our_window(self):
        player = self.make()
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
        player = self.make()
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        control.player = player
        self.assertEqual(control.run("show_player")["message"], "Here's the video.")


if __name__ == "__main__":
    unittest.main()
