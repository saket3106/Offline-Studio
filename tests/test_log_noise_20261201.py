"""Recurring log warnings that were not faults (DECISIONS 2026-12-01 "Diagnostics round 2").

- The vision projector correction was only kept in memory, so the mismatch was re-detected and
  warned at every launch (99 times in app.log). It is now saved once, only over the mismatched file.
- A Stop or voice interrupt that races the stream reader was logged as a stream failure (WinError 10053)."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import integrated_runtime as ir


def engine(conflicts):
    obj = ir.EngineManager.__new__(ir.EngineManager); obj.cfg = {}
    obj._vision_pair_review = lambda model, projector: {'conflict': 'wrong family' if projector.name in conflicts else '', 'error': ''}
    return obj


class ProjectorCorrectionIsSavedTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(); self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name).resolve(); self.model = self.d / 'Qwen3VL-8B-Instruct-Q4_K_M.gguf'
        for name in (self.model.name, 'mmproj-F16.gguf', 'mmproj-Qwen3VL-8B-Instruct-F16.gguf'):
            (self.d / name).write_bytes(b'gguf')
        self.wrong = self.d / 'mmproj-F16.gguf'; self.right = self.d / 'mmproj-Qwen3VL-8B-Instruct-F16.gguf'

    def test_the_mismatched_saved_setting_is_replaced_once(self):
        saved = {'vision_projector': str(self.wrong), 'other': 1}
        with patch.object(ir, 'load_config', return_value=dict(saved)), patch.object(ir, 'save_config') as save:
            self.assertEqual(engine({'mmproj-F16.gguf'})._matching_projector(self.model, self.wrong), self.right)
        save.assert_called_once_with({'vision_projector': str(self.right), 'other': 1})

    def test_a_different_saved_setting_is_never_overwritten(self):
        with patch.object(ir, 'load_config', return_value={'vision_projector': str(self.d / 'other.gguf')}), \
             patch.object(ir, 'save_config') as save:
            engine({'mmproj-F16.gguf'})._matching_projector(self.model, self.wrong)
        save.assert_not_called()


class UserStopIsNotAStreamFailureTests(unittest.TestCase):
    def test_cancelled_stream_errors_are_logged_as_a_stop(self):
        source = (Path(ir.__file__)).read_text(encoding='utf-8')
        stop = source.index('if stream_error and cancel_event is not None and cancel_event.is_set():')
        warn = source.index('Local GPT-OSS stream ended after producing')
        self.assertLess(stop, warn)
        self.assertIn('_runtime_logger.info("Local stream stopped by the user', source[stop:warn])


if __name__ == '__main__':
    unittest.main()
