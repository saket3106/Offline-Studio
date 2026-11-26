"""Safety net for the whole test suite: a test must never act on the PC it runs on.

Imported before any `tests.test_*` module. Locking, suspending, signing out, shutting down and injected
key presses are replaced with calls that fail loudly, so a test that forgets a fake cannot touch the
real session. (A test did exactly that: it approved "lock my pc" and locked the PC on every release.)
"""
import ctypes
import os
import subprocess
import sys

BLOCKED = []


def _refuse(action):
    def stub(*_args, **_kwargs):
        BLOCKED.append(action)
        raise RuntimeError(f"Blocked in tests: {action}. Inject a fake instead.")
    return stub


if sys.platform == "win32":
    ctypes.windll.user32.LockWorkStation = _refuse("lock the PC")
    ctypes.windll.user32.ExitWindowsEx = _refuse("sign out or shut down")
    ctypes.windll.user32.keybd_event = _refuse("press a real key")
    ctypes.windll.powrprof.SetSuspendState = _refuse("suspend the PC")

_popen_init = subprocess.Popen.__init__


def _guarded_popen(self, args, *rest, **kwargs):
    first = args[0] if isinstance(args, (list, tuple)) and args else str(args).split(" ")[0]
    if os.path.basename(str(first)).lower().removesuffix(".exe") in {"shutdown", "logoff", "tsdiscon"}:
        _refuse("run a shutdown or sign-out command")()
    _popen_init(self, args, *rest, **kwargs)


subprocess.Popen.__init__ = _guarded_popen
