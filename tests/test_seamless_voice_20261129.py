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


class GreetingBackIsAnAnswer(unittest.TestCase):
    """'Good morning.' answered with 'Good morning.' was wiped as a prompt echo and Live Voice failed."""
    def test_reply_equal_to_the_transcript_survives(self):
        from validators import finalize_response_text as f
        for said in ["Good morning.", "Hello there.", "Thank you."]:
            self.assertEqual(f(said, {}, said), said)
        self.assertEqual(f("Good night! Sleep well. Good night.", {}, "Good night."), "Good night! Sleep well.")


class CallSurvivesOneBadTurn(unittest.TestCase):
    def _session(self):
        from live_voice import LiveVoiceSession
        s = LiveVoiceSession(lambda _: None)
        s.start("chat-1"); return s

    def test_failed_turn_reopens_the_microphone(self):
        s = self._session()
        s.turn_failed("x"); self.assertEqual(s.state, "recovering"); self.assertFalse(s.error)
        s.turn_failed("x"); self.assertEqual(s.state, "recovering")
        s.turn_failed("x"); self.assertEqual(s.state, "error")

    def test_set_busy_uses_turn_failed(self):
        self.assertIn("live.turn_failed('The local response did not finish.", (ROOT / "app.py").read_text(encoding="utf-8"))


class WordsFollowTheVoice(unittest.TestCase):
    def test_live_reply_is_paced_by_the_spoken_position(self):
        self.assertIn("function useSpokenPosition(playback, active)", MAIN)
        self.assertIn("spokenPrefix(responseText, spokenPosition, speechPlayback.length)", MAIN)


class WordsFollowTheFinishedReply(unittest.TestCase):
    def test_speech_owner_matches_the_streaming_request_id(self):
        # A finished reply is re-keyed chat:row; speech still reports the streaming id (kept as requestId).
        self.assertIn("[message?.id, message?.requestId].some(", MAIN)
        self.assertIn("speechOwnedBy(lastSpeechPlayback, sourceMessage)", MAIN)


class RevealNeverJumpsBack(unittest.TestCase):
    """Live test 2026-11-29: a short reply showed whole then snapped back; streamed speech made long replies flicker."""
    def test_reply_waits_for_its_voice(self):
        self.assertIn("const voicePending = new Map();", MAIN)
        self.assertIn("awaitingVoice || (voiceMode && assistant && message.streaming) ? \"\" : responseText", MAIN)

    def test_loading_speech_shows_nothing_yet(self):
        self.assertIn("speechPlayback.length > 0 ? spokenPrefix(responseText, spokenPosition, speechPlayback.length) : ([\"speaking\", \"paused\"].includes(speechPlayback.state) ? responseText : \"\")", MAIN)

    def test_reveal_uses_absolute_spoken_characters(self):
        logic = (ROOT / "frontend-source" / "src" / "uiLogic.js").read_text(encoding="utf-8")
        self.assertIn("let cut = Math.min(value.length, Math.round(spokenChars));", logic)
        self.assertNotIn("value.length * fraction", logic)


class SpeechWithoutGaps(unittest.TestCase):
    VOICE = (ROOT / "voice_runtime.py").read_text(encoding="utf-8")

    def test_worker_runs_two_sessions(self):
        self.assertIn("POOL_SIZE = 2", self.VOICE)
        self.assertIn("executor.submit(synthesize, request)", self.VOICE)
        self.assertIn("with phoneme_lock:", self.VOICE)

    def test_controller_plays_in_order(self):
        self.assertIn("int(self.inflight) >= (1 if self.preview else 2)", self.VOICE)
        self.assertIn("self.ready.sort(key=lambda c: c.get('index', 0))", self.VOICE)
        self.assertIn("self.ready[0].get('index', 0) != getattr(self, 'next_play', 0)", self.VOICE)


class DroppedTurnSaysWhy(unittest.TestCase):
    """Live test 2026-11-29: with a browser playing sound, every turn was ignored and the bar just said Listening."""
    def test_media_gate_sets_a_notice_the_bar_shows(self):
        app = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("record['ignoredWhileMedia']=True;self._save_voice_profile(turn);live.notice='media';live.retry()", app)
        self.assertIn("session.notice==='media'?'Sound is playing · start with \"Hey Studio\"'", SESSION)

    def test_snapshot_carries_the_notice(self):
        from live_voice import LiveVoiceSession
        s = LiveVoiceSession(lambda _: None); s.start("chat-1")
        self.assertEqual(s.snapshot()["notice"], "")
        s.notice = "media"; s.retry(); self.assertEqual(s.snapshot()["notice"], "media")


class SnappierModels(unittest.TestCase):
    def test_gpu_batch_is_512(self):
        self.assertIn('"ubatch": 512 if gpu_layers != 0 else', RUNTIME)
        self.assertIn('ubatch = 512 if projector else', RUNTIME)

    def test_typed_model_reloads_after_live_voice(self):
        app = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("def _warm_chat_model(self,after_voice=False):", app)
        self.assertIn("DesktopBridge._warm_chat_model(self,after_voice=True)", app)


if __name__ == "__main__":
    unittest.main()
