"""Faults of the app, not of the model, found by the varied intelligence test (2026-12-19). Other wording than the test's."""
import unittest

from evidence_state import asks_total
from intelligence import response_plan, testable_code_change as code_change, testable_code_request as code_request
from logic_engine import solve_structured_planning

CODE = "Here it is.\n\n```python\ndef initials(name):\n    return ''.join(p[0] for p in name.split())\n```"


class VariedFaultTests(unittest.TestCase):
    def test_durations_alone_are_no_plan(self):
        self.assertIsNone(solve_structured_planning("The guests come at 19:00. Cooking takes 50 minutes, cleaning 30 minutes and dressing 20 minutes, one after another. When do I have to start before that?"))
        self.assertIsNotNone(solve_structured_planning("Painting takes 3 hours and sanding takes 2 hours. Both start in parallel. When is everything finished?"))
        self.assertIn("5 hours", str(solve_structured_planning("Task A takes 2 hours. Task B takes 3 hours and starts after A.")))

    def test_the_words_of_a_given_text_are_not_the_request(self):
        for text in ('Make this sound more polite: "Your printer is not working because you never read the manual."',
                     "Rewrite this in a formal tone: the login fails every morning and nobody does anything about it"):
            self.assertEqual(response_plan(text)["kind"], "rewriting", text)
        for text in ('My PC shows "Windows could not start, error 0xc000000f". How do I fix it?', "My printer is not working, what can I do?"):
            self.assertNotEqual(response_plan(text)["kind"], "rewriting", text)
        self.assertNotEqual(response_plan('Turn this function into a generator: "def f(a): return [x for x in a]"', {"category": "coding"})["kind"], "rewriting")

    def test_corrected_code_is_tested_like_new_code(self):
        self.assertTrue(code_request("Here is my function:\n\ndef total(a):\n    return a[0]\n\nIt ignores the rest. Give me the corrected function."))
        self.assertTrue(code_request("def total(a):\n    return a[0]\n\nShow the fixed function."))
        self.assertFalse(code_request("What does this do?\n\ndef total(a):\n    return a[0]"))

    def test_a_change_to_tested_code_is_tested(self):
        before = [{"role": "user", "content": "Write a Python function initials(name) that returns the first letters."}, {"role": "assistant", "content": CODE}]
        self.assertTrue(code_change("Now make it skip words in lower case.", before))
        self.assertFalse(code_change("Why does it use join?", before))
        self.assertFalse(code_change("Now make it skip words in lower case.", before + [{"role": "assistant", "content": "Paris is the capital."}]))
        self.assertFalse(code_change("Now add a tkinter window for it.", before))

    def test_a_total_is_recognised(self):
        for text in ("How many visitors came in the entire month?", "What did the trip cost in total?", "How much rain fell altogether? Give the sum of all days."):
            self.assertTrue(asks_total(text), text)
        self.assertFalse(asks_total("Who was on duty on Tuesday?"))


if __name__ == "__main__":
    unittest.main()
