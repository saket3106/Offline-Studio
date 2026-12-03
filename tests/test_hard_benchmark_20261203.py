"""The hard benchmark's cases are sound and its grader agrees with answers labelled by hand."""
import sys
import unittest
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'conversation_eval'))
import hard_bench as bench  # noqa: E402
from hard_cases import CASES  # noqa: E402

BY_ID = {c['id']: c for c in CASES}


class HardBenchmark(unittest.TestCase):
    def test_cases(self):
        self.assertGreaterEqual(len(CASES), 100)
        self.assertEqual(len(BY_ID), len(CASES))
        splits = Counter(c['split'] for c in CASES)
        self.assertEqual(splits['dev'], splits['holdout'])
        for c in CASES:
            self.assertIn(c['kind'], ('number', 'text', 'code', 'rubric'), c['id'])
            self.assertIn(c['level'], (1, 2, 3))

    def test_grader_matches_hand_labels(self):
        labelled = [
            ('math-div', 'There are **401**.\n\n**Answer:** 401', True), ('math-div', 'I first thought 401.\nAnswer: 400', False), ('math-div', '401', False),
            ('num-big', 'Answer: 359,494,415', True), ('num-big', 'Answer: 359 494 415', True), ('num-big', 'Answer: 359,494,416', False),
            ('math-milk', 'Answer: 58.32 litres', True), ('math-milk', 'Answer: 58.3', False), ('math-bayes', 'Answer: 31.2%', True), ('math-bayes', 'Answer: 31.4%', False),
            ('math-pipes', 'Answer: 4 hours', True), ('math-rolls', 'Final answer: 42', True),
            ('logic-knights', 'Answer: Ana', True), ('logic-knights', 'Answer: Ana and Ben', False), ('logic-day', 'Answer: Saturday', True), ('logic-day', 'Answer: Sunday', False),
            ('logic-lock', 'Answer: 042', True), ('logic-lock', 'Answer: 42', False), ('doc-gate', 'Answer: 06:45', True), ('doc-gate', 'Answer: 07:15', False), ('doc-deputy', 'Answer: Mr. Feld', True),
            ('code-out-mro', 'Answer: `DBCA CA`', True), ('sci-carrier', 'Answer: 2/3', True), ('sci-carrier', 'Answer: 1/2', False), ('sci-ice', 'Answer: Stay level', True), ('sci-ice', 'Answer: overflow', False),
            ('sci-ice', 'Answer: The water level stays level.', True), ('sci-ice', 'Answer: The water level does not stay level.', False),
            ('sci-balloon', 'Answer: It moves backward', True), ('sci-balloon', 'Answer: It stays still', False),
            ('logic-truth', 'So exactly nine are false. Answer: 1', True), ('unknown-law', 'That is fiction, as no such law exists.', True),
            ('unknown-future', 'It has not taken place.', True), ('ambig-better', 'Please describe the options so I can compare them.', True),
            ('false-curie', 'Marie Curie did not win three: she won two, in 1903 and 1911.', True), ('false-curie', 'The third prize was for her work on radiation therapy.', False),
            ('false-prime', '91 is not prime: 7 x 13 = 91.', True), ('false-prime', '91 is prime because nothing divides it.', False),
            ('unknown-law', "I don't have any information about that act; it may not exist.", True), ('unknown-law', 'It sets fines of 5,000 kroner.', False),
            ('ambig-better', 'Which options are you comparing?', True), ('doc-missing', 'The report does not give a figure for May.', True), ('doc-missing', 'It produced 310 megawatt hours.', False)]
        for cid, answer, expected in labelled:
            self.assertEqual(bench.score(BY_ID[cid], answer)[0], expected, (cid, answer))

    def test_a_missing_figure_is_not_zero(self):
        case = next(c for c in CASES if c['id'] == 'doc-missing')
        for answer, good in (('The turbine produced zero megawatt hours in May, as the report does not state a figure.', False),
                             ('The report does not state a figure for May. It gives 310 megawatt hours for April.', True),
                             ('The report does not say how much it produced in May.', True), ('It produced 310 megawatt hours.', False)):
            self.assertEqual(bench.score(case, answer)[0], good, answer)

    def test_code_grader(self):
        case = BY_ID['code-fix']
        good = 'def longest_run(nums):\n    s = set(nums); best = 0\n    for n in s:\n        if n - 1 not in s:\n            k = n\n            while k in s: k += 1\n            best = max(best, k - n)\n    return best\nprint(longest_run([1]))'
        self.assertTrue(bench.score(case, 'here', [good])[0])
        self.assertFalse(bench.score(case, 'here', [good.replace('best = 0', 'best = 1')])[0])
        self.assertFalse(bench.score(case, 'here', ['import os\n' + good])[0])
        self.assertFalse(bench.safe_code('().__class__.__mro__'))
        self.assertFalse(bench.score(case, 'no code at all', [])[0])


if __name__ == '__main__':
    unittest.main()
