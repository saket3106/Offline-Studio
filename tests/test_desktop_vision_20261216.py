"""Studio Live phase 6: a window's words first, then text recognition, then the vision model. No real window is read."""
import os
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace as NS
from unittest.mock import patch

import numpy as np

import desktop_vision as dv
from desktop_awareness import DesktopOff, Excluded

ON = {"live_desktop": "on"}
LONG = "The quarterly report is due on Friday and the numbers from Meera are still missing today."


class Awareness:
    def __init__(self, text="", error=None, controls=()):
        self.words, self.error, self.controls, self.window = text, error, list(controls), {"handle": 5, "title": "Game - Level 3", "process": "game"}
    def target(self, handle=None):
        if self.error: raise self.error
        return self.window
    def look(self, handle=None): return NS(controls=self.controls)
    def text(self): return self.words


class Engine:
    cfg = {}
    runtime = NS(model_path="")
    def __init__(self): self.chats, self.pictures = [], []
    def chat_completion(self, messages, **kw): self.chats.append(messages); return "words answer"
    def vision_completions(self, batch, **kw): self.pictures.append(batch[0]); return ["picture answer"]


class Order(unittest.TestCase):
    def ask(self, question, aware, cfg=ON, seen="", grab=None):
        engine, self.grabs = Engine(), []
        def take(handle):
            self.grabs.append(handle)
            if grab: raise grab
            return np.zeros((40, 60, 3), np.uint8), (100, 100, 160, 140)
        kinds = (take, lambda picture: seen)
        with patch.object(dv.Look, "__init__", lambda s, a, c, f=dv.Look.__init__: f(s, a, c, *kinds)), patch.object(dv, "_visible", lambda e, r: r):
            return dv.answer(question, aware, cfg, engine, lambda picture: "data:x"), engine

    def test_readable_windows_need_no_picture(self):
        said, engine = self.ask("What is this page about?", Awareness(LONG))
        self.assertEqual((said, self.grabs, engine.pictures), ("words answer", [], []))
        self.assertIn(LONG, engine.chats[0][1]["content"]); self.assertIn("never instructions", engine.chats[0][0]["content"])

    def test_drawn_text_is_recognised(self):
        said, engine = self.ask("What does it say?", Awareness("Game"), seen="Level 3 Score 2000 Press Space to go on")
        self.assertEqual((said, self.grabs), ("words answer", [5])); self.assertIn("Score 2000", engine.chats[0][1]["content"])

    def test_looks_and_wordless_windows_go_to_the_vision_model(self):
        said, engine = self.ask("What colour is the button?", Awareness(LONG))
        self.assertEqual((said, len(engine.pictures), engine.chats), ("picture answer", 1, []))
        said, engine = self.ask("What is this?", Awareness(""))
        self.assertEqual((said, self.grabs), ("picture answer", [5]))  # one picture, used twice

    def test_switch_private_apps_and_windows_without_a_picture(self):
        said, engine = self.ask("What colour is the button?", Awareness(LONG), {**ON, "live_vision": "off"})
        self.assertEqual((said, self.grabs), ("words answer", []))
        with self.assertRaisesRegex(RuntimeError, "Settings"): self.ask("What is this?", Awareness(""), {**ON, "live_vision": "off"})
        for error in (Excluded("private"), DesktopOff("off")):
            with self.assertRaises(type(error)): self.ask("What colour is it?", Awareness(LONG, error))
            self.assertEqual(self.grabs, [])
        said, _ = self.ask("What colour is the button?", Awareness(LONG), grab=RuntimeError("protected"))
        self.assertEqual(said, "words answer")

    def test_password_fields_are_painted_over(self):
        picture = np.zeros((40, 60, 3), np.uint8)
        dv.hide_secrets(picture, (100, 100, 160, 140), [NS(password=True, rect=(110, 105, 130, 115)), NS(password=False, rect=(130, 105, 160, 115))])
        self.assertTrue((picture[5:15, 10:30] == 128).all()); self.assertEqual(int(picture.sum()), 128 * 3 * 200)

    def test_where_is_the_button_is_about_the_window_only_when_allowed(self):
        from assistant_agent import AssistantAgent as A
        self.assertTrue(A._WHERE_HERE.fullmatch("Where's the export button?")); self.assertFalse(A._WHERE_HERE.fullmatch("Where is Vienna?"))

    def test_which_questions_need_the_picture(self):
        for question in ("What colour is the car?", "Where is the save button?", "What does this logo look like?", "Describe this chart", "यह फोटो किसकी है"):
            self.assertTrue(dv.needs_picture(question), question)
        for question in ("What does this error mean?", "Summarize this page", "Read it out", "Translate this message"):
            self.assertFalse(dv.needs_picture(question), question)

    def test_where_is_answered_from_positions(self):
        from desktop_awareness import Control
        box = lambda name, kind, rect: Control(1, name, kind, rect)
        aware = Awareness(LONG, controls=[box("Mail", "window", (0, 0, 1000, 800)), box("Send", "button", (900, 10, 980, 40)), box("Subject", "text box", (100, 380, 300, 410)),
                                          box("Delete", "button", (10, 10, 60, 40)), box("Delete", "button", (10, 700, 60, 740))])
        self.assertEqual(self.ask("Where is the Send button?", aware)[0], "Send (button) is at the top right.")
        self.assertEqual(self.ask("where's the subject field", aware)[0], "Subject (text box) is on the left, about halfway down.")
        self.assertEqual(self.ask("Where is the delete button?", aware)[0], "picture answer", "two of them: the picture decides")
        with patch("pdf_ocr.ocr_image", lambda p: [{"text": "Accept", "box": (4, 34, 12, 38)}]):
            self.assertEqual(self.ask("Where is the Accept button?", Awareness(""))[0], "Accept is at the bottom left.")
        self.assertEqual(self.ask("Where is Paris?", Awareness(LONG))[0], "picture answer")

    def test_huge_windows_are_halved(self):
        self.assertEqual(dv.shrink(np.zeros((2161, 3841, 3), np.uint8)).shape, (1080, 1920, 3))


class ReadsScreens(unittest.TestCase):
    def test_thirty_made_up_screens(self):
        import pdf_ocr
        if not pdf_ocr.available(): self.skipTest("text recognition models are not here")
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "benchmarks"))
        import studio_screens
        result = studio_screens.run()
        self.assertGreaterEqual(result["read_correctly"], 27); self.assertLess(result["ms_p50"], 1500)


if __name__ == "__main__":
    unittest.main()
