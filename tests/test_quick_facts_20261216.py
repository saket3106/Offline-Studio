"""Small questions the app works out itself (quick_facts) and the lower thinking limit for short questions."""
import unittest

import conversation_memory as cm
import intelligence as it
from quick_facts import quick_facts


class QuickFacts(unittest.TestCase):
    def test_settled_questions(self):
        for question, expected in {
            'Convert 72 km/h to metres per second.': '72 km/h = 20 m/s',
            'How many km/h is 36 m/s?': '36 m/s = 129.6 km/h',
            'What is 86 degrees Fahrenheit in Celsius?': '86°F = 30°C',
            'What is -40 C in F?': '-40°C = -40°F',
            'How many millilitres are in 2.75 litres?': '2.75 litres = 2750 ml',
            'How many kilometres is 26.2 miles, to one decimal?': '26.2 miles = about 42.164813 km',
            'A shirt costs 1,250 rupees and is 18% off. What do I pay?': '= 1025 to pay',
            '7 friends share a bill of 2,275 rupees equally. How much does each pay?': '= 325 each',
            'Which is bigger, 9.11 or 9.9?': '9.9 is the larger one',
            'Which is smaller, 7.09 or 7.5?': '7.09 is the smaller one',
            'What is the average of 1,200, 1,400 and 1,900?': 'the average of the 3 numbers is 1500',
            'What date is 45 days after 14 March 2026?': 'is Tuesday 28 April 2026',
            'What date is 2 weeks before 1 January 2027?': 'is Friday 18 December 2026',
            'How many days are there between 1 March 2026 and 31 March 2026?': 'are 30 days (31 when',
            'A film starts at 22:50 and lasts 95 minutes. When does it end?': '00:25 (12:25 am) the next day',
            'The meeting starts at 9 am and lasts 1 hour and 20 minutes. When does it end?': '10:20 (10:20 am)',
            'Ravi is older than Sunil. Sunil is older than Tarun. Who is the youngest?': 'the youngest is Tarun',
            'Anna is shorter than Bea and Bea is shorter than Cara. Who is the tallest?': 'the tallest is Cara',
        }.items():
            with self.subTest(question): self.assertIn(expected, quick_facts(question))

    def test_anything_with_a_catch_keeps_its_thinking(self):
        for question in (
            'A bat and a ball cost 110 rupees together. The bat costs 100 more than the ball. What does the ball cost?',
            'A shirt costs 1,250 rupees and is 18% off, then another 10% off. What do I pay?',
            'Anna is taller than Bea. Cara is taller than Bea. Who is the tallest?',   # not settled by the statements
            'Anna is taller than Bea. Bea is taller than Anna. Who is the tallest?',   # contradiction
            'Anna is taller than Bea. Bea is taller than Cara. Who is the oldest?',
            'Which version is newer, 9.11 or 9.9?',
            'A train leaves Mumbai at 10:00 and takes 3 hours. When does it arrive in Dubai?',
            'I drive 60 km at 30 km/h and back at 60 km/h. What is my average speed?',
            'What is the average speed of a car?', 'Convert 5 pounds to dollars', 'Convert 100 m to seconds',
            'What date is 45 days after 31 February 2026?', 'A film starts at 25:10 and lasts 95 minutes. When does it end?',
            'Convert my essay to bullet points', 'hello', '', None, 'x' * 5000,
        ):
            with self.subTest(str(question)[:60]): self.assertEqual(quick_facts(question), '')

    def test_the_note_carries_only_the_settled_answer(self):
        note = it.response_guidance_message({}, 'What date is 45 days after 14 March 2026?')
        self.assertIn('Tuesday 28 April 2026', note)
        self.assertNotIn('Calendar facts', note)


class ShortQuestionThinking(unittest.TestCase):
    def test_only_short_number_questions_get_the_lower_limit(self):
        self.assertEqual(cm.short_question_cap('Convert 72 km/h to m/s'), cm.SHORT_QUESTION_THINKING)
        self.assertIsNone(cm.short_question_cap('Prove that 72 km/h equals 20 m/s'))
        self.assertIsNone(cm.short_question_cap('Tell me about cats'))
        self.assertIsNone(cm.short_question_cap('Convert 72 km/h to m/s. ' * 20))

    def test_the_limit_is_for_one_request(self):
        from integrated_runtime import _LocalLlamaServer as Adapter
        seen = []
        adapter = Adapter.__new__(Adapter)
        adapter._complete_once = lambda *a, **k: seen.append(adapter._reasoning_cap) or 'ok'
        ask = lambda effort: adapter.complete([], 4096, 2400, .2, None, lambda t: None, lambda s: None, reasoning_effort=effort)
        adapter.thinking_cap = 480; ask('high'); ask('high')
        adapter.thinking_cap = 480; ask('low')
        self.assertEqual(seen, [480, 1280, 256])


if __name__ == '__main__': unittest.main()
