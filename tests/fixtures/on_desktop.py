"""python on_desktop.py DESKTOP SCRIPT: run SCRIPT on another Windows desktop (subprocess cannot name one) and pass its output on."""
import ctypes
import msvcrt
import os
import subprocess
import sys
from ctypes import wintypes as w


class STARTUPINFO(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR), ("x", w.DWORD), ("y", w.DWORD), ("xs", w.DWORD), ("ys", w.DWORD),
                ("xc", w.DWORD), ("yc", w.DWORD), ("fill", w.DWORD), ("flags", w.DWORD), ("show", w.WORD), ("cb2", w.WORD), ("r2", ctypes.c_void_p),
                ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE)]


class PROCESS(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


k = ctypes.WinDLL("kernel32", use_last_error=True)
read, write = os.pipe()
os.set_inheritable(write, True)
out = msvcrt.get_osfhandle(write)
info, made = STARTUPINFO(), PROCESS()
info.cb, info.desktop, info.flags, info.stdout, info.stderr = ctypes.sizeof(info), sys.argv[1], 0x100, out, out
line = ctypes.create_unicode_buffer(subprocess.list2cmdline([sys.executable, "-B", *sys.argv[2:]]))
if not k.CreateProcessW(None, line, None, None, True, 0x08000000, None, None, ctypes.byref(info), ctypes.byref(made)):
    sys.exit("could not start on that desktop: " + str(ctypes.get_last_error()))
os.close(write)
with os.fdopen(read, "r", encoding="utf-8", errors="replace") as pipe:
    for text in pipe:
        print(text, end="", flush=True)
k.WaitForSingleObject(made.process, 5000)
