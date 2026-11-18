"""POLISH Step 1 P0: a failed page writes its error to the app log (never silent), capped in size."""
import json
import unittest
from types import SimpleNamespace

import app


class FrontendErrorLogTests(unittest.TestCase):
    def test_view_failure_is_logged_and_capped(self):
        with self.assertLogs('offline_gpt', level='ERROR') as logs:
            result = json.loads(app.DesktopBridge.logFrontendError(SimpleNamespace(), 'TypeError: x\n' + 'y' * 20000))
        self.assertTrue(result['ok'])
        self.assertIn('Frontend view failed: TypeError: x', logs.output[0])
        self.assertLess(len(logs.output[0]), 8200)

    def test_empty_details_still_logs(self):
        with self.assertLogs('offline_gpt', level='ERROR'):
            self.assertTrue(json.loads(app.DesktopBridge.logFrontendError(SimpleNamespace(), None))['ok'])


if __name__ == '__main__':
    unittest.main()
