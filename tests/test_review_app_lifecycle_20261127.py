"""Review fix BUG-016: a wake-word server that never answers is stopped, not left running."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import app


class _Process:
    def __init__(self, exit_code=None):
        self.code = exit_code
        self.terminated = False

    def poll(self):
        return self.code

    def terminate(self):
        self.terminated = True
        self.code = 1

    def wait(self, timeout=None):
        return self.code

    def kill(self):
        self.code = 1


class WakeServerTimeoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        model = Path(self.tmp.name, 'ggml-tiny.en.bin')
        model.write_bytes(b'x')
        self.server = Path(self.tmp.name, 'whisper-server.exe')
        patches = [mock.patch.object(app, 'wake_model_path', return_value=model),
                   mock.patch.object(app, 'tie_child_to_app', lambda process: None),
                   mock.patch.object(app, 'DATA_DIR', Path(self.tmp.name))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(app._WAKE_WHISPER.update, process=None, port=None, model=None)

    def test_timeout_stops_the_server(self):
        process = _Process()
        with mock.patch.object(app.subprocess, 'Popen', return_value=process):
            with self.assertRaises(RuntimeError):
                app.ensure_wake_whisper({}, self.server, timeout=0.2)
        self.assertTrue(process.terminated)
        self.assertIsNone(app._WAKE_WHISPER['process'])

    def test_crash_while_loading_clears_the_record(self):
        process = _Process(exit_code=3)
        with mock.patch.object(app.subprocess, 'Popen', return_value=process):
            with self.assertRaises(RuntimeError):
                app.ensure_wake_whisper({}, self.server, timeout=0.2)
        self.assertIsNone(app._WAKE_WHISPER['process'])


if __name__ == '__main__':
    unittest.main()
