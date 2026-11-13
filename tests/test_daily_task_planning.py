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

    def test_no_dates_no_note(self):
        self.assertEqual(calendar_facts("hello there", self.TODAY), "")
        self.assertEqual(calendar_facts("31 February", self.TODAY), "")

    def test_guidance_carries_facts(self):
        text = "Write a leave application for 20 November 2026"
        note = response_guidance_message(response_plan(text, analyze_request(text), 0), text)
        self.assertIn("is a Friday", note)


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
