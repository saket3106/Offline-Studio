import os
import sys
import tempfile
import time
import unittest
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
import pc_control as pc
from assistant_agent import AssistantAgent
from assistant_host import AssistantHost


class MediaSynonymsAndHonestRepliesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.keys = []
        self.events = []
        self.control = pc.PCControl(keypress=self.keys.append)
        self.host = AssistantHost(self.tmp.name, lambda: {}, self.events.append)
        self.agent = AssistantAgent(self.host, self.control, self.events.append, lambda: {})

    def test_exact_recording_phrasing_pause_that_song_okay(self):
        """'Pause that song. Okay. Pause that playing song.' parses to media play_pause."""
        phrase = "Pause that song. Okay. Pause that playing song."
        steps = pc.quick_command(phrase)
        self.assertEqual(steps, [{"tool": "media", "args": {"action": "play_pause"}}])

    def test_media_synonyms_mapping(self):
        """Accept pause, resume, play, stop, next, skip, previous, back and replay as synonyms."""
        cases = {
            "pause": pc.VK["play_pause"],
            "resume": pc.VK["play_pause"],
            "play": pc.VK["play_pause"],
            "play_pause": pc.VK["play_pause"],
            "next": pc.VK["next"],
            "skip": pc.VK["next"],
            "previous": pc.VK["previous"],
            "back": pc.VK["previous"],
            "replay": pc.VK["previous"],
            "stop": pc.VK["stop"],
        }
        for action, expected_key in cases.items():
            self.keys.clear()
            res = self.control.media(action)
            self.assertTrue(res.get("ok"), action)
            self.assertEqual(self.keys, [expected_key], action)

    def test_media_phrasings_with_filler(self):
        cases = [
            ("okay pause that song", "play_pause"),
            ("please pause that playing song", "play_pause"),
            ("pause that song", "play_pause"),
            ("pause it", "play_pause"),
            ("skip it", "next"),
            ("next one", "next"),
            ("replay that song", "previous"),
            ("stop that song", "stop"),
            ("stop it", "stop"),
        ]
        for text, act in cases:
            steps = pc.quick_command(text)
            self.assertEqual(steps, [{"tool": "media", "args": {"action": act}}], text)

    def test_honest_reply_when_step_fails(self):
        """If any step fails, never claim success or pre-planned optimistic text."""
        # Force a failing low-risk tool in agent run
        failing_steps = [{"tool": "open_folder", "args": {"name": "non_existent_folder_xyz"}}]
        run = self.agent.start("open non_existent_folder_xyz", planned=(failing_steps, "The folder has been opened.", "model"))
        deadline = time.time() + 3.0
        while time.time() < deadline:
            r = self.agent.runs.get(run["id"])
            if r and r.get("status") in ("done", "error"):
                break
            time.sleep(0.01)

        final_run = self.agent.runs[run["id"]]
        self.assertEqual(final_run["status"], "error")
        self.assertIn("That didn't work", final_run["reply"])
        self.assertNotIn("The folder has been opened", final_run["reply"])


if __name__ == "__main__":
    unittest.main()
