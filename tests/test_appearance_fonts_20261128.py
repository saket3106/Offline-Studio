"""Appearance 2026-11-28: accent swatches, interface/chat fonts, code text size, listSystemFonts slot."""
import ast, json, os, sys, unittest
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOURCE))
import ui_preferences as up  # noqa: E402


class AppearanceFontTests(unittest.TestCase):
    def test_new_defaults(self):
        self.assertEqual(up.DEFAULTS['ui_font'], '')
        self.assertEqual(up.DEFAULTS['ui_chat_font'], '')
        self.assertEqual(up.DEFAULTS['ui_code_font_size'], 13)
        self.assertEqual(up.DEFAULTS['ui_accent'], 'neutral')

    def test_accents(self):
        for accent in ('neutral', 'blue', 'green', 'sage', 'yellow', 'orange', 'pink', 'purple', 'red'):
            self.assertEqual(up.validate({'ui_accent': accent}), {'ui_accent': accent})
        with self.assertRaises(ValueError): up.validate({'ui_accent': 'teal'})
        with self.assertRaises(ValueError): up.validate({'ui_accent': '#ff0000'})

    def test_font_names_are_safe_for_css(self):
        self.assertEqual(up.validate({'ui_font': 'Segoe UI'}), {'ui_font': 'Segoe UI'})
        self.assertEqual(up.validate({'ui_chat_font': '  Times   New Roman '}), {'ui_chat_font': 'Times New Roman'})
        self.assertEqual(up.validate({'ui_font': ''}), {'ui_font': ''})
        for bad in ('Arial"; color:red', 'x{}', 'a\\b', 'A' * 65, 'Font;', "It's", 12, None):
            with self.assertRaises(ValueError, msg=repr(bad)): up.validate({'ui_font': bad})

    def test_code_font_size_range(self):
        self.assertEqual(up.validate({'ui_code_font_size': 11}), {'ui_code_font_size': 11})
        self.assertEqual(up.validate({'ui_code_font_size': 18}), {'ui_code_font_size': 18})
        for bad in (10, 19, '13', 13.5, True):
            with self.assertRaises(ValueError): up.validate({'ui_code_font_size': bad})

    def test_read_drops_bad_saved_values(self):
        prefs = up.read({'ui_font': 'Bad"Font', 'ui_code_font_size': 99, 'ui_accent': 'purple'})
        self.assertEqual(prefs['ui_font'], '')
        self.assertEqual(prefs['ui_code_font_size'], 13)
        self.assertEqual(prefs['ui_accent'], 'purple')

    def test_list_system_fonts_slot_and_contract(self):
        tree = ast.parse((SOURCE / 'app.py').read_text(encoding='utf-8'))
        names = {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        self.assertIn('listSystemFonts', names)
        self.assertIn("M('listSystemFonts'", (SOURCE / 'contracts' / 'bridge.py').read_text(encoding='utf-8'))
        self.assertIn('"listSystemFonts"', (SOURCE / 'frontend-source' / 'src' / 'contracts.generated.js').read_text(encoding='utf-8'))

    def test_list_system_fonts_runs_offscreen(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        try:
            from PySide6.QtGui import QGuiApplication, QFontDatabase
        except ImportError:
            self.skipTest('PySide6 not available')
        app = QGuiApplication.instance() or QGuiApplication([])
        self.assertIsNotNone(app)
        safe = []
        for family in QFontDatabase.families():
            if family[:1] in '@.': continue
            try: safe.append(up.font_name(family))
            except ValueError: pass
        self.assertTrue(all('"' not in f and ';' not in f for f in safe))
        json.dumps(safe)


if __name__ == '__main__':
    unittest.main()
