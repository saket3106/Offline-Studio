"""Review fix BUG-004: spoken confirmations and voice cards across Live Voice sessions."""
import tempfile
import time
import unittest
from pathlib import Path

import assistant_host
from assistant_host import AssistantHost, spoken_answer


class _Index:
    def apps(self):
        return []

    def resolve(self, query, limit=5):
        return [{"name": "Notepad", "path": "notepad.exe", "score": 1.0}]


class SpokenAnswerTests(unittest.TestCase):
    def test_refusals_and_edits_never_confirm(self):
        for text in ["Okay, cancel it", "Okay, don't send it", "Okay, don’t send it", "Yes, wait, change the recipient",
                     "yes but not now", "Sure, actually hold on", "yeah no", "Okay stop"]:
            self.assertNotEqual(spoken_answer(text), "confirm", text)

    def test_cancels(self):
        for text in ["No", "no thanks", "Cancel.", "Okay, cancel it", "never mind", "don't"]:
            self.assertEqual(spoken_answer(text), "cancel", text)

    def test_plain_confirms(self):
        for text in ["Yes", "Okay.", "yes please", "Yeah, send it.", "go ahead", "Sure, do it now", "ok thanks", "haan"]:
            self.assertEqual(spoken_answer(text), "confirm", text)

    def test_other_speech_is_not_an_answer(self):
        for text in ["", "what time is it", "open notepad", "okay what is the weather"]:
            self.assertIsNone(spoken_answer(text), text)


class VoiceCardSessionTests(unittest.TestCase):
    def make(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        host = AssistantHost(Path(tmp.name), lambda: {"assistant_enabled": True}, lambda payload: None, app_index=_Index())
        if host.reminders:
            self.addCleanup(host.reminders.stop) if hasattr(host.reminders, "stop") else None
        return host

    def _card(self, host, session):
        card = {"id": "c-" + session, "kind": "launch", "source": "voice", "status": "awaiting", "voiceSession": session,
                "createdAt": time.time(), "app": {"name": "Notepad"}}
        host.cards[card["id"]] = card
        return card

    def test_card_from_another_session_is_not_pending(self):
        host = self.make()
        self._card(host, "old")
        self.assertIsNone(host.pending_voice_card("new"))
        self.assertEqual(host.pending_voice_card("old")["id"], "c-old")

    def test_stale_card_expires(self):
        host = self.make()
        card = self._card(host, "s1")
        card["createdAt"] = time.time() - assistant_host.VOICE_CARD_TTL - 5
        self.assertIsNone(host.pending_voice_card("s1"))

    def test_ending_live_voice_cancels_its_cards(self):
        host = self.make()
        self._card(host, "s1")
        other = self._card(host, "s2")
        self.assertEqual(host.cancel_voice_cards("s1"), 1)
        self.assertEqual(host.card("c-s1")["status"], "cancelled")
        self.assertEqual(host.card(other["id"])["status"], "awaiting")


if __name__ == "__main__":
    unittest.main()
