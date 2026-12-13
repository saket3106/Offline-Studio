"""Number-only arithmetic is answered by the calculator; a looping reply is caught (installed app 2026-12-14).

"What is 17 + 25? Reply with the number only." went to the model with the calculator tool, and the model wrote
"42 … Let me correct this … I need to stop … 42 …" until its 450-token cap (12 s instead of an instant "42")."""
import unittest
from pathlib import Path

import integrated_runtime as ir
import validators
from intelligence import resolve_deterministic_task

ROOT = Path(__file__).resolve().parents[1]


def calc(text):
    return (resolve_deterministic_task({"text": text, "route_target": "CALCULATOR"}) or {}).get("answer")


class NumberOnlyArithmetic(unittest.TestCase):
    def test_number_only_requests_get_the_bare_value(self):
        self.assertEqual(calc("What is 17 + 25? Reply with the number only."), "42")
        self.assertEqual(calc("What is 17 + 25? Answer with just the number."), "42")
        self.assertEqual(calc("17*3? Give only the result."), "51")
        self.assertEqual(calc("What is 2/3? number only"), "0.666667")

    def test_other_forms_still_go_to_the_model(self):
        self.assertIsNone(calc("What is 17 + 25? Finish with one line in the form 'Answer: <number>'"))
        self.assertIsNone(calc("What is 17 + 25? Reply with the number only, then end with DONE."))

    def test_plain_questions_keep_the_worked_line(self):
        self.assertEqual(calc("What is 17 + 25?"), "Calculation: 17 + 25 = 42")
        self.assertEqual(calc("What is 15% of 240?"), "Calculation: 15.0% of 240 = 36")


LOOP = ("42. The calculator tool computed 17 + 25 = 42. The result is 42.\nLet me correct this.\n\n42\n"
        "Actually, I should not include the note. Let me provide just the number.\n\n42\n\n"
        "The user asked for the number only, so I should provide just \"42\".\n\n42\n\n"
        "I need to stop overthinking and just provide the answer.\n\n42\n\nThe correct response is simply:\n\n42\n\n"
        "I realize I've been repeating myself. The final answer is:\n\n42\n\n")


class LoopingReplies(unittest.TestCase):
    def test_the_second_guessing_loop_is_caught(self):
        self.assertTrue(validators.self_correction_loop(LOOP))
        self.assertFalse(validators.self_correction_loop("She said let me correct the paper. It was fine."))

    def test_an_exact_repeat_is_cut_to_one_copy(self):
        short = "I am sorry, I cannot help with that request right now, please try again. "
        text = "Here is my answer. " + short * 4
        self.assertGreater(ir.repeating_tail_cut(text), 0)
        self.assertEqual(text[:ir.repeating_tail_cut(text)], "Here is my answer. " + short)
        long = ("The plan has three steps: gather the receipts, sort them by month, and enter each total into the "
                "sheet before Friday so that the monthly report can be sent on time. ")
        self.assertGreaterEqual(len(long), 150)
        text = "Sure. " + long * 2
        self.assertEqual(text[:ir.repeating_tail_cut(text)], "Sure. " + long)

    def test_normal_text_code_and_tables_are_left_alone(self):
        for text in ("The quick brown fox jumps over the lazy dog near the river bank today. " * 2,
                     "```python\n" + "print('hello world from the loop body here ok')\n" * 5,
                     "| a | b | c | d |\n" * 40,
                     "Chorus: we will sing all night long under the stars tonight my friend\n" * 2,
                     "".join(f"Paragraph {i} talks about a different subject with distinct words. " for i in range(300))):
            self.assertEqual(ir.repeating_tail_cut(text), -1, text[:40])

    def test_the_stream_loop_and_the_app_use_it(self):
        runtime = (ROOT / "integrated_runtime.py").read_text(encoding="utf-8")
        body = runtime[runtime.index("def _complete_once("):runtime.index("def complete_vision(")]
        self.assertIn("repeating_tail_cut(joined)", body)
        self.assertIn('"finish_reason": "repetition"', body)
        app = (ROOT / "app.py").read_text(encoding="utf-8")
        self.assertIn("runtime_diag.get('finish_reason')=='repetition'", app)


if __name__ == "__main__":
    unittest.main()
