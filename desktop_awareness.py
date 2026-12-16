"""Studio Live: which app is in front and what is in its window (phase 2).

Read only. It looks when a request needs it, keeps nothing afterwards and never logs what it read. Window contents come
from Windows UI Automation through plain ctypes, so there is no extra package.

Rules that hold below the model, in code:
  - nothing is read while the setting `live_desktop` is off
  - excluded apps (password managers, banks, private browser windows, the user's own list) give nothing at all
  - the value of a password field is never asked for
  - Studio's own windows are never read or used
  - every call runs on its own thread with a time limit: a stuck app cannot hold Studio up
"""
from __future__ import annotations

import ctypes
import os
import queue
import re
import threading
import time
from ctypes import POINTER, byref, c_int, c_void_p
from dataclasses import dataclass, field

READ_LIMIT_S = 2.5
MAX_ELEMENTS = 4000
MAX_TEXT = 6000

# Windows control type number -> the plain word used for it.
TYPES = {50000: "button", 50002: "checkbox", 50003: "dropdown", 50004: "text box", 50005: "link", 50007: "item", 50008: "list",
         50011: "menu item", 50013: "option", 50015: "slider", 50016: "number box", 50019: "tab", 50020: "text", 50021: "toolbar",
         50023: "tree", 50024: "item", 50025: "custom", 50026: "group", 50028: "table", 50029: "row", 50030: "document",
         50031: "split button", 50032: "window", 50033: "pane", 50035: "header"}
ACTIONABLE = frozenset({"button", "checkbox", "dropdown", "text box", "link", "item", "menu item", "option", "slider", "number box",
                        "tab", "split button", "document"})
TEXT_FIELDS = frozenset({"text box", "number box", "document", "dropdown"})

# Invoke, Value, Scroll, ExpandCollapse, SelectionItem, Text, Toggle: ids of the "is this available" property -> name.
PATTERNS = {30031: "invoke", 30043: "value", 30034: "scroll", 30028: "expand", 30036: "select", 30040: "text", 30041: "toggle"}
PATTERN_ID = {"invoke": 10000, "value": 10002, "scroll": 10004, "expand": 10005, "select": 10010, "text": 10014, "toggle": 10015,
              "scroll_item": 10017}

# Never read and never used, whatever the settings say: Windows' own permission and sign-in windows.
SECURE = frozenset({"consent", "credentialuibroker", "logonui", "lockapp", "winlogon"})
EXCLUDED_APPS = ("1password", "bitwarden", "keepass", "keepassxc", "lastpass", "dashlane", "nordpass", "protonpass", "enpass",
                 "roboform", "authy", "ledger live", "exodus")
_PRIVATE_TITLE = re.compile(r"\b(?:inprivate|incognito|private browsing|private window|net ?banking|internet banking|online banking|"
                            r"(?:hdfc|icici|axis|kotak|sbi|yes|canara|federal|idfc|paytm payments) ?bank|onlinesbi|paypal|password manager|"
                            r"vault)\b|(?:inkognito|privat(?:er|es) (?:fenster|modus))", re.I)


class DesktopOff(RuntimeError):
    """The user has not switched this on."""


class Excluded(RuntimeError):
    """This app is on the private list."""


@dataclass
class Control:
    """One thing in a window. `ref` is the live UI Automation element, valid only on the reader's thread."""
    index: int
    name: str
    type: str
    rect: tuple = (0, 0, 0, 0)
    enabled: bool = True
    password: bool = False
    focused: bool = False
    can: frozenset = frozenset()
    note: str = ""            # what it holds now: '= "Dentist"', "(on)"; only filled in for "use_app"
    hint: str = ""          # automation id, used only to tell two controls apart
    ref: object = field(default=None, repr=False, compare=False)

    @property
    def key(self):
        return (self.type, self.name, self.hint)

    def line(self) -> str:
        # The end of a long name says how long, how old and how often watched: "the shortest one", "the newest one".
        name = self.name if len(self.name) <= 110 else self.name[:55] + " … " + self.name[-50:]
        return f"[{self.index}] {self.type} \"{name}\"" + (" " + self.note if self.note else "") + ("" if self.enabled else " (greyed out)")


@dataclass
class Snapshot:
    window: dict
    controls: list
    ms: float = 0.0
    truncated: bool = False

    @property
    def actionable(self):
        return [c for c in self.controls if c.type in ACTIONABLE and c.name and not c.password]

    def signature(self, focus=True):
        """Equal for two looks at an unchanged window. focus=False: the cursor moving is not a change."""
        return (self.window.get("handle"), self.window.get("title"),
                hash(tuple((c.type, c.name, c.enabled, c.focused and focus) for c in self.controls)))


def app_label(window: dict) -> str:
    """"chrome" -> "Google Chrome"; an unknown program keeps its own name."""
    process = str(window.get("process") or "").strip()
    known = {"chrome": "Google Chrome", "msedge": "Microsoft Edge", "firefox": "Firefox", "brave": "Brave", "explorer": "File Explorer",
             "winword": "Word", "excel": "Excel", "powerpnt": "PowerPoint", "outlook": "Outlook", "olk": "Outlook", "code": "Visual Studio Code",
             "notepad": "Notepad", "windowsterminal": "Terminal", "cmd": "Command Prompt", "powershell": "PowerShell", "spotify": "Spotify",
             "whatsapp": "WhatsApp", "whatsapp.root": "WhatsApp", "ms-teams": "Teams", "calculatorapp": "Calculator", "systemsettings": "Settings",
             "acrobat": "Adobe Acrobat", "vlc": "VLC", "mspaint": "Paint", "taskmgr": "Task Manager"}
    key = process.casefold()
    if key == "applicationframehost":  # a Store app: the title is its name
        return str(window.get("title") or "this app")
    return known.get(key) or (process[:1].upper() + process[1:] if process else str(window.get("title") or "this app"))


def is_excluded(window: dict, extra=()) -> bool:
    """Private apps by program name, by window title, and by the user's own list (either of the two)."""
    process, title = str(window.get("process") or "").casefold(), str(window.get("title") or "").casefold()
    if process in SECURE or _PRIVATE_TITLE.search(title):
        return True
    if any(name in process or process and process in name.replace(" ", "") for name in EXCLUDED_APPS if len(process) > 3):
        return True
    return any(name in process or name in title for name in (str(e).casefold().strip() for e in extra or ()) if len(name) > 1)


# ---------------------------------------------------------------- UI Automation, through ctypes

class _GUID(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint32), ("b", ctypes.c_uint16), ("c", ctypes.c_uint16), ("d", ctypes.c_ubyte * 8)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long), ("right", ctypes.c_long), ("bottom", ctypes.c_long)]


class _VARIANT(ctypes.Structure):
    class _U(ctypes.Union):
        _fields_ = [("boolVal", ctypes.c_short), ("lVal", ctypes.c_long), ("pad", ctypes.c_uint64 * 2)]
    _fields_ = [("vt", ctypes.c_ushort), ("r1", ctypes.c_ushort), ("r2", ctypes.c_ushort), ("r3", ctypes.c_ushort), ("u", _U)]


def _bstr():
    """(make, free) for Windows' own text type."""
    lib = ctypes.WinDLL("oleaut32")
    make, free = lib.SysAllocString, lib.SysFreeString
    make.restype, make.argtypes, free.restype, free.argtypes = c_void_p, [ctypes.c_wchar_p], None, [c_void_p]
    return make, free


_make_text, _free_text = _bstr() if os.name == "nt" else (None, None)


class _Com:
    """A counted COM pointer: released when Python lets go of it, on the thread that made it."""
    __slots__ = ("p",)

    def __init__(self, pointer):
        self.p = pointer

    def call(self, slot, types, *args):
        table = ctypes.cast(self.p, POINTER(POINTER(c_void_p)))[0]
        return ctypes.WINFUNCTYPE(ctypes.HRESULT, c_void_p, *types)(table[slot])(self.p, *args)

    def out(self, slot, types=(), *args):
        """Call a method whose last argument is a returned interface; None when Windows returns nothing."""
        result = c_void_p()
        self.call(slot, (*types, POINTER(c_void_p)), *args, byref(result))
        return _Com(result) if result.value else None

    def number(self, slot, kind=c_int):
        value = kind()
        self.call(slot, (POINTER(kind),), byref(value))
        return value.value

    def text(self, slot, types=(), *args) -> str:
        value = c_void_p()
        self.call(slot, (*types, POINTER(c_void_p)), *args, byref(value))
        if not value.value:
            return ""
        try:
            return ctypes.wstring_at(value.value)
        finally:
            _free_text(value)

    def __del__(self):
        try:
            if self.p and self.p.value:
                table = ctypes.cast(self.p, POINTER(POINTER(c_void_p)))[0]
                ctypes.WINFUNCTYPE(ctypes.c_ulong, c_void_p)(table[2])(self.p)
                self.p = None
        except Exception:
            pass


class UIAutomation:
    """The few calls Studio needs. Every method runs on the reader's thread (see Reader)."""

    def __init__(self):
        ole = ctypes.OleDLL("ole32")
        try:
            ole.CoInitializeEx(None, 0)
        except OSError:
            pass  # this thread already has another kind of apartment; UI Automation works from both
        ids = []
        for text in ("{e22ad333-b25f-460c-83d0-0581107395c9}", "{34723aff-0c9d-49d0-9896-7ab52df8cd8a}"):  # CUIAutomation8, IUIAutomation2
            guid = _GUID(); ole.CLSIDFromString(ctypes.c_wchar_p(text), byref(guid)); ids.append(guid)
        pointer = c_void_p()
        ole.CoCreateInstance(byref(ids[0]), None, 1, byref(ids[1]), byref(pointer))
        self.uia = _Com(pointer)
        self.uia.call(59, (c_int,), 0)         # AutoSetFocus off: pressing a button must not pull its window to the front (and cost 2 s)
        self.view = self.uia.out(18)           # ControlViewCondition
        self.request = self.uia.out(20)        # CreateCacheRequest
        # type, name, rectangle, enabled, off screen, password, focus, automation id, and which actions it takes
        for prop in (30003, 30005, 30001, 30010, 30022, 30019, 30008, 30011, 30012, 30020, *PATTERNS):  # ... class, window handle
            self.request.call(3, (c_int,), prop)

    def _control(self, element, index):
        rect = _RECT(); element.call(75, (POINTER(_RECT),), byref(rect))
        can = set()
        for prop, name in PATTERNS.items():
            value = _VARIANT()
            element.call(12, (c_int, POINTER(_VARIANT)), prop, byref(value))
            if value.vt == 11 and value.u.boolVal:
                can.add(name)
        return Control(index=index, name=re.sub(r"\s+", " ", element.text(55)).strip()[:300], type=TYPES.get(element.number(53), "other"),
                       rect=(rect.left, rect.top, rect.right, rect.bottom), enabled=bool(element.number(60)),
                       password=bool(element.number(67)), focused=bool(element.number(58)), can=frozenset(can),
                       hint=element.text(61)[:80], ref=element)

    def controls(self, handle, limit=MAX_ELEMENTS):
        """Visible controls of one window in reading order, plus whether the list was cut."""
        root = self.uia.out(6, (c_void_p,), handle)
        found = root.out(8, (c_int, c_void_p, c_void_p), 4, self.view.p, self.request.p) if root else None
        if found is None:
            return [], False
        total, out = found.number(3), []
        for i in range(min(total, limit)):
            try:
                element = found.out(4, (c_int,), i)
                if element is None or element.number(70):  # off screen
                    continue
                out.append(self._control(element, len(out) + 1))
            except OSError:
                continue  # it disappeared while the window was being read
        return out, total > limit

    def focused(self):
        element = self.uia.out(12, (c_void_p,), self.request.p)
        return self._control(element, 0) if element else None

    def pattern(self, control, name):
        return control.ref.out(16, (c_int,), PATTERN_ID[name])

    def value(self, control) -> str | None:
        """What a field holds; None when it cannot be read. Never asked of a password field."""
        if control.password:
            raise Excluded("That is a password field.")
        if "value" in control.can:
            pattern = self.pattern(control, "value")
            return pattern.text(4) if pattern else None
        if "text" in control.can:
            return self.document_text(control)
        return None

    def document_text(self, control, limit=MAX_TEXT) -> str:
        pattern = None if control.password else self.pattern(control, "text")
        whole = pattern.out(7) if pattern else None
        return whole.text(12, (c_int,), limit) if whole else ""

    def selection(self, control, limit=MAX_TEXT) -> str:
        pattern = None if control.password or "text" not in control.can else self.pattern(control, "text")
        ranges = pattern.out(5) if pattern else None
        parts = [ranges.out(4, (c_int,), i).text(12, (c_int,), limit) for i in range(ranges.number(3))] if ranges else []
        return "\n".join(p for p in parts if p).strip()[:limit]

    # ---- acting through the control itself: no mouse, no keys, and it cannot land in another window
    def invoke(self, control):
        """A classic button gets its click as a message: Invoke would wait until the dialog it opens is closed, and with it
        everything else in that program."""
        handle = control.ref.number(68, c_void_p)
        if handle and control.type == "button" and "button" in control.ref.text(62).casefold():
            post = ctypes.WinDLL("user32").PostMessageW
            post.argtypes = [c_void_p, ctypes.c_uint, c_void_p, c_void_p]
            if post(handle, 0xF5, None, None):  # BM_CLICK
                return
        self.pattern(control, "invoke").call(3, ())

    def toggle(self, control):
        self.pattern(control, "toggle").call(3, ())

    def toggle_state(self, control) -> int:
        return self.pattern(control, "toggle").number(4)

    def select(self, control):
        self.pattern(control, "select").call(3, ())

    def under(self, control, x, y) -> bool:
        """The thing at this point of the screen is the control itself or lies inside it: nothing else would take the click."""
        from ctypes import wintypes as w
        here, walker = self.uia.out(7, (w.POINT,), w.POINT(x, y)), self.uia.out(14)  # ElementFromPoint, ControlViewWalker
        for _ in range(8):
            if here is None:
                return False
            same = c_int()
            self.uia.call(3, (c_void_p, c_void_p, POINTER(c_int)), control.ref.p, here.p, byref(same))
            if same.value:
                return True
            here = walker.out(3, (c_void_p,), here.p)
        return False

    def is_selected(self, control) -> bool:
        return bool(self.pattern(control, "select").number(6))

    def expand(self, control):
        pattern = self.pattern(control, "expand")
        pattern.call(4 if pattern.number(5) == 1 else 3, ())

    def set_value(self, control, text):
        value = _make_text(text)
        try:
            self.pattern(control, "value").call(3, (c_void_p,), value)
        finally:
            _free_text(value)

    def read_only(self, control) -> bool:
        return bool(self.pattern(control, "value").number(5)) if "value" in control.can else True

    def focus(self, control):
        control.ref.call(3, ())

    def scroll(self, control, amount):
        """amount: 0 page up, 3 page down (UI Automation ScrollAmount: LargeDecrement, LargeIncrement)."""
        self.pattern(control, "scroll").call(3, (c_int, c_int), 2, amount)

    def scroll_position(self, control) -> float:
        return float(self.pattern(control, "scroll").number(6, ctypes.c_double))


class Reader:
    """One thread that talks to UI Automation. A call that takes too long is given up and its thread left behind."""

    def __init__(self, make=UIAutomation):
        self.make = make
        self._lock = threading.Lock()
        self._jobs: queue.Queue | None = None

    def _work(self, jobs):
        try:
            uia, failed = self.make(), None
        except Exception as exc:
            uia, failed = None, exc
        while True:
            job = jobs.get()
            if job is None:
                return
            fn, box, done = job
            try:
                if failed is not None:
                    raise failed
                box["value"] = fn(uia)
            except BaseException as exc:
                box["error"] = exc
            done.set()
            del job, fn, box, done

    def run(self, fn, limit=READ_LIMIT_S):
        with self._lock:
            if self._jobs is None:
                self._jobs = queue.Queue()
                threading.Thread(target=self._work, args=(self._jobs,), name="desktop-reader", daemon=True).start()
            jobs, box, done = self._jobs, {}, threading.Event()
            jobs.put((fn, box, done))
            if not done.wait(limit):
                jobs.put(None)
                self._jobs = None
                raise TimeoutError("That app is not answering right now.")
        if "error" in box:
            error = box["error"]
            if isinstance(error, OSError):
                raise RuntimeError("Windows did not let me look into that app.") from error
            raise error
        return box["value"]


def user_input_tick() -> int:
    """Milliseconds (Windows tick count) of the last key press or mouse move, including injected ones."""
    class Info(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint32)]
    info = Info(ctypes.sizeof(Info), 0)
    try:
        ctypes.windll.user32.GetLastInputInfo(byref(info))
    except Exception:
        return 0
    return int(info.time)


class DesktopAwareness:
    """What the Assistant may know about the window in front."""

    def __init__(self, config=lambda: {}, windows=None, reader=None, own_pid=None, pid_of=None, popup_of=None):
        import pc_control
        self.config, self.windows_fn = config, windows or pc_control.win_list_windows
        self.reader = reader or Reader()
        self.own_pid = os.getpid() if own_pid is None else own_pid
        self.pid_of = pid_of or _window_pid
        self.popup_of = popup_of or (_open_dialog if windows is None else lambda handle: None)

    # ---- permission
    def allowed(self) -> bool:
        return str((self.config() or {}).get("live_desktop", "off")).strip().lower() == "on"

    def _need(self):
        if not self.allowed():
            raise DesktopOff("To do that I need to see the app in front. You can switch that on under Settings, Voice, Studio Live.")

    def excluded(self, window) -> bool:
        listed = (self.config() or {}).get("live_excluded_apps", "")
        extra = re.split(r"[,;\n]", listed) if isinstance(listed, str) else list(listed or [])
        return is_excluded(window, extra) or bool(window.get("app_title")) and is_excluded({**window, "title": window["app_title"]}, extra)

    # ---- which window
    def front(self) -> dict | None:
        """The app the user is working in: the top window that is not Studio itself. Enumerated when asked, so nothing
        runs in the background."""
        for window in self.windows_fn() or []:
            if window.get("minimized") or self.pid_of(window["handle"]) == self.own_pid:
                continue
            return self._with_dialog(window)
        return None

    def _with_dialog(self, window) -> dict:
        """A dialog that is open over its app is what the user sees and what must be answered."""
        dialog = self.popup_of(window["handle"])
        return {**window, **dialog, "over": window["handle"], "app_title": window.get("title", "")} if dialog else dict(window)

    def target(self, handle=None) -> dict:
        self._need()
        window = self.front()
        if handle is not None and (window is None or window["handle"] != handle):
            every = [w for w in self.windows_fn() or []]
            window = next((dict(w) for w in every if w["handle"] == handle), None) \
                or next((w for w in map(self._with_dialog, every) if w["handle"] == handle), None)
        if window is None:
            raise RuntimeError("No other app window is open.")
        if self.excluded(window):
            raise Excluded("That app is on your private list, so I don't look at it or use it.")
        return window

    # ---- what is in it
    def look(self, handle=None) -> Snapshot:
        window = self.target(handle)
        started = time.perf_counter()
        controls, cut = self.reader.run(lambda uia: uia.controls(window["handle"]))
        return Snapshot(window, controls, round((time.perf_counter() - started) * 1000, 1), cut)

    def describe(self) -> dict:
        window = self.target()
        name, title = app_label(window), str(window.get("title") or "")
        shown = re.sub(r"\s+[-–—]\s+" + re.escape(name) + r"$", "", title, flags=re.I).strip()
        more = f": {shown}" if shown and shown.casefold() != name.casefold() else ""
        return {"app": name, "title": title, "message": f"You're in {name}{more}."}

    def selected_text(self) -> str:
        window = self.target()

        def read(uia):
            control = uia.focused()
            if control is not None:
                text = uia.selection(control)
                if text:
                    return text
            for control in uia.controls(window["handle"])[0]:
                if "text" in control.can and control.type in ("document", "text box"):
                    text = uia.selection(control)
                    if text:
                        return text
            return ""
        return self.reader.run(read)

    def text(self, limit=MAX_TEXT) -> str:
        """The words in the window in front: the main document if it has one, otherwise its visible labels."""
        window = self.target()

        def read(uia):
            controls, _ = uia.controls(window["handle"])
            area = lambda c: max(0, c.rect[2] - c.rect[0]) * max(0, c.rect[3] - c.rect[1])
            for control in sorted((c for c in controls if c.type in ("document", "text box") and not c.password), key=area, reverse=True)[:3]:
                text = uia.document_text(control, limit) if "text" in control.can else (uia.value(control) or "")
                if len(text.split()) >= 5:
                    return text
            seen, lines = set(), []
            for control in controls:
                if control.name and not control.password and control.name not in seen and control.type != "window":
                    seen.add(control.name); lines.append(control.name)
            return "\n".join(lines)
        text = re.sub(r"[ \t\r\f\v ￼]+", " ", self.reader.run(read) or "")
        return re.sub(r"\s*\n\s*", "\n", text).strip()[:limit]


def _open_dialog(handle) -> dict | None:
    """The dialog in front of this window, when it has one: {"handle", "title", "class"}."""
    from ctypes import wintypes as w
    try:
        u = ctypes.WinDLL("user32")
        u.GetLastActivePopup.restype, u.GetLastActivePopup.argtypes = w.HWND, [w.HWND]
        u.IsWindowVisible.argtypes = u.IsWindowEnabled.argtypes = [w.HWND]
        popup = u.GetLastActivePopup(handle)
        if not popup or int(popup) == int(handle) or not u.IsWindowVisible(popup) or u.IsWindowEnabled(handle):
            return None  # a tool tip or a floating palette: the window itself still takes input
        title, kind = ctypes.create_unicode_buffer(300), ctypes.create_unicode_buffer(100)
        u.GetWindowTextW(w.HWND(popup), title, 300); u.GetClassNameW(w.HWND(popup), kind, 100)
        return {"handle": int(popup), "title": title.value.strip(), "class": kind.value}
    except Exception:
        return None


def _window_pid(handle) -> int:
    from ctypes import wintypes as w
    try:
        pid = w.DWORD()
        ctypes.windll.user32.GetWindowThreadProcessId(w.HWND(handle), byref(pid))
        return int(pid.value)
    except Exception:
        return 0


# ---------------------------------------------------------------- finding what the user named

_FILLER = re.compile(r"\b(?:the|a|an|button|link|tab|icon|menu|option|checkbox|check box|box|field|text|item|called|named|that says|labelled|labeled|please)\b", re.I)
_KIND = {"button": ("button", "split button"), "link": ("link",), "tab": ("tab",), "checkbox": ("checkbox",), "check box": ("checkbox",),
         "menu": ("menu item", "button"), "field": ("text box", "dropdown"), "box": ("text box", "dropdown", "checkbox"), "item": ("item", "menu item")}


def _norm(text) -> str:
    return re.sub(r"[^\wऀ-ॿ]+", " ", str(text or "").casefold().replace("&", " and ")).strip()


# Speech recognition writes "Click 7"; the button is called "Seven" (Calculator, real app 2026-12-17), and the other way round.
_NUMBER_NAMES = dict(enumerate("zero one two three four five six seven eight nine ten".split()))
_OTHER_NUMBER = {**{str(n): word for n, word in _NUMBER_NAMES.items()}, **{word: str(n) for n, word in _NUMBER_NAMES.items()}}


def find_controls(controls, wanted, kinds=None) -> list:
    """Controls the user's words can mean, best first; only the best rank is returned. Several = it must be asked."""
    asked = _norm(wanted)
    bare = _norm(_FILLER.sub(" ", str(wanted or ""))) or asked
    other = _OTHER_NUMBER.get(bare, bare)
    named = {kind for word, group in _KIND.items() if re.search(rf"\b{word}\b", str(wanted or ""), re.I) for kind in group}
    ranked: dict[int, list] = {}
    for control in controls:
        if not control.name or control.type in ("window", "pane", "other", "group") or (kinds and control.type not in kinds):
            continue
        name = _norm(control.name)
        # "Save Ctrl+S", "Inbox 12 unread": the label without its shortcut or count
        short = re.sub(r"\s+(?:ctrl|alt|shift)\b.*$|\s+\d+(?:\s+\w+)?$", "", name)
        if name in (asked, bare, other) or short in (asked, bare, other): rank = 0
        elif name.startswith(bare + " "): rank = 1
        elif re.search(rf"\b{re.escape(bare)}\b", name) and len(bare) > 2: rank = 2
        elif len(bare) > 4 and _close(bare, short): rank = 3
        else: continue
        penalty = 0 if not named or control.type in named else 4
        penalty += 0 if control.type in ACTIONABLE else 8
        penalty += 0 if control.enabled else 16
        ranked.setdefault(rank + penalty, []).append(control)
    if not ranked:
        return []
    best, seen, out = ranked[min(ranked)], set(), []
    for control in best:  # the same control often appears twice (a button and the text in it)
        box = tuple(v // 12 for v in control.rect)
        if (_norm(control.name), box) not in seen:
            seen.add((_norm(control.name), box)); out.append(control)
    return out


def _close(a: str, b: str) -> bool:
    from difflib import SequenceMatcher
    return abs(len(a) - len(b)) <= 3 and SequenceMatcher(None, a, b).ratio() >= .84
