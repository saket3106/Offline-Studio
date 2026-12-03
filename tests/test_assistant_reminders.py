import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import assistant_actions as aa
import pc_control as pc


class TestReminderEngine(unittest.TestCase):
    """Unit tests for the persistent single-timer Reminders Engine."""

    def test_add_and_atomic_json_persistence(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rem_file = Path(tmpdir) / "reminders.json"
            engine = aa.ReminderEngine(rem_file)

            now = time.time()
            item = engine.add("Drink water", due_at=now + 600)
            self.assertEqual(item["text"], "Drink water")
            self.assertEqual(item["status"], "pending")

            # Verify persisted file
            self.assertTrue(rem_file.is_file())
            data = json.loads(rem_file.read_text(encoding="utf-8"))
            self.assertEqual(len(data), 1)
            self.assertEqual(data[0]["id"], item["id"])
            self.assertEqual(data[0]["text"], "Drink water")
            engine.stop()

    def test_single_timer_arms_for_earliest_reminder(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rem_file = Path(tmpdir) / "reminders.json"
            notifications = []
            current_time = [1000.0]

            engine = aa.ReminderEngine(
                rem_file,
                notify=notifications.append,
                time_fn=lambda: current_time[0]
            )

            # Add r1 due at t=1050 (in 50s)
            r1 = engine.add("Check oven", due_at=1050.0)
            self.assertIsNotNone(engine.active_timer)

            # Add r2 due at t=1020 (in 20s, earlier!)
            r2 = engine.add("Take medication", due_at=1020.0)
            self.assertIsNotNone(engine.active_timer)

            # Timer should be set for r2 first
            items = engine.list(status="pending")
            earliest = min(items, key=lambda x: x["due_at"])
            self.assertEqual(earliest["id"], r2["id"])

            # Simulate firing at t=1020
            current_time[0] = 1020.5
            engine._on_timer_fire()

            self.assertEqual(notifications, ["Reminder: Take medication"])
            # Now only r1 should be pending
            pending = engine.list(status="pending")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["id"], r1["id"])

            engine.stop()

    def test_cancel_rearms_next_reminder(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rem_file = Path(tmpdir) / "reminders.json"
            current_time = [2000.0]

            engine = aa.ReminderEngine(
                rem_file,
                time_fn=lambda: current_time[0]
            )

            # Add two reminders
            r1 = engine.add("First reminder", due_at=2010.0)
            r2 = engine.add("Second reminder", due_at=2040.0)

            # Cancel first
            cancelled = engine.cancel(r1["id"])
            self.assertTrue(cancelled)

            pending = engine.list(status="pending")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["id"], r2["id"])

            engine.stop()

    def test_startup_sweeps_missed_reminders_once(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rem_file = Path(tmpdir) / "reminders.json"
            # Pre-seed a reminder that was due 5 minutes ago while the app was closed
            old_items = [{
                "id": "rem_missed_1",
                "text": "Call mom",
                "due_at": 500.0,
                "created_at": 200.0,
                "status": "pending"
            }, {
                "id": "rem_future_1",
                "text": "Future task",
                "due_at": 1500.0,
                "created_at": 200.0,
                "status": "pending"
            }]
            rem_file.write_text(json.dumps(old_items, indent=2), encoding="utf-8")

            missed_reported = []
            engine = aa.ReminderEngine(
                rem_file,
                on_missed=missed_reported.append,
                time_fn=lambda: 1000.0  # Current time is 1000, so rem_missed_1 is missed
            )

            missed = engine.start()
            self.assertEqual(len(missed), 1)
            self.assertEqual(missed[0]["id"], "rem_missed_1")
            self.assertEqual(missed[0]["status"], "missed")
            self.assertEqual(len(missed_reported), 1)

            # File should reflect status="missed"
            data = json.loads(rem_file.read_text(encoding="utf-8"))
            by_id = {it["id"]: it for it in data}
            self.assertEqual(by_id["rem_missed_1"]["status"], "missed")
            self.assertEqual(by_id["rem_future_1"]["status"], "pending")

            engine.stop()

    def test_no_polling_when_empty(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rem_file = Path(tmpdir) / "reminders.json"
            engine = aa.ReminderEngine(rem_file)
            engine.start()
            # With no pending reminders, active_timer must be None (zero polling)
            self.assertIsNone(engine.active_timer)
            engine.stop()

    def test_pc_control_timer_routes_to_reminder_engine(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            rem_file = Path(tmpdir) / "reminders.json"
            engine = aa.ReminderEngine(rem_file, time_fn=lambda: 3000.0)

            c = pc.PCControl(reminder_engine=engine)
            res = c.timer(10.0, "Reminder: Stretch and drink water")

            self.assertTrue(res["ok"])
            self.assertIn("reminderId", res)
            self.assertIn("Stretch and drink water", res["message"])

            pending = engine.list(status="pending")
            self.assertEqual(len(pending), 1)
            self.assertEqual(pending[0]["text"], "Stretch and drink water")
            self.assertEqual(pending[0]["due_at"], 3000.0 + 600.0)

            engine.stop()

    def test_a_due_reminder_and_the_missed_ones_reach_the_app(self):
        from assistant_host import AssistantHost
        with tempfile.TemporaryDirectory() as tmpdir:
            (Path(tmpdir) / "assistant_reminders.json").write_text(json.dumps(
                [{"id": "a", "text": "Call the bank", "due_at": 1.0, "status": "pending"}]), encoding="utf-8")
            due = []
            host = AssistantHost(tmpdir, dict, lambda payload: None, on_due=lambda message, missed=False: due.append((message, missed)))
            self.assertEqual(len(due), 1); self.assertIn("Call the bank", due[0][0]); self.assertTrue(due[0][1])
            pc.PCControl(reminder_engine=host.reminders).timer(0.001, "Reminder: Drink water")
            deadline = time.time() + 5
            while len(due) < 2 and time.time() < deadline: time.sleep(0.02)
            host.reminders.stop()
            self.assertEqual(due[1:], [("Reminder: Drink water", False)])

    def test_the_app_saves_reminders_and_shows_them_from_any_thread(self):
        # A QTimer started in a threading.Timer thread never fires, so a due reminder was never spoken; and without
        # reminder_engine a reminder was gone when the app closed (2026-12-03).
        source = (Path(__file__).resolve().parent.parent / "app.py").read_text(encoding="utf-8")
        wiring = source[source.index("def _assistant_host(self)"):source.index("def _assistant_due(")]
        self.assertIn("reminder_engine=self.assistant.reminders", wiring)
        self.assertIn("def timer_done(message):self.assistantMainCall.emit(", wiring)
        self.assertNotIn("QTimer.singleShot", wiring)


if __name__ == "__main__":
    unittest.main()
