"""The 200-case intelligence eval (cases.py) runs with the unit tests: no case that passes may start failing.

FLOOR is the number of cases that pass today; raise it whenever a fix makes more pass (never lower it to make a change fit).
Run `python -m tests.eval_intelligence.run_eval --out DIR` for the full scorecard and every failure.
"""
import unittest

from tests.eval_intelligence.run_eval import run, scorecard

FLOOR = 200  # 2026-12-14 after the Phase 3 router work (baseline before it: 108)


class IntelligenceEval(unittest.TestCase):
    def test_no_case_that_passed_fails_now(self):
        report = run()
        self.assertEqual(report["total"], 200)
        self.assertGreaterEqual(report["passed"], FLOOR, scorecard(report))

    def test_held_out_prompts(self):
        # Prompts written after the router work (holdout.py). Unseen round 1 scored 65/69, round 2 107/109 before its fixes.
        report = run(holdout=True)
        self.assertGreaterEqual(report["passed"], 109, scorecard(report))


if __name__ == "__main__":
    unittest.main()
