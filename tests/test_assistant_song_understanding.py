import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
import pc_control as pc


class SongUnderstandingAndDirectActionTests(unittest.TestCase):
    def setUp(self):
        self.keys = []
        self.started_targets = []
        self.control = pc.PCControl(
            keypress=self.keys.append,
            starter=self.started_targets.append,
            intelligence_mode="offline",  # Offline mode deterministic fixture
        )

    def test_normalize_music_query(self):
        """Understands artist names and keywords (latest, new, top)."""
        cases = [
            ("weekend's latest song", "The Weeknd latest song"),
            ("the weekend latest song", "The Weeknd latest song"),
            ("weeknd's new track", "The Weeknd new track"),
            ("weekend top song", "The Weeknd top song"),
            ("taylor swift's latest song", "Taylor Swift latest song"),
            ("ed sheeran's new song", "Ed Sheeran new song"),
            ("play starboy on youtube", "starboy"),
            ("search on youtube for blinding lights", "blinding lights"),
        ]
        for inp, expected in cases:
            res = aa.normalize_music_query(inp)
            self.assertEqual(res, expected, inp)

    def test_quick_command_open_youtube_and_play(self):
        """'Open youtube and play X' parses into 1 single direct play_music action."""
        steps = pc.quick_command("Open youtube and play weekend's latest song")
        self.assertEqual(steps, [{"tool": "play_music", "args": {"query": "weekend's latest song", "source": "youtube"}}])

        steps2 = pc.quick_command("open yt and play starboy")
        self.assertEqual(steps2, [{"tool": "play_music", "args": {"query": "starboy", "source": "youtube"}}])

    def test_play_music_pauses_previous_and_honest_reply(self):
        """play_music sends play_pause media key before launching YouTube video and reports honest reply."""
        self.control.last_played = "Old Song"
        res = self.control.play_music("weekend's latest song", source="youtube")
        # Media key for play_pause sent to pause previous playback
        self.assertIn(pc.VK["play_pause"], self.keys)
        # Message clearly states previous playback was paused
        self.assertEqual(res["message"], "Paused the previous song and playing The Weeknd latest song on YouTube.")
        self.assertTrue(len(self.started_targets) > 0)
        self.assertIn("The+Weeknd+latest+song", self.started_targets[-1])

    def test_follow_ups_mapped_to_last_action(self):
        """Follow-ups 'pause it', 'next one', 'close it', 'louder' correctly mapped."""
        self.assertEqual(pc.quick_command("pause it"), [{"tool": "media", "args": {"action": "play_pause"}}])
        self.assertEqual(pc.quick_command("next one"), [{"tool": "media", "args": {"action": "next"}}])
        self.assertEqual(pc.quick_command("close it"), [{"tool": "close_app", "args": {"name": "current window"}}])
        self.assertEqual(pc.quick_command("louder"), [{"tool": "volume", "args": {"change": "up"}}])


if __name__ == "__main__":
    unittest.main()
