"""U1 of docs/UNIVERSAL_PC_PLAN_20261201.md: clean-up without behaviour change.

- Padding blank lines (3 per statement) were removed from app.py, integrated_runtime.py and voice_runtime.py; the
  program was checked identical with ast.dump before writing. Blank lines inside strings (SQL) were kept.
- `except Exception:pass` in app.py now calls swallowed(), which counts the error once per place in run diagnostics."""
import io
import tokenize
import unittest
from pathlib import Path
from unittest.mock import patch

import app

ROOT = Path(app.__file__).resolve().parent


def padding_runs(path):
    src = path.read_text(encoding='utf-8'); inside = set()
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.STRING:
            inside.update(range(tok.start[0] + 1, tok.end[0] + 1))
    runs, run = 0, 0
    for number, line in enumerate(src.split('\n'), 1):
        if not line.strip() and number not in inside:
            run += 1
        else:
            runs += run >= 3; run = 0
    return runs


class PaddingTests(unittest.TestCase):
    def test_no_padding_runs_outside_strings(self):
        for name in ('app.py', 'integrated_runtime.py', 'voice_runtime.py'):
            self.assertEqual(padding_runs(ROOT / name), 0, name)


class SwallowedErrorTests(unittest.TestCase):
    def test_app_has_no_silent_except_pass(self):
        source = (ROOT / 'app.py').read_text(encoding='utf-8')
        self.assertNotIn('except Exception:pass', source)
        self.assertNotIn('except Exception: pass', source)
        self.assertGreaterEqual(source.count('except Exception:swallowed()'), 40)

    def test_swallowed_records_a_warning_with_its_place(self):
        with patch('thread_diagnostics.DIAG.error') as record:
            try:
                raise OSError('disk gone')
            except Exception:
                app.swallowed()
        exc = record.call_args.args[0]
        self.assertIsInstance(exc, OSError)
        self.assertEqual(record.call_args.kwargs, {'kind': 'warning', 'source': 'swallowed'})

    def test_swallowed_never_raises(self):
        with patch('thread_diagnostics.DIAG.error', side_effect=RuntimeError('diagnostics down')):
            try:
                raise ValueError('x')
            except Exception:
                app.swallowed()


if __name__ == '__main__':
    unittest.main()
