"""Smart-speaker behaviour around music (owner screen recording 2026-11-27).

The recording showed: song lyrics taken as commands, a new YouTube tab for every song, the reply
"Opened the YouTube video for Vigal by Jason Derulo" after the music had already started, "Yes, close the
Chrome tabs" queuing a second card, "Local speech preparation timed out" mid-session, and Steam reported as
"still open". Every OS effect here is a fake: no real volume, window, browser or network is touched.
"""
import os
import sys
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
import pc_control as pc
from assistant_agent import AssistantAgent
from assistant_host import AssistantHost, step_answer
from live_voice import LiveVoiceSession


class FakeSession:
    def __init__(self, pid, peak, volume=1.0, key=None):
        self.pid, self.peak, self.volume, self.key = pid, peak, volume, key or f"{pid}:0"

    def get_volume(self):
        return self.volume

    def set_volume(self, level):
        self.volume = level
        return True


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


def watcher_with(sessions, clock=None):
    return pc.MediaWatcher(sessions_fn=lambda visit: visit(sessions), own_pid=1, clock=clock or Clock(),
                           tree_fn=lambda root: {1, 2})


class MediaWatcherTests(unittest.TestCase):
    def test_another_apps_sound_is_audible_and_our_own_processes_never_are(self):
        clock = Clock()
        own = watcher_with([FakeSession(1, 0.5), FakeSession(2, 0.4)], clock)
        own.poll()
        self.assertFalse(own.audible(), "Offline Studio's own speech must not count as music")
        other = watcher_with([FakeSession(1, 0.5), FakeSession(900, 0.3)], clock)
        other.poll()
        self.assertTrue(other.audible())

    def test_quiet_passage_keeps_counting_for_a_moment_then_stops(self):
        clock = Clock(); song = FakeSession(900, 0.3)
        w = watcher_with([song], clock)
        w.poll(); song.peak = 0.0
        clock.now += 1.0; w.poll(); self.assertTrue(w.audible())
        clock.now += 3.0; w.poll(); self.assertFalse(w.audible())

    def test_expect_counts_a_song_we_just_opened_before_its_first_note(self):
        clock = Clock(); w = watcher_with([], clock)
        w.expect(10); self.assertTrue(w.audible())
        clock.now += 11; self.assertFalse(w.audible())

    def test_duck_lowers_only_playing_apps_and_restore_puts_back_exactly(self):
        clock = Clock(); song = FakeSession(900, 0.3, 0.8); silent = FakeSession(901, 0.0, 0.6); ours = FakeSession(2, 0.5, 1.0)
        w = watcher_with([song, silent, ours], clock)
        w.poll(); clock.now += 1
        w.duck(); w.poll()
        self.assertAlmostEqual(song.volume, 0.16)
        self.assertEqual(silent.volume, 0.6); self.assertEqual(ours.volume, 1.0)
        self.assertTrue(w.is_ducked())
        w.restore(); w.poll()
        self.assertAlmostEqual(song.volume, 0.8); self.assertFalse(w.is_ducked())

    def test_restore_respects_a_volume_the_user_changed_meanwhile(self):
        song = FakeSession(900, 0.3, 0.8); w = watcher_with([song])
        w.poll(); w.duck(); w.poll()
        song.volume = 0.5  # the user moved the slider
        w.restore(); w.poll()
        self.assertEqual(song.volume, 0.5)

    def test_music_is_never_left_lowered(self):
        clock = Clock(); song = FakeSession(900, 0.3, 0.8); w = watcher_with([song], clock)
        w.poll(); w.duck(); w.poll()
        clock.now += w.MAX_DUCK + 1; w.poll()
        self.assertAlmostEqual(song.volume, 0.8)

    def test_mixer_errors_are_harmless(self):
        def broken(visit):
            raise OSError("no audio device")
        w = pc.MediaWatcher(sessions_fn=broken, own_pid=1, tree_fn=lambda r: {1})
        self.assertFalse(w.poll()); self.assertFalse(w.audible())


class MusicGateTests(unittest.TestCase):
    """While another app plays sound, only "Hey Studio ..." is a request."""

    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import app
        cls.App = app.App

    def setUp(self):
        self.song = FakeSession(900, 0.3, 0.8)
        self.watcher = watcher_with([self.song])
        self.watcher.poll()
        self.saved = []
        self.host = SimpleNamespace(media_watcher=self.watcher, _save_voice_profile=self.saved.append)
        self.retries = []
        self.live = SimpleNamespace(retry=lambda: self.retries.append(1), wake_followup_until=0)

    def gate(self, text, record=None):
        return self.App._music_gate(self.host, self.live, record if record is not None else {}, "t1", text)

    def test_lyrics_are_dropped_without_a_reply(self):
        record = {}
        self.assertIsNone(self.gate("Leheya Onyugu", record))
        self.assertTrue(record["ignoredWhileMedia"]); self.assertEqual(self.retries, [1])
        self.watcher.poll(); self.assertEqual(self.song.volume, 0.8, "lyrics must not duck the music")

    def test_wake_phrase_command_is_handled_and_music_ducks(self):
        self.assertEqual(self.gate("Hey Studio, next song."), "next song")
        self.watcher.poll(); self.assertAlmostEqual(self.song.volume, 0.16)

    def test_wake_phrase_alone_opens_a_short_follow_up(self):
        self.assertIsNone(self.gate("Hey Studio."))
        self.assertGreater(self.live.wake_followup_until, time.monotonic())
        self.assertEqual(self.gate("volume down"), "volume down")
        self.assertEqual(self.live.wake_followup_until, 0)

    def test_stop_with_music_on_means_the_music(self):
        self.assertEqual(self.gate("Hey Studio, stop."), "pause the music")
        self.assertEqual(self.gate("Hey Studio pause the song"), "pause the music")

    def test_without_music_every_turn_counts_as_before(self):
        quiet = pc.MediaWatcher(sessions_fn=lambda visit: visit([]), own_pid=1, tree_fn=lambda r: {1})
        self.host.media_watcher = quiet
        self.assertEqual(self.gate("what time is it"), "what time is it")
        self.host.media_watcher = None
        self.assertEqual(self.gate("what time is it"), "what time is it")

    def test_handoff_still_stopping_is_retried_not_failed(self):
        import app
        answers = iter(['{"ok": false, "error": "The previous voice handoff is stopping. Try again in a moment."}', '{"ok": true}'])
        failed = []
        live = SimpleNamespace(matches=lambda sid, turn=None: True, response_id="m1", fail=failed.append)
        host = SimpleNamespace(frontend_bridge=SimpleNamespace(speakResponse=lambda mid, text: next(answers)))
        with patch.object(app, "QTimer", SimpleNamespace(singleShot=lambda ms, fn: fn())):
            self.App._play_voice_reply(host, live, "s", "t", "m1", "Okay.")
        self.assertEqual(failed, [])


YT_VIDEO = ('{"videoRenderer":{"videoId":"hiP14ED28CA","title":{"runs":[{"text":"Jason Derulo - Wiggle feat. Snoop Dogg '
            '[Official Music Video]"}]},"longBylineText":{"runs":[{"text":"Jason Derulo"}]}}}')
YT_LOCKUP = ('{"lockupViewModel":{"contentImage":{"thumbnailViewModel":{"image":{"sources":[{"url":"https://i.ytimg.com/vi/'
             'Pd1yGW_g2T8/hq720.jpg"}]}}},"metadata":{"lockupMetadataViewModel":{"title":{"content":"Ashke (Music Video) '
             'Karan Aujla  | Mxrci  | Aujla Szn 1"}}}}}')


class YouTubeTitleTests(unittest.TestCase):
    def test_both_result_layouts_give_id_and_title(self):
        self.assertEqual(aa.youtube_top_result(YT_VIDEO)["id"], "hiP14ED28CA")
        top = aa.youtube_top_result(YT_LOCKUP)
        self.assertEqual(top["id"], "Pd1yGW_g2T8"); self.assertTrue(top["title"].startswith("Ashke"))

    def test_spoken_title_is_the_real_song_not_the_misheard_query(self):
        self.assertEqual(aa.spoken_song_title("Jason Derulo - Wiggle feat. Snoop Dogg [Official Music Video]", "Jason Derulo",
                                              "vigal by jason derulo"), "Wiggle by Jason Derulo")
        self.assertEqual(aa.spoken_song_title("Ashke (Music Video) Karan Aujla  | Mxrci", "", "karan aujla"), "Ashke by Karan Aujla")
        self.assertEqual(aa.spoken_song_title("Kesariya - Brahmastra", "", "kesariya"), "Kesariya")
        self.assertEqual(aa.spoken_song_title("Tum Hi Ho - Arijit Singh", "", "tum hi ho"), "Tum Hi Ho by Arijit Singh")

    def test_announcement_comes_before_the_music(self):
        order = []
        result = aa.play_music_action("vigal by jason derulo", starter=lambda url: order.append(("start", url)),
                                      html_fetcher=lambda url: YT_VIDEO, announce=lambda text: order.append(("say", text)))
        self.assertEqual(order[0], ("say", "Playing Wiggle by Jason Derulo on YouTube."))
        self.assertEqual(order[1][0], "start")
        self.assertEqual(result["message"], "Playing Wiggle by Jason Derulo on YouTube.")


class PlayerWindowTests(unittest.TestCase):
    def make(self, windows):
        self.windows, self.closed, self.launched, self.fallback = windows, [], [], []

        def launch(argv):
            self.launched.append(argv)
            self.windows.append({"handle": 500 + len(self.launched), "process": "chrome", "title": "Song - YouTube - Google Chrome"})
        return pc.PlayerWindow(browser_fn=lambda: r"C:\Browser\chrome.exe", launch=launch, windows=lambda: list(self.windows),
                               close=self.closed.append, fallback=self.fallback.append, sleep=lambda s: None)

    def test_each_song_replaces_the_previous_player_window(self):
        player = self.make([{"handle": 10, "process": "chrome"}])  # the user's own browser window
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.assertEqual(self.launched[-1][1:], ["--new-window", "https://www.youtube.com/watch?v=aaaaaaaaaaa"])
        self.assertEqual(player.handle, 501)
        player.open("https://www.youtube.com/watch?v=bbbbbbbbbbb")
        self.assertEqual(self.closed, [501], "only the window we opened is closed, never the user's")
        self.assertEqual(player.handle, 502)

    def test_a_reused_handle_from_another_app_is_never_closed(self):
        player = self.make([])
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.windows[:] = [{"handle": 501, "process": "notepad"}]
        player.open("https://www.youtube.com/watch?v=bbbbbbbbbbb")
        self.assertEqual(self.closed, [])

    def test_other_targets_and_non_chromium_browsers_use_the_normal_opener(self):
        player = self.make([])
        player.open(r"C:\Users\me\Music\song.mp3")
        player.browser_fn = lambda: None
        player.open("https://www.youtube.com/watch?v=aaaaaaaaaaa")
        self.assertEqual(len(self.fallback), 2); self.assertEqual(self.launched, [])


class AgentAnnounceTests(unittest.TestCase):
    def make(self):
        import tempfile
        self.events, self.launched = [], []
        host = AssistantHost(tempfile.mkdtemp(), lambda: {}, self.events.append, app_index=aa.AppIndex(providers=[lambda: []]))
        control = pc.PCControl(keypress=lambda vk: None, starter=self.launched.append)
        return AssistantAgent(host, control, self.events.append, lambda: {"assistant_auto_low_risk": True})

    def wait(self, check, timeout=5):
        end = time.time() + timeout
        while time.time() < end:
            if check():
                return True
            time.sleep(0.01)
        return False

    def test_voice_run_speaks_first_and_plays_after_the_announcement(self):
        agent = self.make()
        found = {"id": "hiP14ED28CA", "title": "Jason Derulo - Wiggle [Official Music Video]", "channel": "Jason Derulo"}
        with patch.object(aa, "resolve_youtube", return_value=found):
            run = agent.start("play vigal by jason derulo", "voice",
                              planned=([{"tool": "play_music", "args": {"query": "vigal by jason derulo"}}], "", "rules"),
                              voice_session="s1")
            self.assertTrue(self.wait(lambda: run["steps"] and run["steps"][0].get("announce")))
            self.assertEqual(run["steps"][0]["announce"], "Playing Wiggle by Jason Derulo on YouTube.")
            time.sleep(0.05); self.assertEqual(self.launched, [], "nothing plays while the reply is being said")
            agent.announced(run["id"])
            self.assertTrue(self.wait(lambda: run["status"] == "done"))
        self.assertEqual(self.launched, ["https://www.youtube.com/watch?v=hiP14ED28CA"])

    def test_typed_run_plays_at_once(self):
        agent = self.make()
        with patch.object(aa, "resolve_youtube", return_value={"id": "hiP14ED28CA", "title": "Wiggle", "channel": ""}):
            run = agent.start("play wiggle", "assistant", planned=([{"tool": "play_music", "args": {"query": "wiggle"}}], "", "rules"))
            self.assertTrue(self.wait(lambda: run["status"] == "done"))
        self.assertFalse(run["steps"][0].get("announce"))
        self.assertEqual(len(self.launched), 1)


class SpokenAnswerTests(unittest.TestCase):
    def test_yes_that_repeats_the_request_confirms_the_waiting_step(self):
        for text in ("Yes, close the Chrome tabs.", "yes", "yeah do it", "haan", "okay go ahead"):
            self.assertEqual(step_answer(text), "confirm", text)
        for text in ("No.", "no, don't close it", "stop", "yes, no wait"):
            self.assertEqual(step_answer(text), "cancel", text)
        self.assertIsNone(step_answer("okay but wait"))
        self.assertIsNone(step_answer("close it"))


class SteamCloseTests(unittest.TestCase):
    def test_steam_is_shut_down_with_its_own_exit_command(self):
        started = []
        c = pc.PCControl(starter=started.append, windows=lambda: [{"handle": 7, "title": "Steam", "process": "steam", "class": "x"}],
                         close_window=lambda h: True, is_window=lambda h: True)
        with patch.object(pc.time, "sleep", lambda s: None), patch.object(pc.time, "time", side_effect=[0, 0, 5, 5, 5, 5]):
            result = c.close_app("Steam")
        self.assertEqual(started, ["steam://exit"]); self.assertEqual(result["message"], "Closing Steam.")


class WarmupTimeoutTests(unittest.TestCase):
    def test_a_warmup_later_in_the_session_gets_its_own_minute(self):
        clock = Clock(); events = []
        s = LiveVoiceSession(events.append, clock=clock)
        s.start("chat")
        s.tick(chat="chat", busy=False)  # speech ready
        clock.now += 300; s.retry()
        s.tick(chat="chat", busy=False, warming=True)
        self.assertNotEqual(s.state, "error", "a re-warm five minutes in must not fail at once")
        clock.now += 61; s.tick(chat="chat", busy=False, warming=True)
        self.assertEqual(s.state, "error")


if __name__ == "__main__":
    unittest.main()
