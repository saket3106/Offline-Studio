"""Thinking effort chip: Off / Low / Medium / High per chat, Settings default (may be Auto), legacy names kept."""
import json
import sqlite3
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import app
from model_runtime import ModelBehavior
from model_runtime import Family


class EffortLevelTests(unittest.TestCase):
    def test_normalize_and_legacy_names(self):
        self.assertEqual(app.normalize_effort("deep"), "high")
        self.assertEqual(app.normalize_effort("Quick"), "low")
        self.assertEqual(app.normalize_effort("standard"), "medium")
        self.assertEqual(app.normalize_effort("off"), "off")
        self.assertEqual(app.normalize_effort("bogus"), "auto")
        self.assertEqual(app.normalize_effort("bogus", ""), "")

    def test_profile_modes(self):
        self.assertEqual([app.effort_profile_mode(x) for x in ("auto", "off", "low", "medium", "high")],
                         ["auto", "quick", "quick", "standard", "deep"])


class StoreEffortTests(unittest.TestCase):
    def setUp(self):
        self.store = SimpleNamespace(con=sqlite3.connect(":memory:"), lock=threading.RLock())
        self.get = lambda cid: app.Store.get_chat_effort(self.store, cid)
        self.set = lambda cid, level: app.Store.set_chat_effort(self.store, cid, level)

    def test_round_trip_and_clear(self):
        self.assertEqual(self.get("c1"), "")
        self.assertEqual(self.set("c1", "high"), "high")
        self.assertEqual(self.get("c1"), "high")
        self.set("c1", "deep")
        self.assertEqual(self.get("c1"), "high")
        self.assertEqual(self.set("c1", "auto"), "")
        self.assertEqual(self.get("c1"), "")
        self.assertEqual(self.get(""), "")


class BridgeEffortTests(unittest.TestCase):
    def _bridge(self):
        bridge = MagicMock()
        bridge.backend.store.chats.return_value = [("c1", "t")]
        bridge.backend.store.set_chat_effort.side_effect = lambda cid, level: level
        bridge.backend.store.get_chat_effort.return_value = ""
        bridge.backend.pending_chat_effort = ""
        return bridge

    def test_new_chat_keeps_a_pending_level(self):
        bridge = self._bridge()
        result = json.loads(app.DesktopBridge.setChatEffort(bridge, "", "off"))
        self.assertTrue(result["pending"])
        self.assertEqual(bridge.backend.pending_chat_effort, "off")
        with patch.object(app, "load_config", return_value={"reasoning_mode": "auto"}):
            shown = json.loads(app.DesktopBridge.getChatEffort(bridge, ""))
        self.assertEqual((shown["level"], shown["own"], shown["default"]), ("off", "off", "auto"))

    def test_existing_chat_and_unknown_values(self):
        bridge = self._bridge()
        self.assertEqual(json.loads(app.DesktopBridge.setChatEffort(bridge, "c1", "medium"))["level"], "medium")
        bridge.backend.store.set_chat_effort.assert_called_with("c1", "medium")
        self.assertFalse(json.loads(app.DesktopBridge.setChatEffort(bridge, "c1", "turbo"))["ok"])
        self.assertFalse(json.loads(app.DesktopBridge.setChatEffort(bridge, "gone", "low"))["ok"])

    def test_default_accepts_new_names(self):
        saved = {}
        with patch.object(app, "load_config", side_effect=lambda: dict(saved)), patch.object(app, "save_config", side_effect=lambda c: saved.update(c)):
            self.assertTrue(json.loads(app.DesktopBridge.setReasoningMode(MagicMock(), "off"))["ok"])
            self.assertEqual(saved["reasoning_mode"], "off")
            self.assertEqual(json.loads(app.DesktopBridge.setReasoningMode(MagicMock(), "deep"))["mode"], "high")


class FamilyParameterTests(unittest.TestCase):
    """The exact parameters each family receives (documented in docs/parity/EFFORT.md)."""

    def test_gpt_oss(self):
        b = ModelBehavior(Family.GPT_OSS)
        self.assertEqual(b.generation_options("low", 1200), {"chat_template_kwargs": {"reasoning_effort": "low"}, "reasoning_budget_tokens": 0})
        self.assertEqual(b.generation_options("medium", 1200), {"chat_template_kwargs": {"reasoning_effort": "medium"}, "reasoning_budget_tokens": 256})
        self.assertEqual(b.generation_options("high", 1200), {"chat_template_kwargs": {"reasoning_effort": "high"}, "reasoning_budget_tokens": 400})

    def test_qwen3(self):
        b = ModelBehavior(Family.QWEN3, thinking_branch_observed=True)
        self.assertEqual(b.generation_options("low", 1200), {"chat_template_kwargs": {"enable_thinking": False}})
        self.assertEqual(b.generation_options("medium", 1200), {"chat_template_kwargs": {"enable_thinking": False}})
        self.assertEqual(b.generation_options("high", 1200), {"chat_template_kwargs": {"enable_thinking": True}})


if __name__ == "__main__":
    unittest.main()
