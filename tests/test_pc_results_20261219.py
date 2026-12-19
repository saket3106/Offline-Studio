"""A PC action reports what happened, not that Windows took the command (owner directive 2026-12-19, section 7)."""
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pc_control as pc


def control(**more):
    made = pc.PCControl(keypress=more.pop("keypress", lambda vk: None), starter=more.pop("starter", lambda t: None), runner=more.pop("runner", lambda c: SimpleNamespace(returncode=0, stdout="", stderr="")), **more)
    made.WINDOW_WAIT_S = .15
    return made


class Volume(unittest.TestCase):
    def speakers(self, level=40, muted=False, stuck=False):
        state = [level, muted]
        def volume(level=None, muted=None):
            if not stuck:
                if level is not None: state[0] = level
                if muted is not None: state[1] = muted
            return tuple(state)
        made = control(); made.volume_fn = volume
        return made, state

    def test_the_level_is_set_and_read_back(self):
        made, state = self.speakers(muted=True)
        self.assertEqual(made.volume(level=70), {"ok": True, "message": "Volume is 70%.", "confirmed": True})
        self.assertEqual(state, [70, False])
        self.assertEqual(made.volume("down")["message"], "Volume is 60%.")
        self.assertEqual(made.volume("mute")["message"], "Muted."); self.assertEqual(made.volume("mute")["message"], "Sound is on again.")

    def test_a_volume_that_does_not_move_is_an_error(self):
        with self.assertRaisesRegex(RuntimeError, "did not change"): self.speakers(stuck=True)[0].volume(level=70)

    def test_without_an_answer_from_windows_the_keys_are_used(self):
        keys = []; made = control(keypress=keys.append); made.volume_fn = lambda *a, **k: None
        made.volume("up"); self.assertEqual(keys, [pc.VK["volume_up"]] * 5)


class Media(unittest.TestCase):
    def player(self, sounding, obeys=True):
        state = [sounding]; keys = []
        def press(vk):
            keys.append(vk)
            if obeys: state[0] = not state[0]
        made = control(keypress=press); made.audible_fn = lambda: state[0]
        return made, keys

    def test_pause_with_nothing_playing_presses_nothing(self):
        made, keys = self.player(False)
        self.assertEqual(made.media("pause")["message"], "Nothing is playing right now."); self.assertEqual(keys, [])

    def test_pause_and_play_are_confirmed_by_the_sound(self):
        made, keys = self.player(True)
        self.assertEqual(made.media("pause"), {"ok": True, "message": "Paused.", "confirmed": True})
        self.assertEqual(made.media("play"), {"ok": True, "message": "Playing.", "confirmed": True}); self.assertEqual(len(keys), 2)

    def test_a_player_that_goes_on_is_told(self):
        made, _ = self.player(True, obeys=False)
        self.assertFalse(made.media("pause")["confirmed"])


class Opening(unittest.TestCase):
    def opener(self, appears):
        windows = [{"handle": 1, "title": "Editor", "process": "editor", "class": "x", "minimized": False}]
        start = lambda target: appears and windows.insert(0, {"handle": 2, "title": "New", "process": "new", "class": "x", "minimized": False})
        made = control(starter=start, windows=lambda: list(windows), known_folders=lambda: {"music": Path("C:/Music")}); made.checks_windows = True
        return made

    def test_a_folder_or_settings_page_counts_only_with_its_window(self):
        self.assertEqual(self.opener(True).open_folder("music"), {"ok": True, "message": "Opened Music.", "confirmed": True})
        self.assertFalse(self.opener(False).open_folder("music")["confirmed"])
        self.assertTrue(self.opener(True).open_settings("display")["confirmed"]); self.assertFalse(self.opener(False).open_settings("display")["confirmed"])

    def test_another_store_app_in_front_is_not_the_settings_window(self):
        made = control(windows=lambda: [{"handle": 1, "title": "Calculator", "process": "ApplicationFrameHost", "class": "x", "minimized": False}]); made.checks_windows = True
        self.assertFalse(made.open_settings("display")["confirmed"])


class Commands(unittest.TestCase):
    def test_a_refused_shutdown_is_not_reported_as_done(self):
        for code, words in ((1116, "No shutdown"), (1190, "already pending"), (5, "refused")):
            made = control(runner=lambda c, code=code: SimpleNamespace(returncode=code, stdout="", stderr="Access denied"))
            for act in (made.shutdown_pc, made.restart_pc, made.abort_shutdown):
                with self.assertRaisesRegex(RuntimeError, words): act()

    def test_a_program_that_stays_is_still_running(self):
        made = control(windows=lambda: [], runner=lambda c: SimpleNamespace(returncode=0, stdout="player.exe 12 Console" if c[0] == "tasklist" else ""))
        with patch.object(pc.time, "time", side_effect=[0, 10, 10, 10]): result = made.close_app("player")
        self.assertFalse(result["closed"]); self.assertFalse(result["confirmed"])

    def test_brightness_is_read_back(self):
        answers = iter(["50", "", "90"]); run = lambda c: SimpleNamespace(returncode=0, stdout=next(answers))
        self.assertEqual(control(runner=run).brightness(90)["message"], "Brightness 90%.")
        answers = iter(["50", "", "50"])
        with self.assertRaisesRegex(RuntimeError, "still 50"): control(runner=run).brightness(90)


if __name__ == "__main__": unittest.main()
