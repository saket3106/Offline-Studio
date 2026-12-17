"""Opening Offline Studio again while the last copy is still stopping its engines (2026-12-18).

The window is hidden at once on close, the engines stop after that. A second launch found the data lock taken, asked the
closing copy to come forward and exited: the click did nothing. Two real processes on a temporary data folder.
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

SRC = Path(__file__).resolve().parents[1]
CHILD = r"""
import sys
from PySide6.QtCore import QCoreApplication
application = QCoreApplication(sys.argv)
import app
print('READY', flush=True)
result = app.claim_single_instance(sys.argv[1], wait_ms=100)
print('OWNER' if result else 'HANDED_OVER', flush=True)
"""


class ReopenWhileClosingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.qt = QCoreApplication.instance() or QCoreApplication(sys.argv)
        import app
        cls.app = app

    def child(self, folder):
        env = dict(os.environ, QT_QPA_PLATFORM='offscreen', OFFLINE_GPT_DATA_DIR=folder)
        process = subprocess.Popen([sys.executable, '-c', CHILD, folder], cwd=SRC, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True)
        self.addCleanup(process.stdout.close)
        self.addCleanup(lambda: process.poll() is None and process.kill())
        self.assertEqual(process.stdout.readline().strip(), 'READY')
        return process

    def test_the_new_launch_waits_for_the_closing_copy_and_opens(self):
        with tempfile.TemporaryDirectory() as folder:
            lock, server = self.app.claim_single_instance(folder, on_activate=lambda: None)
            process = self.child(folder)
            time.sleep(3)  # the window's thread is busy stopping engines: no events are handled
            server.close(); lock.unlock()
            self.assertEqual(process.stdout.readline().strip(), 'OWNER')
            process.wait(20)

    def test_a_copy_that_says_it_is_closing_is_waited_for(self):
        with tempfile.TemporaryDirectory() as folder:
            shown = []
            lock, server = self.app.claim_single_instance(folder, on_activate=lambda: shown.append(1))
            self.app.leave_single_instance((lock, server))
            process = self.child(folder)
            until = time.monotonic() + 2
            while time.monotonic() < until:
                self.qt.processEvents(); time.sleep(.02)
            self.assertIsNone(process.poll())
            lock.unlock()
            self.assertEqual(process.stdout.readline().strip(), 'OWNER')
            self.assertEqual(shown, [])
            process.wait(20)

    def test_a_shutdown_that_hangs_is_ended(self):
        ended = []
        timer = self.app.end_stuck_shutdown(.05, ended.append)
        timer.join(5)
        self.assertEqual(ended, [0])

    def test_the_engine_is_stopped_without_the_three_second_wait(self):
        import integrated_runtime
        process = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdin=subprocess.DEVNULL,
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        started = time.monotonic()
        integrated_runtime._LocalLlamaServer._end_process(process, None, True)
        self.assertIsNotNone(process.poll())
        self.assertLess(time.monotonic() - started, 2.5)


if __name__ == '__main__':
    unittest.main()
