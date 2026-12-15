"""Studio Live phase 1: one task acts at a time; it can be paused, resumed and cancelled; a failed step stops the rest."""
import os, sys, tempfile, threading, time, unittest
from types import SimpleNamespace
from unittest.mock import patch
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
import pc_control as pc
from assistant_agent import AssistantAgent
from assistant_host import AssistantHost
from live_controller import LiveController, TaskRun, doing_text, steering_command


def until(check, timeout=4):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(.005)
    return False


class Steering(unittest.TestCase):
    def test_whole_sentences_only(self):
        cases = {
            "quiet": ["Stop talking.", "be quiet", "Quiet!", "shut up", "चुप रहो", "OK, stop talking please"],
            "cancel": ["Cancel.", "cancel that", "Cancel the task", "stop that", "stop the task please", "never mind", "Forget it",
                       "रद्द करो", "no, cancel it", "cancel, cancel"],
            "pause": ["Pause.", "wait", "Hold on.", "hold on a second", "pause the task", "रुको", "wait a minute"],
            "resume": ["Resume.", "continue", "go on", "keep going", "carry on please", "जारी रखो"],
            "stop": ["Stop.", "stop stop stop", "please stop", "बस"],
        }
        for want, texts in cases.items():
            for text in texts:
                self.assertEqual(steering_command(text), want, text)

    def test_requests_are_not_steering(self):
        for text in ["pause the music", "stop the music", "cancel my 5 pm meeting", "what does cancel mean?", "stop Spotify",
                     "continue the story about the fox", "wait for the download and then open it", "resume writing tips", "cancel?", "",
                     "open Spotify", "don't stop", "pause listening", "stop listening", "go ahead and open Chrome"]:
            self.assertIsNone(steering_command(text), text)

    def test_doing_text(self):
        self.assertEqual(doing_text("open_app", {"name": "spotify"}), "Opening Spotify")
        self.assertEqual(doing_text("open_website", {"url": "https://www.youtube.com/"}), "Opening youtube.com")
        self.assertEqual(doing_text("volume", {"level": 30}), "Changing the volume")
        self.assertEqual(doing_text("open_app", {}), "Opening")
        self.assertEqual(doing_text("something_new", {}), "Working")
        self.assertLessEqual(len(doing_text("play_music", {"query": "x" * 200})), 50)


class Controller(unittest.TestCase):
    def run_record(self, rid, status="running", **extra):
        return {"id": rid, "status": status, "steps": [], **extra}

    def test_one_task_acts_at_a_time_in_order(self):
        live = LiveController(); order = []
        tasks = [live.track(self.run_record(str(i))) for i in range(3)]
        self.assertTrue(live.claim(tasks[0]))
        def work(task):
            self.assertTrue(live.claim(task)); order.append(task.id); time.sleep(.02); live.release(task)
        threads = []
        for task in tasks[1:]:
            t = threading.Thread(target=work, args=(task,)); t.start(); threads.append(t)
            self.assertTrue(until(lambda: task.waiting_turn))
        self.assertEqual(order, [])
        live.release(tasks[0])
        for t in threads: t.join(3)
        self.assertEqual(order, ["1", "2"])

    def test_cancel_frees_a_task_that_waits_or_is_paused(self):
        live = LiveController(); first, second = (live.track(self.run_record(x)) for x in "ab")
        live.claim(first); got = []
        t = threading.Thread(target=lambda: got.append(live.ready(second))); t.start()
        until(lambda: second.waiting_turn); live.cancel("b"); t.join(1)
        self.assertEqual(got, [False]); self.assertTrue(first.acting)
        self.assertTrue(live.pause("a")); self.assertFalse(live.pause("a"))
        t = threading.Thread(target=lambda: got.append(live.ready(first))); t.start()
        self.assertTrue(until(lambda: not first.acting))  # a paused task lets others act
        live.cancel("a"); t.join(1)
        self.assertEqual(got, [False, False])

    def test_waiting_too_long_says_so_and_waiting_for_the_user_costs_no_working_time(self):
        now = [100.0]; live = LiveController(clock=lambda: now[0])
        first, second = (live.track(self.run_record(x)) for x in "ab")
        live.claim(first)
        with self.assertRaises(TimeoutError): live.claim(second, wait=0)
        deadline = first.deadline
        live.rest(first, lambda: now.__setitem__(0, 400.0))
        self.assertEqual(first.deadline, deadline + 300); self.assertFalse(first.acting)

    def test_events_only_when_the_view_changes(self):
        events = []; live = LiveController(events.append)
        run = self.run_record("a", "planning", voiceSession="s"); live.track(run); live.update(run); live.update(run)
        self.assertEqual([e["task"]["doing"] for e in events], ["Planning"])
        run.update(status="running", steps=[{"tool": "open_app", "args": {"name": "spotify"}, "status": "running"},
                                            {"tool": "volume", "args": {}, "status": "pending"}]); live.update(run)
        self.assertEqual({k: events[-1]["task"][k] for k in ("doing", "step", "steps", "state")},
                         {"doing": "Opening Spotify", "step": 1, "steps": 2, "state": "running"})
        live.pause(); self.assertEqual(events[-1]["task"]["state"], "paused")
        live.resume(); run["status"] = "done"; live.update(run)
        self.assertIsNone(events[-1]["task"]); self.assertIsNone(live.task("a"))
        self.assertEqual([e["revision"] for e in events], list(range(1, len(events) + 1)))


class Runs(unittest.TestCase):
    def setUp(self):
        self.events, self.launched, self.keys = [], [], []
        apps = [{"name": n, "source": "windows", "target": n.lower() + ".exe"} for n in ("Spotify", "Notepad", "Calculator")]
        self.index = aa.AppIndex(providers=[lambda: apps])
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        host = AssistantHost(self.tmp.name, lambda: {}, self.events.append, app_index=self.index, power=SimpleNamespace(),
                             launcher=lambda a: self.launched.append(a["target"]))
        self.control = pc.PCControl(keypress=self.keys.append, starter=self.launched.append, app_index=self.index)
        self.agent = AssistantAgent(host, self.control, self.events.append, lambda: {"assistant_auto_low_risk": True})

    def start(self, *steps, **kw):
        return self.agent.start("test", "voice", planned=([{"tool": t, "args": a} for t, a in steps], "", "rules"),
                                voice_session=kw.get("session", "call"))

    def finished(self, run, *statuses):
        self.assertTrue(until(lambda: run["status"] in (statuses or ("done", "error", "cancelled")) and (run["status"] == "awaiting" or "totalMs" in run)), run)
        return run

    def blocking(self, tool="open_app"):
        """Replace a tool with one that waits until released; returns (started, release)."""
        started, release = threading.Event(), threading.Event()
        real = self.control.tools[tool].fn
        def slow(args):
            started.set(); release.wait(5); return real(args)
        self.control.tools[tool].fn = slow
        self.addCleanup(release.set)
        return started, release

    def test_a_failed_step_stops_the_rest_and_says_what_was_done(self):
        run = self.finished(self.start(("volume", {"change": "up"}), ("open_app", {"name": "zzzqqq"}), ("open_app", {"name": "notepad"})))
        self.assertEqual([s["status"] for s in run["steps"]], ["done", "error", "skipped"])
        self.assertEqual(self.launched, []); self.assertEqual(run["status"], "error")
        self.assertIn("Volume up", run["reply"]); self.assertIn("That didn't work", run["reply"]); self.assertIn("didn't do the rest", run["reply"])

    def test_cancel_while_a_tool_runs_answers_at_once_and_starts_nothing_more(self):
        for _ in range(20):
            self.launched.clear()
            started, release = self.blocking()
            run = self.start(("open_app", {"name": "spotify"}), ("open_app", {"name": "notepad"}))
            self.assertTrue(started.wait(2))
            asked = time.perf_counter(); self.assertTrue(self.agent.cancel(run["id"])["ok"])
            self.assertEqual(run["status"], "cancelled"); self.assertIsNone(self.agent.live.view())
            keys = len(self.keys); self.finished(self.start(("volume", {"change": "up"}), session="next"))  # no waiting for the slow tool
            self.assertGreater(len(self.keys), keys); self.assertLess(time.perf_counter() - asked, .3)
            release.set(); self.finished(run)
            self.assertEqual(self.launched, [])  # the slow tool woke up after the cancel and was refused its effect
            self.control.tools = {t.name: t for t in self.control._catalog()}

    def test_pause_holds_the_next_step_and_resume_continues(self):
        started, release = self.blocking("volume")
        run = self.start(("volume", {"change": "up"}), ("open_app", {"name": "notepad"}))
        started.wait(2); self.assertTrue(self.agent.pause()["ok"]); release.set()
        self.assertTrue(until(lambda: run["steps"][0]["status"] == "done")); time.sleep(.1)
        self.assertEqual((run["steps"][1]["status"], self.launched, run["paused"]), ("pending", [], True))
        other = self.finished(self.start(("open_app", {"name": "calculator"})))  # something else may run meanwhile
        self.assertEqual(other["status"], "done"); self.assertEqual(self.launched, ["calculator.exe"])
        self.assertTrue(self.agent.resume(run["id"])["ok"]); self.finished(run)
        self.assertEqual(self.launched, ["calculator.exe", "notepad.exe"]); self.assertFalse(run["paused"])
        self.assertFalse(self.agent.resume()["ok"]); self.assertFalse(self.agent.pause()["ok"])

    def test_two_tasks_never_act_together_but_looking_does_not_wait(self):
        started, release = self.blocking("open_app")
        first = self.start(("open_app", {"name": "spotify"})); started.wait(2)
        second = self.start(("volume", {"change": "up"})); time.sleep(.1)
        self.assertEqual((second["steps"][0]["status"], self.keys), ("pending", []))
        look = self.finished(self.start(("get_date", {}) if "get_date" in self.control.tools else ("list_windows", {})))
        self.assertEqual(look["status"], "done")
        release.set(); self.finished(first); self.finished(second)
        self.assertTrue(self.keys)

    def test_a_task_waiting_for_yes_does_not_block_another(self):
        waiting = self.finished(self.start(("lock_pc", {})), "awaiting")
        self.assertEqual(self.finished(self.start(("volume", {"change": "down"})))["status"], "done")
        self.agent.cancel(waiting["id"]); self.assertEqual(self.finished(waiting)["status"], "cancelled")

    def test_open_app_looks_for_the_window(self):
        windows = [{"handle": 1, "title": "Inbox", "process": "mail", "class": "x", "minimized": False}]
        c = pc.PCControl(starter=self.launched.append, app_index=self.index, windows=lambda: list(windows)); c.WINDOW_WAIT_S = .2; c.checks_windows = True
        result = c.open_app("notepad")
        self.assertEqual(result["confirmed"], False); self.assertIn("don't see its window", result["message"])
        def starter(target): windows.insert(0, {"handle": 2, "title": "Untitled", "process": "Notepad", "class": "x", "minimized": False})
        c.starter = starter
        self.assertEqual(c.open_app("notepad")["confirmed"], True)
        c.starter = lambda target: None  # it was open and in front already
        self.assertEqual(c.open_app("notepad")["message"], "Opened Notepad.")
        self.assertEqual(c.open_website("example.com")["confirmed"], False)
        windows.insert(0, {"handle": 3, "title": "Example", "process": "msedge", "class": "x", "minimized": False})
        self.assertEqual(c.open_website("example.com")["confirmed"], True)

    def test_what_was_done_is_context_for_the_next_request_but_not_what_was_read(self):
        self.finished(self.start(("open_app", {"name": "spotify"})))
        self.control.clipboard_get = lambda: "private words"
        self.finished(self.start(("read_clipboard", {})))
        now = {"id": "n", "startedAt": time.time(), "source": "voice", "voiceSession": "call"}
        text = str(self.agent.conversation_context(now))
        self.assertIn("Opened Spotify", text); self.assertNotIn("private words", text)
        self.assertEqual(self.agent.conversation_context({**now, "voiceSession": "other"}), [])

    def test_time_limit_reaches_the_tools(self):
        with patch("live_controller.RUN_SECONDS", 0):
            run = self.finished(self.start(("open_app", {"name": "spotify"})))
        self.assertEqual((run["status"], self.launched), ("error", []))

    def test_repeated_cancel_leaves_no_task_behind(self):
        run = self.start(("lock_pc", {})); self.finished(run, "awaiting"); self.agent.cancel(run["id"]); self.finished(run)
        self.assertFalse(self.agent.cancel(run["id"])["ok"])
        self.assertTrue(until(lambda: not self.agent.live._tasks)); self.assertIsNone(self.agent.live.view())


if __name__ == "__main__":
    unittest.main()
