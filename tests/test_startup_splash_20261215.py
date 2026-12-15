"""The opening window shown while Windows checks and loads the app's files (a slow first start on a new PC)."""
import ast
import subprocess
import sys
import unittest
from pathlib import Path

import startup_splash

SOURCE = Path(startup_splash.__file__).resolve().parent


class StartupSplashTests(unittest.TestCase):
    def test_it_loads_nothing_but_the_standard_library(self):
        tree = ast.parse((SOURCE / 'startup_splash.py').read_text(encoding='utf-8'))
        names = {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        names |= {n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertEqual(names, {'sys', 'threading', 'ctypes'})

    def test_app_shows_it_before_qt_and_closes_it_with_the_window(self):
        app = (SOURCE / 'app.py').read_text(encoding='utf-8')
        self.assertLess(app.index('startup_splash.show('), app.index('prime_agent_sdk()'))
        self.assertLess(app.index('startup_splash.show('), app.index('from PySide6'))
        self.assertIn("'--minimized' not in sys.argv and not os.environ.get('QT_QPA_PLATFORM')", app)
        self.assertGreater(app.index("__import__('startup_splash').close()\n        _diag"), app.index('else w.show()'))
        self.assertIn("'startup_splash.py'", (SOURCE / 'tools' / 'release_inplace.py').read_text(encoding='utf-8'))

    @unittest.skipUnless(sys.platform == 'win32', 'Windows only')
    def test_closing_before_or_without_a_window_is_safe(self):
        code = ("import startup_splash as s; s.close(); s.close(); s.show(''); s._STATE['thread'].join(10); "
                "assert not s._STATE['thread'].is_alive() and s._STATE['hwnd'] is None; print('ok')")
        run = subprocess.run([sys.executable, '-c', code], cwd=SOURCE, capture_output=True, text=True, timeout=60)
        self.assertEqual(run.stdout.strip(), 'ok', run.stderr)


if __name__ == '__main__':
    unittest.main()
