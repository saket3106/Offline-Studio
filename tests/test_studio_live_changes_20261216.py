"""Studio Live phase 4: "no, Firefox instead", "and also ...", a correction inside an app. No real action on the PC."""
import threading
import time
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

import pc_control as pc
from live_controller import change_command, same_command
from test_desktop_control_20261216 import FakeWindow, Runs, agent_for, finish
import test_studio_live_voice_20261216 as voice

step = lambda tool, **args: {"tool": tool, "args": args}
CHROME, JAZZ, LOUD = step("open_app", name="Chrome"), step("play_music", query="jazz"), step("volume", level="50")
# (what runs, what is said, what is done then; "" = nothing changes)
CHANGES = [
    (CHROME, "No, open Firefox instead.", "open Firefox"), (CHROME, "Open Firefox instead", "open Firefox"), (CHROME, "Firefox instead.", "open Firefox"),
    (CHROME, "No, I meant Firefox.", "open Firefox"), (CHROME, "Not Chrome, Firefox", "open Firefox"), (CHROME, "not Chrome but Firefox", "open Firefox"),
    (CHROME, "Sorry, I said Firefox", "open Firefox"), (CHROME, "Wait, open Firefox", "open Firefox"), (CHROME, "Actually, open Firefox.", "open Firefox"),
    (CHROME, "No, YouTube.", "open YouTube"), (CHROME, "no no, close Notepad instead", "close Notepad"), (CHROME, "नहीं, YouTube", "open YouTube"),
    (JAZZ, "No, play Arijit Singh instead", "play Arijit Singh"), (JAZZ, "change it to some rock", "play some rock"), (JAZZ, "I meant Karan Aujla", "play Karan Aujla"),
    (LOUD, "make it 30", "set volume to 30"), (LOUD, "No, 30 percent", "set volume to 30 percent"), (LOUD, "make that forty instead", "set volume to forty"),
    (step("open_folder", name="Downloads"), "no, the Documents folder instead", "open the Documents folder"), (step("open_settings", page="display"), "sound instead", "open sound settings"),
    (step("close_app", name="Notepad"), "No, I meant Paint", "close Paint"), (step("timer", minutes="5"), "make it 10 minutes", "set a timer for 10 minutes"),
    (CHROME, "And also open Notepad", "+open Notepad"), (CHROME, "then open Notepad", "+open Notepad"), (CHROME, "After that, set the volume to 30", "+set the volume to 30"),
    (CHROME, "open Notepad too", "+open Notepad"), (CHROME, "and then take a screenshot", "+take a screenshot"), (CHROME, "YouTube as well", "+open YouTube"),
    (CHROME, "No thanks.", ""), (CHROME, "No, that's fine", ""), (CHROME, "Actually, what is the capital of Japan?", ""), (CHROME, "and why is the sky blue", ""),
    (CHROME, "No, I don't think so", ""), (JAZZ, "Who is singing?", ""), (CHROME, "also tell me a joke", ""), (LOUD, "no, the weather is bad", ""), (CHROME, "No problem", ""),
]


class Sentences(unittest.TestCase):
    def outcome(self, running, said, status="running"):
        import live_tasks
        cancelled = []
        run = {"id": "r1", "status": status, "voiceSession": "s", "actedAt": time.monotonic(), "steps": [{**running, "status": status}]}
        agent = NS(runs={"r1": run}, desktop_steps=lambda t, hint=True: None, in_front_request=lambda t: False, correct=lambda *a: {"ok": False},
                   _is_an_app=lambda name: name in ("firefox", "notepad", "paint", "chrome"), cancel=lambda i: cancelled.append(i) or {"ok": True})
        backend = NS(frontend_bridge=NS(assistant_agent=agent))
        new = live_tasks.change(NS(_live_metric=lambda *a: None), backend, NS(chat_at=0), "s", said)
        return new, cancelled

    def test_scripted_changes(self):
        self.assertGreaterEqual(len(CHANGES), 30)
        for running, said, expected in CHANGES:
            with self.subTest(said):
                new, cancelled = self.outcome(running, said)
                self.assertEqual((new or "").casefold(), expected.lstrip("+").casefold())
                self.assertEqual(cancelled, [] if expected.startswith("+") or not expected else ["r1"])
                if expected: self.assertTrue(pc.quick_command(new) or pc.action_candidate(new), "nothing would carry this out")

    def test_the_last_command_can_still_be_changed_when_it_is_already_done(self):
        self.assertEqual(self.outcome(CHROME, "No, Firefox instead", "done"), ("open Firefox", []))
        with patch("live_tasks.CHANGE_WINDOW_S", 0): self.assertEqual(self.outcome(CHROME, "No, Firefox instead", "done"), (None, []))

    def test_without_a_task_nothing_is_read_into_a_sentence(self):
        import live_tasks
        backend = NS(frontend_bridge=NS(assistant_agent=NS(runs={})))
        self.assertIsNone(live_tasks.change(None, backend, NS(chat_at=0), "s", "No, Vienna instead"))

    def test_shapes(self):
        self.assertIsNone(change_command("open Chrome")); self.assertIsNone(change_command("what instead?")); self.assertIsNone(same_command(None, "x")); self.assertIsNone(same_command(LOUD, "blue"))


class InAnApp(unittest.TestCase):
    """A goal that is being worked on takes the correction along."""
    def start(self, answers):
        self.w = Runs.window(None); self.agent = agent_for(self.w, planner=lambda t: {"steps": [{"tool": "use_app", "args": {"goal": t}}], "reply": ""})
        self.goals, self.gate, self.asked = [], threading.Event(), threading.Event()
        def choose(goal, shot, choices, log):
            self.goals.append(goal); self.asked.set()
            if len(self.goals) == 1: self.gate.wait(3)
            return answers(goal, choices)
        self.agent.app_chooser = choose
        self.run = self.agent.start("tidy this up for me", "assistant"); self.assertTrue(self.asked.wait(3))

    @staticmethod
    def click(name): return lambda choices: {"action": "click", "number": next(c.index for c in choices if c.name == name)}

    def test_corrected_while_the_model_is_choosing(self):
        done = []
        def answers(goal, choices):
            if "Dark mode" in goal:
                if done: return {"action": "done"}
                done.append(1); return self.click("Dark mode")(choices)
            return self.click("Save")(choices)
        self.start(answers); self.assertTrue(self.agent.correct(self.run["id"], "no, Dark mode")["ok"]); self.gate.set(); finish(self.agent, self.run)
        self.assertEqual((self.run["status"], self.w.pressed, self.w.values.get("Dark mode"), self.run["reply"]), ("done", [], 1, "Done."))

    def test_corrected_at_the_question(self):
        done = []
        def answers(goal, choices):
            if "Save" not in goal: return self.click("Delete")(choices)
            if done: return {"action": "done"}
            done.append(1); return self.click("Save")(choices)
        self.start(answers); self.gate.set(); finish(self.agent, self.run); self.assertEqual(self.run["status"], "awaiting")
        self.assertTrue(self.agent.correct(self.run["id"], "no, press Save")["ok"]); time.sleep(.05); ends = time.monotonic() + 4
        while self.run["status"] != "done" and time.monotonic() < ends: time.sleep(.01)
        self.assertEqual((self.run["status"], self.w.pressed), ("done", ["Save"]))

    def test_a_plain_no_ends_the_goal(self):
        self.start(lambda goal, choices: self.click("Delete")(choices)); self.gate.set(); finish(self.agent, self.run)
        index = next(i for i, s in enumerate(self.run["steps"]) if s["status"] == "awaiting"); self.agent.decide(self.run["id"], index, False); time.sleep(.05); finish(self.agent, self.run)
        self.assertEqual((self.w.pressed, len(self.goals)), ([], 1)); self.assertIn("said no", self.run["reply"])
        self.assertFalse(self.agent.correct(self.run["id"], "x")["ok"])


class ByVoice(voice.ListeningWhileWorking.__mro__[1]):
    def test_replace_stops_the_rest_and_does_the_new_thing(self):
        run = self.start_task('spotify', 'chrome'); t = time.perf_counter(); self.say('No, open Notepad instead.'); self.wait(lambda: run['status'] == 'cancelled')
        self.gates['spotify'].set(); self.wait(lambda: 'notepad' in self.started); self.idle(.4)
        self.assertEqual(self.started, ['spotify', 'notepad']); self.assertEqual(len([s for s in self.said if 'spotify' in s.casefold()]), 0)

    def test_add_waits_for_the_running_task(self):
        run = self.start_task('spotify', 'chrome'); self.say('And also open Notepad.'); self.idle(.4); self.assertEqual(self.started, ['spotify']); self.assertEqual(run['status'], 'running')
        self.gates['spotify'].set(); self.gates['chrome'].set(); self.wait(lambda: 'notepad' in self.started); self.assertEqual(self.started, ['spotify', 'chrome', 'notepad'])

    def test_a_question_in_between_stays_a_question(self):
        run = self.start_task('spotify'); self.say('Actually, what is the capital of Japan?'); self.wait(lambda: self.chats); self.assertEqual(run['status'], 'running')

    def test_a_chat_in_between_ends_the_time_to_correct(self):
        self.say('Open Spotify.'); self.wait(lambda: self.said); self.say('What is the capital of Australia?'); self.wait(lambda: self.chats)
        self.backend.live_voice_session.retry() if not self.live.capture_requested else None
        self.say('No, I meant Austria.'); self.wait(lambda: len(self.chats) == 2); self.assertEqual(self.started, ['spotify'])


if __name__ == "__main__":
    unittest.main()
