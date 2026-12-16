"""A question about the user's own life is never searched on the web on its own (real app, 2026-12-17)."""
import unittest

from intelligence_engine import needs_web, own_matter, web_judge_candidate

OWN = ["When is my dentist appointment?", "Answer very short: when is my dentist appointment?", "What time is my flight?", "When is my exam?",
       "What is my wifi password?", "When is my mother's birthday?", "When does my passport expire?", "When is my meeting with Rahul?",
       "How much is my rent?", "What's my sister's name?", "What was the date I told you?", "Where did I park my car?", "What did I say about the trip?"]
PUBLIC = ["When is the next iPhone coming out?", "What is the weather today?", "Who won the match yesterday?", "When is my NEET exam in 2027?",
          "Where is my nearest dentist?", "What is the status of my flight AI 302?", "What's the latest price of my phone, the iQOO 13?",
          "Who is the CEO of Nvidia?", "Which tyre pressure does a Swift need?", "How much is the rent in Pune now?", "When is Diwali this year?"]


class OwnMatters(unittest.TestCase):
    def test_own_questions_stay_on_this_pc(self):
        for text in OWN:
            with self.subTest(text):
                self.assertTrue(own_matter(text)); self.assertFalse(needs_web(text, "hybrid")); self.assertFalse(web_judge_candidate(text, "hybrid"))

    def test_public_questions_are_searched_as_before(self):
        for text in PUBLIC:
            with self.subTest(text):
                self.assertFalse(own_matter(text)); self.assertTrue(needs_web(text, "hybrid") or web_judge_candidate(text, "hybrid"))

    def test_asking_for_the_web_still_searches(self):
        self.assertTrue(needs_web("Search the web: when is my exam?", "hybrid"))


if __name__ == "__main__":
    unittest.main()
