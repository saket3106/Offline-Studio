"""The 200-case intelligence eval (cases.py) runs with the unit tests: no case that passes may start failing.

FLOOR is the number of cases that pass today; raise it whenever a fix makes more pass (never lower it to make a change fit).
Run `python -m tests.eval_intelligence.run_eval --out DIR` for the full scorecard and every failure.
"""
import unittest

from tests.eval_intelligence.run_eval import run, scorecard

FLOOR = 108  # baseline 2026-12-14, before the Phase 3 router work


class IntelligenceEval(unittest.TestCase):
    def test_no_case_that_passed_fails_now(self):
        report = run()
        self.assertEqual(report["total"], 200)
        self.assertGreaterEqual(report["passed"], FLOOR, scorecard(report))


if __name__ == "__main__":
    unittest.main()
