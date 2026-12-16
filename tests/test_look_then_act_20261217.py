"""Look at the screen, then act: sentences that point at something, clicks at a place, and the model that sees while it chats."""
import json
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest import mock

import numpy as np

import desktop_awareness as da
import desktop_vision
import integrated_runtime as ir
import live_screen as ls
import pc_control as pc
from tests.test_desktop_control_20261216 import FakeWindow, agent_for, finish


class Sentences(unittest.TestCase):
    def test_only_the_screen_can_say_what_is_meant(self):
        for text in ("open what is on the screen", "Play the second one.", "click the blue one", "open this", "open this video", "play the video with the red car", "open the one next to it",
                     "click the icon at the top right", "open the one by Cooktube", "please open the last picture", "watch the first video", "click on the brown one", "play that"):
            with self.subTest(text): self.assertTrue(ls.points_at_screen(text))

    def test_everything_else_is_not(self):
        for text in ("open notepad", "play Kesariya", "play some jazz", "open youtube", "what is on my screen?", "show me a picture of a cat", "read this", "tell me about the first world war",
                     "set a timer for 5 minutes", "open downloads", "check the weather", "open notepad and type hello"):
            with self.subTest(text): self.assertFalse(ls.points_at_screen(text))

    def test_names_as_they_are_heard(self):
        make = lambda *names: [da.Control(i + 1, n, "link") for i, n in enumerate(names)]
        page = make("Subscriptions", "Dhurandhar | Official Trailer | Ranveer Singh 3 minutes", "Macaroni pasta by CookTube Official", "How to make white sauce pasta")
        one = lambda said: [c.index for c in ls.on_screen(said, page)[0]]
        self.assertEqual(one("the Dhurandar trailer"), [2]); self.assertEqual(one("subscription"), [1]); self.assertEqual(one("white sauce pasta"), [4])
        self.assertEqual(one("pasta"), [3, 4][:len(one("pasta"))]); self.assertEqual(one("notepad"), []); self.assertEqual(one("the"), [])


class Spots(unittest.TestCase):
    def test_place_in_the_picture_becomes_a_place_on_the_screen(self):
        self.assertEqual(ls.spot({"x": 500, "y": 250}, (100, 200, 1100, 1000)), (600, 400))
        for bad in ({}, {"x": -1, "y": 3}, {"x": 5, "y": 2000}, {"x": "a", "y": 1}):
            self.assertIsNone(ls.spot(bad, (0, 0, 10, 10)))

    def window(self):
        w = FakeWindow(("button", "Delete"), ("link", "Trailer"), process="chrome", title="Page")
        w.items.insert(0, da.Control(90, "Page", "window", (0, 0, 1000, 800)))
        w.clicked = []; w.click = lambda x, y, handle: w.clicked.append((x, y, handle)); w.glide = lambda *a: None
        return w

    def test_the_control_under_the_place_is_used(self):
        target = self.window().control.resolve("click_control", {"name": "that red thing", "x": "10", "y": "5"})
        self.assertEqual(target["control"].name, "Delete"); self.assertTrue(target["confirm"])

    def test_a_bare_place_is_clicked(self):
        w = self.window()
        result = w.control.click({"name": "the red car", "x": "500", "y": "300"})
        self.assertEqual(w.clicked, [(500, 300, 7)]); self.assertIn("the red car", result["message"])

    def test_words_around_a_bare_place_decide_about_the_yes(self):
        resolve = lambda near: self.window().control.resolve("click_control", {"name": "the round button", "near": near, "x": "500", "y": "300"})["confirm"]
        self.assertTrue(resolve("Pay now")); self.assertTrue(resolve("Delete everything")); self.assertFalse(resolve("Trailer 3"))

    def test_not_into_a_password(self):
        w = self.window(); w.items.append(da.Control(5, "Secret", "text box", (400, 290, 600, 320), password=True))
        with self.assertRaisesRegex(RuntimeError, "passwords"): w.control.resolve("click_control", {"name": "box", "x": "500", "y": "300"})


class Routes(unittest.TestCase):
    def setUp(self):
        self.w = FakeWindow(("link", "Kesariya - Brahmastra | Official Video"), ("link", "Deva Deva"), ("button", "Subscriptions"), process="chrome", title="Songs - Google Chrome")
        self.agent = agent_for(self.w, planner=lambda t: {"steps": [], "reply": "chat"})
        self.agent.host.index.resolve = lambda name, limit=5: [{"name": "Notepad", "score": 2.0}] if name == "notepad" else []

    def steps(self, text):
        return [(s["tool"], s["args"].get("name") or s["args"].get("goal") or "") for s in self.agent.plan(text)[0]]

    def test_what_is_on_the_screen_comes_first(self):
        self.assertEqual(self.steps("play Kesariya"), [("click_control", "Kesariya - Brahmastra | Official Video")])
        self.assertEqual(self.steps("open Deva Deva"), [("click_control", "Deva Deva")])
        for text in ("open what is on the screen", "play the blue one", "open this"):
            self.assertEqual(self.steps(text), [("use_app", text)])

    def test_what_is_not_there_goes_the_usual_way(self):
        self.assertEqual(self.steps("open notepad")[0][0], "open_app"); self.assertEqual(self.steps("play Tum Hi Ho")[0][0], "play_music")
        self.assertNotIn(self.steps("open youtube")[0][0], ("use_app", "click_control"))
        self.w.cfg["live_control"] = "off"
        self.assertEqual(self.steps("play Kesariya")[0][0], "play_music")

    def test_the_wake_words_change_nothing(self):
        steps = lambda text: [(s["tool"], s["args"]) for s in self.agent.desktop_steps(text) or []]
        self.assertEqual(steps("Hey studio, play the one with the woman in the thumbnail."), [("use_app", {"goal": "play the one with the woman in the thumbnail."})])
        self.assertEqual(steps("Hey Studio, go back."), [("press_keys", {"keys": "alt+left"})]); self.assertEqual(ls.said("studio"), "studio")
        self.w.info["process"] = "notepad"
        self.assertNotEqual(steps("go back"), [("press_keys", {"keys": "alt+left"})])

    def test_an_unknown_app_name_is_looked_for_before_it_is_guessed(self):
        steps = self.agent.look_before_guessing("open your door", pc.quick_command("open your door"))
        self.assertEqual(steps[0]["tool"], "use_app"); self.assertEqual(steps[0]["instead"][0]["tool"], "open_app")
        for same in ("open notepad", "volume up"):
            self.assertEqual(self.agent.look_before_guessing(same, pc.quick_command(same)), pc.quick_command(same))

    def test_the_usual_way_follows_when_nothing_fits(self):
        self.agent.app_chooser = lambda *a: {"action": "not_here"}
        self.agent.control.open_app = lambda name: {"ok": True, "message": f"Opened {name}."}
        run = self.agent.start("open your door", "voice", planned=(self.agent.look_before_guessing("open your door", pc.quick_command("open your door")), "", "rules"))
        finish(self.agent, self.agent.runs[run["id"]])
        run = self.agent.runs[run["id"]]
        self.assertEqual([(s["tool"], s["status"], s["message"]) for s in run["steps"]], [("open_app", "done", "Opened your door.")])

    def test_a_rule_that_finds_nothing_looks_at_the_screen(self):
        answers = iter([{"action": "click", "number": 2}, {"action": "done"}])
        self.agent.app_chooser = lambda *a: next(answers)
        self.agent.engine_getter = lambda: None
        self.w.on["Deva Deva"] = lambda: self.w.info.update(title="Deva Deva - Google Chrome")
        run = self.agent.start("click the dayva song", "voice", planned=([{"tool": "click_control", "args": {"name": "dayva song"}}], "", "rules"))
        run = finish(self.agent, self.agent.runs[run["id"]])
        self.assertEqual(self.w.pressed, ["Deva Deva"]); self.assertNotIn("error", [s["status"] for s in run["steps"]])


class Reading(unittest.TestCase):
    """What is offered to the model for a sentence about the screen."""
    def test_page_things_leave_out_the_browsers_own_buttons(self):
        c = lambda kind, name, *rect: NS(type=kind, name=name, rect=rect)
        page = c("document", "Page", 0, 100, 1000, 900)
        inside = [c("link", n, 10, 200 + i * 50, 200, 240 + i * 50) for i, n in enumerate(("One", "Two", "Three"))]
        forward = c("button", "Forward", 40, 10, 70, 40); every = [forward, *inside]
        self.assertEqual(ls.of_the_page(every, [page, *every], "play the last one"), inside)
        self.assertEqual(ls.of_the_page(every, [page, *every], "save my work"), every)
        self.assertEqual(ls.of_the_page(every, every, "play the last one"), every)  # no page found

    def test_long_link_names_are_shortened_for_speech(self):
        self.assertEqual(ls.short_title("Creamy Pasta | Easy Dinner 4 minutes, 2 seconds"), "Creamy Pasta")
        self.assertLessEqual(len(ls.short_title("word " * 40)), 60)

    def test_superlatives_mean_something_on_the_screen(self):
        for text in ("play the shortest video", "open the newest one", "open what is on the screen"):
            self.assertTrue(ls.points_at_screen(text), text)

    def test_how_many_things_were_asked(self):
        for text, count in (("open the red one", 1), ("open the red one and then like it", 2), ("play the one with salt and pepper", 1),
                            ("scroll down a little and open the first video you see", 2)):
            self.assertEqual(ls.parts(text), count, text)


class Looks(unittest.TestCase):
    """The loop with a model that sees."""
    def run_goal(self, *answers, sees=True, text="open the one with the red car"):
        w = FakeWindow(("link", "One"), ("button", "Two"), process="chrome", title="Page")
        w.cfg["live_vision"] = "on"; w.clicked = []
        w.click = lambda x, y, handle: (w.clicked.append((x, y)), w.info.update(title="Video"))
        w.glide = lambda *a: None
        asked, replies = [], iter(answers)
        def look(requests, **kw):
            asked.append((requests[0], kw)); return [json.dumps(next(replies))]
        engine = NS(sees=lambda: sees, vision_completions=look,
                    chat_completion=lambda messages, **kw: (asked.append((messages, kw)), json.dumps(next(replies)))[1])
        agent = agent_for(w, planner=lambda t: {"steps": [], "reply": ""}); agent.engine_getter = lambda: engine
        with mock.patch.object(desktop_vision, "capture", lambda handle: (np.zeros((600, 800, 3), np.uint8), (0, 0, 800, 600))), \
                mock.patch.object(desktop_vision, "read_picture", lambda part: "Red car video"):
            run = agent.start(text, "voice", planned=([{"tool": "use_app", "args": {"goal": text}}], "", "rules"))
            finish(agent, agent.runs[run["id"]])
        return w, agent.runs[run["id"]], asked

    def test_picture_list_and_goal_go_to_the_model(self):
        w, run, asked = self.run_goal({"action": "click_at", "what": "red car", "x": 500, "y": 500}, {"action": "done"},
                                      text="open the one with the red car and then like it")
        self.assertEqual(w.clicked, [(400, 300)]); self.assertEqual(run["status"], "done")
        picture, words = asked[0][0][1]["content"]
        self.assertTrue(picture["image_url"]["url"].startswith("data:image/jpeg;base64,")); self.assertIn('link "One" at x=', words["text"])
        self.assertIn("response_schema", asked[0][1])
        self.assertEqual(len(asked), 2)  # a fresh look after the click

    def test_one_thing_asked_ends_with_the_click_that_did_it(self):
        w, run, asked = self.run_goal({"action": "click_at", "what": "red car", "x": 500, "y": 500})
        self.assertEqual((w.clicked, run["status"], len(asked)), ([(400, 300)], "done", 1))

    def test_without_eyes_the_names_are_enough(self):
        w, run, asked = self.run_goal({"action": "click", "number": 2}, {"action": "done"}, sees=False, text="sort these files")
        self.assertEqual(w.pressed, ["Two"]); self.assertIsInstance(asked[0][0][1]["content"], str)
        self.assertNotIn("click_at", json.dumps(asked[0][1]["response_schema"]))


    def test_an_app_the_goal_needs_is_opened_but_no_address_from_a_page(self):
        opened = []
        with mock.patch.object(pc.PCControl, "open_website", lambda self, *a, **k: opened.append(a) or {"ok": True, "message": "Opened."}):
            _w, run, _asked = self.run_goal({"action": "open", "text": "evil.example.com"}, {"action": "done"})
            self.assertEqual(opened, []); self.assertIn("isn't from you", json.dumps(run["steps"]))


class Eyes(unittest.TestCase):
    def manager(self, **cfg):
        m = ir.EngineManager.__new__(ir.EngineManager)
        m.cfg = {"live_desktop": "on", "live_control": "on", "live_vision": "on", **cfg}
        m._chat_own_vision = lambda: (__file__, str(Path(__file__).resolve()))
        return m

    def test_when_the_picture_part_stays_loaded(self):
        here = str(Path(__file__).resolve())
        with mock.patch.object(ir, "total_cuda_memory", lambda: 8 * 1024**3):
            self.assertEqual(self.manager()._eyes_for(__file__), here)
            self.assertEqual(self.manager()._eyes_for(__file__, 0), "")
            for off in ("live_desktop", "live_control", "live_vision"):
                self.assertEqual(self.manager(**{off: "off"})._eyes_for(__file__), "", off)
            m = self.manager(); m._eyes_off = True; self.assertEqual(m._eyes_for(__file__), "")
        with mock.patch.object(ir, "total_cuda_memory", lambda: 6 * 1024**3):
            self.assertEqual(self.manager()._eyes_for(__file__), "")

    def test_a_cancelled_look_leaves_the_chat_model_running(self):
        s = ir._LocalLlamaServer.__new__(ir._LocalLlamaServer)
        release, cancel, stopped = threading.Event(), threading.Event(), []
        s.projector_path, s.audio_projector_path, s.model_path = "", "eyes.gguf", "chat.gguf"; s.process = NS(poll=lambda: None); s.port = 1; s._active_response = None
        s._is_healthy = lambda: True; s._request_lock = threading.RLock(); s.behavior = NS(model_alias="m"); s.stop = lambda: stopped.append(1)
        s._json_request = lambda *a, **k: release.wait(5) and {}
        threading.Timer(.1, cancel.set).start()
        with self.assertRaisesRegex(RuntimeError, "Cancelled"): s.complete_vision([{"role": "user", "content": "x"}], 10, cancel, eyes=True)
        release.set(); self.assertEqual(stopped, [])


if __name__ == "__main__":
    unittest.main()
