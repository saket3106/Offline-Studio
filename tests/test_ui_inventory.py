"""PARITY B1: tools/ui_inventory redaction, summary and diff on synthetic captures (no window needed)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'ui_inventory'))
import diff  # noqa: E402
import inventory  # noqa: E402
import summarize  # noqa: E402


def row(i, parent, role, name='', **extra):
    return {'id': i, 'parent': parent, 'depth': 0, 'role': role, 'name': name, 'offscreen': False, **extra}


class RedactTests(unittest.TestCase):
    def test_history_names_typed_text_and_item_labels_are_hidden(self):
        rows = inventory.redact([
            row(0, -1, 'Window', 'App'),
            row(1, 0, 'Group', 'Today'),
            row(2, 1, 'Hyperlink', 'Trip to Lisbon budget'),
            row(3, 2, 'Text', 'Trip to Lisbon budget'),
            row(4, 0, 'Edit', 'Message input', value='my private draft'),
            row(5, 0, 'Button', 'Actions for Trip to Lisbon budget'),
            row(6, 0, 'Button', 'New chat'),
            row(7, 0, 'Text', 'x' * 61),
        ])
        names = [r['name'] for r in rows]
        self.assertEqual(names[2], '<redacted 21 chars>')
        self.assertEqual(names[3], '<redacted 21 chars>')
        self.assertEqual(rows[4]['value'], '<typed 16 chars>')
        self.assertEqual(names[5], 'Actions for <redacted 21 chars>')
        self.assertEqual(names[6], 'New chat')
        self.assertEqual(names[7], '<redacted 61 chars>')
        self.assertNotIn('Lisbon', json.dumps(rows))


class SummaryAndDiffTests(unittest.TestCase):
    def doc(self, label, elements):
        return {'app': 'x', 'label': label, 'elementCount': len(elements), 'elements': elements, 'png': None}

    def test_summary_lists_controls_with_shortcut_and_state(self):
        text = summarize.render('chatgpt', [self.doc('home', [
            row(0, -1, 'Window', 'App'),
            row(1, 0, 'Button', 'Search chats', acceleratorKey='Ctrl+K'),
            row(2, 0, 'Button', 'Search chats', acceleratorKey='Ctrl+K'),
            row(3, 0, 'CheckBox', 'Temporary', checked='On'),
            row(4, 0, 'Button', 'Hidden', offscreen=True),
        ])])
        self.assertEqual(text.count('| Button | Search chats | Ctrl+K |'), 1)
        self.assertIn('| CheckBox | Temporary |  |  | checked |', text)
        self.assertNotIn('Hidden', text)

    def test_diff_matches_by_name_across_roles_and_aliases(self):
        left = self.doc('home', [row(0, -1, 'Window'), row(1, 0, 'Button', 'Search chats', acceleratorKey='Ctrl+K'),
                                 row(2, 0, 'MenuItem', 'New chat'), row(3, 0, 'Button', 'Library'),
                                 row(4, 0, 'Button', '<redacted 30 chars>')])
        right = self.doc('home', [row(0, -1, 'Window'), row(1, 0, 'Button', 'Search · Ctrl K'),
                                  row(2, 0, 'Button', 'New chat'), row(3, 0, 'Button', 'Knowledge')])
        result = diff.compare(left, right, {'Search chats': 'Search'})
        self.assertEqual(result['matched'], 2)
        self.assertEqual(result['onlyLeft'], [('Button', 'library')])
        self.assertEqual(result['onlyRight'], [('Button', 'knowledge')])
        self.assertEqual(result['shortcuts'], [('search', 'Ctrl+K', '')])

    def test_report_names_one_sided_states(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / 'inventory'
            for app, label in (('chatgpt', 'home'), ('chatgpt', 'scheduled'), ('offline_studio', 'home')):
                (root / app).mkdir(parents=True, exist_ok=True)
                (root / app / f'{label}.json').write_text(json.dumps(self.doc(label, [row(0, -1, 'Window')])), encoding='utf-8')
            self.assertEqual(diff.main(['--root', str(root)]), 0)
            report = (Path(folder) / 'PARITY_DIFF.md').read_text(encoding='utf-8')
            self.assertIn('| scheduled | captured | not captured |', report)
            self.assertEqual(summarize.main(['--root', str(root)]), 0)
            self.assertTrue((Path(folder) / 'CHATGPT_INVENTORY.md').exists())


class MotionTests(unittest.TestCase):
    def test_first_burst_ends_after_a_quiet_gap(self):
        import motion
        times = [i * 10.0 for i in range(60)]
        changes = [0.0] * 60
        for i in range(10, 27):changes[i] = 0.02   # 100..260 ms: the transition
        changes[50] = 0.02                           # a later, separate change is ignored
        self.assertEqual(motion.first_burst(times, changes, quiet_ms=150),
                         {'onsetMs': 100.0, 'settleMs': 260.0, 'durationMs': 160.0})
        self.assertIsNone(motion.first_burst(times, [0.0] * 60, quiet_ms=150))


if __name__ == '__main__':
    unittest.main()
