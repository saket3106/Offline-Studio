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


_DANGEROUS = {
    "user32": {"LockWorkStation": "lock the PC", "ExitWindowsEx": "sign out or shut down",
               "keybd_event": "press a real key", "SendInput": "press a real key"},
    "powrprof": {"SetSuspendState": "suspend the PC"},
    # The mixer: a test must never lower or restore a real app's volume (pc_control.MediaWatcher).
    "ole32": {"CoCreateInstance": "change another app's volume"},
}

if sys.platform == "win32":
    ctypes.windll.user32.LockWorkStation = _refuse("lock the PC")
    ctypes.windll.user32.ExitWindowsEx = _refuse("sign out or shut down")
    ctypes.windll.user32.keybd_event = _refuse("press a real key")
    ctypes.windll.powrprof.SetSuspendState = _refuse("suspend the PC")

    class _GuardedWinDLL(ctypes.WinDLL):
        """Private handles (ctypes.WinDLL("user32")) are guarded too: pc_control loads its own (2026-11-27,
        a test locked the PC because only the shared ctypes.windll was patched)."""
        def _guarded(self, name):
            library = os.path.basename(str(self.__dict__.get("_name") or "")).lower().removesuffix(".dll")
            action = _DANGEROUS.get(library, {}).get(name) if isinstance(name, str) else None
            return _refuse(action) if action else None

        def __getattr__(self, name):
            if name.startswith("_"):
                raise AttributeError(name)
            stub = self._guarded(name)
            if stub:
                setattr(self, name, stub)
                return stub
            return super().__getattr__(name)

        def __getitem__(self, name):
            return self._guarded(name) or super().__getitem__(name)

    ctypes.WinDLL = _GuardedWinDLL

_popen_init = subprocess.Popen.__init__


def _guarded_popen(self, args, *rest, **kwargs):
    first = args[0] if isinstance(args, (list, tuple)) and args else str(args).split(" ")[0]
    if os.path.basename(str(first)).lower().removesuffix(".exe") in {"shutdown", "logoff", "tsdiscon"}:
        _refuse("run a shutdown or sign-out command")()
    _popen_init(self, args, *rest, **kwargs)


subprocess.Popen.__init__ = _guarded_popen
