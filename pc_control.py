"""Typed, allowlisted PC controls for the local assistant (Windows).

No shell or general command runner: every tool has fixed, validated arguments, and each one
declares a risk tier. "low" tools may run immediately when the user enables that; "confirm"
tools always need the user's approval first. Nothing here touches the network.
"""
from __future__ import annotations

import base64
import ctypes
import datetime as _dt
import os
import re
import subprocess
import threading
import time
from collections import deque
from pathlib import Path

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_WINRT_ASYNC = """
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.IsGenericMethodDefinition -and
    $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation'+[char]96+'1'
} | Select-Object -First 1
function Await-WinRTResult($operation, [Type]$type) {
    $task = $asTask.MakeGenericMethod($type).Invoke($null, @($operation))
    if (-not $task.Wait(4000)) { throw 'Windows request timed out.' }
    return $task.Result
}
"""

# Virtual-key codes for media/volume keys (sent like a keyboard would).
VK = {"play_pause": 0xB3, "next": 0xB0, "previous": 0xB1, "stop": 0xB2, "mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF}

SETTINGS_PAGES = {
    "wifi": "ms-settings:network-wifi", "network": "ms-settings:network", "bluetooth": "ms-settings:bluetooth",
    "display": "ms-settings:display", "night light": "ms-settings:nightlight", "sound": "ms-settings:sound",
    "battery": "ms-settings:batterysaver", "power": "ms-settings:powersleep", "update": "ms-settings:windowsupdate",
    "apps": "ms-settings:appsfeatures", "notifications": "ms-settings:notifications", "privacy": "ms-settings:privacy",
    "storage": "ms-settings:storagesense", "personalization": "ms-settings:personalization", "gaming": "ms-settings:gaming-gamemode",
    "mouse": "ms-settings:mousetouchpad", "keyboard": "ms-settings:typing", "date and time": "ms-settings:dateandtime",
    "accounts": "ms-settings:yourinfo", "default apps": "ms-settings:defaultapps", "settings": "ms-settings:",
}
SETTINGS_ALIASES = {"wi-fi": "wifi", "wireless": "wifi", "internet": "network", "brightness": "display", "volume": "sound",
                    "audio": "sound", "updates": "update", "windows update": "update", "game mode": "gaming", "time": "date and time"}


# Sites people name like apps ("open youtube"). Used only when no installed app matches the name.
KNOWN_SITES = {
    "youtube": "https://www.youtube.com", "yt": "https://www.youtube.com", "gmail": "https://mail.google.com",
    "google": "https://www.google.com", "google maps": "https://maps.google.com", "maps": "https://maps.google.com",
    "google drive": "https://drive.google.com", "drive": "https://drive.google.com", "github": "https://github.com",
    "whatsapp web": "https://web.whatsapp.com", "instagram": "https://www.instagram.com", "facebook": "https://www.facebook.com",
    "twitter": "https://x.com", "x": "https://x.com", "linkedin": "https://www.linkedin.com", "reddit": "https://www.reddit.com",
    "netflix": "https://www.netflix.com", "amazon": "https://www.amazon.in", "flipkart": "https://www.flipkart.com",
    "wikipedia": "https://www.wikipedia.org", "outlook": "https://outlook.live.com", "hotstar": "https://www.hotstar.com",
    "prime video": "https://www.primevideo.com", "spotify web": "https://open.spotify.com",
}

DANGEROUS_DOWNLOAD_EXTS = {".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".jar", ".lnk", ".scr", ".com", ".reg", ".pif", ".hta"}


def _known_folders() -> dict:
    home = Path(os.environ.get("USERPROFILE", str(Path.home())))
    return {"downloads": home / "Downloads", "documents": home / "Documents", "desktop": home / "Desktop", "pictures": home / "Pictures",
            "music": home / "Music", "videos": home / "Videos", "home": home}


FOLDER_ALIASES = {"download": "downloads", "document": "documents", "my documents": "documents", "photos": "pictures",
                  "images": "pictures", "picture": "pictures", "video": "videos", "movies": "videos", "user folder": "home"}


CLIPBOARD_SHOW_CHARS = 600
CLIPBOARD_MAX_CHARS = 100_000


def _win32():
    """Private WinDLL handles with 64-bit-safe signatures (never mutates the shared ctypes.windll)."""
    from ctypes import wintypes as w
    u = ctypes.WinDLL("user32", use_last_error=True); k = ctypes.WinDLL("kernel32", use_last_error=True)
    u.OpenClipboard.argtypes = [w.HWND]; u.OpenClipboard.restype = w.BOOL
    u.GetClipboardData.argtypes = [w.UINT]; u.GetClipboardData.restype = ctypes.c_void_p
    u.SetClipboardData.argtypes = [w.UINT, ctypes.c_void_p]; u.SetClipboardData.restype = ctypes.c_void_p
    u.GetWindowTextLengthW.argtypes = [w.HWND]; u.GetWindowTextW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]
    u.IsWindowVisible.argtypes = [w.HWND]; u.IsIconic.argtypes = [w.HWND]; u.GetWindow.argtypes = [w.HWND, w.UINT]; u.GetWindow.restype = w.HWND
    u.GetWindowLongW.argtypes = [w.HWND, ctypes.c_int]; u.GetWindowThreadProcessId.argtypes = [w.HWND, ctypes.POINTER(w.DWORD)]
    u.ShowWindow.argtypes = [w.HWND, ctypes.c_int]; u.SetForegroundWindow.argtypes = [w.HWND]; u.GetForegroundWindow.restype = w.HWND
    u.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]; u.PostMessageW.restype = w.BOOL
    u.IsWindow.argtypes = [w.HWND]; u.IsWindow.restype = w.BOOL
    u.GetClassNameW.argtypes = [w.HWND, w.LPWSTR, ctypes.c_int]; u.GetClassNameW.restype = ctypes.c_int
    u.EnumWindows.argtypes = [ctypes.c_void_p, w.LPARAM]; u.EnumWindows.restype = w.BOOL
    u.keybd_event.argtypes = [w.BYTE, w.BYTE, w.DWORD, ctypes.c_size_t]; u.keybd_event.restype = None
    u.LockWorkStation.argtypes = []; u.LockWorkStation.restype = w.BOOL
    k.GlobalAlloc.argtypes = [w.UINT, ctypes.c_size_t]; k.GlobalAlloc.restype = ctypes.c_void_p
    k.GlobalLock.argtypes = [ctypes.c_void_p]; k.GlobalLock.restype = ctypes.c_void_p
    k.GlobalUnlock.argtypes = [ctypes.c_void_p]; k.GlobalFree.argtypes = [ctypes.c_void_p]
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]; k.OpenProcess.restype = w.HANDLE
    k.QueryFullProcessImageNameW.argtypes = [w.HANDLE, w.DWORD, w.LPWSTR, ctypes.POINTER(w.DWORD)]; k.CloseHandle.argtypes = [w.HANDLE]
    return u, k


def _open_clipboard(u):
    for _ in range(10):  # another app may hold the clipboard for a moment
        if u.OpenClipboard(None):
            return
        time.sleep(0.03)
    raise RuntimeError("The clipboard is busy in another app; try again in a moment.")


def win_clipboard_get() -> str:
    u, k = _win32(); _open_clipboard(u)
    try:
        handle = u.GetClipboardData(13)  # CF_UNICODETEXT
        if not handle:
            return ""
        ptr = k.GlobalLock(handle)
        try:
            return ctypes.wstring_at(ptr) if ptr else ""
        finally:
            k.GlobalUnlock(handle)
    finally:
        u.CloseClipboard()


def win_clipboard_set(text: str) -> None:
    u, k = _win32(); data = ctypes.create_unicode_buffer(text)
    size = ctypes.sizeof(data)
    handle = k.GlobalAlloc(0x0002, size)  # GMEM_MOVEABLE
    if not handle:
        raise RuntimeError("Not enough memory to copy that.")
    ptr = k.GlobalLock(handle); ctypes.memmove(ptr, data, size); k.GlobalUnlock(handle)
    _open_clipboard(u)
    try:
        u.EmptyClipboard()
        if not u.SetClipboardData(13, handle):
            k.GlobalFree(handle); raise RuntimeError("Windows refused the clipboard update.")
    finally:
        u.CloseClipboard()


def win_list_windows() -> list[dict]:
    """Visible top-level app windows (what Alt+Tab shows), newest z-order first."""
    from ctypes import wintypes as w
    u, k = _win32(); out = []
    try:
        dwm = ctypes.WinDLL("dwmapi"); dwm.DwmGetWindowAttribute.argtypes = [w.HWND, w.DWORD, ctypes.c_void_p, w.DWORD]
    except OSError:
        dwm = None

    def process_name(hwnd):
        pid = w.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = k.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024); size = w.DWORD(1024)
            return Path(buf.value).stem if k.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)) else ""
        finally:
            k.CloseHandle(handle)

    @ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)
    def visit(hwnd, _):
        if not u.IsWindowVisible(hwnd) or u.GetWindow(hwnd, 4) or u.GetWindowLongW(hwnd, -20) & 0x80:  # owned or tool window
            return True
        if dwm is not None:
            cloaked = w.DWORD()
            if dwm.DwmGetWindowAttribute(hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked)) == 0 and cloaked.value:
                return True  # suspended Store apps and windows on other virtual desktops
        length = u.GetWindowTextLengthW(hwnd)
        if length:
            buf = ctypes.create_unicode_buffer(length + 1); u.GetWindowTextW(hwnd, buf, length + 1)
            if buf.value.strip() and buf.value not in {"Program Manager", "Windows Input Experience"}:
                cls_buf = ctypes.create_unicode_buffer(256)
                u.GetClassNameW(hwnd, cls_buf, 256)
                out.append({"handle": int(hwnd), "title": buf.value.strip(), "process": process_name(hwnd), "class": cls_buf.value.strip(), "minimized": bool(u.IsIconic(hwnd))})
        return True

    u.EnumWindows(visit, 0)
    return out


def win_focus_window(handle: int) -> bool:
    u, _ = _win32()
    if u.IsIconic(handle):
        u.ShowWindow(handle, 9)  # SW_RESTORE
    # Windows only lets the foreground app hand focus over; a tap of Alt marks this as user input.
    u.keybd_event(0x12, 0, 0, 0); u.keybd_event(0x12, 0, 2, 0)
    if not u.SetForegroundWindow(handle):
        return False
    # Windows says yes and may still only blink the taskbar button: look which window is in front.
    ends = time.monotonic() + .5
    while True:
        front = u.GetForegroundWindow()
        if front == handle or front and _window_pid(u, front) == _window_pid(u, handle):  # a dialog of the same program counts
            return True
        if time.monotonic() >= ends:
            return False
        time.sleep(.03)


def _window_pid(u, handle) -> int:
    from ctypes import wintypes as w
    pid = w.DWORD(); u.GetWindowThreadProcessId(handle, ctypes.byref(pid))
    return int(pid.value)


def win_close_window(handle: int) -> bool:
    """Posts WM_CLOSE (0x0010) to the window handle, allowing graceful exit without killing the process."""
    u, _ = _win32()
    return bool(u.PostMessageW(handle, 0x0010, 0, 0))


def win_is_window(handle: int) -> bool:
    """Is the window still on screen? A window hidden to the tray (Steam, Discord) counts as closed."""
    u, _ = _win32()
    return bool(u.IsWindow(handle)) and bool(u.IsWindowVisible(handle))


# ---------------------------------------------------------------- other apps' audio (Core Audio sessions)
class _GUID(ctypes.Structure):
    _fields_ = [("Data1", ctypes.c_ulong), ("Data2", ctypes.c_ushort), ("Data3", ctypes.c_ushort), ("Data4", ctypes.c_ubyte * 8)]


def _guid(text: str) -> "_GUID":
    import uuid
    return _GUID.from_buffer_copy(uuid.UUID(text).bytes_le)


_CLSID_MMDEVICE_ENUMERATOR = "BCDE0395-E52F-467C-8E3D-C4579291692E"
_IID_IMMDEVICE_ENUMERATOR = "A95664D2-9614-4F35-A746-DE8DB63617E6"
_IID_SESSION_MANAGER2 = "77AA99A0-1BD6-484F-8BC7-2C654C9A9B6F"
_IID_SESSION_CONTROL2 = "BFB7FF88-7239-4FC9-8FA2-07C950BE9C6D"
_IID_METER = "C02216F6-8C67-4B5B-9D00-D008E73E0064"
_IID_SIMPLE_VOLUME = "87CE5498-68D6-44E5-9215-6DA47EF883D8"


def _vcall(obj, index, argtypes, *args) -> int:
    """Call COM method `index` of the interface pointer `obj` (an int); returns the HRESULT."""
    table = ctypes.cast(ctypes.c_void_p(obj), ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
    fn = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *argtypes)(table[index])
    return fn(ctypes.c_void_p(obj), *args)


def _release(obj):
    if obj:
        try:
            _vcall(obj, 2, ())
        except Exception:
            pass


class AudioSession:
    """One app's audio stream on the default speakers: its process, current peak level and volume."""

    def __init__(self, pid, peak, volume_ptr, key):
        self.pid, self.peak, self._volume, self.key = pid, peak, volume_ptr, key

    def get_volume(self) -> float:
        value = ctypes.c_float()
        if not self._volume or _vcall(self._volume, 4, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(value)) < 0:
            return -1.0
        return float(value.value)

    def set_volume(self, level: float) -> bool:
        if not self._volume:
            return False
        level = max(0.0, min(1.0, float(level)))
        return _vcall(self._volume, 3, (ctypes.c_float, ctypes.c_void_p), level, None) >= 0


def core_audio_sessions(visit):
    """Calls visit([AudioSession, ...]) for the default render device while the COM objects are alive."""
    ole32 = ctypes.WinDLL("ole32")
    ole32.CoInitializeEx(None, 0)  # multithreaded; an already-initialized thread just keeps its mode
    enumerator, device, manager, sessions = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    held, out = [], []
    try:
        clsid, iid = _guid(_CLSID_MMDEVICE_ENUMERATOR), _guid(_IID_IMMDEVICE_ENUMERATOR)
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid), ctypes.byref(enumerator)) < 0:
            return visit([])
        P = ctypes.POINTER(ctypes.c_void_p)
        if _vcall(enumerator.value, 4, (ctypes.c_int, ctypes.c_int, P), 0, 1, ctypes.byref(device)) < 0:  # eRender, eMultimedia
            return visit([])
        iid_manager = _guid(_IID_SESSION_MANAGER2)
        if _vcall(device.value, 3, (ctypes.POINTER(_GUID), ctypes.c_ulong, ctypes.c_void_p, P),
                  ctypes.byref(iid_manager), 23, None, ctypes.byref(manager)) < 0:
            return visit([])
        if _vcall(manager.value, 5, (P,), ctypes.byref(sessions)) < 0:
            return visit([])
        count = ctypes.c_int()
        _vcall(sessions.value, 3, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(count))
        iid_control2, iid_meter, iid_volume = _guid(_IID_SESSION_CONTROL2), _guid(_IID_METER), _guid(_IID_SIMPLE_VOLUME)
        for i in range(max(0, min(count.value, 64))):
            control, control2, meter, volume = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
            if _vcall(sessions.value, 4, (ctypes.c_int, P), i, ctypes.byref(control)) < 0 or not control.value:
                continue
            held.append(control.value)
            query = lambda iid, target: _vcall(control.value, 0, (ctypes.POINTER(_GUID), P), ctypes.byref(iid), ctypes.byref(target))
            if query(iid_control2, control2) < 0 or not control2.value:
                continue
            held.append(control2.value)
            pid, peak = ctypes.c_ulong(), ctypes.c_float()
            _vcall(control2.value, 14, (ctypes.POINTER(ctypes.c_ulong),), ctypes.byref(pid))
            if query(iid_meter, meter) >= 0 and meter.value:
                held.append(meter.value)
                _vcall(meter.value, 3, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(peak))
            if query(iid_volume, volume) >= 0 and volume.value:
                held.append(volume.value)
            out.append(AudioSession(int(pid.value), float(peak.value), volume.value, f"{pid.value}:{i}"))
        return visit(out)
    finally:
        for obj in reversed(held):
            _release(obj)
        for obj in (sessions, manager, device, enumerator):
            _release(obj.value)


def master_volume(level=None, muted=None):
    """Set (when given) and read the volume of the default speakers: (0..100, muted), or None when Windows does not tell."""
    ole32 = ctypes.WinDLL("ole32"); ole32.CoInitializeEx(None, 0)
    enumerator, device, volume = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    P = ctypes.POINTER(ctypes.c_void_p)
    try:
        clsid, iid = _guid(_CLSID_MMDEVICE_ENUMERATOR), _guid(_IID_IMMDEVICE_ENUMERATOR)
        if ole32.CoCreateInstance(ctypes.byref(clsid), None, 23, ctypes.byref(iid), ctypes.byref(enumerator)) < 0:
            return None
        if _vcall(enumerator.value, 4, (ctypes.c_int, ctypes.c_int, P), 0, 1, ctypes.byref(device)) < 0:
            return None
        iid_volume = _guid("5CDF2C82-841E-4546-9722-0CF74078229A")  # IAudioEndpointVolume
        if _vcall(device.value, 3, (ctypes.POINTER(_GUID), ctypes.c_ulong, ctypes.c_void_p, P), ctypes.byref(iid_volume), 23, None, ctypes.byref(volume)) < 0:
            return None
        if level is not None and _vcall(volume.value, 7, (ctypes.c_float, ctypes.c_void_p), max(0.0, min(1.0, level / 100)), None) < 0:
            return None
        if muted is not None and _vcall(volume.value, 14, (ctypes.c_int, ctypes.c_void_p), int(bool(muted)), None) < 0:
            return None
        now, silent = ctypes.c_float(), ctypes.c_int()
        if _vcall(volume.value, 9, (ctypes.POINTER(ctypes.c_float),), ctypes.byref(now)) < 0 or _vcall(volume.value, 15, (ctypes.POINTER(ctypes.c_int),), ctypes.byref(silent)) < 0:
            return None
        return round(now.value * 100), bool(silent.value)
    finally:
        for obj in (volume, device, enumerator):
            _release(obj.value)


def others_audible() -> bool:
    """Does another program make sound at this moment? Raises when Windows does not tell."""
    own = process_tree(os.getpid())
    return core_audio_sessions(lambda sessions: any(s.peak > .001 for s in sessions if s.pid not in own))


def process_tree(root: int) -> set[int]:
    """root and every process it started (Offline Studio's page and speech run in child processes)."""
    from ctypes import wintypes as w

    class ENTRY(ctypes.Structure):
        _fields_ = [("dwSize", w.DWORD), ("cntUsage", w.DWORD), ("th32ProcessID", w.DWORD), ("th32DefaultHeapID", ctypes.c_size_t),
                    ("th32ModuleID", w.DWORD), ("cntThreads", w.DWORD), ("th32ParentProcessID", w.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", w.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateToolhelp32Snapshot.restype = w.HANDLE; k.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [w.HANDLE, ctypes.POINTER(ENTRY)]
    k.CloseHandle.argtypes = [w.HANDLE]
    snap = k.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    parents = {}
    if snap and snap != w.HANDLE(-1).value:
        try:
            entry = ENTRY(); entry.dwSize = ctypes.sizeof(ENTRY)
            ok = k.Process32FirstW(snap, ctypes.byref(entry))
            while ok:
                parents.setdefault(int(entry.th32ParentProcessID), []).append(int(entry.th32ProcessID))
                ok = k.Process32NextW(snap, ctypes.byref(entry))
        finally:
            k.CloseHandle(snap)
    tree, todo = {int(root)}, [int(root)]
    while todo:
        for child in parents.get(todo.pop(), []):
            if child not in tree:
                tree.add(child); todo.append(child)
    return tree


class MediaWatcher:
    """Is another app playing sound (a song in the browser, Spotify)? And lower it while the user speaks.

    A smart speaker hears its own music; while music plays only "Hey Studio" commands count, and the
    music is ducked from the wake word until the reply has been spoken. Offline Studio's own processes
    (its page and speech) never count. The watcher polls the Windows mixer a few times a second; it reads
    levels only, and changes a volume only between duck() and restore(), putting back exactly what it lowered.
    """
    THRESHOLD = 0.004      # peak level that is real sound, not a stream left open in silence
    HANGOVER = 2.5         # seconds a song counts as playing after its last loud moment (quiet passages)
    DUCK_TO = 0.2          # ducked level, as a share of the app's own volume
    MAX_DUCK = 45.0        # never leave music lowered longer than this

    def __init__(self, sessions_fn=None, own_pid=None, clock=time.monotonic, interval=0.35, tree_fn=None):
        self.sessions_fn = sessions_fn or core_audio_sessions
        self.own_pid = int(own_pid or os.getpid())
        self.tree_fn = tree_fn if tree_fn is not None else (process_tree if sessions_fn is None else (lambda root: {root}))
        self.clock, self.interval = clock, interval
        self.last_audible, self.expect_until, self.ducked_at = -1e9, 0.0, 0.0
        self.ducked = {}            # session key -> (original level, level we set)
        self.loud_at = {}           # session key -> last time that app was audible
        self.request = None         # "duck" | "restore"
        self.lock = threading.Lock()
        self._own, self._own_at = {self.own_pid}, -1e9
        self._kick, self._stop = threading.Event(), threading.Event()
        self.thread = None

    # -- queries (cheap; any thread)
    def audible(self) -> bool:
        now = self.clock()
        with self.lock:
            return now - self.last_audible < self.HANGOVER or now < self.expect_until or bool(self.ducked)

    def is_ducked(self) -> bool:
        with self.lock:
            return bool(self.ducked) or self.request == "duck"

    def expect(self, seconds: float = 10.0):
        """Music is about to start (we just opened a song): treat it as playing before the first note."""
        with self.lock:
            self.expect_until = max(self.expect_until, self.clock() + seconds)

    # -- commands (applied on the watcher thread, or inline by poll())
    def duck(self):
        with self.lock:
            self.request = "duck"
        self._kick.set()

    def restore(self):
        with self.lock:
            if not self.ducked and self.request != "duck":
                return
            self.request = "restore"
        self._kick.set()

    def poll(self):
        """One pass over the mixer: note whether others are audible, then apply a pending duck/restore."""
        now = self.clock()
        if now - self._own_at > 10:
            try:
                self._own = set(self.tree_fn(self.own_pid)) | {self.own_pid}
            except Exception:
                self._own = {self.own_pid}
            self._own_at = now

        def visit(sessions):
            others = [s for s in sessions if s.pid and s.pid not in self._own]
            loud = any(s.peak > self.THRESHOLD for s in others)
            for s in others:
                if s.peak > self.THRESHOLD:
                    self.loud_at[s.key] = now
            with self.lock:
                if loud:
                    self.last_audible = now
                request, self.request = self.request, None
                if self.ducked and now - self.ducked_at > self.MAX_DUCK:
                    request = "restore"
            if request == "duck":
                for s in others:
                    if s.key in self.ducked or now - self.loud_at.get(s.key, -1e9) > self.HANGOVER:
                        continue  # only apps that are playing (or just paused between lines) are lowered
                    level = s.get_volume()
                    if level > 0.05:
                        target = round(level * self.DUCK_TO, 4)
                        if s.set_volume(target):
                            with self.lock:
                                self.ducked[s.key] = (level, target); self.ducked_at = now
            elif request == "restore":
                with self.lock:
                    ducked, self.ducked = dict(self.ducked), {}
                for s in others:
                    if s.key in ducked:
                        level, target = ducked[s.key]
                        if abs(s.get_volume() - target) < 0.02:  # the user did not change it meanwhile
                            s.set_volume(level)
            return loud
        try:
            return bool(self.sessions_fn(visit))
        except Exception:
            return False

    # -- background thread
    def start(self):
        if self.thread and self.thread.is_alive():
            return self
        self._stop.clear()
        self.thread = threading.Thread(target=self._loop, name="media-watcher", daemon=True)
        self.thread.start()
        return self

    def _loop(self):
        while not self._stop.is_set():
            self.poll()
            self._kick.wait(self.interval); self._kick.clear()

    def stop(self):
        """Put back anything we lowered, then stop polling."""
        self.restore()
        if self.thread and self.thread.is_alive():
            self._stop.set(); self._kick.set(); self.thread.join(timeout=2)
        if self.ducked:
            self.request = "restore"; self.poll()


_CHROMIUM_BROWSERS = {"chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe"}


def default_browser_exe() -> str | None:
    """The default browser's program when it can open an app window (--app); None for others (Firefox)."""
    try:
        import winreg
        key = r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as handle:
            prog = winreg.QueryValueEx(handle, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\shell\open\command") as handle:
            command = winreg.QueryValueEx(handle, "")[0]
    except (OSError, ImportError):
        return None
    m = re.match(r'\s*"([^"]+)"|\s*(\S+)', command or "")
    exe = (m.group(1) or m.group(2)) if m else ""
    return exe if exe and Path(exe).name.lower() in _CHROMIUM_BROWSERS and Path(exe).is_file() else None


# The player window's title while it still shows YouTube: "<video> - YouTube - Google Chrome" (or just "YouTube").
_PLAYER_TITLE = re.compile(r"(?:^|\s-\s)YouTube(?:\s-\s[^-]+)?$")


class PlayerWindow:
    """Songs play in one browser window that is replaced for each song, instead of a new tab every time
    (dozens of YouTube tabs piled up, 2026-11-27). The window is the default browser's own (same sign-in),
    opened as a normal browser window that stays on screen; only the window this class opened is ever closed,
    and only while it still shows YouTube (the user may have used it for something else).
    Not minimized: in the owner's Chrome a minimized player did not start the song (2026-11-29), and the
    owner asked for YouTube to stay open in Chrome. "Show the video" brings the window to the front."""

    def __init__(self, browser_fn=default_browser_exe, launch=None, windows=None, close=None, fallback=None,
                 sleep=time.sleep, clock=time.monotonic, focus=None):
        self.browser_fn = browser_fn
        self.launch = launch or (lambda argv: subprocess.Popen(argv, close_fds=True))
        self.windows_fn = windows or win_list_windows
        self.close_fn = close or win_close_window
        self.fallback = fallback or getattr(os, "startfile", None)
        self.sleep, self.clock = sleep, clock
        self.focus_fn = focus or win_focus_window
        self.handle, self.process = None, ""
        self.lock = threading.Lock()

    def _ours(self):
        """Our window, if it is still open and still the browser's (a handle can be reused by another app)."""
        if not self.handle:
            return None
        try:
            return next((w for w in self.windows_fn() or [] if w.get("handle") == self.handle
                         and w.get("process", "").casefold() == self.process), None)
        except Exception:
            return None

    def close(self) -> bool:
        with self.lock:
            window, self.handle = self._ours(), None
            if window and _PLAYER_TITLE.search(str(window.get("title", ""))):
                self.close_fn(window["handle"])
                return True
            return False

    def show(self) -> bool:
        """Bring the player window to the front ("show the video")."""
        with self.lock:
            window = self._ours()
            if window:
                self.focus_fn(window["handle"])
            return bool(window)

    def open(self, url: str) -> bool:
        url = str(url)
        exe = self.browser_fn() if url.startswith("https://www.youtube.com/") else None
        if not exe:
            if not self.fallback:
                raise RuntimeError("Opening items is only supported on Windows.")
            self.fallback(url)
            return False
        process = Path(exe).stem.casefold()
        self.close()
        with self.lock:
            before = {w.get("handle") for w in self.windows_fn() or [] if w.get("process", "").casefold() == process}
            self.launch([exe, "--new-window", url])
            deadline = self.clock() + 6.0
            while self.clock() < deadline:
                fresh = [w for w in self.windows_fn() or [] if w.get("process", "").casefold() == process
                         and w.get("handle") not in before]
                if fresh:
                    self.handle, self.process = fresh[0]["handle"], process
                    break
                self.sleep(0.15)
        return True


def match_window(windows: list[dict], name: str) -> dict | None:
    """Best window for a spoken name: process name first ("chrome"), then title words ("budget.xlsx")."""
    q = re.sub(r"\s+", " ", name.strip().lower())
    q = re.sub(r"^(?:the|my)\s+|\s+(?:window|app|application)$", "", q).strip()
    if not q:
        return None
    squashed = q.replace(" ", "")
    best, best_score = None, 0
    for index, win in enumerate(windows):
        proc, title = win.get("process", "").lower(), win.get("title", "").lower()
        score = (100 if proc == squashed else 80 if title == q else 60 if proc.startswith(squashed) or squashed in proc
                 else 50 if re.search(r"(?:^|\W)" + re.escape(q) + r"(?:$|\W)", title) else 30 if q in title else 0)
        if score and score - index * 0.01 > best_score:
            best, best_score = win, score - index * 0.01
    return best


class Tool:
    def __init__(self, name, risk, summary, params, fn):
        self.name, self.risk, self.summary, self.params, self.fn = name, risk, summary, params, fn


# Apps opened by voice this session, spelled as installed: speech recognition is told about them.
RECENT_APP_NAMES: "deque[str]" = deque(maxlen=12)


def foreground_pid() -> int:
    """Process id of the window in front (0 when unknown)."""
    from ctypes import wintypes as w
    try:
        u, _ = _win32()
        hwnd = u.GetForegroundWindow()
        if not hwnd:
            return 0
        pid = w.DWORD(); u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value)
    except Exception:
        return 0


class LiveScreen:
    """Live Screen (owner request 2026-11-27): while switched on, the newest picture of the screen is kept in memory
    so the Assistant can look when asked. One frame only, never written to disk, dropped when switched off.
    Frames are taken only while another app is in front (the last thing the user was looking at)."""

    MAX_AGE = 300.0

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.enabled = False
        self._frame = None
        self._at = 0.0
        self._lock = threading.Lock()

    def start(self):
        with self._lock:
            self.enabled = True

    def stop(self):
        with self._lock:
            self.enabled, self._frame, self._at = False, None, 0.0

    def offer(self, data: bytes) -> bool:
        with self._lock:
            if not self.enabled or not data:
                return False
            self._frame, self._at = bytes(data), self.clock()
            return True

    def latest(self):
        """(jpeg bytes, seconds old) or (None, None)."""
        with self._lock:
            if not self.enabled or self._frame is None or self.clock() - self._at > self.MAX_AGE:
                return None, None
            return self._frame, self.clock() - self._at


class PCControl:
    """Holds the tool implementations. OS access is injectable for tests."""

    def __init__(self, keypress=None, starter=None, runner=None, screenshot=None, notify=None, app_index=None,
                 windows=None, focus=None, clipboard_get=None, clipboard_set=None, intelligence_mode="hybrid",
                 known_folders=None, now_fn=None, power_status_fn=None, reminder_engine=None,
                 close_window=None, is_window=None, player=None, screen_look=None, screen_switch=None, desktop=None):
        self.windows_fn, self.focus_fn = windows or win_list_windows, focus or win_focus_window
        # After opening something, look for its window. Not with an injected starter: nothing real was started then.
        self.checks_windows = starter is None
        self.close_window_fn = close_window or win_close_window
        self.is_window_fn = is_window or win_is_window
        self.clipboard_get, self.clipboard_set = clipboard_get or win_clipboard_get, clipboard_set or win_clipboard_set
        self.keypress = keypress or self._send_key
        # The real speakers can be asked; with injected keys nothing real was pressed, so nothing is checked.
        real = keypress is None and os.name == "nt"
        self.volume_fn, self.audible_fn = (master_volume, others_audible) if real else (None, None)
        self.starter = starter or getattr(os, "startfile", None)
        # Songs reuse one player window on the real PC; tests that inject a starter keep it.
        self.player = player if player is not None else (PlayerWindow(fallback=self.starter) if starter is None and os.name == "nt" else None)
        # announce(text): a voice reply said before a song starts (set by the Assistant for one play_music call).
        self.announce = None
        self.runner = runner or (lambda cmd: subprocess.run(cmd, capture_output=True, text=True, timeout=20, creationflags=CREATE_NO_WINDOW))
        self.screenshot_fn = screenshot
        # Live Screen: screen_look(question) -> answer from the local vision model; screen_switch(on) -> message.
        self.screen_look_fn, self.screen_switch_fn = screen_look, screen_switch
        self.notify = notify or (lambda message: None)
        self.app_index = app_index
        self.intelligence_mode = intelligence_mode or "hybrid"
        self.known_folders_fn = known_folders or _known_folders
        self.now_fn = now_fn or _dt.datetime.now
        self.power_status_fn = power_status_fn
        self.reminder_engine = reminder_engine
        self.last_played = ""
        # name_repair(kind, heard, candidates) -> str: the local model's guess at a misheard name
        # ("Ebit is learns" -> "AP Dhillon"). Set by the Assistant; used only when nothing matched.
        self.name_repair = None
        # Studio Live: the app in front (desktop_control.DesktopControl), or None where this PC has no such thing.
        self.desktop = desktop
        if desktop is not None:
            desktop.cancelled = lambda: bool(getattr(self._turn, "cancel", None) and self._turn.cancel.is_set())
        self.timers: dict[str, threading.Timer] = {}
        self._timer_lock, self._timer_seq = threading.Lock(), 0
        self.tools = {t.name: t for t in self._catalog()}

    # ------------------------------------------------------------------ OS primitives
    @staticmethod
    def _send_key(vk: int):
        user32, _ = _win32()
        user32.keybd_event(vk, 0, 0, 0); user32.keybd_event(vk, 0, 2, 0)

    _turn = threading.local()

    def bind_cancel(self, event):
        """The running request's cancel switch, for the thread that carries it out."""
        self._turn.cancel = event

    def _go(self):
        """Called right before something happens on the PC."""
        event = getattr(self._turn, "cancel", None)
        if event is not None and event.is_set():
            raise RuntimeError("Cancelled.")

    def _start(self, target: str):
        if self.starter is None:
            raise RuntimeError("Opening items is only supported on Windows.")
        self._go()
        self.starter(target)

    WINDOW_WAIT_S = 2.5

    def _handles(self):
        """Handles of the open windows before something is opened; None when windows are not checked here."""
        if not self.checks_windows:
            return None
        try:
            return {w["handle"] for w in self.windows_fn() or []}
        except Exception:
            return None

    def _window_came(self, before, names, wait=None):
        """True when a window for `names` is in front or a new one appeared, False when none did, None when unknown."""
        if before is None:
            return None
        ends = time.monotonic() + (self.WINDOW_WAIT_S if wait is None else wait)
        while True:
            try:
                windows = [w for w in self.windows_fn() or [] if not w.get("minimized")]
            except Exception:
                return None
            if any(w["handle"] not in before for w in windows):
                return True
            if windows and any(match_window(windows[:1], name) for name in names if name):
                return True
            if time.monotonic() >= ends:
                return False
            event = getattr(self._turn, "cancel", None)
            if event is not None:
                if event.wait(.08):
                    return False
            else:
                time.sleep(.08)

    def _sound(self, want: bool, seconds: float):
        """Wait until other programs are audible (or silent) as wanted: True, False after `seconds`, None when unknown."""
        if self.audible_fn is None:
            return None
        ends, quiet_since = time.monotonic() + seconds, None
        while True:
            try:
                now = bool(self.audible_fn())
            except Exception:
                return None
            if now:
                quiet_since = None
                if want:
                    return True
            else:
                quiet_since = quiet_since or time.monotonic()
                if not want and time.monotonic() - quiet_since >= .35:  # a pause between two notes is not silence
                    return True
            if time.monotonic() >= ends:
                return False
            time.sleep(.05)

    def _opened(self, before, names, message, unseen, **more):
        """The result of opening something: confirmed only when its window is there."""
        came = self._window_came(before, names)
        if came is False:
            return {"ok": True, "message": unseen, "confirmed": False, **more}
        return {"ok": True, "message": message, **more, **({"confirmed": True} if came else {})}

    # ------------------------------------------------------------------ tools
    def media(self, action: str):
        act = str(action or "").strip().lower()
        synonyms = {
            "pause": "play_pause", "resume": "play_pause", "play": "play_pause", "play_pause": "play_pause",
            "stop": "stop",
            "next": "next", "skip": "next",
            "previous": "previous", "back": "previous", "replay": "previous", "prev": "previous",
        }
        mapped = synonyms.get(act)
        if not mapped:
            raise ValueError(f"Unknown media action: {action}.")
        last = getattr(self, "last_played", "").strip()
        if act in ("pause", "stop") and self._sound(True, .6) is False:
            # The play/pause key would start what is paused.
            return {"ok": True, "message": "Nothing is playing right now.", "confirmed": True}
        self._go()
        self.keypress(VK[mapped])
        if act in ("pause", "stop"):
            silent = self._sound(False, 2.0)
            if silent is not None:
                done = "Paused" if act == "pause" else "Stopped"
                return {"ok": True, "message": f"{done} ({last})." if silent and last else f"{done}." if silent else f"I sent {act}, but something is still playing.", "confirmed": silent}
        elif act in ("play", "resume"):
            heard = self._sound(True, 2.5)
            if heard is not None:
                return {"ok": True, "message": "Playing." if heard else "I sent play, but I don't hear anything yet.", "confirmed": heard}
        if mapped == "play_pause":
            msg = f"Sent play/pause signal ({last})." if last else "Play/pause sent."
        elif mapped == "next":
            msg = "Next track."
        elif mapped == "previous":
            msg = "Previous track."
        else:
            msg = f"Stopped playback ({last})." if last else "Stopped playback."
        return {"ok": True, "message": msg}

    def volume(self, change: str = "", level: int | None = None):
        done = self._set_volume(change, level) if self.volume_fn is not None else None
        if done is not None:
            return done
        if level is not None:
            level = max(0, min(100, int(level)))
            for _ in range(50): self.keypress(VK["volume_down"])  # each key step is 2%
            for _ in range(round(level / 2)): self.keypress(VK["volume_up"])
            return {"ok": True, "message": f"Volume set to about {level}%."}
        if change == "mute":
            self.keypress(VK["mute"]); return {"ok": True, "message": "Mute toggled."}
        steps = 5
        key = VK["volume_up"] if change == "up" else VK["volume_down"] if change == "down" else None
        if key is None:
            raise ValueError("Say volume up, down, mute or a level.")
        for _ in range(steps): self.keypress(key)
        return {"ok": True, "message": f"Volume {change} ~{steps * 2}%."}

    def _set_volume(self, change, level):
        """Set the volume at the speakers and read it back; None when Windows does not tell (then the volume keys are used)."""
        try:
            before = self.volume_fn()
            if before is None:
                return None
            now, muted = before
            if level is None and change not in ("up", "down", "mute"):
                raise ValueError("Say volume up, down, mute or a level.")
            self._go()
            if level is None and change == "mute":
                after = self.volume_fn(muted=not muted)
                wanted = after is not None and after[1] is not muted
                message = "Muted." if not muted else "Sound is on again."
            else:
                goal = max(0, min(100, int(level) if level is not None else now + (10 if change == "up" else -10)))
                after = self.volume_fn(goal, muted=False if goal > 0 and (level is not None or change == "up") else None)
                wanted = after is not None and abs(after[0] - goal) <= 2
                message = f"Volume is {after[0]}%." if after else ""
                if after and after[1]:
                    message = f"Volume is {after[0]}%, and the sound is muted."
        except OSError:
            return None
        if not wanted:
            raise RuntimeError("Windows did not change the volume.")
        return {"ok": True, "message": message, "confirmed": True}

    def pause_named_media(self, title: str):
        title = str(title).strip()
        if not title or len(title) > 120:
            raise ValueError("Say the media title you want to pause.")
        encoded = base64.b64encode(title.encode("utf-8")).decode("ascii")
        script = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$managerType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager, Windows.Media.Control, ContentType=WindowsRuntime]
$propertiesType = [Windows.Media.Control.GlobalSystemMediaTransportControlsSessionMediaProperties, Windows.Media.Control, ContentType=WindowsRuntime]
""" + _WINRT_ASYNC + """
$title = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('__TITLE__'))
$manager = Await-WinRTResult ($managerType::RequestAsync()) $managerType
$session = $manager.GetCurrentSession()
if ($null -eq $session) { Write-Output 'Missing'; exit }
$properties = Await-WinRTResult ($session.TryGetMediaPropertiesAsync()) $propertiesType
if ($properties.Title -notmatch ('(?<!\\w)' + [Regex]::Escape($title) + '(?!\\w)')) {
    Write-Output 'Mismatch'; exit
}
if ($session.GetPlaybackInfo().PlaybackStatus.ToString() -eq 'Paused') {
    Write-Output 'AlreadyPaused'; exit
}
if (-not (Await-WinRTResult ($session.TryPauseAsync()) ([bool]))) { Write-Output 'Failed'; exit }
for ($check = 0; $check -lt 8; $check++) {
    if ($session.GetPlaybackInfo().PlaybackStatus.ToString() -eq 'Paused') { Write-Output 'Paused'; exit }
    Start-Sleep -Milliseconds 100
}
Write-Output 'Unverified'
""".replace("__TITLE__", encoded)
        result = self.runner(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
        status = (getattr(result, "stdout", "") or "").strip()
        if result.returncode == 0:
            if status == "Paused":
                return {"ok": True, "message": f"Paused {title}."}
            if status == "AlreadyPaused":
                return {"ok": True, "message": f"{title} is already paused."}
            if status in {"Missing", "Mismatch"}:
                raise RuntimeError(f"Windows does not show {title} in the current media session.")
        raise RuntimeError("Windows did not confirm that playback paused.")

    def brightness(self, level: int | None = None, change: str = ""):
        current = None
        out = self.runner(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                           "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop).CurrentBrightness"])
        try:
            current = int(str(getattr(out, "stdout", "")).strip().splitlines()[0])
        except (ValueError, IndexError):
            current = None
        if level is None:
            if current is None:
                raise RuntimeError("This display does not support brightness control from Windows (external monitors usually don't).")
            level = current + (20 if change == "up" else -20)
        level = max(0, min(100, int(level)))
        result = self.runner(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                              f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods -ErrorAction Stop) | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={level}}}"])
        if getattr(result, "returncode", 0) != 0:
            raise RuntimeError("This display does not support brightness control from Windows (external monitors usually don't).")
        check = self.runner(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                             "Start-Sleep -Milliseconds 150; (Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop).CurrentBrightness"])
        try:
            shown = int(str(getattr(check, "stdout", "")).strip().splitlines()[0])
        except (ValueError, IndexError):
            return {"ok": True, "message": f"I set the brightness to {level}%, but Windows does not tell whether it changed.", "confirmed": False}
        if abs(shown - level) > 10:  # some screens only know steps
            raise RuntimeError(f"The brightness is still {shown}%.")
        return {"ok": True, "message": f"Brightness {shown}%.", "confirmed": True}

    def open_folder(self, name: str):
        key = FOLDER_ALIASES.get(name.strip().lower(), name.strip().lower())
        folder = self.known_folders_fn().get(key)
        if folder is None:
            raise ValueError("Known folders: downloads, documents, desktop, pictures, music, videos.")
        before = self._handles()
        self._start(str(folder))
        return self._opened(before, [folder.name, key], f"Opened {key.capitalize()}.", f"I asked Windows to open {key.capitalize()}, but I don't see its window yet.")

    def set_radio(self, radio: str, state: str):
        kinds = {"bluetooth": "Bluetooth", "wifi": "WiFi"}
        states = {"on": "On", "off": "Off"}
        kind, setting = kinds.get(str(radio).lower()), states.get(str(state).lower())
        if kind is None or setting is None:
            raise ValueError("Choose Bluetooth or Wi-Fi and specify on or off.")
        script = """
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$null = [Windows.Devices.Radios.Radio, Windows.System.Devices, ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioAccessStatus, Windows.System.Devices, ContentType=WindowsRuntime]
$null = [Windows.Devices.Radios.RadioState, Windows.System.Devices, ContentType=WindowsRuntime]
""" + _WINRT_ASYNC + """$kind = '__KIND__'
$state = [Windows.Devices.Radios.RadioState]::__STATE__
$radios = @(Await-WinRTResult ([Windows.Devices.Radios.Radio]::GetRadiosAsync()) ([System.Collections.Generic.IReadOnlyList[Windows.Devices.Radios.Radio]]) |
    Where-Object { $_.Kind.ToString() -eq $kind })
if (-not $radios.Count) { Write-Output 'Missing'; exit }
$changes = @($radios | Where-Object { $_.State -ne $state })
if ($changes.Count) {
    $access = Await-WinRTResult ([Windows.Devices.Radios.Radio]::RequestAccessAsync()) ([Windows.Devices.Radios.RadioAccessStatus])
    if ($access.ToString() -ne 'Allowed') { Write-Output $access.ToString(); exit }
    foreach ($device in $changes) {
        $result = Await-WinRTResult ($device.SetStateAsync($state)) ([Windows.Devices.Radios.RadioAccessStatus])
        if ($result.ToString() -ne 'Allowed') { Write-Output $result.ToString(); exit }
    }
}
for ($check = 0; $check -lt 12; $check++) {
    if (-not @($radios | Where-Object { $_.State -ne $state }).Count) {
        Write-Output ('Verified:' + $state.ToString()); exit
    }
    Start-Sleep -Milliseconds 100
}
Write-Output 'Unverified'
""".replace("__KIND__", kind).replace("__STATE__", setting)
        result = self.runner(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script])
        receipt = (getattr(result, "stdout", "") or "").strip()
        label = "Bluetooth" if kind == "Bluetooth" else "Wi-Fi"
        if result.returncode == 0:
            if receipt == f"Verified:{setting}":
                return {"ok": True, "message": f"{label} is {setting.lower()}."}
            if receipt == "DeniedByUser":
                self.open_settings(radio)
                raise RuntimeError(f"Windows denied access to change {label}. I opened its settings.")
            if receipt == "Missing":
                raise RuntimeError(f"Windows did not find a {label} radio.")
            if receipt == "DeniedBySystem":
                raise RuntimeError(f"Windows policy denied the {label} change.")
        raise RuntimeError(f"Windows did not confirm the {label} change.")

    def open_settings(self, page: str = "settings"):
        key = SETTINGS_ALIASES.get(page.strip().lower(), page.strip().lower())
        uri = SETTINGS_PAGES.get(key)
        if uri is None:
            raise ValueError("Settings pages: " + ", ".join(sorted(SETTINGS_PAGES)))
        before = self._handles()
        self._start(uri)
        return self._opened(before, ["Settings"], f"Opened {key} settings.", f"I asked Windows to open the {key} settings, but I don't see them yet.")

    def open_app(self, name: str):
        if not self.app_index:
            raise RuntimeError("App index unavailable.")
        from assistant_actions import launch_app
        try:
            match = self.app_index.launch_choice(name)
        except ValueError:
            # "Open YouTube" / "open Gmail": no installed app, so open the site instead of failing.
            site = KNOWN_SITES.get(re.sub(r"\s+", " ", (name or "").strip().lower()))
            if site is not None:
                return self._open_site(site, site.split('//', 1)[-1].removeprefix('www.'))
            match = self._repaired_app(name)
            if match is None:
                raise
        before = self._handles()
        self._go()
        launch_app(match, starter=self.starter)
        if match.get("name") and match["name"] not in RECENT_APP_NAMES:
            RECENT_APP_NAMES.append(match["name"])
        came = self._window_came(before, [match["name"], name])
        if came is False:
            return {"ok": True, "message": f"I started {match['name']}, but I don't see its window yet.", "confirmed": False}
        return {"ok": True, "message": f"Opened {match['name']}.", **({"confirmed": True} if came else {})}

    def _repair(self, kind: str, heard: str, candidates: list[str]) -> str:
        if not self.name_repair or not (heard or "").strip():
            return ""
        try:
            return str(self.name_repair(kind, heard, candidates) or "").strip()[:120]
        except Exception:
            return ""

    def _repaired_app(self, name: str):
        """A misheard app name: the model picks one installed app that sounds like it, or none."""
        import difflib
        try:
            apps = self.app_index.apps()
        except Exception:
            return None
        names = list(dict.fromkeys(a["name"] for a in apps if a.get("name")))
        heard = re.sub(r"[^a-z0-9]", "", (name or "").lower())
        names.sort(key=lambda n: -difflib.SequenceMatcher(None, heard, re.sub(r"[^a-z0-9]", "", n.lower())).ratio())
        choice = self._repair("app", name, names[:40])
        if not choice or choice.casefold() not in {n.casefold() for n in names[:40]}:
            return None
        try:
            return self.app_index.launch_choice(choice)
        except ValueError:
            return None

    @staticmethod
    def resolve_windows_to_close(windows: list[dict], name: str) -> list[dict]:
        raw = (name or "").strip()
        q = raw.lower()
        q = re.sub(r"^(?:the|my)\s+", "", q).strip()
        q = re.sub(r"\s+(?:which|that)\s+is\s+opened(?:\s+in\s+taskbar)?$", "", q).strip()
        q = re.sub(r"\s+(?:which|that)\s+is\s+open$", "", q).strip()
        q = re.sub(r"\s+opened(?:\s+in\s+taskbar)?$", "", q).strip()
        q = re.sub(r"\s+in\s+taskbar$", "", q).strip()
        q = re.sub(r"\s+(?:(?:which|that)\s+(?:is|are)\s+)?(?:open(?:ed)?\s+|running\s+)?in\s+(?:the\s+)?background$", "", q).strip()
        q = re.sub(r"\s+(?:(?:which|that)\s+(?:is|are)\s+)?running$", "", q).strip()

        # Active / current window
        if q in ("this", "this window", "current", "current window", "active", "active window"):
            return [windows[0]] if windows else []

        # File Explorer / folder count e.g. 'two open file explorers', '2 file explorers', 'file explorers'
        m_exp = re.search(r"\b(?:(\w+|\d+)\s+)?(?:open\s+)?(?:file\s+explorers?|explorer\s+windows?)\b", q)
        if m_exp or q in ("file explorer", "file explorers", "explorers", "explorer"):
            cnt_str = m_exp.group(1) if m_exp else None
            word_num = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}
            count = word_num.get(cnt_str, int(cnt_str) if cnt_str and cnt_str.isdigit() else None)
            matched = [w for w in windows if (w.get("process", "").lower() == "explorer" or
                                              "cabinetwclass" in w.get("class", "").lower() or
                                              "explorer" in w.get("title", "").lower())]
            if count:
                return matched[:count]
            return matched if "explorers" in q else (matched[:1] if matched else [])

        # Folder: e.g. 'the application folder which is opened', 'downloads folder', 'folder'
        m_folder = re.search(r"(?:(?:open\s+)?(?:the\s+)?(.+?)\s+folder)|(?:folder\s+(.+))", q)
        if m_folder or "folder" in q:
            folder_term = (m_folder.group(1) or m_folder.group(2) or "").strip() if m_folder else q.replace("folder", "").strip()
            folder_term = re.sub(r"^(?:the|open)\s+", "", folder_term).strip()
            matched = []
            for w in windows:
                if w.get("process", "").lower() == "explorer" or "cabinetwclass" in w.get("class", "").lower():
                    if not folder_term or folder_term in w.get("title", "").lower():
                        matched.append(w)
            if matched:
                return matched
            if not folder_term:
                matched = [w for w in windows if w.get("process", "").lower() == "explorer" or "cabinetwclass" in w.get("class", "").lower()]
                if matched:
                    return matched[:1]

        # Settings
        if "setting" in q:
            matched = [w for w in windows if w.get("process", "").lower() in ("systemsettings", "applicationframehost") or "setting" in w.get("title", "").lower()]
            if matched:
                return matched

        # App title or process matching (e.g. Lenovo Vantage)
        squashed = re.sub(r"[\s\-_.]", "", q)
        matched = []
        for w in windows:
            p = re.sub(r"[\s\-_.]", "", w.get("process", "").lower().removesuffix(".exe"))
            t = w.get("title", "").lower()
            proc_hit = bool(p and squashed and (squashed == p or (len(squashed) >= 3 and squashed in p)))
            title_hit = bool(t and q and (
                re.search(r"(?<!\w)" + re.escape(q) + r"(?!\w)", t)
                or (len(t) >= 4 and re.search(r"(?<!\w)" + re.escape(t) + r"(?!\w)", q))
                or (len(squashed) >= 4 and squashed in re.sub(r"[\s\-_.]", "", t))))
            if proc_hit or title_hit:
                matched.append(w)
        if not matched and len(squashed) >= 5:
            # Misheard names ("anti gravity", "antigravitty"): the closest open app by spelling, if it is close.
            import difflib
            best, best_ratio = None, 0.0
            for w in windows:
                p = re.sub(r"[\s\-_.]", "", w.get("process", "").lower().removesuffix(".exe"))
                ratio = difflib.SequenceMatcher(None, squashed, p).ratio() if len(p) >= 4 else 0.0
                if ratio > best_ratio:
                    best, best_ratio = p, ratio
            if best and best_ratio >= 0.8:
                matched = [w for w in windows if re.sub(r"[\s\-_.]", "", w.get("process", "").lower().removesuffix(".exe")) == best]
        return matched

    def close_app(self, name: str):
        raw = (name or "").strip()
        if not raw:
            raise ValueError("Which app should I close?")
        protected = {"explorer", "offline studio", "offlinestudio", "winlogon", "csrss", "svchost", "lsass"}
        if raw.casefold().removesuffix(".exe") in protected:
            raise RuntimeError("System processes and Offline Studio itself cannot be closed here.")
        wins = self.windows_fn() or []
        targets = self.resolve_windows_to_close(wins, raw)
        if not targets and wins and self.name_repair:
            from live_voice import app_names_from_windows
            open_names = app_names_from_windows(wins, limit=30)
            choice = self._repair("app", raw, open_names)
            if choice and choice.casefold() in {n.casefold() for n in open_names}:
                targets = self.resolve_windows_to_close(wins, choice)
                if targets:
                    raw = choice
        closeable = [
            window for window in targets
            if window.get("process", "").casefold().removesuffix(".exe") not in protected
            or (window.get("process", "").casefold().removesuffix(".exe") == "explorer"
                and window.get("class", "").casefold() in {"cabinetwclass", "explorewclass"})
        ]
        if targets and not closeable:
            raise RuntimeError("No closeable app windows matched that request.")
        targets = closeable
        self._go()
        if targets:
            for w in targets:
                h = w.get("handle")
                if h:
                    self.close_window_fn(h)

            # Wait up to 3.0s checking if windows are still open
            deadline = time.time() + 3.0
            still_open = []
            while time.time() < deadline:
                still_open = [w for w in targets if w.get("handle") and self.is_window_fn(w["handle"])]
                if not still_open:
                    break
                time.sleep(0.05)

            display = raw
            if still_open and any(w.get("process", "").casefold().removesuffix(".exe") in {"steam", "steamwebhelper"} for w in still_open):
                # Steam ignores a window close (it keeps running); its own exit command shuts it down cleanly.
                self.starter("steam://exit")
                return {"ok": True, "message": "Closing Steam.", "closed": True}
            if still_open:
                return {"ok": True, "message": f"{display} is still open — it may be asking to save.", "closed": False, "confirmed": False}
            return {"ok": True, "message": f"Closed {display}.", "closed": True}

        # Fallback to process termination if not an open window
        exe = re.sub(r"[^A-Za-z0-9 ._-]", "", raw).strip()
        if not exe:
            raise ValueError("Which app should I close?")
        image = exe if exe.lower().endswith(".exe") else re.sub(r"[\s\-]", "", exe) + ".exe"
        if image.casefold().removesuffix(".exe") in protected:
            raise RuntimeError("I won't close a system process or Offline Studio itself.")
        # Graceful close request (no /F): the app may ask to save unsaved work.
        result = self.runner(["taskkill", "/IM", image])
        if getattr(result, "returncode", 1) != 0:
            raise RuntimeError(f"{exe} doesn't seem to be running.")
        ends = time.time() + 3.0
        while True:
            left = str(getattr(self.runner(["tasklist", "/FI", f"IMAGENAME eq {image}", "/NH"]), "stdout", "") or "")
            if image.casefold()[:25] not in left.casefold():
                return {"ok": True, "message": f"Closed {exe}.", "closed": True}
            if time.time() >= ends:
                return {"ok": True, "message": f"I asked {exe} to close, but it is still running.", "closed": False, "confirmed": False}
            time.sleep(.2)

    def screenshot(self):
        if not self.screenshot_fn:
            raise RuntimeError("Screenshots are unavailable.")
        folder = Path(self.known_folders_fn()["pictures"]) / "Offline Studio"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"Screenshot {_dt.datetime.now():%Y-%m-%d %H.%M.%S}.png"
        self.screenshot_fn(str(path))
        return {"ok": True, "message": f"Screenshot saved to {path}.", "path": str(path)}

    def look_at_screen(self, question: str):
        if not self.screen_look_fn:
            raise RuntimeError("Live Screen isn't available here.")
        answer = str(self.screen_look_fn(str(question or "What is on my screen?")) or "").strip()
        if not answer:
            raise RuntimeError("I couldn't make out the screen. Try again.")
        return {"ok": True, "message": answer}

    def live_screen(self, state: str):
        if not self.screen_switch_fn:
            raise RuntimeError("Live Screen isn't available here.")
        on = str(state or "on").strip().lower() not in {"off", "false", "0", "stop", "disable"}
        return {"ok": True, "message": str(self.screen_switch_fn(on))}

    def timer(self, minutes: float, label: str = ""):
        minutes = float(minutes)
        if not 0 < minutes <= 24 * 60:
            raise ValueError("Timers can be 1 second to 24 hours.")
        tid = self._new_timer_id()
        label_str = label.strip()

        if self.reminder_engine and label_str.startswith("Reminder:"):
            rem_text = label_str[9:].strip()
            item = self.reminder_engine.add(rem_text, self.reminder_engine.time_fn() + minutes * 60)
            return {"ok": True, "message": f"Okay, I'll remind you in {self._fmt_minutes(minutes)}: {rem_text}.",
                    "timerId": item["id"], "reminderId": item["id"]}

        text = label_str if label_str.startswith("Reminder:") else (label_str or "Timer") + " is done."
        t = threading.Timer(minutes * 60, lambda: (self.timers.pop(tid, None), self.notify(text)))
        t.daemon = True; t.start(); self.timers[tid] = t
        if label_str.startswith("Reminder:"):
            return {"ok": True, "message": f"Okay, I'll remind you in {self._fmt_minutes(minutes)}: {label_str[9:].strip()}.", "timerId": tid}
        return {"ok": True, "message": f"Timer set for {self._fmt_minutes(minutes)}" + (f" ({label_str})." if label_str else "."), "timerId": tid}

    @staticmethod
    def _fmt_minutes(minutes: float) -> str:
        if minutes < 1: return f"{round(minutes * 60)} seconds"
        if minutes < 60: return f"{minutes:g} minute" + ("" if minutes == 1 else "s")
        return f"{minutes / 60:g} hour" + ("" if minutes == 60 else "s")

    def system_status(self):
        info = {}
        try:
            class MEM(ctypes.Structure):
                _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong),
                            ("pt", ctypes.c_ulonglong), ("pa", ctypes.c_ulonglong), ("vt", ctypes.c_ulonglong), ("va", ctypes.c_ulonglong), ("ve", ctypes.c_ulonglong)]
            m = MEM(); m.len = ctypes.sizeof(MEM); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            info["memory"] = f"{m.load}% RAM used ({m.avail / 2**30:.1f} GB free of {m.total / 2**30:.0f} GB)"
        except Exception:
            pass
        try:
            if self.power_status_fn:
                p_ac, p_pct = self.power_status_fn()
            else:
                class PWR(ctypes.Structure):
                    _fields_ = [("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("pct", ctypes.c_byte), ("saver", ctypes.c_byte), ("life", ctypes.c_ulong), ("full", ctypes.c_ulong)]
                p = PWR(); ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(p))
                p_ac, p_pct = p.ac, p.pct
            if 0 <= p_pct <= 100:
                info["battery"] = f"{p_pct}% battery" + (", charging" if p_ac == 1 else ", on battery")
        except Exception:
            pass
        now = self.now_fn()
        info["time"] = now.strftime("%A %d %B, %I:%M %p")
        return {"ok": True, "message": "; ".join(info.values()), "status": info}

    def find_files(self, query: str, limit: int = 8):
        q = query.strip().lower()
        if len(q) < 2:
            raise ValueError("Tell me part of the file name.")
        words = [w for w in re.split(r"\W+", q) if w]
        hits, scanned, deadline = [], 0, time.monotonic() + 3.0
        for key in ("desktop", "documents", "downloads", "pictures", "music", "videos"):
            root = _known_folders()[key]
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if not d.startswith(".") and d.lower() not in {"node_modules", "appdata", "$recycle.bin"}]
                for f in filenames:
                    scanned += 1
                    low = f.lower()
                    if all(w in low for w in words):
                        p = Path(dirpath) / f
                        try: mtime = p.stat().st_mtime
                        except OSError: mtime = 0
                        hits.append((mtime, str(p)))
                if time.monotonic() > deadline or scanned > 200000:
                    break
        hits.sort(reverse=True)
        files = [p for _, p in hits[:limit]]
        return {"ok": True, "message": (f"Found {len(files)} file(s)." if files else f"No files matching “{query}” in your folders."), "files": files}

    def open_file(self, path: str):
        p = Path(path)
        home = _known_folders()["home"].resolve()
        if not p.is_file() or home not in p.resolve().parents:
            raise RuntimeError("I can only open files from your user folders that were found by a search.")
        if p.suffix.lower() in {".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".msi", ".scr", ".com", ".lnk", ".reg"}:
            raise RuntimeError("I don't open programs or scripts from files; ask me to open the app by name instead.")
        before = self._handles()
        self._start(str(p))
        return self._opened(before, [p.name, p.stem], f"Opened {p.name}.", f"I asked Windows to open {p.name}, but I don't see its window yet.")

    def show_desktop(self):
        self.combo([0x5B, 0x44]); return {"ok": True, "message": "Showing the desktop."}  # Win+D

    def combo(self, keys):
        if self.keypress is not self._send_key:
            for k in keys: self.keypress(k)
            return
        user32, _ = _win32()
        for k in keys: user32.keybd_event(k, 0, 0, 0)
        for k in reversed(keys): user32.keybd_event(k, 0, 2, 0)

    def open_website(self, url: str):
        url = url.strip()
        if not re.match(r"^https?://", url, re.I):
            if not re.fullmatch(r"[a-z0-9.-]+\.[a-z]{2,}(?:/\S*)?", url, re.I):
                raise ValueError("Give me a web address like youtube.com.")
            url = "https://" + url
        return self._open_site(url, url)

    BROWSERS = ("chrome", "msedge", "firefox", "brave", "opera", "vivaldi", "arc", "iexplore")

    def _open_site(self, url, shown):
        before = self._handles()
        self._start(url)
        came = self._window_came(before, self.BROWSERS)
        if came is False:
            return {"ok": True, "message": f"I asked your browser to open {shown}, but I don't see it yet.", "url": url, "confirmed": False}
        return {"ok": True, "message": f"Opened {shown}.", "url": url, **({"confirmed": True} if came else {})}

    def lock(self):
        if not _win32()[0].LockWorkStation():
            raise RuntimeError("Windows did not lock the PC.")
        return {"ok": True, "message": "PC locked."}

    def sleep(self):
        # SetSuspendState(hibernate=False, force=False, disableWake=False)
        tid = self._new_timer_id()
        t = threading.Timer(1.5, lambda: (self.timers.pop(tid, None), ctypes.windll.powrprof.SetSuspendState(0, 0, 0)))
        t.daemon = True; t.start(); self.timers[tid] = t
        return {"ok": True, "message": "Going to sleep.", "timerId": tid}

    def cancel_timer(self, timer_id: str) -> bool:
        """Cancels a pending timer (including a pending sleep) by id."""
        t = self.timers.pop(timer_id, None)
        if t is None:
            return False
        t.cancel()
        return True

    def _new_timer_id(self) -> str:
        with self._timer_lock:
            self._timer_seq += 1
            return f"t{int(time.time() * 1000)}-{self._timer_seq}"

    def list_windows(self):
        wins = self.windows_fn()
        if not wins:
            return {"ok": True, "message": "No app windows are open.", "windows": []}
        names = []
        for win in wins[:12]:
            label = win["title"] if len(win["title"]) <= 60 else win["title"][:57] + "…"
            names.append(label + (" (minimized)" if win.get("minimized") else ""))
        more = f" and {len(wins) - 12} more" if len(wins) > 12 else ""
        return {"ok": True, "message": f"{len(wins)} window(s) open: " + "; ".join(names) + more + ".", "windows": [w["title"] for w in wins]}

    def switch_window(self, name: str):
        win = match_window(self.windows_fn(), name)
        if win is None:
            raise RuntimeError(f"No open window matches “{name.strip()}”. Ask me which windows are open, or to open the app.")
        if not self.focus_fn(win["handle"]):
            raise RuntimeError(f"Windows didn't let me bring “{win['title']}” to the front; click it in the taskbar.")
        return {"ok": True, "message": f"Switched to {win['title']}."}

    def read_clipboard(self):
        text = self.clipboard_get() or ""
        if not text.strip():
            return {"ok": True, "message": "The clipboard has no text (it may be empty or hold an image or files).", "text": ""}
        shown = text if len(text) <= CLIPBOARD_SHOW_CHARS else text[:CLIPBOARD_SHOW_CHARS].rstrip() + f"… ({len(text):,} characters in total)"
        return {"ok": True, "message": "Clipboard: " + shown, "text": text[:CLIPBOARD_MAX_CHARS]}

    def copy_to_clipboard(self, text: str):
        text = str(text or "")
        if not text.strip():
            raise ValueError("Tell me what text to copy.")
        if len(text) > CLIPBOARD_MAX_CHARS:
            raise ValueError("That text is too long to copy (100,000 characters at most).")
        self.clipboard_set(text)
        if self.clipboard_set is win_clipboard_set and (self.clipboard_get() or "").replace("\r\n", "\n") != text.replace("\r\n", "\n"):
            raise RuntimeError("The clipboard does not hold that text; another app may have changed it.")
        preview = text if len(text) <= 80 else text[:77] + "…"
        return {"ok": True, "message": f"Copied to the clipboard: {preview}"}

    def _shutdown_command(self, *args):
        result = self.runner(["shutdown", *args])
        code = getattr(result, "returncode", 0) or 0
        if code == 1116:
            raise RuntimeError("No shutdown or restart is pending.")
        if code == 1190:
            raise RuntimeError("A shutdown or restart is already pending. Say 'abort shutdown' to stop it.")
        if code:
            raise RuntimeError("Windows refused that" + (": " + str(getattr(result, "stderr", "") or "").strip()[:160] if str(getattr(result, "stderr", "") or "").strip() else "."))

    def shutdown_pc(self):
        self._shutdown_command("/s", "/t", "60")
        return {"ok": True, "message": "PC will shut down in 60 seconds. Say 'abort shutdown' or 'cancel' to stop it."}

    def restart_pc(self):
        self._shutdown_command("/r", "/t", "60")
        return {"ok": True, "message": "PC will restart in 60 seconds. Say 'abort shutdown' or 'cancel' to stop it."}

    def abort_shutdown(self):
        self._shutdown_command("/a")
        return {"ok": True, "message": "Shutdown cancelled."}

    def get_time(self):
        now = self.now_fn()
        time_str = now.strftime("%I:%M %p").lstrip("0")
        return {"ok": True, "message": f"It is {time_str}.", "time": time_str}

    def get_date(self):
        now = self.now_fn()
        date_str = now.strftime("%A, %B %d, %Y")
        return {"ok": True, "message": f"Today is {date_str}.", "date": date_str}

    def open_recent_downloads(self, open_file: bool = False, confirm_dangerous: bool = False):
        dl = self.known_folders_fn().get("downloads")
        if not dl or not Path(dl).is_dir():
            raise RuntimeError("Downloads folder not found.")
        dl_path = Path(dl)
        files = []
        for p in dl_path.iterdir():
            try:  # a temp download can vanish between listing and stat()
                if p.is_file() and not p.name.startswith("."):
                    files.append((p.stat().st_mtime, p))
            except OSError:
                continue
        if not files:
            return {"ok": True, "message": "No files found in Downloads.", "path": None}
        latest = max(files, key=lambda item: item[0])[1]
        is_exec = latest.suffix.lower() in DANGEROUS_DOWNLOAD_EXTS

        if not open_file:
            # Default safe behavior: reveal the file in Explorer
            self.runner(["explorer.exe", f"/select,{str(latest)}"])
            return {"ok": True, "message": f"Here's your latest download: {latest.name}", "path": str(latest), "action": "revealed", "is_executable": is_exec}

        # User explicitly asked to open it directly
        if is_exec and not confirm_dangerous:
            raise RuntimeError(f"{latest.name} is an executable program or script. It cannot be opened without confirmation.")

        before = self._handles()
        self._start(str(latest))
        return self._opened(before, [latest.name, latest.stem], f"Opened {latest.name}.", f"I asked Windows to open {latest.name}, but I don't see its window yet.",
                            path=str(latest), action="opened", is_executable=is_exec)

    def play_music(self, query: str = "", source: str = "youtube"):
        import assistant_actions as aa
        # "Play Minecraft" means the installed game, not a YouTube video about it.
        if source == "youtube" and self.app_index and query and not re.search(r"\b(?:song|songs|music|gaana|track|album|video|by)\b", query, re.I):
            try:
                top = (self.app_index.resolve(query, limit=1) or [None])[0]
            except Exception:
                top = None
            if top and top.get("source") in {"steam", "epic"} and top.get("score", 0) >= 1.3:
                from assistant_actions import launch_app
                self._go()
                launch_app(top, starter=self.starter)
                return {"ok": True, "message": f"Launching {top['name']}."}
        normalized_q = aa.normalize_music_query(query)
        artists = list(dict.fromkeys(aa.ARTIST_ALIASES.values()))
        if source == "youtube" and normalized_q and not any(a.casefold() in normalized_q.casefold() for a in artists):
            # No known artist recognized: the model may know what was misheard ("Ebit is learns Brown Moonday").
            fixed = self._repair("music", normalized_q, artists)
            if fixed and fixed.casefold() != normalized_q.casefold() and len(fixed.split()) <= len(normalized_q.split()) + 4:
                normalized_q = aa.normalize_music_query(fixed)
        intel_mode = getattr(self, "intelligence_mode", "hybrid")
        player = getattr(self, "player", None)
        opener = player.open if player is not None and source == "youtube" else self.starter
        def open_song(target):
            self._go()
            return opener(target)
        start = open_song if opener is not None else None
        announce = getattr(self, "announce", None)
        result = aa.play_music_action(normalized_q, source=source, starter=start, intelligence_mode=intel_mode, announce=announce)
        if result.get("ok") and (result.get("video_id") or source == "local"):
            self.last_played = normalized_q
        return result

    def show_player(self):
        player = getattr(self, "player", None)
        if player is not None and player.show():
            return {"ok": True, "message": "Here's the video."}
        raise RuntimeError("Nothing is playing in the music player right now.")

    def cancel_action(self):
        return {"ok": True, "message": "Cancelled."}

    # ------------------------------------------------------------------ catalog
    def _catalog(self):
        return [
            Tool("pause_named_media", "low", "Pause the current Windows media session if it matches the title",
                 {"title": "existing media title"}, lambda a: self.pause_named_media(a["title"])),
            Tool("open_app", "low", "Open an installed app or game", {"name": "app or game name"}, lambda a: self.open_app(a["name"])),
            Tool("close_app", "confirm", "Close a running app (it may ask to save)", {"name": "app name, e.g. spotify or chrome"}, lambda a: self.close_app(a["name"])),
            Tool("set_radio", "confirm", "Turn Bluetooth or Wi-Fi on or off (may disconnect devices)",
                 {"radio": "bluetooth | wifi", "state": "on | off"}, lambda a: self.set_radio(a["radio"], a["state"])),
            Tool("media", "low", "Media keys", {"action": "play_pause | next | previous | stop"}, lambda a: self.media(a["action"])),
            Tool("volume", "low", "Change or set the volume", {"change": "up | down | mute (optional)", "level": "0-100 (optional)"},
                 lambda a: self.volume(a.get("change", ""), int(a["level"]) if str(a.get("level", "")).strip() not in {"", "None"} else None)),
            Tool("brightness", "low", "Change or set screen brightness", {"change": "up | down (optional)", "level": "0-100 (optional)"},
                 lambda a: self.brightness(int(a["level"]) if str(a.get("level", "")).strip() not in {"", "None"} else None, a.get("change", ""))),
            Tool("open_folder", "low", "Open a user folder", {"name": "downloads | documents | desktop | pictures | music | videos"}, lambda a: self.open_folder(a["name"])),
            Tool("open_settings", "low", "Open a Windows Settings page", {"page": "wifi | bluetooth | display | sound | battery | update | ..."}, lambda a: self.open_settings(a.get("page", "settings"))),
            Tool("screenshot", "low", "Save a screenshot to Pictures\\Offline Studio", {}, lambda a: self.screenshot()),
            Tool("look_at_screen", "low", "Look at the user's screen (Live Screen) and answer a question about it: read text, explain an error, describe a page or say which button to press",
                 {"question": "the user's question about the screen"}, lambda a: self.look_at_screen(a.get("question", ""))),
            Tool("live_screen", "low", "Turn Live Screen (the Assistant can see the screen when asked) on or off", {"state": "on | off"},
                 lambda a: self.live_screen(a.get("state", "on"))),
            Tool("timer", "low", "Start a timer", {"minutes": "number", "label": "optional"}, lambda a: self.timer(float(a["minutes"]), a.get("label", ""))),
            Tool("system_status", "low", "Battery level and whether it is charging, memory use, date and time", {}, lambda a: self.system_status()),
            Tool("show_desktop", "low", "Minimize all windows / show the desktop", {}, lambda a: self.show_desktop()),
            Tool("open_website", "low", "Open a web page in the default browser", {"url": "https://... or a site like youtube.com"}, lambda a: self.open_website(a["url"])),
            Tool("find_files", "low", "Find files in your user folders by name", {"query": "part of the file name"}, lambda a: self.find_files(a["query"])),
            Tool("open_file", "confirm", "Open a file found by find_files", {"path": "full path from find_files"}, lambda a: self.open_file(a["path"])),
            Tool("list_windows", "low", "List the app windows that are open", {}, lambda a: self.list_windows()),
            Tool("switch_window", "low", "Bring an open app window to the front", {"name": "app or window title, e.g. chrome or budget.xlsx"}, lambda a: self.switch_window(a["name"])),
            Tool("read_clipboard", "low", "Read the text currently on the clipboard", {}, lambda a: self.read_clipboard()),
            Tool("copy_to_clipboard", "low", "Copy text to the clipboard", {"text": "the exact text to copy"}, lambda a: self.copy_to_clipboard(a["text"])),
            Tool("lock_pc", "confirm", "Lock the PC", {}, lambda a: self.lock()),
            Tool("sleep_pc", "confirm", "Put the PC to sleep", {}, lambda a: self.sleep()),
            Tool("shutdown_pc", "confirm", "Shut down the PC", {}, lambda a: self.shutdown_pc()),
            Tool("restart_pc", "confirm", "Restart the PC", {}, lambda a: self.restart_pc()),
            Tool("abort_shutdown", "low", "Abort scheduled shutdown or restart", {}, lambda a: self.abort_shutdown()),
            Tool("get_time", "low", "Get current system time", {}, lambda a: self.get_time()),
            Tool("get_date", "low", "Get current system date", {}, lambda a: self.get_date()),
            Tool("open_recent_downloads", "low", "Reveal the latest downloaded file in Explorer",
                 {}, lambda a: self.open_recent_downloads()),  # reveal only: a model must not open, or confirm, a download by itself
            Tool("play_music", "low", "Play music on YouTube or locally", {"query": "song name", "source": "youtube | local"}, lambda a: self.play_music(a.get("query", ""), a.get("source", "youtube"))),
            Tool("show_player", "low", "Bring the background music/video player window to the front", {}, lambda a: self.show_player()),
            Tool("cancel", "low", "Cancel active action or timer", {}, lambda a: self.cancel_action()),
            *(self._desktop_catalog() if self.desktop is not None else []),
        ]

    def _desktop_catalog(self):
        d = self.desktop
        where = {"window": "leave empty"}
        spot = {key: "leave empty" for key in ("x", "y", "near", "open")}  # a place found in the picture of the window (live_screen)
        return [
            Tool("active_app", "low", "Say which app is in front", {}, lambda a: d.active_app()),
            Tool("read_screen_text", "low", "Read out the selected text, or the text of the window in front", {"part": "selection | all"},
                 lambda a: d.read_screen_text(a.get("part", "all"))),
            Tool("click_control", "low", "Press one button, link, tab or menu in the app in front", {"name": "its exact label", "number": "leave empty", **where, **spot},
                 lambda a: d.click(a)),
            Tool("type_text", "low", "Type text into the app in front", {"text": "the exact text", "field": "name of the field (optional)", **where},
                 lambda a: d.type_text(a)),
            Tool("press_keys", "low", "Press a key in the app in front", {"keys": "enter | escape | tab | ctrl+s | page down | ...", **where}, lambda a: d.press(a)),
            Tool("scroll", "low", "Scroll the window in front", {"direction": "up | down | top | bottom", **where}, lambda a: d.scroll(a)),
            Tool("search_in_app", "low", "Search with the search box of the website or app in front", {"query": "the words to search for", "site": "the website's name, or empty"},
                 lambda a: d.search_in_app(a)),
            Tool("open_result", "low", "Open one of the results or videos shown on the page in front", {"number": "1 for the first", "name": "words of its title, or empty"},
                 lambda a: d.open_result(a)),
            Tool("use_app", "low", "Reach a goal inside the app in front that needs several clicks or fields",
                 {"goal": "everything the user wants done there, in their words"}, lambda a: {"ok": True, "message": "Done."}),
            # The same three actions after the user's yes; never offered to the model (AssistantAgent.catalog).
            Tool("click_confirmed", "confirm", "Press a button after the user said yes", {"name": "label", "number": "", "target": "what was confirmed", **where, **spot},
                 lambda a: d.click(a, confirmed=True)),
            Tool("type_confirmed", "confirm", "Type text after the user said yes", {"text": "text", "field": "", "target": "what was confirmed", **where},
                 lambda a: d.type_text(a, confirmed=True)),
            Tool("press_confirmed", "confirm", "Press a key after the user said yes", {"keys": "keys", "target": "what was confirmed", **where},
                 lambda a: d.press(a, confirmed=True)),
        ]

    def run(self, name: str, args: dict | None = None) -> dict:
        tool = self.tools.get(name)
        if tool is None:
            raise ValueError(f"Unknown tool: {name}")
        return tool.fn(dict(args or {}))


# ---------------------------------------------------------------------- fast command rules
ROMAN = {"1": "i", "2": "ii", "3": "iii", "4": "iv", "5": "v", "6": "vi", "7": "vii", "8": "viii", "9": "ix", "10": "x"}
_WORD_NUM = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "fifteen": 15, "twenty": 20, "twenty five": 25, "thirty": 30, "forty": 40, "forty five": 45, "fifty": 50,
    "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "a": 1, "an": 1
}

_PREFIX = re.compile(
    r"^(?:(?:hey|okay|ok)\b\s*(?:offline|studio|jarvis|assistant|computer)?[,!]?\s*|"
    r"(?:please|can you please|could you please|would you please|can you|could you|would you|will you|"
    r"i want you to|i need you to|help me|let'?s|go ahead and|bhai|yaar|zara|kripya)\s*)+",
    re.I
)
_COURTESY_SUFFIX = re.compile(
    r"[\s,]+(?:please|for me|now|right now|yaar|bhai|jaldi)[.!]?$",
    re.I
)

_NUM = r"(\d{1,3})"

_CONTROL_HINT = re.compile(r"\b(?:timer|alarm|remind|countdown|volume|louder|quieter|mute|unmute|brightness|brighter|dimmer|screenshot|screen\s?shot|"
                           r"lock|sleep|shut\s?down|restart|pause|resume|skip|next|previous|song|track|music|play|open|launch|start|close|quit|"
                           r"folder|downloads|documents|desktop|settings|wi-?fi|bluetooth|battery|charging|find|search\s+for|file|minimi[sz]e|"
                           r"gaming|game\s+mode|power\s+mode|website|clipboard|switch\s+to|bring\s+up|open\s+windows|time|date)\b", re.I)


def action_candidate(text: str) -> bool:
    """Short utterances that look like PC control and deserve one planning pass by the local model."""
    t = (text or "").strip()
    return 0 < len(t) <= 160 and bool(_CONTROL_HINT.search(t)) and not re.match(r"^(?:how|why|what\s+is|what\s+are|explain|tell\s+me\s+about)\b", t, re.I)


def clean_utterance(text: str) -> str:
    t = (text or "").strip()
    # Handle repeated sentences/phrases (e.g. "Pause that song. Okay. Pause that playing song.")
    # Do not split on dots within domains, filenames or numbers
    parts = [re.sub(r"[.!?]+$", "", p).strip() for p in re.split(r"\s*[.!?]+\s+", t) if p.strip()]
    parts = [p for p in parts if not re.fullmatch(r"^(?:ok|okay|please|thanks|thank you|alright|right|sure|hey|hello|hi)[,.]*$", p, re.I)]
    if len(parts) > 1:
        # Check if segments share common commands/verbs; take the last non-empty actionable one
        actionable = [p for p in parts if action_candidate(p)]
        if actionable:
            t = actionable[-1]
        else:
            t = parts[-1]
    elif parts:
        t = parts[0]
    t = re.sub(r"[.!?]+$", "", t).strip()
    prev = None
    while prev != t:
        prev = t
        t = _PREFIX.sub("", t).strip()
    prev = None
    while prev != t:
        prev = t
        t = _COURTESY_SUFFIX.sub("", t).strip()
    t = re.sub(r"[.!?]+$", "", t).strip()
    return re.sub(r"\s+", " ", t)


_SCREEN_ASK = re.compile(
    r"\b(?:what(?:'s|s| is| am i| do you)?|which|where|read|explain|describe|summari[sz]e|translate|tell\s+me|help\s+me\s+with|"
    r"look\s+at|can\s+you\s+see|do\s+you\s+see|check|see)\b.*?(?:\b(?:my|the|this)\s+screen\b|\bon\s+(?:my\s+|the\s+)?screen\b|"
    r"\bthis\s+(?:page|window|error|message|popup|pop-up|dialog|tab|code|text|email|mail|chart|graph|image|picture|form|website|site|document|notification)\b|"
    r"\b(?:i'?m|i\s+am|am\s+i)\s+looking\s+at\b|\bin\s+front\s+of\s+me\b)", re.I)
_SCREEN_HINGLISH = re.compile(r"\b(?:screen|screen\s*pe|screen\s+par)\b.*\b(?:kya|dekho|dekh|padho|padh|batao|bata|samjhao|samjha)\b|"
                              r"\b(?:ye|yeh|is)\s+(?:error|page|message)\b.*\b(?:kya|batao|samjhao)\b|स्क्रीन", re.I)
_NOT_SCREEN = re.compile(r"\b(?:lock|brightness|bright|dim|dimmer|screenshot|screen\s?shot|record|recording|share|sharing|saver|resolution|wallpaper|rotate|off)\b", re.I)


def screen_question(text: str) -> bool:
    """A question about what is on the screen ("what's on my screen", "explain this error", "स्क्रीन पर क्या है")."""
    t = str(text or "").strip()
    if not t or len(t) > 300 or _NOT_SCREEN.search(t):
        return False
    return bool(_SCREEN_ASK.search(t) or _SCREEN_HINGLISH.search(t) or re.fullmatch(r"what\s+do\s+you\s+see\??", t, re.I))


_FILE_SIGN = re.compile(r"\b(?:files?|folders?|documents?|docs?|pdfs?|resume|cv|invoices?|receipts?|bills?|photos?|pictures?|screenshots?|videos?|recordings?|spreadsheets?|"
                        r"presentations?|certificates?|marksheets?|statements?|assignments?|contracts?|downloads?|my)\b|\S\.[a-z][a-z0-9]{1,4}$", re.I)
_NO_FILE = re.compile(r"\b(?:online|web|internet|google|website|explain|recipes?|synonyms?|near\s+me|under\s+\d+|best|cheapest|mistakes?|errors?|bugs?|phone|location|ip|car|keys?|order|parcel)\b"
                      r"|\b(?:and|then)\s+(?:tell|show|give|explain|summari[sz]e|draw|make|compare|calculate|list|write)\b", re.I)


def _names_a_file(text: str) -> bool:
    """"find my resume" and "where is report.pdf" look for a file; "where is Paris", "find the derivative of x^2" and "find the
    loss function of DPO online" are questions (they were answered "No files matching ..."; live test 2026-12-04)."""
    return len(text.split()) <= 9 and bool(_FILE_SIGN.search(text)) and not _NO_FILE.search(text)


_TENS = {"ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100, "one hundred": 100, "a hundred": 100}
_SPELLED_LEVEL = re.compile(r"\b(one hundred|a hundred|hundred|ten|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety)(?:[\s-](one|two|three|four|five|six|seven|eight|nine))?(?=(?:\s+per\s?cent)?[.!]?$)", re.I)
_ONES = {word: n for n, word in enumerate("one two three four five six seven eight nine".split(), 1)}


def _spelled_level(raw: str) -> str:
    """"Set the volume to thirty percent" -> "... 30 percent"; Whisper writes the number out after a pause."""
    if not re.search(r"\b(?:volume|brightness|sound)\b", raw, re.I):
        return raw
    return _SPELLED_LEVEL.sub(lambda m: str(min(100, _TENS[m[1].lower()] + _ONES.get((m[2] or "").lower(), 0))), raw)


_DUR_NUM = r"(?:\d+(?:\.\d+)?|an?|" + "|".join(sorted((w for w in _WORD_NUM if len(w) > 2), key=len, reverse=True)) + ")"
_DUR_UNIT = r"(hour|hr|minute|min|second|sec)s?"
_DURATION = re.compile(rf"\b(?:({_DUR_NUM})[ -]{_DUR_UNIT} and (a half|a quarter)|({_DUR_NUM}) and (a half|a quarter)[ -]{_DUR_UNIT}|"
                       rf"({_DUR_NUM})[ -]hours?(?: and|,)? ({_DUR_NUM})[ -](minute|min)s?|({_DUR_NUM})[ -]{_DUR_UNIT}(?: and|,)? ({_DUR_NUM})[ -](second|sec)s?|"
                       rf"half an? {_DUR_UNIT}|(?:a )?quarter of an hour|(\d+\.\d+)[ -]{_DUR_UNIT})(?![\w.])")


def whole_durations(text: str) -> str:
    """Durations in several words as one whole number: "two and a half minutes" -> "150 seconds", "an hour and ten minutes" -> "70 minutes"."""
    def number(word):
        return float(word) if re.match(r"\d", word) else _WORD_NUM[word]

    def seconds(value, unit):
        return value * (3600 if unit.startswith("h") else 60 if unit.startswith("m") else 1)

    def whole(m):
        g, part = m.groups(), {"a half": .5, "a quarter": .25}
        total = (seconds(number(g[0]) + part[g[2]], g[1]) if g[0] else seconds(number(g[3]) + part[g[4]], g[5]) if g[3] else
                 number(g[6]) * 3600 + number(g[7]) * 60 if g[6] else seconds(number(g[9]), g[10]) + number(g[11]) if g[9] else
                 seconds(.5, g[13]) if g[13] else seconds(float(g[14]), g[15]) if g[14] else 900)
        if abs(total - round(total)) > 1e-6:
            return m.group(0)
        total = round(total)
        return f"{total // 60} minutes" if total % 60 == 0 else f"{total} seconds"
    text = re.sub(r"\b(twenty|thirty|forty|fifty)[ -](one|two|three|four|five|six|seven|eight|nine)\b", lambda m: str(_WORD_NUM[m[1]] + _WORD_NUM[m[2]]), text)
    return _DURATION.sub(whole, text)


def quick_command(text: str) -> list[dict] | None:
    """Instant, model-free parsing of common single commands. Returns a list of steps or None."""
    raw = (text or "").strip()
    if not raw or len(raw) > 160:
        return None
    raw = _spelled_level(raw)

    raw = re.sub(r"^(?:(?:stop|wait|no wait)[,\s.!]+)+(?=(?:open|launch|close|turn|switch|set|play)\b)",
                 "", raw, flags=re.I)
    # Exclude voice/chat session control commands from PC control
    if re.search(r"\b(?:close|exit|quit|stop|end)\s+(?:this\s+)?(?:live\s+)?(?:voice|chat|session|conversation)\b", raw, re.I):
        return None

    # Live Screen: switch it, or ask about what is on the screen (before the "what is X" conversation rule).
    folded = raw.casefold()
    m = re.fullmatch(r"(?:(?:please\s+)?(?:start|turn\s+on|enable|open|switch\s+on)\s+(?:the\s+)?live\s+screen(?:\s+mode)?|live\s+screen\s+(?:on|chalu\s+karo|shuru\s+karo|on\s+karo))[.!]?", folded)
    if m:
        return [{"tool": "live_screen", "args": {"state": "on"}}]
    m = re.fullmatch(r"(?:(?:please\s+)?(?:stop|turn\s+off|disable|close|end|switch\s+off)\s+(?:the\s+)?live\s+screen(?:\s+mode)?|live\s+screen\s+(?:off|band\s+karo|off\s+karo))[.!]?", folded)
    if m:
        return [{"tool": "live_screen", "args": {"state": "off"}}]
    if screen_question(raw):
        return [{"tool": "look_at_screen", "args": {"question": raw}}]

    # Exclude general conversation and conceptual questions ("what is X", "how do I X")
    if re.match(r"^(?:how|why|who|what\s+is|what\s+are|what\s+was|what\s+were|explain|tell\s+me\s+about)\b", raw, re.I):
        # But allow "what's the time", "what's my battery", "how's my pc", "what windows are open", "what's on clipboard"
        if not re.search(r"\b(?:time|date|battery|charging|windows|apps|clipboard|pc|computer|system)\b", raw, re.I):
            return None
    if re.search(r"\b(?:play\s+a\s+game\s+with\s+me|tell\s+(?:me\s+)?a\s+story)\b", raw, re.I):
        return None

    # Check copy to clipboard first (preserves case of copied text)
    unprefixed = (raw or "").strip()
    prev = None
    while prev != unprefixed:
        prev = unprefixed
        unprefixed = _PREFIX.sub("", unprefixed).strip()
    m = re.fullmatch(r"copy\s+(?:the\s+text\s+)?([\"“”'])(.+?)[\"“”']\s+(?:to|into|onto)\s+(?:my\s+|the\s+)?clipboard[.!]?(?:\s+please)?", unprefixed, re.I | re.S) \
        or re.fullmatch(r"copy\s+(?:the\s+text\s+)?()(.+?)\s+(?:to|into|onto)\s+(?:my\s+|the\s+)?clipboard[.!]?(?:\s+please)?", unprefixed, re.I | re.S)
    if m and not re.fullmatch(r"(?:it|this|that|these|those|the\s+(?:answer|reply|response|text|result|last\s+\w+)|your\s+\w+)", m.group(2).strip(), re.I):
        return [{"tool": "copy_to_clipboard", "args": {"text": m.group(2).strip()}}]

    cleaned = clean_utterance(raw)
    cleaned = re.sub(r"^(?:now|then)[,\s]+(?=(?:close|open|launch|play|pause|switch)\b)", "", cleaned, flags=re.I)
    t = cleaned.lower()
    if not t:
        return None

    # Cancel / Stop first
    if re.fullmatch(r"stop|cancel|never\s+mind|nevermind|abort|ruko|bas|chup", t):
        return [{"tool": "cancel", "args": {}}]

    # 1. Clipboard
    if re.fullmatch(r"(?:what(?:'s| is)\s+(?:on|in)\s+(?:my\s+|the\s+)?clipboard|(?:read|show)\s+(?:me\s+)?(?:what(?:'s| is)\s+(?:on|in)\s+)?(?:my\s+|the\s+)?clipboard(?:\s+(?:text|contents?))?|what\s+did\s+i\s+(?:just\s+)?copy|clipboard(?:\s+kholo|\s+padho|\s+dikhao)?)", t):
        return [{"tool": "read_clipboard", "args": {}}]

    # 2. Open Windows / List Windows
    if re.fullmatch(r"(?:what|which)\s+(?:windows|apps|programs)\s+(?:are\s+)?(?:open|running)(?:\s+right\s+now)?|(?:list|show)\s+(?:me\s+)?(?:all\s+)?(?:my\s+|the\s+)?open\s+(?:windows|apps)|list\s+(?:all\s+)?(?:the\s+)?windows|open\s+windows", t):
        return [{"tool": "list_windows", "args": {}}]

    # 3. Switch Window
    # The background music player ("show the video") before window switching claims "bring up X".
    if re.fullmatch(r"(?:show|bring\s+up|bring\s+back)\s+(?:me\s+)?(?:the\s+)?(?:music\s+|youtube\s+|song\s+)?(?:video|player|music\s+player)(?:\s+(?:window|please))?|video\s+dikhao|gaana\s+dikhao", t):
        return [{"tool": "show_player", "args": {}}]
    m = re.fullmatch(r"switch\s+(?:over\s+)?to\s+(?:the\s+|my\s+)?(\S+(?:\s+\S+){0,2}?)(?:\s+(?:window|app))?|(?:switch\s+to|bring\s+up)\s+(?:the\s+|my\s+)?(.+?)(?:\s+window)?|bring\s+(?:the\s+|my\s+)?(.+?)(?:\s+window)?\s+to\s+the\s+front", t)
    if m:
        target = (m.group(1) or m.group(2) or m.group(3) or "").strip()
        if target and not re.search(r"\b(?:mode|theme|model|light|dark|voice|chat|tab|language|english|hindi|marathi|desktop|settings|folder|power|plan|profile|account|user)\b", target):
            return [{"tool": "switch_window", "args": {"name": target}}]

    # 4. Volume Control
    m = re.fullmatch(r"(?:(?:turn|set|put|bring|increase|raise|decrease|lower|reduce)\s+)?(?:the\s+|my\s+)?(volume|brightness)\s+(?:up\s+|down\s+)?to\s+"
                     + _NUM + r"\s*(?:%|percent)?", t)
    if m and int(m.group(2)) <= 100:
        return [{"tool": m.group(1), "args": {"level": int(m.group(2))}}]
    m = re.fullmatch(r"(?:set\s+(?:the\s+)?)?volume\s+(?:to\s+)?" + _NUM + r"\s*(?:%|percent)?|(?:set|turn)\s+(?:the\s+)?volume\s+(?:to\s+)?" + _NUM + r"\s*(?:%|percent)?|(?:vol|volume)\s+" + _NUM + r"\s*(?:%|percent)?|(?:aawaz|awaz|sound)\s+(?:ko\s+)?(?:set\s+)?(?:to\s+)?" + _NUM + r"\s*(?:%|percent)?(?:\s+karo)?|(?:aawaz|awaz|sound)\s+" + _NUM + r"\s*(?:%|percent)?(?:\s+karo)?", t)
    if m:
        val = int(m.group(1) or m.group(2) or m.group(3) or m.group(4) or m.group(5))
        return [{"tool": "volume", "args": {"level": val}}]

    if re.fullmatch(r"(?:max(?:imum)?|full)\s+volume|volume\s+(?:to\s+)?(?:max(?:imum)?|full)|(?:aawaz|awaaz|awaz)\s+(?:full|poori)(?:\s+karo)?", t):
        return [{"tool": "volume", "args": {"level": 100}}]

    _bit = r"(?:(?:make\s+it|make\s+the\s+(?:sound|volume)|turn\s+it)\s+)?(?:a\s+(?:bit|little)\s+|a\s+little\s+bit\s+|slightly\s+|thoda\s+)?"
    if re.fullmatch(r"(?:turn\s+(?:the\s+)?)?volume\s+up|turn\s+(?:it|the\s+volume)\s+up|" + _bit + r"louder|increase\s+(?:the\s+)?volume|vol\s+up|(?:aawaz|awaaz|awaz)\s+(?:badhao|tez(?:\s+karo)?)|volume\s+badhao|thoda\s+tez(?:\s+karo)?|sound\s+badhao", t):
        return [{"tool": "volume", "args": {"change": "up"}}]

    if re.fullmatch(r"(?:turn\s+(?:the\s+)?)?volume\s+down|turn\s+(?:it|the\s+volume)\s+down|" + _bit + r"(?:quieter|softer)|lower\s+(?:the\s+)?volume|vol\s+down|decrease\s+(?:the\s+)?volume|(?:aawaz|awaaz|awaz)\s+(?:kam(?:\s+karo)?|dheere(?:\s+karo)?)|volume\s+kam(?:\s+karo)?|thoda\s+kam(?:\s+karo)?|sound\s+kam(?:\s+karo)?", t):
        return [{"tool": "volume", "args": {"change": "down"}}]

    if re.fullmatch(r"(?:un)?mute(?:\s+(?:the\s+)?(?:volume|sound|audio|pc|computer))?|aawaz\s+band(?:\s+karo)?|mute(?:\s+karo)?|chup(?:\s+karo)?|sound\s+band(?:\s+karo)?", t):
        return [{"tool": "volume", "args": {"change": "mute"}}]

    # 5. Media Control
    if re.fullmatch(r"pause (?:the |this |that )?(?:open|current|playing) (?:song|video|track|music)", t):
        return [{"tool": "media", "args": {"action": "play_pause"}}]
    if re.fullmatch(r"(?:pause|resume|play)(?:\s+(?:that|the|this)?\s*(?:playing\s+)?(?:music|song|video|media|playback|track|audio))?|rok\s+do|pause(?:\s+karo)?|gaana\s+roko|chalao|resume(?:\s+karo)?|gaana\s+chalao|pause\s+it|resume\s+it|play\s+it", t):
        return [{"tool": "media", "args": {"action": "play_pause"}}]
    if re.fullmatch(r"continue(?:\s+playing)?(?:\s+(?:the\s+)?(?:song|music|video))?|unpause(?:\s+it)?|keep\s+playing", t):
        return [{"tool": "media", "args": {"action": "play_pause"}}]
    if re.fullmatch(r"play\s+(?:the\s+)?next(?:\s+(?:song|track|one|video))?|(?:go\s+to\s+)?(?:the\s+)?next\s+(?:song|track|video)|skip\s+(?:this|the)\s+(?:song|track|one|video)", t):
        return [{"tool": "media", "args": {"action": "next"}}]
    if re.fullmatch(r"(?:play\s+(?:the\s+)?previous|go\s+back\s+to\s+the\s+(?:last|previous))(?:\s+(?:song|track|one|video))?", t):
        return [{"tool": "media", "args": {"action": "previous"}}]
    if re.fullmatch(r"(?:next|skip)(?:\s+(?:that|the|this)?\s*(?:song|track|one|video))?|agla\s+gaana(?:\s+chalao)?|next\s+gaana|skip(?:\s+karo)?|next\s+one|skip\s+it", t):
        return [{"tool": "media", "args": {"action": "next"}}]
    if re.fullmatch(r"(?:previous|go back|back|last|replay)(?:\s+(?:that|the|this)?\s*(?:song|track|one|video))?|pichhla\s+gaana(?:\s+lagao)?|previous\s+gaana|previous\s+one|last\s+one|replay\s+it", t):
        return [{"tool": "media", "args": {"action": "previous"}}]
    if re.fullmatch(r"stop(?:\s+(?:that|the|this)?\s*(?:playing\s+)?(?:music|song|video|media|playback|track|audio))?|gaana\s+band(?:\s+karo)?|playback\s+stop|stop\s+it", t):
        return [{"tool": "media", "args": {"action": "stop"}}]

    # 6. Brightness Control
    m = re.fullmatch(r"(?:set\s+(?:the\s+)?)?brightness\s+(?:to\s+)?" + _NUM + r"\s*(?:%|percent)?|brightness\s+" + _NUM + r"\s*(?:%|percent)?", t)
    if m:
        return [{"tool": "brightness", "args": {"level": int(m.group(1) or m.group(2))}}]
    if re.fullmatch(r"(?:turn\s+(?:the\s+)?)?brightness\s+up|brighter|(?:make\s+(?:it|the\s+screen)\s+)?brighter|increase\s+(?:the\s+)?brightness|brightness\s+badhao|screen\s+brighter", t):
        return [{"tool": "brightness", "args": {"change": "up"}}]
    if re.fullmatch(r"(?:turn\s+(?:the\s+)?)?brightness\s+down|dimmer|(?:make\s+(?:it|the\s+screen)\s+)?dimmer|dim\s+(?:the\s+)?screen|lower\s+(?:the\s+)?brightness|decrease\s+(?:the\s+)?brightness|brightness\s+kam(?:\s+karo)?", t):
        return [{"tool": "brightness", "args": {"change": "down"}}]

    # 7. Screenshot
    if re.fullmatch(r"(?:take\s+a\s+)?screen\s?shot|capture\s+(?:the\s+|my\s+)?screen|screenshot\s+lo|screenshot\s+kheecho", t):
        return [{"tool": "screenshot", "args": {}}]

    # 8. System Power & Security (Lock, Sleep, Shutdown, Restart)
    if re.fullmatch(r"lock(?:\s+(?:the|my))?\s+(?:pc|computer|laptop|screen)|screen\s+lock(?:\s+karo)?|pc\s+lock(?:\s+karo)?", t):
        return [{"tool": "lock_pc", "args": {}}]
    if re.fullmatch(r"(?:put\s+(?:the\s+|my\s+)?(?:pc|computer|laptop)\s+to\s+sleep|go\s+to\s+sleep|sleep\s+(?:mode|the\s+pc)|pc\s+(?:ko\s+)?sula\s+do)", t):
        return [{"tool": "sleep_pc", "args": {}}]
    if re.fullmatch(r"(?:shut\s?down|turn\s+off|power\s+off)(?:\s+(?:the\s+|my\s+)?(?:pc|computer|laptop|system))?|pc\s+band(?:\s+karo)?|computer\s+band(?:\s+karo)?|laptop\s+band(?:\s+karo)?", t):
        return [{"tool": "shutdown_pc", "args": {}}]
    if re.fullmatch(r"(?:restart|reboot)(?:\s+(?:the\s+|my\s+)?(?:pc|computer|laptop|system))?|pc\s+restart(?:\s+karo)?|computer\s+restart(?:\s+karo)?", t):
        return [{"tool": "restart_pc", "args": {}}]
    if re.fullmatch(r"abort\s+shutdown|cancel\s+shutdown|don't\s+shut\s?down|shutdown\s+cancel(?:\s+karo)?", t):
        return [{"tool": "abort_shutdown", "args": {}}]

    # 9. Time and Date
    if re.fullmatch(r"(?:what(?:'s| is)\s+(?:the\s+)?time|what\s+time\s+is\s+it|current\s+time|tell\s+me\s+the\s+time|time\s+batao|time\s+bata\s+do|time\s+kya\s+(?:hua\s+)?hai|kitne\s+baje\s+hai)", t):
        return [{"tool": "get_time", "args": {}}]
    if re.fullmatch(r"(?:what(?:'s| is)\s+(?:today(?:'s)?\s+|the\s+)?date|what\s+date\s+is\s+it|today(?:'s)?\s+date|which\s+day\s+is\s+it|what\s+day\s+is\s+(?:it\s+)?today|aaj\s+konsa\s+din\s+hai|aaj\s+ki\s+date(?:\s+kya\s+hai)?|date\s+batao|day\s+batao)", t):
        return [{"tool": "get_date", "args": {}}]

    # 10. Battery and System Status
    if re.fullmatch(r"(?:what(?:'s| is)\s+(?:my\s+)?(?:battery|battery\s+level|battery\s+percentage|system\s+status|pc\s+status)|battery(?:\s+level|\s+percentage|\s+pct)?|system\s+status|pc\s+status|how(?:'s| is)\s+my\s+(?:pc|computer|battery)|is\s+my\s+(?:laptop|pc|computer)\s+charging(?:\s+right)?(?:\s+now)?|battery\s+kitni\s+hai|charging\s+ho\s+raha\s+hai(?:\s+kya)?|battery\s+status|how\s+much\s+(?:battery|charge)\s+(?:do\s+i\s+have|is\s+left|left|remaining)(?:\s+left)?|(?:check|show)\s+(?:my\s+|the\s+)?battery)", t):
        return [{"tool": "system_status", "args": {}}]

    # 11. Timers and Reminders
    if re.search(r"\b(?:timer|countdown|remind|alarm|wake|alert|ping)\b", t):
        t = whole_durations(t)
    unit_word = r"(second|sec|minute|min|minit|minnit|unit|hour|hr)"
    m = re.fullmatch(r"(?:set\s+(?:a\s+|the\s+)?|start\s+(?:a\s+|the\s+)?|put\s+(?:a\s+)?)?(?:timer\s+(?:for\s+|of\s+|to\s+)?(\d+|\w+(?:\s+five)?)\s+" + unit_word + r"s?(?:\s+(?:for|called)\s+(.+))?|(\d+|\w+)\s+" + unit_word + r"s?\s+timer(?:\s+(?:for|called)\s+(.+))?|timer\s+(\d+|\w+)\s+" + unit_word + r"s?)", t)
    if m:
        n, unit, label = (m.group(1), m.group(2), m.group(3)) if m.group(1) else (m.group(4), m.group(5), m.group(6)) if m.group(4) else (m.group(7), m.group(8), "")
        num = float(n) if n.isdigit() else _WORD_NUM.get(n)
        if num:
            minutes = num / 60 if unit.startswith("sec") else num * 60 if unit.startswith("h") else num
            return [{"tool": "timer", "args": {"minutes": minutes, "label": label or ""}}]

    m_rem = re.fullmatch(r"(?:remind\s+me|set\s+(?:a\s+|an\s+)?(?:reminder|alarm)|wake\s+me(?:\s+up)?|alert\s+me|ping\s+me)\s*(?:for\s+|to\s+|about\s+|that\s+)?(.*)", t)
    if m_rem:
        rest = m_rem.group(1).strip()
        rel = re.search(r"\bin\s+(\d+(?:\.\d+)?|an?|one|two|three|five|ten|fifteen|twenty|thirty|forty\s+five|sixty|half\s+an)\s+" + unit_word + r"s?", rest)
        if rel:
            n_val, u_val = rel.group(1), rel.group(2)
            num = 0.5 if n_val == "half an" else float(n_val) if re.match(r"\d", n_val) else _WORD_NUM.get(n_val)
            if num:
                mins = num / 60 if u_val.startswith("sec") else num * 60 if u_val.startswith("h") else num
                clean_rest = (rest[:rel.start()] + " " + rest[rel.end():]).strip()
                clean_rest = re.sub(r"^(?:to|that|about|for)\s+|\s+(?:to|that|about)$", "", re.sub(r"\s+", " ", clean_rest)).strip(" ,")
                lbl = "Reminder: " + (clean_rest[:1].upper() + clean_rest[1:] if clean_rest else ("Wake up" if "wake" in t else "Reminder"))
                return [{"tool": "timer", "args": {"minutes": round(mins, 3), "label": lbl}}]
        else:
            r = re.search(r"(?:\bat\s+|\bfor\s+)?\b\d{1,2}(?::\d{2})?\s*(?:am|pm|a\.m\.|p\.m\.)|\bat\s+\d{1,2}(?::\d{2})?\b|\b(?:tonight|this evening)\b", rest)
            if r:
                import assistant_actions as aa
                when = aa.parse_when(r.group(0) if r.group(0).strip().startswith("at") else "at " + r.group(0).replace("for ", "").strip())
                if when:
                    minutes = (when - _dt.datetime.now()).total_seconds() / 60
                    if 0 < minutes <= 24 * 60:
                        clean_rest = (rest[:r.start()] + " " + rest[r.end():]).strip()
                        clean_rest = re.sub(r"^(?:to|that|about|for)\s+|\s+(?:to|that|about)$", "", re.sub(r"\s+", " ", clean_rest)).strip(" ,")
                        lbl = "Reminder: " + (clean_rest[:1].upper() + clean_rest[1:] if clean_rest else ("Wake up" if t.startswith("wake") else "Alarm" if "alarm" in t else "Time's up"))
                        return [{"tool": "timer", "args": {"minutes": round(minutes, 3), "label": lbl}}]

    # 12. Show Desktop
    if re.fullmatch(r"show\s+(?:me\s+)?(?:the\s+)?desktop|minimi[sz]e\s+(?:all|everything)(?:\s+windows)?|hide\s+(?:all\s+)?(?:the\s+)?windows|desktop\s+dikhao", t):
        return [{"tool": "show_desktop", "args": {}}]

    # 13. Folders and Recent Downloads
    if re.fullmatch(r"(?:(?:open|show|show\s+me|reveal)\s+)?(?:my\s+|the\s+)?(?:most\s+)?(?:recent|latest|last|newest)\s+(?:downloads?|downloaded\s+file|file\s+i\s+downloaded)|recent\s+files?|aakhri\s+download", t):
        return [{"tool": "open_recent_downloads", "args": {}}]

    m = re.fullmatch(r"(?:open|show|show\s+me|go to|kholo)\s+(?:my\s+|the\s+)?(downloads?|documents?|desktop|pictures?|photos|images|music|videos?|movies)(?:\s+folder)?|(?:\s*my\s+)?(downloads?|documents?|desktop|pictures?|photos|images|music|videos?|movies)\s+(?:folder\s+)?kholo", t)
    if m:
        folder_name = m.group(1) or m.group(2)
        return [{"tool": "open_folder", "args": {"name": folder_name}}]

    radio = r"(bluetooth|wi-?fi|wi fi)"
    device = r"(?:\s+on\s+(?:(?:my|the|this)\s+)?(?:laptop|pc|computer|device))?"
    m = re.fullmatch(r"(?:turn|switch|set)\s+(on|off)\s+(?:the\s+|my\s+)?" + radio + device
                     + r"|(?:turn|switch|set)\s+(?:the\s+|my\s+)?" + radio + r"\s+(?:to\s+)?(on|off)" + device, t)
    if m:
        kind = "bluetooth" if (m.group(2) or m.group(3)) == "bluetooth" else "wifi"
        return [{"tool": "set_radio", "args": {"radio": kind, "state": m.group(1) or m.group(4)}}]

    # 14. Settings
    m = re.fullmatch(r"(?:open\s+)?(?:the\s+)?(wi-?fi|wifi|bluetooth|display|sound|battery|update|windows update|notifications?|privacy|storage|night light|network|default apps|date and time)\s+settings|open\s+settings(?:\s+for\s+(.+))?", t)
    if m:
        page = (m.group(1) or m.group(2) or "settings").replace("notification", "notifications").replace("notificationss", "notifications")
        if page == "windows update":
            page = "update"
        return [{"tool": "open_settings", "args": {"page": page}}]

    # Named media on YouTube is never an installed-app lookup.
    m = re.fullmatch(r"(?:open|launch|put on|start)\s+(.+?)\s+(?:on|in)\s+youtube", cleaned, re.I)
    if m:
        return [{"tool": "play_music", "args": {"query": m[1], "source": "youtube"}}]

    # 15. YouTube & Music (preserves case from `cleaned`)
    m = re.fullmatch(r"(?:(?:open|go\s+to|launch)\s+(?:youtube|yt)\s+(?:and\s+)?(?:play|search(?:\s+for)?)\s+(.+))|(?:play|chalao|lagao|bajao)\s+(.+?)\s+(?:on|in)\s+(?:youtube|yt)|youtube\s+pe\s+(.+?)\s+(?:chalao|lagao|bajao|play\s+karo)", cleaned, re.I)
    if m:
        song = (m.group(1) or m.group(2) or m.group(3)).strip()
        return [{"tool": "play_music", "args": {"query": song, "source": "youtube"}}]

    m = re.fullmatch(r"search\s+(?:on\s+)?(?:youtube|yt)\s+(?:for\s+)?(.+)", cleaned, re.I)
    if m:
        return [{"tool": "play_music", "args": {"query": m.group(1).strip(), "source": "youtube"}}]

    # 15b. Plain "play X" / Hinglish "X bajao": play_music tries an installed game, then YouTube.
    m = re.fullmatch(r"(?:play|put\s+on|bajao|lagao|sunao)\s+(?:me\s+)?(?:some\s+|the\s+song\s+|the\s+)?(.+?)", cleaned, re.I) \
        or re.fullmatch(r"(.+?)\s+(?:(?:wala\s+|ka\s+)?(?:gaana|gana|song)\s+)?(?:bajao|chalao|lagao|sunao|play\s+karo)", cleaned, re.I)
    if m:
        q = m.group(1).strip()
        if len(q.split()) <= 8 and not re.match(r"(?:something|anything|whatever|a\s+(?:song|game)\b|me\b|with\b|around\b)", q, re.I) \
                and not re.search(r"\b(?:radio|podcast|for\s+me|you\s+like)\b|\b(?:timer|alarm|countdown|reminder)$|^(?:(?:mujhe|mala|hamein|humein|ek|koi|koee|ekhadi)\s+)+(?:achchh?i\s+|chhoti\s+)?"
                                  r"(?:kahaa?ni|goshta?|chutakulaa?|chutkula|kavitaa?|joke|khabar(?:en)?|story|news)$|^(?:kahaa?ni|chutakulaa?|chutkula|khabar(?:en)?)$", q, re.I) \
                and not re.fullmatch(r"(?:it|this|that|music|songs?|again|on|gaana|gana|ek|koi|koee|ekhade?|.*\bgames?\b.*|(?:the\s+)?(?:next|previous|last)\b.*)", q, re.I) \
                and not re.search(r"\b(?:on|in)\s+(?:spotify|apple\s+music|vlc|groove)\b", q, re.I):
            return [{"tool": "play_music", "args": {"query": q, "source": "youtube"}}]

    # 15c. Web search in the browser, only when the message names Google or the browser and wants nothing else. "Search the web
    # for X" is answered in the app from the pages it reads (live test 2026-12-04: it opened a Google tab and gave no answer).
    m = re.fullmatch(r"(?:search\s+(?:on\s+)?google\s+(?:for\s+)?|google\s+(?:search\s+)?(?:for\s+)?|search\s+(?:in|on|with)\s+(?:my\s+|the\s+)?(?:web\s+)?browser\s+(?:for\s+)?)(.+)", cleaned, re.I)
    if m and not re.search(r"(?:,|\b(?:and|then))\s*(?:then\s+)?(?:tell|show|give|explain|summari[sz]e|draw|make|create|compare|work\s+out|calculate|list|write|answer)\b", m.group(1), re.I):
        from urllib.parse import quote_plus
        return [{"tool": "open_website", "args": {"url": "https://www.google.com/search?q=" + quote_plus(m.group(1).strip())}}]

    # 16. Web URL / Domain
    m = re.fullmatch(r"(?:open|go to|visit)\s+((?:https?://)?[a-z0-9.-]+\.(?:com|org|net|io|in|dev|ai|co|edu|gov|tv|me)(?:/\S*)?)", t)
    if m:
        return [{"tool": "open_website", "args": {"url": m.group(1)}}]

    # "Open in the background" describes the target window, not a second request.
    if t.startswith("close "):
        cleaned = re.sub(r"\s+(?:(?:which|that)\s+(?:is|are)\s+)?(?:open(?:ed)?\s+)?in\s+(?:the\s+)?(?:background|taskbar)$",
                         "", cleaned, flags=re.I)
        t = cleaned.lower()

    # 17. Close App
    # "Close all the windows/tabs" names no app; never turn "the"/"all" into an app name.
    if re.fullmatch(r"close\s+(?:(?:all|every)\s+(?:of\s+)?)?(?:the\s+|my\s+)?(?:open\s+|other\s+)?(?:windows?|tabs?|apps?|programs?)(?:\s+(?:that\s+are|which\s+are)?\s*open(?:ed)?)?", t):
        return None
    # "Close all the Chrome tabs" / "close the Chrome tab": there is no per-tab control, so it closes the
    # browser (close_app asks for confirmation first).
    m = re.fullmatch(r"close\s+(?:all\s+(?:of\s+)?)?(?:the\s+|my\s+)?(?:open\s+)?(.+?)\s+tabs?(?:\s+(?:that\s+are|which\s+are|which\s+is|that\s+is)?\s*open(?:ed)?)?", cleaned, re.I)
    if m and m.group(1).casefold() not in {"this", "current", "active", "all", "other"}:
        return [{"tool": "close_app", "args": {"name": m.group(1)}}]
    m = re.fullmatch(r"close\s+(?:all\s+(?:of\s+)?)?(?:the\s+)?(.+?)\s+windows?"
                     r"(?:\s+(?:(?:that\s+are|which\s+are)\s+)?open(?:ed)?)?"
                     r"(?:\s+in\s+(?:the\s+)?(?:background|taskbar))?", cleaned, re.I)
    if m and m.group(1).casefold() not in {"this", "current", "active"}:
        return [{"tool": "close_app", "args": {"name": m.group(1)}}]
    if re.fullmatch(r"close\s+(?:this|the\s+current|the\s+active|current|active)\s+window|close\s+it", t):
        return [{"tool": "close_app", "args": {"name": "current window"}}]
    m = re.fullmatch(r"(?:close|quit|exit|kill)\s+(?:the\s+)?(.+?)(?:\s+(?:app|application|program|window))?|(.+?)\s+(?:app|application|window)?\s*band(?:\s+karo)?", cleaned, re.I)
    if m:
        app_name = (m.group(1) or m.group(2) or "").strip()
        if app_name and not re.search(r"\b(?:voice|live|chat|session|conversation|pc|computer|laptop|gaana|playback|audio|aawaz)\b", app_name, re.I):
            return [{"tool": "close_app", "args": {"name": app_name}}]

    m = re.fullmatch(r"(?:open|launch|start|find)\s+(?:me\s+)?(.+\b(?:songs?|track|album|gaana|gana|playlist)\b.*?)", cleaned, re.I)
    if m and not re.search(r"\b(?:file|folder|spotify|apple\s+music|vlc|groove)\b", m.group(1), re.I):
        return [{"tool": "play_music", "args": {"query": m.group(1).strip(), "source": "youtube"}}]

    if t in {"open file explorer", "launch file explorer"}:
        return [{"tool": "open_app", "args": {"name": "File Explorer"}}]
    m = re.fullmatch(r"(?:open|launch|start)\s+(?:the\s+)?(.+?)(?:\s+app)?|(.+?)\s+(?:app\s+)?(?:kholo|chalu\s+karo|open\s+karo)", cleaned, re.I)
    if m and re.match(r"start\b", cleaned, re.I) and re.search(r"\b(?:timer|countdown|alarm|recording|over|again|a\b|an\b)", m.group(1) or "", re.I):
        m = None
    if m:
        m = re.match(r"(.*)", (m.group(1) or m.group(2)).strip())
    if m and not re.search(r"\b(?:file|folder|document|photo|chat|conversation|voice|session|and|then)\b|[;,]", m.group(1), re.I):
        return [{"tool": "open_app", "args": {"name": m.group(1)}}]

    # 18. Find Files (preserves case from `cleaned`)
    m = re.fullmatch(r"(?:find|search for|look for|where is|dhoondho)\s+(?:my\s+|the\s+)?(?:file\s+(?:called\s+|named\s+)?)?(.+?)(?:\s+file)?", cleaned, re.I)
    if m and len(m.group(1)) >= 2 and _names_a_file(cleaned) and not re.search(r"\b(?:conversations?|chats?|messages?|discuss\w*|talked|we|our|said|told)\b", m.group(1), re.I):
        return [{"tool": "find_files", "args": {"query": m.group(1).strip()}}]

    return None


match_command = quick_command
