"""First-run welcome flag and the pure-black work panel (2026-11-28)."""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from ui_preferences import DEFAULTS, read, validate

S = Path(__file__).resolve().parents[1]
CSS = S / 'frontend-source' / 'src'


class WelcomeFlagTests(unittest.TestCase):
    def test_fresh_and_older_configs_read_pending(self):
        self.assertEqual(DEFAULTS['ui_welcome'], 'pending')
        self.assertEqual(read({})['ui_welcome'], 'pending')
        self.assertEqual(read({'ui_welcome': 'done'})['ui_welcome'], 'done')
        self.assertEqual(read({'ui_welcome': 'later'})['ui_welcome'], 'pending')

    def test_only_pending_and_done_are_accepted(self):
        self.assertEqual(validate({'ui_welcome': 'done'}), {'ui_welcome': 'done'})
        for bad in ('', 'skip', True, 1):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate({'ui_welcome': bad})

    def test_reset_appearance_never_brings_the_welcome_back(self):
        src = (S / 'app.py').read_text(encoding='utf-8')
        self.assertIn("json.dumps({k:v for k,v in DEFAULTS.items() if k!='ui_welcome'})", src)


class AmoledPanelTests(unittest.TestCase):
    """Owner 2026-11-28: dark is AMOLED black, not graphite. The work panel is #000000 too; only surfaces are raised."""

    def test_dark_work_panel_is_true_black(self):
        theme = (CSS / 'theme.css').read_text(encoding='utf-8')
        dark = theme.split(':root[data-theme="light"]')[0]
        self.assertIn('--bg-panel: #000000;', dark)
        self.assertIn('--bg-canvas: #000000 !important;', dark)
        workbench = (CSS / 'workbench.css').read_text(encoding='utf-8')
        self.assertIn('--bg-canvas: var(--bg-panel); --canvas: 0 0 0; --bg-app: 0 0 0;', workbench)
        self.assertNotIn('17 17 17', workbench)
        # parity.css loads after theme.css and once greyed the sidebar and Settings frame (#0B0B0B).
        parity = (CSS / 'parity.css').read_text(encoding='utf-8').split('/* ---------- Midnight Black */')[1].split('}')[0]
        self.assertIn('--bg-sidebar: #000000 !important;', parity)
        self.assertIn('--sidebar: 0 0 0 !important;', parity)


if __name__ == '__main__':
    unittest.main()
