"""The test suite itself must not be able to lock, suspend, sign out or shut down the PC."""
import ctypes
import subprocess
import sys
import unittest

import pc_control
import tests


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class SuiteSafety(unittest.TestCase):
    def test_real_lock_and_suspend_are_blocked(self):
        for call in (lambda: pc_control.PCControl().lock(), lambda: ctypes.windll.powrprof.SetSuspendState(0, 0, 0),
                     lambda: pc_control.PCControl().combo([0x5B, 0x44])):
            with self.assertRaisesRegex(RuntimeError, "Blocked in tests"):
                call()

    def test_private_user32_handles_are_blocked(self):
        user32 = ctypes.WinDLL("user32")
        for name in ("LockWorkStation", "keybd_event", "ExitWindowsEx", "SendInput"):
            with self.assertRaisesRegex(RuntimeError, "Blocked in tests"):
                getattr(user32, name)()
        self.assertTrue(user32.GetForegroundWindow)

    def test_shutdown_commands_are_blocked(self):
        for command in (["shutdown", "/a"], [r"C:\Windows\System32\logoff.exe"]):
            with self.assertRaisesRegex(RuntimeError, "Blocked in tests"):
                subprocess.run(command)
        self.assertTrue(tests.BLOCKED)


if __name__ == "__main__":
    unittest.main()
