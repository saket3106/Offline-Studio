"""Regressions from the owner's two screen recordings on 2026-11-29 (Chat Live Voice and the Assistant call)."""
import os, re, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))

from live_voice import merge_continuation, wake_search, wake_match
from voice_runtime import sanitize_spoken_text
from assistant_agent import AssistantAgent
import test_assistant_agent as _taa

APP = (ROOT / "app.py").read_text(encoding="utf-8")


class RestartedContinuation(unittest.TestCase):
    """The capabilities answer hit the length limit; Gemma restarted it and both copies were spoken."""
    DRAFT = ("Offline Studio is a private AI app that runs on this PC. It covers chat, writing and code, and web research "
             "for current facts,")

    def test_restart_keeps_only_the_new_tail(self):
        cont = self.DRAFT.rstrip(',') + ". Then it handles documents, images and voice."
        merged = merge_continuation(self.DRAFT, cont)
        self.assertEqual(merged.count("private AI app"), 1)
        self.assertTrue(merged.endswith("documents, images and voice."))
        self.assertNotIn(",.", merged)

    def test_plain_continuation_still_appends(self):
        merged = merge_continuation(self.DRAFT, " documents, images and voice.")
        self.assertTrue(merged.startswith(self.DRAFT.rstrip()))
        self.assertIn("documents, images and voice.", merged)

    def test_different_rewrite_is_not_spoken_twice(self):
        merged = merge_continuation(self.DRAFT, "Sure! Here is a list of everything I can do for you today in detail.")
        self.assertEqual(merged.count("private AI app"), 1)


class SpokenHeaders(unittest.TestCase):
    def test_inline_markdown_header_is_not_read_aloud(self):
        spoken = sanitize_spoken_text("It works by voice. ### Chat and writing come next.")
        self.assertNotIn("#", spoken)
        self.assertIn("voice. Chat", spoken)

    def test_language_names_keep_their_sharp(self):
        spoken = sanitize_spoken_text("I can write C# and F# code.")
        self.assertIn("C#", spoken); self.assertIn("F#", spoken)


class CapabilityAnswerInVoice(unittest.TestCase):
    def test_voice_mode_uses_the_spoken_capability_prompt(self):
        from tool_registry import CAPABILITY_SPOKEN
        self.assertIn("no Markdown", CAPABILITY_SPOKEN)
        self.assertIn("CAPABILITY_SPOKEN if getattr(self,'voice_mode_active',False) else CAPABILITY_ANSWER", APP)


class AssistantCallWaitsForTheAnswer(unittest.TestCase):
    """The planner took 6-8 s; the call gave up after 4 s and the answer was never spoken."""
    def test_follow_waits_while_planning(self):
        self.assertIn("60000 if status=='planning'", APP)
        self.assertNotRegex(APP, r"status in \{'planning','running'\} and waited<4000")


class StaleRecording(unittest.TestCase):
    def test_new_live_turn_drops_a_stale_recording_instead_of_waiting(self):
        self.assertIn("def _drop_stale_recording(self):", APP)
        start = APP.index("def startLiveVoiceInput")
        self.assertIn("App._drop_stale_recording(self.backend)", APP[start:start + 6000])


class RepeatAndClipboard(unittest.TestCase):
    make = _taa.AgentRuns.make; wait = _taa.AgentRuns.wait
    def test_repeat_request_phrases(self):
        yes = ["Speak out loud just now what I asked you.", "Say that again", "repeat that please", "I didn't hear you.",
               "Read it aloud", "Speak out loud"]
        no = ["Read my clipboard", "Explain LLM vs SLM", "Say hello to my friend"]
        for text in yes: self.assertTrue(AssistantAgent.REPEAT_REQUEST.fullmatch(text), text)
        for text in no: self.assertFalse(AssistantAgent.REPEAT_REQUEST.fullmatch(text), text)

    def test_clipboard_step_dropped_unless_asked(self):
        agent = self.make(planner=lambda text: {"steps": [{"tool": "read_clipboard"}], "reply": "The clipboard has no text."})
        steps, reply, _ = agent._planned("Speak out loud just now what I asked you")
        self.assertEqual(steps, []); self.assertEqual(reply, "")
        tools = set(agent.control.tools) | set(__import__("assistant_agent").ASSISTANT_TOOLS)
        if "read_clipboard" in tools:
            steps, _, _ = agent._planned("read my clipboard")
            self.assertEqual([s["tool"] for s in steps], ["read_clipboard"])

    def test_say_that_again_repeats_the_last_voice_reply(self):
        agent = self.make(planner=lambda text: {"steps": [], "reply": "LLMs are large; SLMs are small and fast."})
        first = self.wait(agent, agent.start("Explain LLM vs SLM", "voice")["id"], ("done",))
        self.assertTrue(first["reply"])
        agent.planner = lambda text: {"steps": [{"tool": "read_clipboard"}], "reply": "clipboard"}
        again = self.wait(agent, agent.start("Say that again", "voice")["id"], ("done",))
        self.assertEqual(again["reply"], first["reply"])
        self.assertEqual(again["route"], "repeat")


class WakeMidBurst(unittest.TestCase):
    def test_phrase_after_noise_in_a_long_burst(self):
        self.assertEqual(wake_search("the fan is loud and then hey studio explain LLM"), (True, "explain LLM"))
        self.assertFalse(wake_match("the fan is loud and then hey studio explain LLM")[0])

    def test_no_false_wake(self):
        for text in ["I went to a studio apartment", "Hey Siri set a timer", "random noise words"]:
            self.assertFalse(wake_search(text)[0], text)

    def test_mid_burst_only_for_long_bursts_and_needs_a_second_listen(self):
        start = APP.index("def wake_check")
        body = APP[start:start + 4000]
        self.assertIn("long_burst=", body)
        self.assertIn("wake_search(plain)", body)


if __name__ == "__main__":
    unittest.main()
