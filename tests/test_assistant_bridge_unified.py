import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app
import assistant_actions as aa
import pc_control as pc
from assistant_agent import AssistantAgent
from assistant_host import AssistantHost


class AssistantBridgeUnifiedPipelineTests(unittest.TestCase):
    """Verifies that typed commands (assistantCommand), chips (assistantQuick),

    chat plan (assistantPlan), and live voice all execute through the unified pipeline.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.events = []
        self.keys = []
        self.spoken = []
        self.runs_captured = []

        apps = [{"name": "Spotify", "source": "start menu", "target": "spotify.lnk"}]
        self.index = aa.AppIndex(providers=[lambda: apps])
        self.power = SimpleNamespace(
            applied=[],
            preview=lambda m: {"mode": m, "target": {"name": "High performance"}},
            apply=lambda p: (self.power.applied.append(p["mode"]), {"ok": True, "plan": "High performance", "gameMode": True})[1]
        )
        self.host = AssistantHost(
            self.tmp.name,
            lambda: {},
            self.events.append,
            app_index=self.index,
            power=self.power,
            launcher=lambda a: None,
        )
        self.control = pc.PCControl(
            keypress=self.keys.append,
            runner=lambda cmd: SimpleNamespace(returncode=0, stdout=""),
            starter=lambda p: None,
            app_index=self.index,
            now_fn=lambda: datetime(2024, 11, 19, 14, 30),
        )
        self.locked = []  # never lock the real PC: "lock my pc" is approved below
        self.control.lock = lambda: (self.locked.append(True), {"ok": True, "message": "PC locked."})[1]
        self.agent = AssistantAgent(
            self.host,
            self.control,
            self._on_agent_event,
            lambda: {"assistant_auto_low_risk": True},
        )
        self.bridge = SimpleNamespace(
            _assistant_agent=lambda: self.agent,
            _assistant_host=lambda: self.host,
        )
        self.B = app.DesktopBridge

    def _on_agent_event(self, event):
        self.events.append(event)
        if event.get("type") == "assistantRun":
            self.runs_captured.append(event["run"])

    def _wait_run(self, run_id, statuses=("done", "awaiting", "error"), timeout=4.0):
        deadline = time.time() + timeout
        while time.time() < deadline:
            run = self.agent.runs.get(run_id)
            if run and run.get("status") in statuses:
                return run
            time.sleep(0.01)
        self.fail(f"Run {run_id} did not reach {statuses} in time: {self.agent.runs.get(run_id)}")

    def test_typed_assistant_command_low_risk_runs_end_to_end(self):
        """Typed command 'set volume to 20' through bridge.assistantCommand runs immediately."""
        raw = self.B.assistantCommand(self.bridge, "set volume to 20")
        res = json.loads(raw)
        self.assertTrue(res.get("ok"), res)
        run_id = res["run"]["id"]
        run = self._wait_run(run_id, ("done",))
        self.assertEqual(run["status"], "done")
        self.assertEqual(run["steps"][0]["tool"], "volume")
        self.assertEqual(run["steps"][0]["status"], "done")
        self.assertIn("20%", run["steps"][0]["message"])
        self.assertIn("20%", run["reply"])
        # Low risk ran keys: 50 volume down + 10 volume up
        self.assertEqual(self.keys.count(pc.VK["volume_down"]), 50)
        self.assertEqual(self.keys.count(pc.VK["volume_up"]), 10)

    def test_typed_assistant_command_empty_refused(self):
        """Typed empty or whitespace command returns error."""
        res = json.loads(self.B.assistantCommand(self.bridge, "   "))
        self.assertFalse(res.get("ok"))
        self.assertIn("Tell me what to do", res.get("error", ""))

    def test_typed_assistant_command_confirm_risk_waits_for_decision(self):
        """Typed command 'lock my pc' stops at 'awaiting' until decided."""
        raw = self.B.assistantCommand(self.bridge, "lock my pc")
        res = json.loads(raw)
        self.assertTrue(res.get("ok"))
        run_id = res["run"]["id"]
        run = self._wait_run(run_id, ("awaiting",))
        self.assertEqual(run["status"], "awaiting")
        self.assertEqual(run["steps"][0]["risk"], "confirm")
        self.assertEqual(run["steps"][0]["status"], "awaiting")

        # Confirm step via bridge
        decide_raw = self.B.assistantDecide(self.bridge, run_id, 0, True)
        decide_res = json.loads(decide_raw)
        self.assertTrue(decide_res.get("ok"))

        final_run = self._wait_run(run_id, ("done",))
        self.assertEqual(final_run["status"], "done")
        self.assertEqual(final_run["steps"][0]["status"], "done")
        self.assertEqual(self.locked, [True])

    def test_chip_assistant_quick_low_risk_executes_directly(self):
        """Quick chip 'volume up' executes synchronously through the dispatcher."""
        self.keys.clear()
        raw = self.B.assistantQuick(self.bridge, "volume", json.dumps({"change": "up"}))
        res = json.loads(raw)
        self.assertTrue(res.get("ok"), res)
        self.assertIn("Volume up", res.get("message", ""))
        self.assertEqual(self.keys.count(pc.VK["volume_up"]), 5)

    def test_chip_assistant_quick_high_risk_refused(self):
        """Quick chip with confirm/high-risk tool is blocked."""
        raw = self.B.assistantQuick(self.bridge, "lock_pc", "{}")
        res = json.loads(raw)
        self.assertFalse(res.get("ok"))
        self.assertIn("needs confirmation", res.get("error", ""))

    def test_typed_chat_command_via_assistant_plan_runs_pipeline(self):
        """Command typed in chat 'what's the time' runs through the unified agent pipeline."""
        raw = self.B.assistantPlan(self.bridge, "what's the time")
        res = json.loads(raw)
        self.assertTrue(res.get("ok"), res)
        self.assertIn("run", res)
        run_id = res["run"]["id"]
        run = self._wait_run(run_id, ("done",))
        self.assertEqual(run["status"], "done")
        self.assertEqual(run["steps"][0]["tool"], "get_time")
        self.assertIn("It is 2:30 PM", run["reply"])

    def test_live_voice_uses_same_pipeline_as_typed_commands(self):
        """Live voice routes to the same agent.start and follows through."""
        app_mock = SimpleNamespace(
            frontend_bridge=self.bridge,
            voice_profiles={"turn1": {"emittedEpochMs": 1000, "status": "success"}},
            current="chat1",
            live_voice_session=SimpleNamespace(
                matches=lambda sid, turn=None: True,
                claim_submission=lambda sid, turn: True,
                bind_response=lambda mid: None,
                dispatched=lambda b: None,
                fail=lambda m: None,
            ),
            voice_worker=None,
            emit_frontend=self.events.append,
        )
        with patch.object(app.App, "_speak_voice_assistant", side_effect=lambda s, t, c, sid, text: self.spoken.append(text)):
            routed = app.App._voice_assistant(app_mock, "turn1", "chat1", "sid1", "what's the time")
            self.assertTrue(routed)

            # Wait for execution and follow to finish
            # The agent created a run with source='voice'
            voice_runs = [r for r in self.agent.runs.values() if r.get("source") == "voice"]
            self.assertTrue(voice_runs)
            run = self._wait_run(voice_runs[-1]["id"], ("done",))
            self.assertEqual(run["steps"][0]["tool"], "get_time")


if __name__ == "__main__":
    unittest.main()
