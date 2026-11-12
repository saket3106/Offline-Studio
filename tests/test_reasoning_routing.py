"""Real app 2026-11-13 hard-case battery: the 9B model answered clock, time-zone and ordering questions
wrongly without thinking. Those questions now get hidden thinking; everyday chat stays quick."""
import unittest

from conversation_memory import needs_reasoning, reasoning_profile


class ReasoningRoutingTests(unittest.TestCase):
    def test_reasoning_questions_think_first(self):
        for text in ('If it is 9:00 AM on Monday in Tokyo, what time and day is it in Paris in winter?',
                     'A train leaves at 14:40 and travels 315 km at an average of 84 km/h. When does it arrive?',
                     'Alice is older than Bob. Carol is younger than Bob. Dave is older than Alice. Who is the second youngest?',
                     'A bat and a ball cost $1.10 in total. The bat costs $1.00 more than the ball. How much does the ball cost?',
                     'Which is further north, Paris or Seattle?'):
            self.assertTrue(needs_reasoning(text), text)
            self.assertEqual(reasoning_profile(text, {'category': 'normal'})['effort'], 'high', text)

    def test_everyday_chat_writing_and_code_stay_quick(self):
        for text in ('Hello', 'What is the capital of France?', 'What time is it?', 'Tell me a joke',
                     'Write a short, polite email to my landlord asking to fix a leaking kitchen tap this week.',
                     'Write a Python function that returns the average of a list', 'What is the price of gold today?'):
            self.assertFalse(needs_reasoning(text), text)

    def test_an_explicit_mode_is_respected(self):
        text = 'Which is further north, Paris or Seattle?'
        self.assertEqual(reasoning_profile(text, {}, 'quick')['effort'], 'low')


if __name__ == '__main__':
    unittest.main()
