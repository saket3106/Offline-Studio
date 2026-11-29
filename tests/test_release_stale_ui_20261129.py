"""Release prepare refuses a stale ui/ build (2026-11-29: g, h and i shipped the 01:47 interface)."""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC / 'tools'))
import release_inplace as r  # noqa: E402


class StaleUiTests(unittest.TestCase):
    def tree(self, d, ui_age, src_age, test_age=None):
        now = time.time()
        (d / 'ui/assets').mkdir(parents=True); (d / 'frontend-source/src').mkdir(parents=True)
        built = d / 'ui/assets/index.js'; built.write_text('x'); os.utime(built, (now - ui_age, now - ui_age))
        main = d / 'frontend-source/src/main.jsx'; main.write_text('x'); os.utime(main, (now - src_age, now - src_age))
        if test_age is not None:
            t = d / 'frontend-source/src/a.test.js'; t.write_text('x'); os.utime(t, (now - test_age, now - test_age))

    def test_source_newer_than_build_is_stale(self):
        with tempfile.TemporaryDirectory() as d:
            self.tree(Path(d), ui_age=100, src_age=10)
            self.assertEqual(r.stale_ui(d), ['main.jsx'])

    def test_fresh_build_and_newer_tests_are_fine(self):
        with tempfile.TemporaryDirectory() as d:
            self.tree(Path(d), ui_age=10, src_age=100, test_age=1)
            self.assertEqual(r.stale_ui(d), [])

    def test_prepare_checks_it_first(self):
        text = (SRC / 'tools/release_inplace.py').read_text(encoding='utf-8')
        body = text.split('def prepare(', 1)[1]
        self.assertLess(body.index('stale_ui()'), body.index('from in_place_packaging'))


if __name__ == '__main__':
    unittest.main()
