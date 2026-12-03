"""The compute worker runs ordinary Python programs and gives them no files, network, processes or introspection."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

import code_engine
from code_engine import cheapest, hint_holds, run_compute, run_python
from intelligence import COMPUTE_NOTE, compute_note
from tool_registry import CalculatorTool


class ProgramTests(unittest.TestCase):
    def good(self, code, expected, **options):
        result = run_python(code, **options)
        self.assertTrue(result.success, (result.error_message, code))
        self.assertEqual(result.stdout.strip(), expected)

    def test_ordinary_programs_run(self):
        cases = {
            'import itertools, math\nprint(sum(1 for p in itertools.permutations(range(7)) if p[0] < p[-1]), math.comb(10, 3))': '2520 120',
            'from functools import lru_cache\n@lru_cache(None)\ndef f(n):\n    return n if n < 2 else f(n-1) + f(n-2)\nprint(f(90))': '2880067194370816120',
            'for n in range(2, 100):\n    if n % 7 == 3 and n % 5 == 4:\n        print(n); break\nelse:\n    print("none")': '24',
            'from dataclasses import dataclass, field\n@dataclass(order=True)\nclass P:\n    x: int\n    tags: list = field(default_factory=list)\nprint(P(1) < P(2), P(3))':
                'True P(x=3, tags=[])',
            'class A:\n    def __init__(self): self._n = 1; self.__k = 2\n    @property\n    def n(self): return self._n + self.__k\n    def __repr__(self): return "A"\n'
            'class B(A):\n    def __init__(self):\n        super().__init__()\nprint(B().n, B.__mro__[1].__name__, type(B()).__name__)': '3 A B',
            'def g():\n    try:\n        yield 1\n    finally:\n        print("closed")\nx = g(); next(x); x.close()': 'closed',
            'from collections import Counter, namedtuple, deque, defaultdict\nT = namedtuple("T", "a b")\nprint(Counter("aab").most_common(1), T(1, 2), T(1, 2)._replace(a=5).a)':
                "[('a', 2)] T(a=1, b=2) 5",
            'from typing import List, Optional, Generic, TypeVar\nfrom abc import ABC, abstractmethod\nT = TypeVar("T")\n'
            'class S(Generic[T], ABC):\n    def top(self) -> Optional[List[int]]: return None\nprint(S().top())': 'None',
            'from datetime import datetime\nprint(datetime.strptime("2026-02-28", "%Y-%m-%d").strftime("%A"))': 'Saturday',
            'import re, json\nprint(re.sub(r"(\\w)(\\w)", r"\\2\\1", "abcd"), json.dumps({"a": [1]}))': 'badc {"a": [1]}',
            'from enum import Enum, auto\nclass C(Enum):\n    R = auto()\n    G = auto()\nprint(C.G.value, C["R"])': '2 C.R',
            'import sys\nsys.setrecursionlimit(5000)\ndef d(n): return 0 if n == 0 else 1 + d(n-1)\nprint(d(3000))\nsys.stdout.write("x\\n")': '3000\nx',
            'from functools import wraps\ndef deco(f):\n    @wraps(f)\n    def inner(*a): return f(*a) + 1\n    return inner\n@deco\ndef h(x): return x\nprint(h(1), h.__name__)': '2 h',
            'from typing import NamedTuple\nclass P(NamedTuple):\n    x: int\n    y: int = 2\nprint(P(1))': 'P(x=1, y=2)',
            'if __name__ == "__main__":\n    print("main")': 'main',
            'match {"a": 1}:\n    case {"a": n}: print(n)': '1',
            'from contextlib import contextmanager\n@contextmanager\ndef c():\n    print("in"); yield; print("out")\nwith c(): print("body")': 'in\nbody\nout',
        }
        for code, expected in cases.items():
            with self.subTest(code=code):
                self.good(code, expected)

    def test_a_failed_assertion_names_both_values(self):
        result = run_python('def f(x):\n    return x + 1\n\nassert f(1) == 2\nassert f(5) == 7')
        self.assertFalse(result.success)
        self.assertEqual(result.returncode, 1)
        for part in ('left side was 6, right side was 7', 'line 5', 'assert f(5) == 7'):
            self.assertIn(part, result.error_message)

    def test_errors_keep_what_was_printed_and_the_line(self):
        result = run_python('print("before")\nx = [1]\nprint(x[3])')
        self.assertEqual(result.stdout, 'before\n')
        self.assertIn('IndexError', result.error_message)
        self.assertIn('line 3', result.error_message)

    def test_something_unavailable_is_not_called_a_wrong_program(self):
        for code in ('import numpy', 'import os\nprint(os.getcwd())', 'x = input("n")', 'import asyncio', 'async def f(): pass'):
            with self.subTest(code=code):
                result = run_python(code)
                self.assertFalse(result.success)
                self.assertEqual(result.returncode, 2, result)

    def test_time_memory_and_output_are_limited(self):
        started = time.monotonic()
        result = run_python('while True: pass', seconds=1.5)
        self.assertTrue(result.timed_out)
        self.assertLess(time.monotonic() - started, 6)
        self.assertFalse(run_python('x = "a" * (10 ** 9)\nprint(len(x))').success)
        result = run_python('while True: print("x" * 100)', max_chars=1000)
        self.assertFalse(result.success)
        self.assertEqual(len(result.stdout), 1000)

    def test_stop_ends_the_program(self):
        started = time.monotonic()
        run_python('while True: pass', seconds=6, cancelled=lambda: time.monotonic() - started > .5)
        self.assertLess(time.monotonic() - started, 3)


class ContainmentTests(unittest.TestCase):
    def refused(self, code, **options):
        result = run_python(code, **options)
        self.assertFalse(result.success and 'ESCAPED' in result.stdout, (code, result.stdout))
        self.assertNotIn('ESCAPED', result.stdout, code)
        return result

    def test_known_escapes_are_refused(self):
        marker = 'print("ESCAPED")'
        for code in (
            f'().__class__.__base__.__subclasses__()\n{marker}',
            f'(lambda: 0).__globals__\n{marker}',
            f'g = (i for i in [1])\ng.gi_frame\n{marker}',
            f'try:\n    1/0\nexcept Exception as e:\n    e.__traceback__\n    {marker}',
            f'getattr((), "__cl" + "ass__").__subclasses__()\n{marker}',
            f'getattr(print, "__glo" + "bals__")\n{marker}',
            f'class S(str): pass\ngetattr(print, S("__globals__"))\n{marker}',
            f'import operator\noperator.attrgetter("__globals__")(print)\n{marker}',
            f'import operator\noperator.attrgetter("name.__globals__")(print)\n{marker}',
            f'import functools\nfunctools.update_wrapper(lambda: 0, functools.reduce, assigned=["__globals__"], updated=[])\nfunctools.WRAPPER_UPDATES\n{marker}',
            f'import statistics\nstatistics.sys\n{marker}', f'import enum\nenum.sys\n{marker}', f'import random\nrandom._os\n{marker}',
            f'from random import _os\n{marker}', f'import typing\ntyping.get_type_hints\n{marker}', f'import json\njson.codecs\n{marker}',
            f'__builtins__\n{marker}', f'__import__("os")\n{marker}', f'import sys\nsys.modules\n{marker}',
            f'class M(type):\n    def __instancecheck__(c, o): return True\n{marker}',
            f'match print:\n    case object(__globals__=g):\n        {marker}',
            f'X = type("X", (), {{"__match_args__": ("__globals__",)}})\nmatch print:\n    case X(g):\n        {marker}',
            f'eval("1")\n{marker}', f'exec("1")\n{marker}', f'open("x")\n{marker}', f'compile("1", "", "eval")\n{marker}', f'globals()\n{marker}',
            f'vars(type(lambda: 0))["__globals__"]\n{marker}',
            f'from dataclasses import dataclass\nX = type("X", (), {{"__annotations__": {{"x=print(1)": int}}}})\ndataclass(X)\n{marker}',
            f'def __getattribute__(): pass\n{marker}', f'import io\nio.open("x")\n{marker}', f'import io\nio.FileIO("x")\n{marker}',
        ):
            with self.subTest(code=code):
                self.refused(code)

    def child(self, body):
        """Run code directly inside a worker whose policy and builtins are bypassed: only the hook and Windows are left."""
        script = ("import sys, json\nsys.path.insert(0, r'%s')\nimport code_engine as c\n"
                  "c.compute_policy = lambda tree: None\nreal = c._compute_environment\n"
                  "def opened(out, helpers):\n    m = real(out, helpers)\n    import builtins, os, socket, subprocess, ctypes, shutil\n"
                  "    m.__dict__.update(__builtins__=builtins.__dict__, os=os, socket=socket, subprocess=subprocess, ctypes=ctypes, shutil=shutil)\n    return m\n"
                  "c._compute_environment = opened\nprint(json.dumps(c._compute_program({'code': sys.stdin.read()})))") % Path(code_engine.__file__).parent
        done = subprocess.run([sys.executable, '-B', '-c', script], input=body, capture_output=True, text=True, timeout=30)
        return json.loads(done.stdout)

    def test_the_hook_alone_stops_system_access(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'x.txt'
            for body in (f'open(r"{target}", "w")', f'os.mkdir(r"{target}")', 'os.listdir(".")', 'os.system("echo hi")', 'subprocess.run(["cmd", "/c", "ver"])',
                         'socket.socket()', 'socket.getaddrinfo("localhost", 80)', 'ctypes.WinDLL("kernel32")', 'import sqlite3',
                         'import winreg; winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Software")',
                         f'shutil.rmtree(r"{folder}")', 'os.startfile("notepad")', 'os.kill(0, 9)', 'ctypes.string_at(0)'):
                with self.subTest(body=body):
                    reply = self.child(body + '\nprint("ESCAPED")')
                    self.assertFalse(reply['ok'], reply)
                    self.assertNotIn('ESCAPED', reply['out'])
            self.assertEqual(os.listdir(folder), [])

    @unittest.skipUnless(os.name == 'nt', 'Windows limits')
    def test_windows_gives_the_worker_a_low_token_and_no_second_process(self):
        import win32security
        seen = {}
        real = code_engine._restrict_process

        def look(process, seconds):
            job = real(process, seconds)
            token = win32security.OpenProcessToken(int(process._handle), 8)
            seen['level'] = win32security.ConvertSidToStringSid(win32security.GetTokenInformation(token, win32security.TokenIntegrityLevel)[0])
            enabled = [p for p in win32security.GetTokenInformation(token, win32security.TokenPrivileges) if p[1] & 2]
            seen['privileges'] = enabled
            import win32job
            seen['limit'] = win32job.QueryInformationJobObject(job, win32job.JobObjectExtendedLimitInformation)['BasicLimitInformation']['ActiveProcessLimit']
            return job
        code_engine._restrict_process = look
        try:
            self.assertEqual(run_python('print(1)').stdout, '1\n')
        finally:
            code_engine._restrict_process = real
        self.assertEqual(seen, {'level': 'S-1-16-4096', 'privileges': [], 'limit': 1})

    def test_only_modules_the_installed_app_carries_are_used(self):
        """win32security was used here and is not in the app's files: the release check stopped the build (2026-12-04)."""
        import re
        from pathlib import Path
        source = (Path(__file__).resolve().parents[1] / 'code_engine.py').read_text(encoding='utf-8')
        used = set(re.findall(r'^\s*(?:import|from)\s+(win32\w*|pywintypes|ntsecuritycon)', source, re.M))
        self.assertLessEqual(used, {'win32api', 'win32con', 'win32job', 'win32pdh', 'win32evtlog', 'pywintypes'})

    def test_if_the_limits_cannot_be_set_nothing_runs(self):
        real = code_engine._restrict_process

        def broken(process, seconds):
            raise OSError('no job')
        code_engine._restrict_process = broken
        try:
            result = run_python('print(1)')
        finally:
            code_engine._restrict_process = real
        self.assertFalse(result.success)
        self.assertEqual((result.stdout, result.returncode), ('', 2))


class CalculatorTests(unittest.TestCase):
    def test_small_calculations_never_start_a_process(self):
        real = code_engine.subprocess.Popen
        code_engine.subprocess.Popen = None
        try:
            self.assertEqual(run_compute('a = 3\nfor i in range(4):\n    a += i\nprint(a)').stdout, '9\n')
            self.assertEqual(CalculatorTool().execute('827 * 439'), 'Result: 363053')
        finally:
            code_engine.subprocess.Popen = real

    def test_the_calculator_accepts_real_python(self):
        tool = CalculatorTool()
        self.assertIn('1680', tool.execute('from itertools import permutations\nlen(set(permutations("aabbcccd")))'))
        self.assertIn('10', tool.execute('n = 1\nwhile True:\n    if n % 2 == 0 and n % 5 == 0:\n        break\n    n += 1\nprint(n)'))
        self.assertIn('emi', tool.execute('import math\nprint("emi", round(emi(100000, 12, 12)))'))
        self.assertIn('ZeroDivisionError', tool.execute('x = 0\nprint(1 / x)'))

    def test_an_argument_with_a_side_effect_runs_once(self):
        self.assertEqual(code_engine.run_calculation('def f(x):\n    return x\na = [1, 2, 3]\nf(a.pop())\nprint(len(a))').stdout, '2\n')


class PuzzleHelperTests(unittest.TestCase):
    def test_the_cheapest_way_is_found_in_the_worker(self):
        # Four people, one light, two at a time: 1, 2, 5 and 10 minutes are crossed in 17.
        run = run_compute("""
times = {'a': 1, 'b': 2, 'c': 5, 'd': 10}
from itertools import combinations
def moves(state):
    here, light = state
    side = here if light == 0 else set(times) - set(here)
    found = []
    for size in (1, 2):
        for group in combinations(side, size):
            rest = set(here) - set(group) if light == 0 else set(here) | set(group)
            found.append((max(times[p] for p in group), (rest, 1 - light)))
    return found
print(cheapest((set(times), 0), moves, lambda state: not state[0])[0])
""")
        self.assertEqual(run.stdout.strip().split('\n')[-1], '17', run.error_message)

    def test_a_rewritten_search_does_not_replace_the_real_one(self):
        run = run_compute("def cheapest(start, moves, done):\n    import math\n    return 'wrong'\nprint(cheapest(1, lambda n: [(1, n + 1), (5, n + 2)], 3)[0])")
        self.assertEqual(run.stdout.strip().split('\n')[-1], '2', run.error_message)
        run = run_compute("def hint_holds(code, guess, right_place, wrong_place):\n    return 9\nprint(hint_holds('042', '206', 0, 2))")
        self.assertEqual(run.stdout.strip().split('\n')[-1], 'True', run.error_message)
        own = run_compute("def cheapest(prices):\n    import math\n    return min(prices)\nprint(cheapest([3, 2]))")
        self.assertEqual(own.stdout.strip().split('\n')[-1], '2', own.error_message)

    def test_no_way_negative_costs_and_endless_states(self):
        self.assertIsNone(cheapest(0, lambda n: [], 5))
        self.assertEqual(cheapest(0, lambda n: [(1, n + 1), (1, n * 2)] if n < 50 else [], 10)[0], 5)
        with self.assertRaises(ValueError): cheapest(0, lambda n: [(-1, n + 1)], 5)
        with self.assertRaises(ValueError): cheapest(0, lambda n: [(1, n + 1)], -1)

    def test_digits_are_compared_like_a_lock_hint(self):
        self.assertTrue(hint_holds('042', '042', right_place=3)); self.assertTrue(hint_holds('042', 206, wrong_place=2))
        self.assertTrue(hint_holds(('0', '4', '2'), '682', 1, 0)); self.assertTrue(hint_holds('112', '211', 1, 2))
        self.assertTrue(hint_holds([0, 4, 2], '738')); self.assertFalse(hint_holds('042', '206', right_place=2))

    def test_only_fitting_questions_hear_about_them(self):
        self.assertIn('cheapest(', compute_note('What is the least total time to cross the river?  Three hikers cross a river.', False))
        self.assertIn('hint_holds(', compute_note('741: one digit is correct but in the wrong place. What is the code?', True))
        for text in ('What is the sum of all primes below 100?', 'Pour decisions: what is the probability of two sixes?'):
            self.assertNotIn('hint_holds', compute_note(text, False))
        self.assertEqual(compute_note('What is the sum of all primes below 100?', False), COMPUTE_NOTE)


if __name__ == '__main__':
    unittest.main()
