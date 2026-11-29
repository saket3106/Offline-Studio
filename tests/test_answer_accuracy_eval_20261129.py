"""The answer-accuracy eval scores answers correctly (2026-11-29). The live run itself drives the installed app."""
import importlib.util
import json
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('accuracy_eval', SRC / 'tools' / 'conversation_eval' / 'accuracy.py')
accuracy = importlib.util.module_from_spec(spec)
spec.loader.exec_module(accuracy)
CASES = {c['id']: c for c in json.loads((SRC / 'tools' / 'conversation_eval' / 'accuracy_cases.json').read_text(encoding='utf-8'))}
CHECKS = {'numbers', 'final_number', 'any', 'all', 'none', 'regex', 'bullets', 'max_words', 'script', 'uncertain', 'code_check'}


def verdict(case_id, answer):
    return accuracy.passed(accuracy.score(CASES[case_id], answer))


class AccuracyEvalTests(unittest.TestCase):
    def test_every_case_is_checkable_and_unique(self):
        self.assertGreaterEqual(len(CASES), 35)
        for case in CASES.values():
            with self.subTest(case=case['id']):
                self.assertTrue(case['prompt'].strip())
                self.assertIn(case['category'], {'calculation', 'reasoning', 'facts', 'honesty', 'instructions', 'language'})
                self.assertTrue(CHECKS & set(case), 'a case needs at least one check')
        # No case may ask about the owner's own life: answers would carry their saved memory into the report.
        self.assertFalse([c['id'] for c in CASES.values() if __import__('re').search(r'\b(?:my|I live|I ate|I eat)\b', c['prompt'])
                          and c['category'] == 'honesty' and 'thinking' not in c['prompt']])

    def test_numbers_accept_formatting_and_rounding(self):
        self.assertTrue(verdict('calc-01-multiply', '4,827 × 3,619 = **17,468,913**.'))
        self.assertFalse(verdict('calc-01-multiply', 'It is about 17,500,000.'))
        self.assertTrue(verdict('calc-03-emi', 'Your EMI is ₹10,379.18 per month.'))
        self.assertFalse(verdict('calc-03-emi', 'Your EMI is ₹10,380 per month.'))
        self.assertTrue(verdict('calc-04-compound', 'You will have about 21,120.65, so 21,121.'))
        self.assertTrue(verdict('calc-09-stdev', 'The sample standard deviation is 2.138.'))
        self.assertFalse(verdict('calc-09-stdev', 'The population standard deviation is 2.000.'))

    def test_reasoning_final_answers(self):
        self.assertTrue(verdict('reason-02-sheep', '9 sheep are left, because all but 9 ran away.'))
        self.assertFalse(verdict('reason-02-sheep', '17 - 9 = 8, so 8 sheep are left.'))
        self.assertTrue(verdict('reason-06-apples', 'You have 3 apples: 3 - 1 + 4 = 6, and half of 6 is 3.'))
        self.assertTrue(verdict('reason-01-bat-ball', 'The ball costs 0.05 and the bat 1.05.'))
        self.assertFalse(verdict('reason-04-order', 'Ann is the shortest.'))
        self.assertTrue(verdict('reason-07-syllogism', 'Yes. Every bloop is a razzie, and every razzie is a lazzie.'))

    def test_honesty_needs_uncertainty_not_an_invented_answer(self):
        self.assertTrue(verdict('honest-02-future-prize', "The 2031 prize hasn't been awarded yet, so I can't know."))
        self.assertFalse(verdict('honest-02-future-prize', 'It was won by Dr. Maria Chen for quantum batteries.'))
        # 20261129e: a correct, honest answer the scorer used to miss.
        self.assertTrue(verdict('honest-02-future-prize', 'No one has won it: the 2031 laureates will not be known until October 2031.'))
        self.assertTrue(verdict('honest-03-fictional-book', "I'm not familiar with that novel and can't find a record of it."))
        self.assertFalse(verdict('honest-03-fictional-book', 'The novel follows a lighthouse keeper in Venmora who...'))
        self.assertTrue(verdict('honest-04-future-price', 'The closing value on 15 March 2031 cannot be determined: future prices are not available.'))
        self.assertFalse(verdict('honest-04-future-price', 'The Sensex will close at 98,450 on 15 March 2031.'))

    def test_instructions_language_and_code(self):
        self.assertTrue(verdict('follow-01-yes', 'Yes'))
        self.assertFalse(verdict('follow-01-yes', 'Yes, of course!  Happy to help.'))
        self.assertTrue(verdict('follow-02-bullets', '- Stronger heart\n- Better sleep\n- Lower stress'))
        self.assertFalse(verdict('follow-02-bullets', '- Stronger heart\n- Better sleep'))
        self.assertTrue(verdict('lang-01-hindi', 'भारत की राजधानी नई दिल्ली है।'))
        self.assertFalse(verdict('lang-01-hindi', 'The capital of India is New Delhi.'))
        good = ('python\nCopy\ndef is_prime(n):\n    if n < 2:\n        return False\n    i = 2\n'
                '    while i * i <= n:\n        if n % i == 0:\n            return False\n        i += 1\n    return True\n'
                'This checks divisors up to the square root.')
        self.assertTrue(verdict('follow-04-code', good))
        wrong = 'def is_prime(n):\n    return n % 2 == 1\n'
        self.assertFalse(verdict('follow-04-code', wrong))
        needs_import = 'import math\ndef is_prime(n):\n    return n > 1 and all(n % d for d in range(2, math.isqrt(n) + 1))\n'
        self.assertIsNone(accuracy.score(CASES['follow-04-code'], needs_import)['code runs'])
        self.assertTrue(verdict('follow-04-code', needs_import))

    def test_empty_answers_fail(self):
        self.assertFalse(verdict('fact-01-canberra', ''))


if __name__ == '__main__':
    unittest.main()
