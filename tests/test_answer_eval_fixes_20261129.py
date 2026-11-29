"""Fixes for the answer-accuracy eval misses of 2026-11-29 (20261129b, 33/37).

calc-03, calc-04 and calc-09 were not calculator mistakes: the app's own pre-computed facts told the model the EMI in
whole rupees, the quarterly figure for a "compounded monthly" question, and nothing at all for a standard deviation.
follow-01 was refused because the default length note said "one to three sentences"."""
import unittest
from pathlib import Path

from intelligence import finance_facts, response_guidance_message, response_plan, statistics_facts

SRC = Path(__file__).resolve().parents[1]


class FinanceFactTests(unittest.TestCase):
    def test_emi_gives_the_exact_figure_too(self):
        text = finance_facts("What is the monthly EMI on a loan of 500000 at 9% annual interest for 60 months? Round to 2 decimals.")
        self.assertIn("₹10,379 a month (exactly ₹10,379.18)", text)
        self.assertIn("₹43,391 a month", finance_facts("EMI on a home loan of 50 lakh at 8.5% for 20 years?"))

    def test_stated_compounding_is_the_only_figure(self):
        text = finance_facts("If I invest 10000 at 7.5% per year compounded monthly, how much will I have after 10 years?")
        self.assertIn("compounded monthly as asked", text)
        self.assertIn("21,121 (exactly 21,120.65", text)
        self.assertNotIn("quarterly", text)
        self.assertIn("compounded daily", finance_facts("I invest 5000 at 6% compounded daily for 2 years"))
        self.assertIn("half-yearly", finance_facts("Deposit 1 lakh at 8% for 3 years with half-yearly compounding"))

    def test_unstated_compounding_keeps_the_three_figures(self):
        text = finance_facts("If I invest 2 lakh in an FD at 7% for 5 years how much will I get?")
        self.assertIn("compounded quarterly as Indian bank FDs are ₹2,82,956", text)
        self.assertIn("simple interest ₹2,70,000", text)


class StatisticsFactTests(unittest.TestCase):
    def test_sample_standard_deviation(self):
        text = statistics_facts("What is the sample standard deviation of 2, 4, 4, 4, 5, 5, 7, 9? Round to 3 decimals.")
        self.assertIn("8 numbers", text)  # the 3 of "3 decimals" is not data
        self.assertIn("sample standard deviation (divide by n − 1) 2.13809", text)
        self.assertNotIn("population", text)

    def test_population_and_unspecified(self):
        self.assertIn("population standard deviation 1.118034", statistics_facts("population variance of 1, 2, 3, 4"))
        both = statistics_facts("standard deviation of 10, 20, 30 and 40")
        self.assertIn("sample standard deviation (n − 1)", both)
        self.assertIn("population standard deviation (n)", both)
        self.assertIn("mean 19.75", statistics_facts("What is the average of 12, 15, 22 and 30?"))

    def test_only_written_lists(self):
        for text in ("average speed of 60 km/h for 2 hours and 80 for 3 hours", "What do you mean by that?",
                     "mean of 4 and 5", "Explain the median voter theorem"):
            with self.subTest(text=text):
                self.assertEqual(statistics_facts(text), "")

    def test_reaches_the_model_and_the_effort_choice(self):
        note = response_guidance_message({"guidance": ""}, "stdev of 2, 4, 4, 4, 5, 5, 7, 9")
        self.assertIn("Statistics computed by the app", note)
        self.assertIn("statistics_facts(text)", (SRC / "app.py").read_text(encoding="utf-8"))


class WordProblemProgramTests(unittest.TestCase):
    def test_steps_are_a_program_not_a_flat_expression(self):
        # Eval 2026-11-29 (20261129c): "3 apples, eat one, buy 4, give half away" was sent as 3 - 1 + 4 / 2 = 4 in
        # two of three runs; the right answer is 3.
        from tool_registry import CalculatorTool
        tool = CalculatorTool()
        self.assertIn("one named step per line", tool.description)
        self.assertEqual(tool.execute(expression="have = 3; have -= 1; have += 4; have -= have / 2; print(have)"), "Output:\n3.0")

    def test_ordered_steps_get_a_running_amount_note(self):
        from intelligence import word_problem_steps
        apples = "I have 3 apples. I eat one, then buy 4 more, then give half of what I have to a friend. How many apples do I have now?"
        self.assertIn("running amount after each step", word_problem_steps(apples))
        self.assertIn("running amount", response_guidance_message({"guidance": ""}, apples))
        for text in ("What is 15% of 2499?", "A tank fills at 12 litres per minute. How long for 450 litres?", "Then what?"):
            with self.subTest(text=text):
                self.assertEqual(word_problem_steps(text), "")
        source = (SRC / "app.py").read_text(encoding="utf-8")
        # The note rides along with the turn but never switches a word problem to quick, low-effort answering.
        self.assertIn("computed=' '.join(part for part in (computed,word_problem_steps(text)) if part)", source)
        self.assertNotIn("statistics_facts(text),word_problem_steps(text)", source)


class ExactFormatTests(unittest.TestCase):
    def test_stated_format_outranks_length_defaults(self):
        for text in ("Reply with only the word yes.", "Answer in one word: capital of France?",
                     "Give me only the code, nothing else", "List exactly 3 benefits of exercise as bullet points and nothing else."):
            with self.subTest(text=text):
                plan = response_plan(text)
                self.assertEqual(plan["kind"], "exact_format")
                self.assertIn("overrides any default length", plan["guidance"])
                self.assertNotIn("one to three sentences", plan["guidance"])

    def test_ordinary_questions_keep_their_plans(self):
        for text in ("what is the capital of france", "Write a poem about rain", "Just tell me the time",
                     "Explain photosynthesis in one sentence of at most 25 words."):
            with self.subTest(text=text):
                self.assertNotEqual(response_plan(text)["kind"], "exact_format")


if __name__ == "__main__":
    unittest.main()
