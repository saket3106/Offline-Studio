"""Only one Offline Studio per data folder (2026-11-29).

A second launch used to open the same chat database and run stop_orphaned_helpers, which kills the first copy's
model servers mid-answer. Now the second launch asks the first to show its window and exits before anything else.
Exercised with two real processes on a temporary data folder (never the owner's UserData).
"""
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1]
CHILD = r"""
import sys
from PySide6.QtCore import QCoreApplication
application = QCoreApplication(sys.argv)
import app
result = app.claim_single_instance(sys.argv[1], wait_ms=100)
print('OWNER' if result else 'HANDED_OVER', flush=True)
"""


class SingleInstanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PySide6.QtCore import QCoreApplication
        cls.qt = QCoreApplication.instance() or QCoreApplication(sys.argv)
        import app
        cls.app = app

    def child(self, folder):
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen", OFFLINE_GPT_DATA_DIR=folder)
        process = subprocess.Popen([sys.executable, "-c", CHILD, folder], cwd=SRC, env=env, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True)
        deadline = time.monotonic() + 90
        while process.poll() is None and time.monotonic() < deadline:
            self.qt.processEvents()  # lets the owner's QLocalServer accept the activation
            time.sleep(0.02)
        if process.poll() is None:
            process.kill()
            self.fail("child did not finish")
        for _ in range(20):
            self.qt.processEvents()
            time.sleep(0.01)
        return process.stdout.read().strip().splitlines()[-1]

    def test_second_launch_hands_over_and_activates_the_first(self):
        with tempfile.TemporaryDirectory() as folder:
            activated = []
            owner = self.app.claim_single_instance(folder, on_activate=lambda: activated.append(1))
            self.assertIsNotNone(owner)
            self.assertEqual(self.child(folder), "HANDED_OVER")
            self.assertTrue(activated, "the running copy was not asked to show its window")
            lock, server = owner
            server.close()
            lock.unlock()

    def test_lock_is_free_again_after_the_owner_exits(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.child(folder), "OWNER")  # the child exited, so its lock is stale
            owner = self.app.claim_single_instance(folder)
            self.assertIsNotNone(owner)
            owner[1].close()
            owner[0].unlock()

    def test_names_differ_per_data_folder(self):
        self.assertNotEqual(self.app.single_instance_name("C:/a"), self.app.single_instance_name("C:/b"))
        self.assertEqual(self.app.single_instance_name("C:/A"), self.app.single_instance_name("c:/a"))

    def test_guard_runs_before_helpers_are_stopped(self):
        text = (SRC / "app.py").read_text(encoding="utf-8")
        main = text.index("if __name__=='__main__':")
        self.assertLess(text.index("claim_single_instance(DATA_DIR", main), text.index("stop_orphaned_helpers(APP_DIR)", main))


if __name__ == "__main__":
    unittest.main()
