"""Regenerate menu: Shorter / Longer replay the latest question with a length note that is never stored."""
import json
import unittest
from unittest.mock import MagicMock

import app


class RegenerateStyleTests(unittest.TestCase):
    def _bridge(self, rows):
        bridge = MagicMock()
        bridge.backend.busy = False
        bridge.backend.current = "chat-1"
        bridge.backend.store.con.execute.return_value.fetchall.return_value = rows
        bridge._retry_last = lambda note="": app.DesktopBridge._retry_last(bridge, note)
        return bridge

    def test_shorter_and_longer_replay_with_a_note(self):
        rows = [(1, "user", "Explain tides", "", "{}"), (2, "assistant", "Long answer", "", "{}")]
        for style in ("shorter", "longer"):
            bridge = self._bridge(rows)
            result = json.loads(app.DesktopBridge.retryLastMessageStyled(bridge, style))
            self.assertTrue(result["ok"])
            args, kwargs = bridge.backend.send.call_args
            self.assertTrue(args[0].startswith("Explain tides\n\n("))
            self.assertIn(app.REGENERATE_STYLE_NOTES[style], args[0])
            self.assertEqual(kwargs["replay_response"], 2)

    def test_unknown_style_or_no_answer_does_nothing(self):
        bridge = self._bridge([(1, "user", "Hi", "", "{}")])
        self.assertFalse(json.loads(app.DesktopBridge.retryLastMessageStyled(bridge, "funnier"))["ok"])
        self.assertFalse(json.loads(app.DesktopBridge.retryLastMessageStyled(bridge, "shorter"))["ok"])
        bridge.backend.send.assert_not_called()

    def test_plain_retry_keeps_the_question_unchanged(self):
        rows = [(1, "user", "Explain tides", "", "{}"), (2, "assistant", "Answer", "", "{}")]
        bridge = self._bridge(rows)
        app.DesktopBridge.retryLastMessage(bridge)
        self.assertEqual(bridge.backend.send.call_args[0][0], "Explain tides")


if __name__ == "__main__":
    unittest.main()
