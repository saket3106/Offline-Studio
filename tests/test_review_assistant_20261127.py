"""Review findings BUG-017, BUG-018, BUG-042 (actions/agent parts), BUG-043, BUG-059 (agent). Everything is mocked:
no mail is sent, no app is opened, no audio plays, and no real timer is ever armed."""
import datetime as dt
import json
import os
import smtplib
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
import pc_control as pc
from assistant_agent import AssistantAgent


class FakeTimer:
    """Stands in for threading.Timer: records the delay, never runs."""
    instances = []

    def __init__(self, delay, fn):
        self.delay, self.fn, self.daemon, self.started, self.cancelled = delay, fn, False, False, False
        FakeTimer.instances.append(self)

    def start(self): self.started = True
    def cancel(self): self.cancelled = True


class ReminderEngineTests(unittest.TestCase):
    def setUp(self):
        FakeTimer.instances = []
        patcher = mock.patch.object(aa.threading, "Timer", FakeTimer)
        patcher.start(); self.addCleanup(patcher.stop)
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "reminders.json"

    def lock_free_from_other_thread(self, engine):
        result = []
        def probe():
            got = engine.lock.acquire(timeout=1)
            result.append(got)
            if got: engine.lock.release()
        worker = threading.Thread(target=probe); worker.start(); worker.join(3)
        return bool(result and result[0])

    def test_notify_runs_without_holding_the_lock(self):
        seen = []
        engine = aa.ReminderEngine(self.path, notify=lambda msg: seen.append(self.lock_free_from_other_thread(engine)), time_fn=lambda: 1000.0)
        engine.add("tea", 1000.0)
        engine._on_timer_fire()
        self.assertEqual(seen, [True])
        self.assertEqual(engine.list("fired")[0]["text"], "tea")

    def test_on_missed_runs_without_holding_the_lock(self):
        self.path.write_text(json.dumps([{"id": "r1", "text": "old", "due_at": 10.0, "status": "pending"}]), encoding="utf-8")
        seen = []
        engine = aa.ReminderEngine(self.path, on_missed=lambda items: seen.append((self.lock_free_from_other_thread(engine), len(items))),
                                   time_fn=lambda: 1000.0)
        missed = engine.start()
        self.assertEqual(seen, [(True, 1)]); self.assertEqual(missed[0]["status"], "missed")

    def test_past_due_pending_reminder_is_armed_not_stranded(self):
        engine = aa.ReminderEngine(self.path, time_fn=lambda: 1000.0)
        engine.add("late", 900.0)
        self.assertIsNotNone(engine.active_timer)
        self.assertTrue(engine.active_timer.started)
        self.assertLessEqual(engine.active_timer.delay, 0.05)
        engine._on_timer_fire()
        self.assertEqual(engine.list("fired")[0]["text"], "late")

    def test_corrupt_file_is_backed_up_not_overwritten(self):
        self.path.write_text("{not json", encoding="utf-8")
        engine = aa.ReminderEngine(self.path, time_fn=lambda: 1000.0)
        engine.add("new", 2000.0)
        backups = list(Path(self.tmp.name).glob("reminders.json.corrupt-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "{not json")
        self.assertEqual([i["text"] for i in json.loads(self.path.read_text(encoding="utf-8"))], ["new"])

    def test_unreadable_file_is_never_saved_over(self):
        original = json.dumps([{"id": "r1", "text": "keep", "due_at": 5000.0, "status": "pending"}])
        self.path.write_text(original, encoding="utf-8")
        engine = aa.ReminderEngine(self.path, time_fn=lambda: 1000.0)
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("locked")):
            with self.assertRaises(OSError):
                engine.add("x", 2000.0)
            self.assertEqual(engine.list(), [])
        self.assertEqual(self.path.read_text(encoding="utf-8"), original)


class OutboxContactsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def test_outbox_stuck_sending_is_marked_failed_with_a_reason_at_startup(self):
        path = self.dir / "outbox.json"
        outbox = aa.Outbox(path)
        item = outbox.add("a@b.com", "hi", "body", 1.0)
        self.assertEqual(len(outbox.due(now=10.0)), 1)  # now "sending"; simulate a crash here
        restarted = aa.Outbox(path)
        row = restarted.list()[0]
        self.assertEqual((row["id"], row["status"]), (item["id"], "failed"))
        self.assertIn("not retried", row["error"])
        self.assertEqual(restarted.due(now=10.0), [])  # never silently sent a second time

    def test_corrupt_outbox_and_contacts_are_backed_up(self):
        for name, cls, add in (("outbox.json", aa.Outbox, lambda o: o.add("a@b.com", "s", "b", 1.0)),
                               ("contacts.json", aa.Contacts, lambda o: o.remember("Ann", "+91 98765 43210"))):
            path = self.dir / name
            path.write_text("[oops", encoding="utf-8")
            add(cls(path))
            backups = list(self.dir.glob(name + ".corrupt-*"))
            self.assertEqual(len(backups), 1, name)
            self.assertEqual(backups[0].read_text(encoding="utf-8"), "[oops")
            self.assertTrue(json.loads(path.read_text(encoding="utf-8")))

    def test_unreadable_contacts_are_not_overwritten(self):
        path = self.dir / "contacts.json"
        contacts = aa.Contacts(path)
        contacts.remember("Ann", "+91 98765 43210")
        before = path.read_text(encoding="utf-8")
        with mock.patch.object(Path, "read_text", side_effect=PermissionError("locked")):
            contacts.remember("Bob", "+91 91234 56789")
            self.assertEqual(contacts.lookup("Ann"), "")
        self.assertEqual(path.read_text(encoding="utf-8"), before)
        self.assertEqual(contacts.lookup("ann"), "919876543210")

    def test_contacts_lookup_holds_the_lock(self):
        contacts = aa.Contacts(self.dir / "contacts.json")
        held = []
        contacts._load = lambda: held.append(contacts.lock.locked()) or {}
        contacts.lookup("x")
        self.assertEqual(held, [True])


class FakeSMTP:
    def __init__(self, login_error=None):
        self.login_error, self.sent = login_error, []
    def ehlo(self): pass
    def starttls(self, context=None): pass
    def login(self, user, password):
        if self.login_error: raise self.login_error
    def send_message(self, message): self.sent.append(message)
    def __enter__(self): return self
    def __exit__(self, *exc): return False


class MailAndIndexTests(unittest.TestCase):
    def test_build_message_strips_line_breaks_from_headers(self):
        msg = aa.build_message("me@x.com", "a@b.com", "Hello\r\nBcc: evil@x.com", "body")
        self.assertEqual(msg["Subject"], "Hello Bcc: evil@x.com")
        self.assertNotIn("\n", msg["Subject"]); self.assertIsNone(msg["Bcc"])

    def test_valid_email_handles_lists_and_display_names(self):
        for good in ("a@b.com", "Ann <a@b.com>", "a@b.com; c@d.org", "a@b.com, Bob <c@d.org>", '"Doe, John" <j@d.org>'):
            self.assertTrue(aa.valid_email(good), good)
        for bad in ("", "a@b", "a@b.com; nope", "a@b.com\r\nBcc: x@y.com", "Ann <nope>"):
            self.assertFalse(aa.valid_email(bad), bad)

    def test_nslookup_domain_cannot_be_an_option(self):
        with mock.patch("subprocess.run") as run:
            self.assertEqual(aa.mx_hosts("-server=evil.example.com"), [])
            run.assert_not_called()

    def test_send_email_explains_login_failures(self):
        msg = aa.build_message("me@gmail.com", "a@b.com", "s", "b")
        cfg = {"assistant_smtp_host": "smtp.gmail.com", "assistant_smtp_port": 587, "assistant_email": "me@gmail.com"}
        smtp = FakeSMTP(smtplib.SMTPAuthenticationError(535, b"bad"))
        with self.assertRaises(RuntimeError) as ctx:
            aa.send_email(cfg, "pw", msg, smtp_factory=lambda: smtp)
        self.assertIn("App Password", str(ctx.exception))
        ok = FakeSMTP()
        self.assertTrue(aa.send_email(cfg, "pw", msg, smtp_factory=lambda: ok)["ok"]); self.assertEqual(len(ok.sent), 1)

    def test_app_index_scans_outside_its_lock_and_prefers_games(self):
        index = aa.AppIndex(providers=[])
        locked = []
        game = {"name": "Portal 2", "source": "steam", "target": "steam://rungameid/620"}
        link = {"name": "Portal 2", "source": "start menu", "target": "portal.lnk"}
        def slow():
            locked.append(index._lock.locked()); return [game]
        index.providers = [slow, lambda: [link]]
        self.assertEqual(index.apps(), [game]); self.assertEqual(locked, [False])
        defaults = aa.AppIndex().providers
        self.assertLess(defaults.index(aa.steam_games), defaults.index(aa.start_menu_apps))
        self.assertLess(defaults.index(aa.epic_games), defaults.index(aa.start_menu_apps))


class ParseWhenTests(unittest.TestCase):
    now = dt.datetime(2026, 11, 7, 19, 0)  # a Saturday evening

    def test_midnight_hour_stays_am_and_bad_times_are_rejected(self):
        self.assertEqual(aa.parse_when("at 0:30", self.now), dt.datetime(2026, 11, 8, 0, 30))
        for bad in ("at 25:00", "at 5:99 pm", "at 13 pm", "at 0 pm", "tomorrow at 24:00"):
            self.assertIsNone(aa.parse_when(bad, self.now), bad)

    def test_past_today_and_tonight_do_not_jump_to_tomorrow(self):
        self.assertIsNone(aa.parse_when("today at 5 pm", self.now))
        self.assertEqual(aa.parse_when("today at 9 pm", self.now), dt.datetime(2026, 11, 7, 21, 0))
        late = dt.datetime(2026, 11, 7, 22, 30)
        self.assertIsNone(aa.parse_when("tonight", late))
        self.assertEqual(aa.parse_when("tonight", self.now), dt.datetime(2026, 11, 7, 20, 0))
        self.assertEqual(aa.parse_when("at 9", self.now), dt.datetime(2026, 11, 8, 9, 0))  # implicit day still rolls over

    def test_in_n_days_keeps_the_time(self):
        self.assertEqual(aa.parse_when("in 2 days at 5 pm", self.now), dt.datetime(2026, 11, 9, 17, 0))
        self.assertEqual(aa.parse_when("in 2 days", self.now), self.now + dt.timedelta(days=2))
        self.assertEqual(aa.parse_when("in 10 minutes", self.now), self.now + dt.timedelta(minutes=10))


class AgentTests(unittest.TestCase):
    def make(self, planner=None, cfg=None, engine=None):
        self.events, self.keys = [], []
        host = SimpleNamespace(index=aa.AppIndex(providers=[lambda: []]), data_dir=None)
        control = pc.PCControl(keypress=self.keys.append, starter=lambda target: None, app_index=host.index)
        return AssistantAgent(host, control, self.events.append, lambda: cfg or {"assistant_auto_low_risk": True},
                              engine_getter=(lambda: engine) if engine is not None else None, planner=planner)

    def test_cancel_voice_session_includes_running_runs(self):
        agent = self.make()
        agent.runs["r1"] = {"id": "r1", "status": "running", "voiceSession": "s1", "steps": [], "startedAt": 0, "source": "voice"}
        agent.runs["r2"] = {"id": "r2", "status": "running", "voiceSession": "other", "steps": [], "startedAt": 0, "source": "voice"}
        agent.cancel_voice_session("s1")
        self.assertEqual((agent.runs["r1"]["status"], agent.runs["r2"]["status"]), ("cancelled", "running"))

    def test_cancelled_run_is_not_overwritten_by_the_worker(self):
        gate, started = threading.Event(), threading.Event()
        def planner(text):
            started.set(); gate.wait(3)
            return {"steps": [{"tool": "volume", "args": {"level": "30"}}], "reply": "late reply"}
        agent = self.make(planner=planner)
        run = agent.start("get some tunes going quietly")
        self.assertTrue(started.wait(3))
        self.assertTrue(agent.cancel(run["id"])["ok"])
        gate.set()
        deadline = time.time() + 3
        while time.time() < deadline and "totalMs" not in run:
            time.sleep(0.01)
        self.assertEqual(run["status"], "cancelled"); self.assertEqual(run["steps"], []); self.assertEqual(self.keys, [])
        self.assertEqual(run["reply"], "Stopped. Actions already started may finish.")

    def test_finished_runs_are_bounded_and_active_runs_kept(self):
        agent = self.make()
        for i in range(260):
            agent.runs[f"d{i}"] = {"id": f"d{i}", "status": "done" if i % 2 else "error", "steps": [], "startedAt": i, "source": "x"}
        agent.runs["live"] = {"id": "live", "status": "running", "steps": [], "startedAt": 0, "source": "x"}
        with agent.lock:
            agent._prune_runs_locked()
        self.assertEqual(len(agent.runs), AssistantAgent.MAX_FINISHED_RUNS + 1)
        self.assertIn("live", agent.runs); self.assertIn("d259", agent.runs); self.assertNotIn("d0", agent.runs)

    def test_repair_name_does_not_use_an_unloaded_model(self):
        calls = []
        chat = lambda *a, **k: calls.append(1) or '{"name": "Spotify"}'
        unloaded = SimpleNamespace(runtime=None, lm_runtime=None, chat_completion=chat)
        self.assertEqual(self.make(engine=unloaded).repair_name("app", "spottify", ["Spotify"]), "")
        stopped = SimpleNamespace(runtime=SimpleNamespace(ready=False), chat_completion=chat)
        self.assertEqual(self.make(engine=stopped).repair_name("app", "spottify", ["Spotify"]), "")
        self.assertEqual(calls, [])
        loaded = SimpleNamespace(runtime=SimpleNamespace(ready=True), chat_completion=chat)
        self.assertEqual(self.make(engine=loaded).repair_name("app", "spottify", ["Spotify"]), "Spotify")
        self.assertEqual(calls, [1])

    def test_plan_retries_the_whole_string_for_an_email_to_several_people(self):
        def planner(text): raise AssertionError("the rules should have understood this")
        agent = self.make(planner=planner)
        steps, _, route = agent.plan("email a@x.com and b@y.com about lunch")
        self.assertEqual((route, [s["tool"] for s in steps]), ("rules", ["email"]))

    def test_weather_with_a_short_forecast_is_a_clear_error(self):
        agent = self.make(cfg={"intelligence_mode": "online"})
        import research_network as rn
        with mock.patch.object(rn, "NetworkGrant"), mock.patch.object(rn, "SafeWebClient"), \
                mock.patch.object(rn, "SearchProviders") as providers:
            providers.return_value.current_weather.return_value = {"text": "Weather for Paris"}
            with self.assertRaises(RuntimeError) as ctx:
                agent._execute({"tool": "weather_forecast", "args": {"place": "Paris"}})
        self.assertIn("incomplete", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
