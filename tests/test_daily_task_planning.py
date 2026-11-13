"""Daily tasks: writing and planning get their own answer shape; weekdays are computed (2026-11-14)."""
import datetime
import unittest

from intelligence import analyze_request, calendar_facts, response_guidance_message, response_plan
from router import route_request


def kind(text):
    return response_plan(text, analyze_request(text), 0)["kind"]


class DailyKindTests(unittest.TestCase):
    def test_writing_and_planning(self):
        self.assertEqual(kind("Write an email to my landlord asking to fix the leaking tap"), "writing")
        self.assertEqual(kind("Draft a LinkedIn post about finishing my internship"), "writing")
        self.assertEqual(kind("Plan my day: gym at 7, meeting at 11, study Python for an hour"), "planning")
        self.assertEqual(kind("Write a Python function that checks palindromes"), "code")

    def test_ambiguous_asks_a_question(self):
        guidance = response_plan("Can you fix it?", analyze_request("Can you fix it?"), 0)["guidance"]
        self.assertIn("question mark", guidance)

    def test_studying_a_language_is_not_code(self):
        self.assertNotEqual(route_request("Plan my day: study Python for an hour, then groceries")["category"], "coding")
        self.assertEqual(route_request("Debug this Python script")["category"], "coding")
        self.assertNotEqual(route_request("Let's go to the market")["category"], "coding")


class CalendarFactTests(unittest.TestCase):
    TODAY = datetime.date(2026, 11, 14)

    def test_named_dates(self):
        facts = calendar_facts("Leave for 3 days starting 20 November", self.TODAY)
        self.assertIn("20 November 2026 is a Friday", facts)
        self.assertIn("1 January 2027 is a Friday", calendar_facts("Party on Jan 1st", self.TODAY))

    def test_relative_dates(self):
        facts = calendar_facts("Meet tomorrow or next monday", self.TODAY)
        self.assertIn("tomorrow is Sunday 15 November 2026", facts)
        self.assertIn("next monday is Monday 16 November 2026", facts)

    def test_day_spans(self):
        facts = calendar_facts("leave for 3 days starting 20 November", self.TODAY)
        self.assertIn("working days of leave from Friday 20 November are Friday 20 November, Monday 23 November, Tuesday 24 November", facts)
        self.assertIn("return date is Wednesday 25 November", facts)
        facts = calendar_facts("a conference for 3 days starting 20 November", self.TODAY)
        self.assertIn("include a weekend", facts)
        self.assertIn("run to Wednesday 18 November", calendar_facts("2 days starting 17 November", self.TODAY))

    def test_no_dates_no_note(self):
        self.assertEqual(calendar_facts("hello there", self.TODAY), "")
        self.assertEqual(calendar_facts("31 February", self.TODAY), "")

    def test_guidance_carries_facts(self):
        text = "Write a leave application for 20 November 2026"
        note = response_guidance_message(response_plan(text, analyze_request(text), 0), text)
        self.assertIn("is a Friday", note)


class BatteryRegressionTests(unittest.TestCase):
    """Measured on the installed 20261114f daily battery."""

    def test_sentence_counts_in_words(self):
        from router import extract_constraints
        cases = {"Summarize in two sentences: the council voted.": 2, "answer in one sentence": 1,
                 "a two-sentence summary please": 2, "explain in 3 sentences": 3, "in a few sentences": None}
        for text, expected in cases.items():
            self.assertEqual(extract_constraints(text)["sentence_count_exact"], expected, text)

    def test_summary_and_list_shapes(self):
        self.assertEqual(kind("Summarize the following article about the city council and its new bike lanes."), "summary")
        self.assertEqual(kind("Write a shopping list for a week of healthy vegetarian meals for two people."), "list")
        self.assertEqual(kind("Make me a packing list for a beach trip"), "list")

    def test_percent_facts(self):
        from intelligence import percent_facts
        self.assertIn("18% of 60,000 is 10,800; 60,000 + 10,800 = 70,800", percent_facts("What is 18% GST on 60,000 rupees and the total?"))
        self.assertIn("1,499 − 299.80 = 1,199.20", percent_facts("20% discount on Rs 1,499"))
        self.assertIn("5% of 2,50,000 is 12,500.", percent_facts("5% interest on 2,50,000 rupees"))
        self.assertIn("12.5% of 640 is 80", percent_facts("what is 12.5% of 640"))
        self.assertEqual(percent_facts("I got 90% in maths"), "")
        note = response_guidance_message(response_plan("Is a 15% tip on $80 fair?", analyze_request("Is a 15% tip on $80 fair?"), 0), "Is a 15% tip on $80 fair?")
        self.assertIn("80 + 12 = 92", note)


class EarlierTurnsDigestTests(unittest.TestCase):
    def test_dropped_turns_keep_the_opening_and_latest(self):
        from intelligence import earlier_turns_digest
        rows = [{"role": "user", "content": "My name is Asha and I am building a bakery website. Can you help?"},
                {"role": "assistant", "content": "## Sure!"}] + [{"role": "user", "content": f"Question {i} about pricing tiers?"} for i in range(40)]
        digest = earlier_turns_digest(rows)
        self.assertIn("Asha", digest)
        self.assertIn("Question 39", digest)
        self.assertNotIn("Question 1 ", digest)
        self.assertLessEqual(len(digest), 800)
        self.assertEqual(earlier_turns_digest([]), "")


if __name__ == "__main__":
    unittest.main()
