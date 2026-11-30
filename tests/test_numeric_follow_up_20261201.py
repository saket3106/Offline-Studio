"""Word-problem follow-ups use the calculator (DECISIONS 2026-12-01): "And if I also buy one more pen, how much change
then?" has no numbers of its own, and without the calculator the model answered 298 instead of 305."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from intelligence import numeric_follow_up  # noqa: E402

PROBLEM = 'I buy three notebooks at 47 rupees each and two pens at 18 rupees each. I pay with a 500 rupee note. How much change do I get?'


class NumericFollowUpTests(unittest.TestCase):
    def test_follow_ups_to_a_word_problem(self):
        for text in ('And if I also buy one more pen, how much change then?',
                     'What if it was 5 notebooks instead, how much would I pay?',
                     'And how many items did I buy in total?',
                     'How much more is the notebook than the pen?'):
            self.assertTrue(numeric_follow_up(text, [PROBLEM]), text)

    def test_problem_a_few_turns_back_still_counts(self):
        self.assertTrue(numeric_follow_up('And if I buy one more pen, how much then?', [PROBLEM, 'thanks', 'ok']))
        self.assertFalse(numeric_follow_up('And if I buy one more pen, how much then?', [PROBLEM, 'a', 'b', 'c']))

    def test_not_follow_ups(self):
        for text in ('Tell me a joke.', 'Why did you answer that?', 'How much is a pen?',
                     'Andrew asked how much it costs', 'And what is the latest news?', ''):
            self.assertFalse(numeric_follow_up(text, [PROBLEM]), text)

    def test_needs_an_earlier_word_problem(self):
        self.assertFalse(numeric_follow_up('And if I also buy one more pen, how much change then?', ['hello', 'Tell me a story.']))
        self.assertFalse(numeric_follow_up('And how much then?', None))


if __name__ == '__main__':
    unittest.main()
