"""A context manager in a code answer always has its `yield` (live test 2026-12-04: 1 of 4 FastAPI answers had none)."""
import ast
import unittest

from code_engine import complete_context_managers

BROKEN = '''Use lifespan:

```python
from contextlib import asynccontextmanager

@asynccontextmanager
async def lifespan(app):
    # Code before 'yield' runs at startup, closing comes later
    print("open")

    # Code after 'yield' runs at shutdown
    print("close")

def other():
    # close the window
    return 1
```

Done.'''


class ContextManagerTests(unittest.TestCase):
    def test_the_missing_line_is_added_where_closing_starts(self):
        fixed = complete_context_managers(BROKEN)
        self.assertEqual(fixed, BROKEN.replace("    # Code after", "    yield\n    # Code after"))
        ast.parse(fixed.split('```python\n')[1].split('```')[0])
        self.assertEqual(complete_context_managers(fixed), fixed)

    def test_other_code_is_left_alone(self):
        for text in (BROKEN.replace('@asynccontextmanager\n', ''), BROKEN.replace("# Code after 'yield' runs at shutdown", '# next'), BROKEN.replace('print("open")', 'yield 1'),
                     BROKEN.replace('def other():', 'def other(:'), 'contextmanager is a decorator', ''):
            self.assertEqual(complete_context_managers(text), text)


if __name__ == '__main__':
    unittest.main()
