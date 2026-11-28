"""Calculator programs (2026-11-29): multi-step maths runs in the bounded AST interpreter, not in the model's head.
The interpreter never uses exec/eval, imports, files, network, dunder names or arbitrary attributes."""
import unittest

import code_engine
import router
from tool_registry import ToolRegistry


def run(src):
    result = code_engine.run_calculation(src)
    return result.success, (result.stdout if result.success else result.error_message).strip()


class CalculationProgramTests(unittest.TestCase):
    def test_results_are_exact(self):
        cases = {
            'x=[3,5,8]\nmean(x)': '5.333333333333333',
            'round(compound(10000, 7.5, 10, per_year=12), 2)': '21120.65',
            'round(emi(500000, 9, 60), 2)': '10379.18',
            'days_between("2026-11-29", "2026-12-25")': '26',
            'add_months("2026-01-31", 1)': "'2026-02-28'",
            'weekday("2026-11-29")': "'Sunday'",
            'sum(i*i for i in range(1, 11))': '385',
            'a, b = 0, 1\nfor _ in range(10):\n    a, b = b, a + b\nprint(a)': '55',
            'f"{1/3:.4f}"': "'0.3333'",
            'round(stdev([2, 4, 4, 4, 5, 5, 7, 9]), 4)': '2.1381',
            'Decimal("0.1") + Decimal("0.2")': '0.3',
            'Fraction(1, 3) + Fraction(1, 6)': '1/2',
            'def f(n):\n    return n * 2\nf(21)': '42',
            'scores = {"a": 3, "b": 5}\nsum(scores.values()) / len(scores)': '4.0',
            'x = []\nx.append(4)\nx.sort(reverse=True)\nx': '[4]',
            '{k: v * 2 for k, v in [("a", 1)]}': "{'a': 2}",
            'print(1, 2, sep="-")': '1-2',
            'round(1.0075 ** 120, 6)': '2.451357',
            'round(percent_change(80, 100), 1)': '25.0',
        }
        for src, expected in cases.items():
            with self.subTest(src=src):
                self.assertEqual(run(src), (True, expected))

    def test_escapes_and_runaway_work_are_refused(self):
        for src in ('().__class__', '"{0.__class__}".format(1)', 'open("x")', 'import os', '__import__("os")',
                    'getattr(1, "real")', 'eval("1")', 'exec("x=1")', 'type(1)', 'globals()', 'lambda: 1',
                    'class A: pass', 'with open("x") as f: pass', 'x = 1\nx.__dict__', 'mean.__globals__',
                    'sorted([1], key=len)', '[1].__class__', 'today.__code__'):
            with self.subTest(src=src):
                self.assertFalse(run(src)[0])
        for src in ('while True: pass', '2 ** 100000', 'factorial(100000)', 'x = list(range(4000))\n[i for i in x for j in x]',
                    'print("a" * 4000)\nprint("b" * 4000)', 'list(range(10 ** 9))'):
            with self.subTest(src=src):
                ok, message = run(src)
                self.assertFalse(ok)
                self.assertRegex(message, 'limit|budget|too large|whole number')

    def test_calculator_tool_keeps_plain_arithmetic_and_runs_programs(self):
        tools = ToolRegistry()
        call = lambda arg: tools.execute_tool_call('calculator', {'expression': arg})
        self.assertEqual(call('827 * 439'), 'Result: 363053')
        self.assertEqual(call('min(10, 20)'), 'Result: 10')
        self.assertEqual(call('1,000 + 5'), 'Result: 1005')
        self.assertEqual(call('prices=[120,80,95]\nround(mean(prices), 2)'), 'Output:\n98.33')
        self.assertEqual(call('sum(range(5))'), 'Output:\n10')
        self.assertTrue(call('x=1\nx.y').startswith('Error: Calculation failed'))
        self.assertEqual(tools.execute_tool_call('calculator', tools.normalize_arguments('calculator', {'code': 'sum([1, 2])'})), 'Output:\n3')
        self.assertIn('compound(principal', tools.get_tool('calculator').description)

    def test_numeric_statistics_money_and_dates_route_to_the_calculator(self):
        quiet = lambda text: router.get_relevant_tools({}, text) or []
        for text in ('What is the average of 12, 15, 22 and 30?', 'EMI on a 5 lakh loan at 9% for 5 years',
                     'How many days until 2026-12-25?', 'I got a 10% discount, what do I pay on 2499?',
                     'compound interest on 10000 at 7% for 3 years'):
            with self.subTest(text=text):
                self.assertIn('calculator', quiet(text))
        # Review 2026-11-29: compounding, "15% of", "choose 3 from 10" and × were missed; one number plus a common word
        # ("dark mode in Windows 11", "error 404 mean") used to pull the calculator into ordinary chat.
        for text in ('If I invest 10000 at 7.5% per year compounded monthly, how much after 10 years?', 'What is 15% of 2499?',
                     'What is 17% of 340 plus 25% of 88?', 'How many ways can you choose 3 people from a group of 10?',
                     'What is 4,827 × 3,619?', 'What is the mode of 3, 3, 5, 7?'):
            with self.subTest(text=text):
                self.assertIn('calculator', quiet(text))
        for text in ('Tell me about the history of Rome', 'What is a mean person like?', 'Write a poem about 3 cats',
                     'What is the average lifespan of a cat?', 'Turn on dark mode in Windows 11', 'What does error 404 mean?',
                     'I paid 500 tax last year, is that normal?', 'Give me a tip for my 3 kids',
                     'I want to invest 5 minutes a day in 2 hobbies'):
            with self.subTest(text=text):
                self.assertNotIn('calculator', quiet(text))


if __name__ == '__main__':
    unittest.main()
