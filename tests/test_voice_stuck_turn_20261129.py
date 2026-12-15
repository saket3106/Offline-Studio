"""Live Voice never sits on "Waiting for the previous microphone turn", and "Hey Studio" recovers an
errored session (owner report, 2026-11-29). The logic lives in main.jsx; these pin the source contract."""
from tests.page_source import page_source
import re
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "frontend-source" / "src"
MAIN = page_source()
WAKE = (SRC / "wakeWord.js").read_text(encoding="utf-8")


class VoiceStuckTurnTests(unittest.TestCase):
    def test_waits_for_the_previous_sentence_then_recovers_instead_of_failing(self):
        self.assertNotIn("ack.retryable && attempt<10", MAIN, "the 0.6 s give-up is gone")
        self.assertEqual(int(re.search(r"LIVE_START_WAIT_MS = (\d+)", WAKE)[1]), 15000)
        block = MAIN[MAIN.index("const waitUntil=performance.now()+LIVE_START_WAIT_MS"):][:900]
        self.assertIn('liveVoiceControl?.(live.sessionId,"retry"', block)
        self.assertLess(block.index('"retry"'), block.index("return;"))

    def test_wake_word_listens_while_voice_shows_an_error(self):
        self.assertIn('wakeEnabled && (!voiceMode || liveSession.state === "error")', MAIN)
        start = MAIN[MAIN.index("const startWakeSession = async"):][:1200]
        self.assertIn('liveSessionRef.current.state === "error"', start)
        self.assertIn('settingsRequest(bridge, "setLiveVoiceMode", false)', start)

    def test_an_errored_wake_session_ends_by_itself(self):
        self.assertEqual(int(re.search(r"WAKE_ERROR_END_MS = (\d+)", WAKE)[1]), 3000)
        self.assertIn('if (live.active && live.wake && live.state === "error") liveControl("exit");', MAIN)


if __name__ == "__main__":
    unittest.main()
