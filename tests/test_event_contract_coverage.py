"""A4: the "internal mismatch" toast came from an event type the backend emits but the bridge contract did not list
(intelligenceProgress, sent at the start of every chat turn). Every event type literal in the backend must be in the
contract, and contract breaks must reach a persisted app log."""
import ast
import glob
import logging
import os
import re
import tempfile
import unittest

from contracts.bridge import EVENT_BY_TYPE
from contracts.validate import check_event, HUMAN_ERROR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EVENT_NAME = re.compile(r'^[a-z]+[A-Z][A-Za-z]*$')  # events are camelCase; JSON-schema/tool words are lower or snake case
NOT_EVENTS = {'image_url', 'json_object'}


def literal_event_types():
    found = {}
    for path in glob.glob(os.path.join(ROOT, '*.py')) + glob.glob(os.path.join(ROOT, 'contracts', '*.py')):
        tree = ast.parse(open(path, encoding='utf-8').read())
        for node in ast.walk(tree):
            if not isinstance(node, ast.Dict):
                continue
            keys = [k.value if isinstance(k, ast.Constant) else None for k in node.keys]
            if 'type' not in keys:
                continue
            value = node.values[keys.index('type')]
            if isinstance(value, ast.Constant) and isinstance(value.value, str) and EVENT_NAME.match(value.value) and value.value not in NOT_EVENTS:
                found.setdefault(value.value, f'{os.path.basename(path)}:{node.lineno}')
    return found


class EventContractCoverage(unittest.TestCase):
    def test_every_camel_case_event_literal_is_in_the_contract(self):
        missing = {t: where for t, where in literal_event_types().items() if t not in EVENT_BY_TYPE}
        self.assertEqual(missing, {})

    def test_intelligence_progress_shape_passes(self):
        event = {'type': 'intelligenceProgress', 'runId': 'abc', 'chatId': '12', 'stage': 'LOCAL_RETRIEVAL',
                 'detail': 'Searching project knowledge and saved research', 'counts': {'queries': 0}, 'elapsedMs': 2.5}
        self.assertIsNone(check_event(event))

    def test_human_error_has_no_internal_wording(self):
        self.assertNotIn('mismatch', HUMAN_ERROR)


class AppLogTests(unittest.TestCase):
    def test_contract_problems_reach_logs_app_log(self):
        import app
        folder = tempfile.mkdtemp()
        root = logging.getLogger()
        old = [h for h in root.handlers if getattr(h, '_studio_app_log', False)]
        for h in old:
            root.removeHandler(h)
        try:
            handler = app.install_app_log(folder)
            self.assertIsNotNone(handler)
            logging.getLogger('offline_studio.contracts').error('bridge contract: %s', 'event x: missing y')
            handler.flush()
            text = open(os.path.join(folder, 'app.log'), encoding='utf-8').read()
            self.assertIn('bridge contract: event x: missing y', text)
            self.assertIsNone(app.install_app_log(folder))  # installed once
        finally:
            for h in [h for h in root.handlers if getattr(h, '_studio_app_log', False)]:
                root.removeHandler(h); h.close()
            for h in old:
                root.addHandler(h)


if __name__ == '__main__':
    unittest.main()
