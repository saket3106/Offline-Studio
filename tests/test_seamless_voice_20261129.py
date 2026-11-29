"""Owner video 2026-11-29 (second pass): dictation after New chat, voice turns stuck on Searching/Preparing voice."""
import re, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import intelligence_host

MAIN = (ROOT / "frontend-source" / "src" / "main.jsx").read_text(encoding="utf-8")
SESSION = (ROOT / "frontend-source" / "src" / "VoiceSession.jsx").read_text(encoding="utf-8")
HOST = (ROOT / "intelligence_host.py").read_text(encoding="utf-8")
RUNTIME = (ROOT / "integrated_runtime.py").read_text(encoding="utf-8")


class VoiceSkipsLocalResearch(unittest.TestCase):
    def test_document_words(self):
        rx = intelligence_host._NAMES_DOCUMENTS
        for text in ["summarize my notes", "what does the uploaded PDF say", "search my files for invoices"]:
            self.assertTrue(rx.search(text), text)
        for text in ["Explain LLM vs SLM", "Hello, what are you doing today?", "tell me a joke"]:
            self.assertFalse(rx.search(text), text)

    def test_voice_turn_skips_research_unless_web_or_documents(self):
        self.assertIn("getattr(self.backend,'voice_mode_active',False)", HOST)
        self.assertIn("not _NAMES_DOCUMENTS.search(text)", HOST)
        self.assertIn("is_standalone_greeting(text)", HOST)


class DictationOwnsItsEvents(unittest.TestCase):
    def test_dictation_events_not_dropped_on_a_fresh_chat(self):
        self.assertIn("const dictationRef = useRef(false);", MAIN)
        self.assertIn("const ownDictation = dictationRef.current", MAIN)
        self.assertIn("!ownDictation && event.type?.startsWith(\"voice\")", MAIN)

    def test_capture_starts_without_waiting_for_backend_echo(self):
        i = MAIN.index("bridge.startVoiceInput();session.submitted=true")
        self.assertIn("activateVoiceCapture();", MAIN[i:i + 400])

    def test_no_whisper_loading_label(self):
        self.assertNotIn("Loading the local Whisper model", MAIN)
        self.assertIn("Starting the microphone", MAIN)


class LiveVoiceFeelsLikeACall(unittest.TestCase):
    def test_message_player_hidden_in_live_voice(self):
        self.assertRegex(MAIN, r"<Message key=\{message\.id\} message=\{message\} bridge=\{bridge\} voiceMode=\{voiceMode\}")

    def test_between_turns_reads_listening(self):
        self.assertIn("starting:session.prepared?'Listening':'Preparing voice…'", SESSION)


class EngineMessages(unittest.TestCase):
    def test_no_old_product_name(self):
        self.assertNotIn("Offline GPT's", RUNTIME)


if __name__ == "__main__":
    unittest.main()
