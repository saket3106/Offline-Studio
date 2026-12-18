"""Studio Live: use the app in front - press a button, type, press keys, scroll (phase 3).

These are ordinary Assistant tools: they run through the same dispatcher, approvals, audit log, pause and cancel as every
other PC action. This module finds the target, decides how risky it is, acts, and checks what happened.

Rules held here, in code, so that no model and no text on the screen can change them:
  - nothing happens while the setting `live_control` is off
  - risk follows the effect: "Delete", "Send", "Pay", "Install", "Allow" need a yes for exactly that control in that app
  - passwords, one-time codes and card fields are never filled in
  - right before acting: same window, same control, not cancelled
  - keys are sent only while the chosen window really is in front
  - "done" is said only for something that was checked; otherwise Studio says that it could not see a change
"""
from __future__ import annotations

import ctypes
import re
import time

from desktop_awareness import (ACTIONABLE, TEXT_FIELDS, Control, DesktopAwareness, DesktopOff, Excluded, _norm, app_label, find_controls,
                               user_input_tick)

# ---------------------------------------------------------------- what needs a yes

_SENSITIVE = re.compile(
    r"\b(?:delete|remove|erase|discard|don'?t save|clear (?:all|history|data)|format|empty|reset|uninstall|install|update now|"
    r"send|reply all|submit|post|publish|tweet|share|invite|call|pay|buy|purchase|order|check ?out|place order|subscribe|donate|transfer|withdraw|"
    r"sign out|sign off|log ?out|log off|allow|grant|approve|authori[sz]e|accept|agree|trust|enable|disable|turn off|"
    r"permanent(?:ly)?|overwrite|replace|merge|deploy|run|execute|end task|end process|shut ?down|restart|block|unfriend|"
    r"deactivate|close|quit|exit|unsubscribe|confirm|verify)\b"
    r"|हटा|मिटा|डिलीट|भेज|भुगतान|खरीद|इंस्टॉल|अनुमति|स्वीकार|बंद|साइन आउट|लॉग आउट|पाठव|काढून|हटव|परवानगी|खरेदी|पैसे|पुष्टी", re.I)
_AGREE = re.compile(r"\b(?:agree|accept|consent|allow|grant|trust|delete|erase|remove|share|subscribe|disable|turn off|admin|save (?:my )?(?:card|password)|remember (?:my )?(?:card|password))\b"
                    r"|स्वीकार|अनुमति|सहमत|हटा|मिटा|परवानगी|मान्य", re.I)
_GENERIC = re.compile(r"^(?:ok|okay|yes|continue|proceed|next|finish|done|apply|save|हाँ|हां|ठीक है|जारी रखें|होय|पुढे)$", re.I)
# A general button ("OK", "Yes") gets its meaning from the question above it.
_GRAVE = re.compile(r"\b(?:delete|remove|erase|permanent|format|uninstall|install|pay|payment|purchase|order|send|discard|unsaved|overwrite|"
                    r"replace|reset|sign out|administrator|make changes|permission|allow)\b|हटा|मिटा|भुगतान|डिलीट|काढून", re.I)
_SYSTEM_APPS = frozenset({"systemsettings", "control", "mmc", "regedit", "taskmgr", "securityhealthui", "securityhealthhost", "msiexec", "gpedit"})
TERMINALS = frozenset({"windowsterminal", "cmd", "powershell", "pwsh", "conhost", "wsl", "ubuntu", "mintty", "putty", "openconsole"})
CHATS = re.compile(r"whatsapp|telegram|discord|slack|teams|outlook|olk|signal|skype|messenger|thunderbird|mail|"
                   r"^(?:claude|chatgpt|copilot|gemini|perplexity)(?:$| [-–—|])|[-–—|] (?:claude|chatgpt|gemini|perplexity)(?: [-–—|]|$)", re.I)  # Enter there sends a message
_SECRET_FIELD = re.compile(r"pass ?(?:word|code|phrase)|\bpin\b|\botp\b|one[- ]?time|verification code|security code|2fa|card ?(?:number|no)|\bcvv\b|\bcvc\b|"
                           r"expiry|account number|\bifsc\b|aadhaa?r|\bpan (?:number|card)\b|पासवर्ड|ओटीपी|पिन|कार्ड नंबर", re.I)

KEYS = {"enter": 0x0D, "return": 0x0D, "escape": 0x1B, "esc": 0x1B, "tab": 0x09, "space": 0x20, "backspace": 0x08, "delete": 0x2E,
        "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27, "home": 0x24, "end": 0x23, "page up": 0x21, "page down": 0x22,
        **{f"f{n}": 0x6F + n for n in range(1, 13)}}
MODIFIERS = {"ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12}
# Everything else with a modifier needs a yes or is refused; the Windows key is never pressed here.
EASY_COMBOS = frozenset({"ctrl+c", "ctrl+a", "ctrl+f", "ctrl+z", "ctrl+y", "ctrl+b", "ctrl+i", "ctrl+u", "ctrl+t", "ctrl+n", "ctrl+tab",
                         "ctrl+shift+tab", "ctrl+home", "ctrl+end", "ctrl+s", "ctrl+x", "ctrl+v", "ctrl+l", "ctrl+r", "shift+tab", "alt+left", "alt+right"})
_EXTENDED = frozenset({0x2E, 0x26, 0x28, 0x25, 0x27, 0x24, 0x23, 0x21, 0x22})

TOOLS = frozenset({"active_app", "read_screen_text", "click_control", "type_text", "press_keys", "scroll", "click_confirmed",
                   "type_confirmed", "press_confirmed", "use_app", "search_in_app", "open_result"})
ACTS = frozenset({"click_control", "type_text", "press_keys", "scroll"})
PAGE_ACTS = frozenset({"search_in_app", "open_result"})  # find their own target once the page is there
CONFIRMED = {"click_control": "click_confirmed", "type_text": "type_confirmed", "press_keys": "press_confirmed"}


def click_needs_yes(control, window, around=()) -> bool:
    """around: the other words in the window, used when the button itself says nothing ("OK", "Yes")."""
    if control.type in ("text box", "document") and "invoke" not in control.can:
        return False  # putting the cursor somewhere
    if control.type in ("checkbox", "option"):
        if _AGREE.search(control.name):  # "Buy milk" on a to-do list is not a purchase, and a tick can be taken back
            return True
    elif _SENSITIVE.search(control.name):
        return True
    process = str(window.get("process") or "").casefold()
    if process in _SYSTEM_APPS and control.type in ("button", "checkbox", "split button", "dropdown", "option", "slider"):
        return True
    return bool(_GENERIC.match(control.name.strip()) and _GRAVE.search(" ".join([str(window.get("title") or ""), *around])[:4000]))


def normal_keys(text) -> str:
    """"Control and shift T" -> "ctrl+shift+t"; "" when it is not a key Studio presses."""
    value = re.sub(r"\b(?:the|key|keys|button|arrow)\b", " ", str(text or "").casefold())
    value = value.replace("control", "ctrl").replace("return", "enter").replace("esc ", "escape ")
    value = re.sub(r"\bpage\s*(up|down)\b", r"page \1", value)
    parts = [p.strip() for p in re.split(r"\s*(?:\+|\bplus\b|\band\b|-)\s*|(?<=ctrl)\s+|(?<=shift)\s+|(?<=alt)\s+", value) if p and p.strip()]
    parts = ["escape" if p == "esc" else p for p in parts]
    if not parts or any(p not in MODIFIERS for p in parts[:-1]) or not (parts[-1] in KEYS or re.fullmatch(r"[a-z0-9]", parts[-1])):
        return ""
    if len(parts) == 1 and parts[0] not in KEYS:
        return ""
    order = {"ctrl": 0, "alt": 1, "shift": 2}
    return "+".join([*sorted(set(parts[:-1]), key=order.get), parts[-1]])


def keys_need_yes(keys, window) -> bool:
    process = str(window.get("process") or "").casefold()
    if keys.split("+")[-1] in ("enter", "return"):
        title = str(window.get("title") or "")
        return process in TERMINALS or process in _SYSTEM_APPS or bool(CHATS.search(process) or CHATS.search(title))
    if keys == "delete":
        return process not in ("notepad", "winword", "code")
    return "+" in keys and keys not in EASY_COMBOS


# ---------------------------------------------------------------- keyboard and mouse, only where a control cannot act itself

class _Input(ctypes.Structure):
    class _U(ctypes.Union):
        class _K(ctypes.Structure):
            _fields_ = [("vk", ctypes.c_ushort), ("scan", ctypes.c_ushort), ("flags", ctypes.c_uint32), ("time", ctypes.c_uint32), ("extra", ctypes.c_void_p)]

        class _M(ctypes.Structure):
            _fields_ = [("dx", ctypes.c_long), ("dy", ctypes.c_long), ("data", ctypes.c_uint32), ("flags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                        ("extra", ctypes.c_void_p)]
        _fields_ = [("k", _K), ("m", _M)]
    _fields_ = [("type", ctypes.c_uint32), ("u", _U)]


class MouseTaken(RuntimeError):
    """The user moved the mouse while Studio was moving it: it is theirs."""
    TEXT = "You moved the mouse, so I stopped."

    def __init__(self, text=TEXT):
        super().__init__(text)


class RealInput:
    """SendInput and the few window calls around it."""

    def __init__(self):
        from ctypes import wintypes as w
        self.u = ctypes.WinDLL("user32")
        for name in ("GetForegroundWindow", "GetAncestor", "WindowFromPoint"):
            getattr(self.u, name).restype = w.HWND
        self.u.GetAncestor.argtypes = [w.HWND, w.UINT]
        self.u.WindowFromPoint.argtypes = [w.POINT]
        self.point = w.POINT

    def _send(self, events):
        block = (_Input * len(events))(*events)
        if self.u.SendInput(len(events), block, ctypes.sizeof(_Input)) != len(events):
            raise RuntimeError("Windows blocked the key presses for that app.")

    @staticmethod
    def _key(vk=0, scan=0, flags=0):
        event = _Input(type=1)
        event.u.k.vk, event.u.k.scan, event.u.k.flags = vk, scan, flags
        return event

    def keys(self, names):
        codes = [MODIFIERS.get(n) or KEYS.get(n) or ord(n.upper()) for n in names]
        extended = lambda vk: 1 if vk in _EXTENDED else 0
        self._send([self._key(vk, flags=extended(vk)) for vk in codes] + [self._key(vk, flags=2 | extended(vk)) for vk in reversed(codes)])

    def text(self, text):
        units = [int.from_bytes(text.encode("utf-16-le")[i:i + 2], "little") for i in range(0, len(text.encode("utf-16-le")), 2)]
        for start in range(0, len(units), 40):
            self._send([e for unit in units[start:start + 40] for e in (self._key(scan=unit, flags=4), self._key(scan=unit, flags=6))])

    def foreground(self) -> int:
        return int(self.u.GetAncestor(self.u.GetForegroundWindow(), 2) or 0)  # GA_ROOT

    def glide(self, x, y, stop=lambda: False):
        """Move the real mouse there the way a hand does: quick at first, then settling. A move by the user ends it."""
        at = self.point()
        self.u.GetCursorPos(ctypes.byref(at))
        x0, y0 = at.x, at.y
        far = ((x - x0) ** 2 + (y - y0) ** 2) ** .5
        if far < 3:
            return
        lasts, bend, begun = min(.42, .12 + far / 4500), min(40, far * .06), time.perf_counter()
        while True:
            part = min(1, (time.perf_counter() - begun) / lasts)
            ease = 1 - (1 - part) ** 3
            side = bend * 4 * ease * (1 - ease)
            nx, ny = round(x0 + (x - x0) * ease - (y - y0) / far * side), round(y0 + (y - y0) * ease + (x - x0) / far * side)
            self.u.SetCursorPos(nx, ny)
            if part >= 1:
                return
            time.sleep(.007)
            self.u.GetCursorPos(ctypes.byref(at))
            if abs(at.x - nx) + abs(at.y - ny) > 24:
                raise MouseTaken()
            if stop():
                raise RuntimeError("Cancelled.")

    def click(self, x, y, handle):
        if int(self.u.GetAncestor(self.u.WindowFromPoint(self.point(x, y)), 2) or 0) != handle:
            raise RuntimeError("Something is covering that button.")
        self.u.SetCursorPos(x, y)
        down, up = _Input(type=0), _Input(type=0)
        down.u.m.flags, up.u.m.flags = 2, 4
        self._send([down, up])


class DesktopControl:
    def __init__(self, awareness: DesktopAwareness, inputs=None, focus=None, cancelled=lambda: False, sleep=time.sleep, tick=user_input_tick):
        import pc_control
        self.see, self._inputs, self.focus_fn = awareness, inputs, focus or pc_control.win_focus_window
        self.cancelled, self.sleep, self.tick = cancelled, sleep, tick

    @property
    def inputs(self):
        if self._inputs is None:
            self._inputs = RealInput()
        return self._inputs

    def allowed(self) -> bool:
        return self.see.allowed() and str((self.see.config() or {}).get("live_control", "off")).strip().lower() == "on"

    def by_mouse(self) -> bool:
        """Point and click with the user's own mouse, so that they see what happens (`live_mouse`). Without it, controls are
        pressed directly and the mouse stays where it is."""
        return str((self.see.config() or {}).get("live_mouse", "on")).strip().lower() != "off"

    def _point_and_click(self, control, window) -> bool:
        """The mouse goes to the control and clicks. False when it cannot be clicked there (covered, outside the screen): it is
        then pressed directly."""
        rect = control.rect
        self._in_front(window)
        for _ in range(3):  # a page that is still loading moves its links: go after them
            left, top, right, bottom = rect
            if right - left < 4 or bottom - top < 4:
                return False
            # A wide link or field is clicked near its start, where its words are.
            x, y = left + min((right - left) // 2, 160), top + min((bottom - top) // 2, 60)
            self.inputs.glide(x, y, self.cancelled)
            if self.cancelled():
                raise RuntimeError("Cancelled.")

            def still(uia):
                now = [c for c in uia.controls(window["handle"])[0] if c.key == control.key and c.enabled]
                same = min(now, key=lambda c: abs(c.rect[0] - rect[0]) + abs(c.rect[1] - rect[1]), default=None)
                return (None, False) if same is None else (same.rect, same.rect == rect and uia.under(same, x, y))
            now, there = self.see.reader.run(still)
            if there:
                break
            if now is None or now == rect:
                return False  # gone, or something lies over it
            rect = now
        else:
            return False
        try:
            self.inputs.click(x, y, window["handle"])
        except RuntimeError:
            return False
        return True

    def _need(self):
        if not self.allowed():
            raise DesktopOff("I can do that once you let me use apps. You can switch that on under Settings, Voice, Studio Live.")

    # ---- choosing the target (before anything happens)
    def resolve(self, tool, args) -> dict:
        """The exact target of a step: {"window", "app", "label", "confirm", "control"}. Raises with a plain sentence when the
        target is missing, unclear or not allowed."""
        self._need()
        args = dict(args or {})
        handle = int(args["window"]) if str(args.get("window") or "").isdigit() else None
        if tool == "press_keys":
            window = self.see.target(handle)
            keys = normal_keys(args.get("keys"))
            if not keys:
                raise ValueError("I don't press that key.")
            return {"window": window, "app": app_label(window), "keys": keys, "confirm": keys_need_yes(keys, window), "control": None,
                    "label": f"Press {_spoken_keys(keys)} in {app_label(window)}"}
        if tool == "scroll":
            window = self.see.target(handle)
            return {"window": window, "app": app_label(window), "confirm": False, "control": None, "label": "Scroll"}
        shot = self.see.look(handle)
        window, app = shot.window, app_label(shot.window)
        if tool == "type_text":
            control = self._field(shot, args.get("field", ""))
            if control is not None:
                self._not_secret(control)
            process = str(window.get("process") or "").casefold()
            return {"window": window, "app": app, "control": control, "confirm": process in TERMINALS, "shot": shot,
                    "label": f"Type “{str(args.get('text') or '')[:60]}” in {app}"}
        control = self._at(shot, args) if str(args.get("x") or "") and str(args.get("y") or "") else self._pick(shot, args)
        around = [c.name for c in shot.controls if c is not control and c.type in ("text", "window", "other", "group", "pane")][:40]
        return {"window": window, "app": app, "control": control, "confirm": click_needs_yes(control, window, around), "shot": shot,
                "label": f"Press {control.name[:60]} in {app}"}

    def _at(self, shot, args):
        """What lies at this place of the window (the model saw it in the picture). The control there, when Windows knows one;
        otherwise the bare spot, under all the names that are written there: they decide whether it needs a yes."""
        x, y = int(args["x"]), int(args["y"])
        size = lambda c: max(1, (c.rect[2] - c.rect[0]) * (c.rect[3] - c.rect[1]))
        frame = next((c for c in shot.controls if c.type == "window"), None)
        whole = size(frame) if frame is not None else max(map(size, shot.controls), default=1)
        here = sorted((c for c in shot.controls if c.rect[0] <= x < c.rect[2] and c.rect[1] <= y < c.rect[3] and size(c) < whole * .25), key=size)
        known = next((c for c in here if c.type in ACTIONABLE and c.name and not c.password), None)
        if known is not None:
            return known
        if any(c.password for c in here):
            raise RuntimeError("I don't fill in passwords, codes or card details. Please type that yourself.")
        said = [str(args.get("name") or "").strip(), str(args.get("near") or "").strip(), *(c.name for c in here[:4] if c.name)]
        name = " · ".join(dict.fromkeys(s[:80] for s in said if s)) or "that spot"
        return Control(-1, name, "spot", (x, y, x, y))

    def _pick(self, shot, args):
        number = str(args.get("number") or "")
        if number.isdigit():  # chosen from the numbered list of this very window (use_app); the name must still agree
            control = next((c for c in shot.controls if c.index == int(number)), None)
            if control is not None and _norm(control.name) == _norm(args.get("name") or control.name):
                return control
        name = str(args.get("name") or "").strip()
        if not name:
            raise ValueError("Tell me which button you mean.")
        found = find_controls(shot.controls, name)
        if not found:
            if not shot.actionable:
                raise RuntimeError(f"{app_label(shot.window)} doesn't show me its buttons.")
            raise RuntimeError(f"I can't find “{name}” in {app_label(shot.window)}.")
        if len(found) > 1:
            names = list(dict.fromkeys(c.name[:40] for c in found))
            if len(names) > 1:
                raise RuntimeError("Which one did you mean: " + ", ".join(names[:3]) + (" or others" if len(names) > 3 else "") + "?")
            found = [c for c in found if c.type in ACTIONABLE and c.enabled] or found
            if len(found) > 1:
                raise RuntimeError(f"There are {len(found)} things called “{names[0]}” here. Click it yourself, or tell me more.")
        return found[0]

    def _field(self, shot, name):
        fields = [c for c in shot.controls if c.type in TEXT_FIELDS and c.enabled]
        if str(name or "").strip():
            asked = re.sub(r"\b(?:box|field|bar|input)\b", " ", str(name), flags=re.I).strip() or str(name)
            found = find_controls(fields, asked)
            if not found:
                raise RuntimeError(f"I can't find a “{name}” field in {app_label(shot.window)}.")
            if len(found) > 1:
                raise RuntimeError("Which one did you mean: " + ", ".join(c.name[:40] for c in found[:3]) + "?")
            return found[0]
        here = next((c for c in fields if c.focused), None)
        if here is not None:
            return here
        writable = [c for c in fields if c.type != "document" or "value" not in c.can]
        return writable[0] if len(writable) == 1 else None

    @staticmethod
    def _not_secret(control):
        if control.password or _SECRET_FIELD.search(control.name) or _SECRET_FIELD.search(control.hint):
            raise RuntimeError("I don't fill in passwords, codes or card details. Please type that yourself.")

    # ---- acting
    def _guard(self, window, confirmed, target, args):
        """After the yes: it must still be the very thing that was asked about."""
        if target["confirm"] and not confirmed:
            raise RuntimeError(f"That needs your yes first: {target['label']}.")
        if confirmed and args.get("target") != target["label"]:
            raise RuntimeError("The window changed since you said yes, so I did nothing.")
        if self.cancelled():
            raise RuntimeError("Cancelled.")

    def _in_front(self, window):
        handle = window["handle"]
        if self.inputs.foreground() == handle:
            return
        self.focus_fn(handle)
        for _ in range(15):
            if self.inputs.foreground() == handle:
                self.sleep(.05)
                return
            self.sleep(.04)
        raise RuntimeError(f"I couldn't bring {app_label(window)} to the front, so I did nothing.")

    def click(self, args, confirmed=False):
        target = self.resolve("click_control", args)
        self._guard(target["window"], confirmed, target, args)
        control, window, shot = target["control"], target["window"], target["shot"]
        if control.type == "spot":
            self._in_front(window)
            if self.by_mouse():
                self.inputs.glide(*control.rect[:2], self.cancelled)
            if self.cancelled():
                raise RuntimeError("Cancelled.")
            self.inputs.click(*control.rect[:2], window["handle"])
            name, changed = str(args.get("name") or "").strip() or "it", self._changed(shot)
            return self._done(f"Clicked {name}." if changed else f"I clicked {name}, but I don't see a change.", changed)
        if not control.enabled:
            raise RuntimeError(f"{control.name} is greyed out right now.")
        key = control.key

        def act(uia):
            # Found again on this thread right before acting: it must be the same control of the same window.
            now = [c for c in uia.controls(window["handle"])[0] if c.key == key]
            same = next((c for c in now if c.rect == control.rect), now[0] if len(now) == 1 else None)
            if same is None or not same.enabled:
                raise RuntimeError(f"“{control.name}” is no longer there.")
            if self.cancelled():
                raise RuntimeError("Cancelled.")
            if "toggle" in same.can:
                before = uia.toggle_state(same); uia.toggle(same)
                return ("toggle", before, uia.toggle_state(same))
            if "select" in same.can and same.type in ("tab", "option", "item", "row"):
                uia.select(same); return ("select", None, uia.is_selected(same))
            if same.type in ("text box", "document"):
                uia.focus(same); return ("focus", None, None)
            if "invoke" in same.can:
                uia.invoke(same); return ("invoke", None, None)
            if "expand" in same.can:
                uia.expand(same); return ("expand", None, None)
            return ("mouse", None, None)

        def state(uia):
            now = next((c for c in uia.controls(window["handle"])[0] if c.key == key), None)
            if now is None: return None
            return uia.toggle_state(now) if "toggle" in now.can else uia.is_selected(now)
        kind = "toggle" if "toggle" in control.can else "select" if "select" in control.can and control.type in ("tab", "option", "item", "row") else \
            "focus" if control.type == "text box" else "invoke"
        before = self.see.reader.run(state) if self.by_mouse() and kind in ("toggle", "select") else None
        if self.by_mouse() and control.type != "document" and self._point_and_click(control, window):
            how, after = kind, None
            if kind in ("toggle", "select"):
                for _ in range(6):
                    self.sleep(.05)
                    after = self.see.reader.run(state)
                    if after != before: break
        else:
            try:
                how, before, after = self.see.reader.run(act)
            except TimeoutError:
                how, before, after = "invoke", None, None  # a button that opens a dialog answers only when the dialog closes
        if how == "mouse":
            self._in_front(window)
            if self.cancelled():
                raise RuntimeError("Cancelled.")
            self.inputs.click((control.rect[0] + control.rect[2]) // 2, (control.rect[1] + control.rect[3]) // 2, window["handle"])
        if how == "toggle":
            return self._done(f"{control.name} is now {'on' if after == 1 else 'off'}." if after != before else f"I pressed {control.name}, but it did not change.", after != before)
        if how == "select" and str(args.get("open") or "") and control.type in ("item", "row") and str(window.get("process") or "").casefold() == "explorer":
            self._in_front(window)  # a click only chooses a file; asked was to open it
            self.inputs.keys(["enter"])
            return self._done(f"Opened {control.name}.", self._changed(shot, 3))
        if how == "select":
            return self._done(f"{control.name} is selected." if after else f"I chose {control.name}, but it isn't selected.", bool(after))
        if how == "focus":
            return self._done(f"The cursor is in {control.name}.", True)
        changed = self._changed(shot)
        if control.type == "link" and len(control.name) > 40 or str(args.get("open") or "") and control.type in ("link", "item", "row"):
            from live_screen import short_title
            title = short_title(control.name)
            return self._done(f"Opened {title}." if changed else f"I clicked {title}, but I don't see a change.", changed)
        return self._done(f"Pressed {control.name}." if changed else f"I pressed {control.name}, but I don't see a change.", changed)

    @staticmethod
    def _done(message, confirmed):
        return {"ok": True, "message": message, "confirmed": bool(confirmed)}

    def _changed(self, before, wait=1.6) -> bool:
        ends = time.monotonic() + wait
        while True:
            try:
                front = self.see.front()
                if front is None or front["handle"] != before.window["handle"] or front["title"] != before.window["title"]:
                    return True
                if self.see.look(before.window["handle"]).signature(False) != before.signature(False):
                    return True
            except Exception:
                return True  # the window is gone
            if time.monotonic() >= ends:
                return False
            self.sleep(.08)

    def type_text(self, args, confirmed=False):
        text = re.sub(r"[\x00-\x1f]+", " ", str(args.get("text") or ""))[:2000]
        if not text.strip():
            raise ValueError("Tell me what to type.")
        target = self.resolve("type_text", args)
        self._guard(target["window"], confirmed, target, args)
        window, field, shot = target["window"], target["control"], target["shot"]
        self._in_front(window)
        if field is not None and field.type != "document" and not field.focused and self.by_mouse():
            self._point_and_click(field, window)
        key = field.key if field is not None else None
        browser = re.search(r"chrom|mozilla", str(window.get("class") or ""), re.I)

        def ready(uia):
            """Put the cursor where the text goes; fill an empty plain field directly."""
            spot = None
            if key is not None:
                spot = next((c for c in uia.controls(window["handle"])[0] if c.key == key and c.enabled), None)
                if spot is None:
                    raise RuntimeError("That field is no longer there.")
                if not spot.focused:
                    uia.focus(spot)
            now = uia.focused()
            if now is None or now.type not in TEXT_FIELDS and "value" not in now.can and "text" not in now.can:
                raise RuntimeError("Click where I should type first.")
            self._not_secret(now)
            return uia.value(now) if not browser or "value" in now.can else None
        before = self.see.reader.run(ready)
        if self.cancelled():
            raise RuntimeError("Cancelled.")
        if self.inputs.foreground() != window["handle"]:
            raise RuntimeError("Another window came to the front, so I did nothing.")
        self._write(text, window)

        def read(uia):
            now = uia.focused()
            return uia.value(now) if now is not None and not now.password else None
        squeeze = lambda s: re.sub(r"\s+", " ", str(s or "")).casefold()
        slow = False
        for _ in range(8):
            self.sleep(.06)
            try:
                after = self.see.reader.run(read)
            except TimeoutError:
                # The keys were already sent: an app busy taking them in is slow to check, not "not answering".
                if slow:
                    break
                slow = True
                continue
            if squeeze(text).strip() in squeeze(after) and after != before:
                return self._done("Typed it.", True)
        return self._done("I typed it, but that app was too busy for me to check it." if slow else "I typed it, but I can't check it in this app.", False)

    def _write(self, text, window):
        """In one go, or letter by letter like a hand when the mouse is used too. Another window in front ends it."""
        if not self.by_mouse() or len(text) > 200:
            self.inputs.text(text)
            return
        for start in range(0, len(text), 2):
            if self.cancelled():
                raise RuntimeError("Cancelled.")
            if self.inputs.foreground() != window["handle"]:
                raise RuntimeError("Another window came to the front, so I stopped typing.")
            self.inputs.text(text[start:start + 2])
            self.sleep(.012)

    def press(self, args, confirmed=False):
        target = self.resolve("press_keys", args)
        self._guard(target["window"], confirmed, target, args)
        self._in_front(target["window"])
        if self.cancelled():
            raise RuntimeError("Cancelled.")
        self.inputs.keys(target["keys"].split("+"))
        return {"ok": True, "message": f"Pressed {_spoken_keys(target['keys'])}."}

    def scroll(self, args):
        direction = "up" if re.search(r"up|top|ऊपर|वर", str(args.get("direction") or "down"), re.I) else "down"
        far = bool(re.search(r"top|bottom|end", str(args.get("direction") or ""), re.I))
        target = self.resolve("scroll", args)
        window = target["window"]
        if self.cancelled():
            raise RuntimeError("Cancelled.")

        def act(uia):
            area = lambda c: (c.rect[2] - c.rect[0]) * (c.rect[3] - c.rect[1])
            for control in sorted((c for c in uia.controls(window["handle"])[0] if "scroll" in c.can), key=area, reverse=True)[:3]:
                before = uia.scroll_position(control)
                if before < 0:
                    continue
                for _ in range(200 if far else 1):
                    uia.scroll(control, 0 if direction == "up" else 3)
                    now = uia.scroll_position(control)
                    if not far or now <= 0 or now >= 100 or self.cancelled():
                        break
                return before, now
            return None
        moved = self.see.reader.run(act)
        if moved is None:
            self._in_front(window)
            self.inputs.keys(["ctrl", "home" if direction == "up" else "end"] if far else ["page " + direction])
            return {"ok": True, "message": "Scrolled."}
        if abs(moved[0] - moved[1]) < .01:
            return self._done("That's the top." if direction == "up" else "That's the end.", True)
        return self._done("Scrolled.", True)

    # ---- searching a page and opening what it shows
    PAGE_WAIT_S = 9.0

    def _wait_for(self, find, missing, site="", seconds=PAGE_WAIT_S):
        """Ask again until the page (of this site or app) is there: a browser shows its page to Studio only after the first look, and pages load."""
        from live_web import in_window
        ends = time.monotonic() + seconds
        while True:
            if self.cancelled():
                raise RuntimeError("Cancelled.")
            window = self.see.front()
            if window is not None and in_window(site, window):
                try:
                    shot = self.see.look()
                    found = find(shot)
                except (DesktopOff, Excluded):
                    raise
                except RuntimeError:  # the page is being replaced
                    found = None
                if found:
                    return shot, found
            if time.monotonic() >= ends:
                raise RuntimeError(missing)
            self.sleep(.15)

    def _browser(self, window) -> bool:
        from live_web import BROWSERS
        return bool(BROWSERS.match(str(window.get("process") or "")))

    def search_in_app(self, args):
        """Click the search box of the page or app in front, write the words, press Enter."""
        self._need()
        from live_web import search_button, search_field
        query = re.sub(r"[\x00-\x1f]+", " ", str(args.get("query") or "")).strip()[:200]
        if not query:
            raise ValueError("Tell me what to search for.")
        site = str(args.get("site") or "").casefold()
        site = "" if site in ("yt", "x") else site
        bar = re.fullmatch(r"(?:google )?chrome|(?:microsoft )?edge|firefox|brave|opera|vivaldi|(?:the )?browser", site) is not None
        begun = time.monotonic()

        def box(s):
            web = self._browser(s.window)
            return search_field(s.controls, web, bar) or time.monotonic() - begun > 1.5 and search_button(s.controls, web)
        shot, field = self._wait_for(box, "I can't find a search box here.", site)
        if field.type not in TEXT_FIELDS:  # only a button that opens the box
            if not (self.by_mouse() and self._point_and_click(field, shot.window)):
                self.click({"name": field.name, "number": str(field.index), "window": str(shot.window["handle"])})
            shot, field = self._wait_for(lambda s: search_field(s.controls, self._browser(s.window)), "I can't find a search box here.", site)
        window = shot.window
        for attempt in range(3):
            self._into(field, window)
            self._write(query, window)
            if self._holds(field, query):
                break
            # A page that is still starting takes the cursor away again: look for its box once more.
            shot, field = self._wait_for(lambda s: search_field(s.controls, self._browser(s.window), bar), "I can't find a search box here.", site)
        else:
            raise RuntimeError("The search box doesn't take the words yet. Try again in a moment.")
        if self.cancelled():
            raise RuntimeError("Cancelled.")
        web = self._browser(window)
        before = self._address(window) if web else None
        self._searched = (query, time.monotonic())
        process, title = str(window.get("process") or ""), str(window.get("title") or "")
        if not (CHATS.search(process) or CHATS.search(title)):  # there Enter could open or send something
            self.sleep(.1)
            self.inputs.keys(["enter"])
        if not web:
            return self._done(f"Searched for {query}.", self._changed(shot, 4))
        # A web page says it is done with a new title or address; the list of suggestions changes the page before that.
        begun, again = time.monotonic(), False
        while time.monotonic() - begun < 7 and not self.cancelled():
            front = self.see.front()
            if front is None or front["handle"] != window["handle"] or front["title"] != title:
                return self._done(f"Searched for {query}.", True)
            now = self._address(window)
            if before and now and now != before:
                return self._done(f"Searched for {query}.", True)
            if not again and time.monotonic() - begun > 2 and self.inputs.foreground() == window["handle"] and self._holds(field, query, wait=0):
                again = True
                self.inputs.keys(["enter"])  # the page was not listening yet
            self.sleep(.1)
        from urllib.parse import unquote_plus
        if query.casefold() in unquote_plus(self._address(window) or "").casefold():
            return self._done(f"Searched for {query}.", False)  # the same search once more
        raise RuntimeError("The page didn't start the search.")

    def _address(self, window):
        """The address of the web page in this window, or None while it cannot be read."""
        def read(uia):
            page = next((c for c in uia.controls(window["handle"])[0] if c.type == "document" and "value" in c.can), None)
            return uia.value(page) if page is not None else None
        try:
            return self.see.reader.run(read)
        except (RuntimeError, TimeoutError):
            return None

    @staticmethod
    def _cursor_in(field, control) -> bool:
        """The cursor is in this box (pages swap the element under it), and not in another one like the browser's address bar."""
        return control is not None and control.type in TEXT_FIELDS and control.type != "document" and (
            control.key == field.key or control.rect[0] < field.rect[2] and field.rect[0] < control.rect[2]
            and control.rect[1] < field.rect[3] and field.rect[1] < control.rect[3])

    def _into(self, field, window):
        """The cursor into this box, with everything in it selected, so that typing replaces it."""
        self._not_secret(field)
        self._in_front(window)
        clicked = self.by_mouse() and self._point_and_click(field, window)

        def ready(uia):
            ends, focused = time.monotonic() + 1.2, not clicked
            while True:
                if focused:
                    spot = next((c for c in uia.controls(window["handle"])[0] if c.key == field.key and c.enabled), None)
                    if spot is None:
                        raise RuntimeError("The search box is no longer there.")
                    uia.focus(spot)
                now = uia.focused()
                if self._cursor_in(field, now):
                    self.sleep(.1)
                    now = uia.focused()
                    if self._cursor_in(field, now):  # and it stays there
                        self._not_secret(now)
                        return uia.value(now)
                if time.monotonic() > ends:
                    raise RuntimeError("I couldn't put the cursor into the search box.")
                focused = time.monotonic() > ends - .6
                self.sleep(.04)
        old = self.see.reader.run(ready)
        if self.cancelled():
            raise RuntimeError("Cancelled.")
        if self.inputs.foreground() != window["handle"]:
            raise RuntimeError("Another window came to the front, so I did nothing.")
        if old:
            self.inputs.keys(["ctrl", "a"])

    def _holds(self, field, text, wait=.6) -> bool:
        """The words are in the box (also True when Windows cannot say what a box with the cursor holds)."""
        def read(uia):
            now = uia.focused()
            return (True, uia.value(now)) if self._cursor_in(field, now) else (False, None)
        ends = time.monotonic() + wait
        while True:
            try:
                there, value = self.see.reader.run(read)
                if there and (value is None or text.casefold() in value.casefold()):
                    return True
            except (RuntimeError, TimeoutError):
                pass
            if time.monotonic() >= ends:
                return False
            self.sleep(.05)

    def open_result(self, args):
        """Click the result the user named: "the second video", "the one by Andy Guitar"."""
        self._need()
        from live_web import named_result, results
        name, number = str(args.get("name") or "").strip(), int(str(args.get("number") or "1") if str(args.get("number") or "1").lstrip("-").isdigit() else 1)

        def find(shot):
            kinds = ("link",) if self._browser(shot.window) else ("link", "item", "row")
            links = [c for c in shot.controls if c.type in kinds and c.enabled and c.name][:400]

            def addresses(uia):
                out = []
                for control in links:
                    try:
                        out.append((control, uia.value(control) if control.type == "link" and "value" in control.can else ""))
                    except (Excluded, OSError, AttributeError):
                        pass
                page = next((c for c in shot.controls if c.type == "document" and "value" in c.can), None)
                return out, uia.value(page) if page is not None else ""
            found = results(*self.see.reader.run(addresses), query)
            if name:
                return named_result(found, name, links)
            return found[-1] if number == -1 and found else found[number - 1] if 0 < number <= len(found) else None
        query, asked_at = getattr(self, "_searched", ("", 0.0))
        query = query if time.monotonic() - asked_at < 15 else ""
        missing = f"I can't find {'“' + name + '”' if name else 'that result'} on this page."

        def choose(attempt):
            for scrolled in range(3):
                try:
                    return self._wait_for(find, missing, seconds=2 if scrolled or attempt else self.PAGE_WAIT_S / 2)
                except RuntimeError:
                    if scrolled == 2 or self.cancelled():
                        raise
                    self.scroll({"direction": "down"})  # further down the page

        def press(uia):
            same = next((c for c in uia.controls(window["handle"])[0] if c.key == control.key), None)
            if same is not None:
                uia.invoke(same) if "invoke" in same.can else uia.select(same)
            return same is not None
        for attempt in range(4):  # the page was still changing under it: look once more
            shot, control = choose(attempt)
            window = shot.window
            if self.by_mouse() and self._point_and_click(control, window) or self.see.reader.run(press):
                break
        else:
            raise RuntimeError(missing)
        from live_screen import short_title
        return self._done(f"Opened {short_title(control.name)}.", self._changed(shot, 5))

    # ---- looking
    def active_app(self):
        return {"ok": True, **self.see.describe()}

    def read_screen_text(self, part="all"):
        chosen = self.see.selected_text()
        if not chosen and str(part).strip().lower() == "selection":
            raise RuntimeError("I don't see any selected text.")
        text = chosen
        if not text:
            from desktop_vision import Look
            text = Look(self.see, self.see.config()).text()[0]
        if not text:
            raise RuntimeError("I can't find readable text in this window.")
        spoken = text if len(text) <= 900 else re.split(r"(?<=[.!?।])\s", text[:900])[0:-1]
        if not isinstance(spoken, str):
            spoken = (" ".join(spoken) or text[:900]).strip() + " … That's the beginning; there is more."
        return {"ok": True, "message": spoken}

    # ---- several steps: what the model may choose from
    MAX_CHOICES = 60
    # With a picture everything on the page counts: a page full of links has 150, and what is not offered cannot be chosen
    # (Wikipedia 2026-12-17: 4 of 9 requests right with 60, 8 of 9 with all; 1 s more for the first look, none after that).
    ALL_CHOICES, ALL_LETTERS = 160, 15000

    def choices(self, shot, goal="", only=None, everything=False) -> list:
        """At most 60 usable controls (160 with everything) with what they hold now; when there are more, the goal's own words come first."""
        usable = [c for c in shot.actionable if c.enabled]
        usable = only(usable) if only is not None else usable
        most = self.ALL_CHOICES if everything else self.MAX_CHOICES
        if everything:  # the model reads 8,192 tokens
            most = min(most, max(self.MAX_CHOICES, self.ALL_LETTERS * len(usable) // max(1, sum(len(c.line()) + 14 for c in usable))))
        if len(usable) > most:
            words = {w[:5] for w in re.findall(r"[^\W_]{3,}", str(goal).casefold())}
            order = {"button": 0, "text box": 0, "split button": 0, "menu item": 1, "tab": 1, "link": 2}
            said = lambda c: bool(words & {w[:5] for w in re.findall(r"[^\W_]{3,}", c.name.casefold())})
            keep = sorted(usable, key=lambda c: (not c.focused, not said(c), order.get(c.type, 3), c.index))[:most]
            usable = sorted(keep, key=lambda c: c.index)
        fields = [c for c in usable if c.type == "text box" and not _SECRET_FIELD.search(c.name)][:12]
        ticks = [c for c in usable if "toggle" in c.can][:30]

        def read(uia):
            for control in (*fields, *ticks):
                try:
                    if "toggle" in control.can:
                        control.note = "(on)" if uia.toggle_state(control) == 1 else "(off)"
                    else:
                        value = re.sub(r"\s+", " ", uia.value(control) or "").strip()
                        control.note = f'= "{value[:60]}"' if value else "(empty)"
                except (Excluded, OSError, AttributeError):
                    pass
        if fields or ticks:
            self.see.reader.run(read)
        return usable


def input_mark(tick=user_input_tick):
    """(time of the last input, mouse position) right after an action of Studio."""
    from ctypes import wintypes as w
    point = w.POINT()
    try:
        ctypes.windll.user32.GetCursorPos(ctypes.byref(point))
    except Exception:
        pass
    return tick(), point.x, point.y


def user_took_over(mark, tick=user_input_tick) -> bool:
    """A key, a click or a real mouse move since `mark`. A few pixels are a hand resting on the mouse."""
    now = input_mark(tick)
    moved = abs(now[1] - mark[1]) + abs(now[2] - mark[2])
    return now[0] != mark[0] and (moved == 0 or moved > 60)


def _spoken_keys(keys):
    return "+".join(p.upper() if len(p) == 1 or re.fullmatch(r"f\d+", p) else p.capitalize() for p in keys.split("+"))


# ---------------------------------------------------------------- "click save", "type hello", "scroll down" without a model

_LEAD = r"^(?:(?:please|now|then|and|ok(?:ay)?|can you|could you)\s+)*"
_WRITE_REQUEST = re.compile(r"^(?:up\s+)?(?:me\s+)?(?:a|an|the|my|some)\s+(?:\w+\s+){0,3}(?:letter|e-?mail|mail|essay|poem|story|summary|report|note|message|application|"
                            r"paragraph|article|code|program|script|list|reply|response|answer|post|speech)\b", re.I)


def desktop_command(text) -> list[dict] | None:
    """One step for a whole sentence about the app in front, or None."""
    raw = re.sub(r"\s+", " ", str(text or "")).strip()
    if not raw or len(raw) > 400:
        return None
    said = re.sub(r"[\s.!?।]+$", "", raw)
    low = re.sub(_LEAD, "", said.casefold())
    step = lambda tool, **args: [{"tool": tool, "args": args}]
    if re.fullmatch(r"(?:which|what) (?:app|application|program|window) (?:is (?:this|open|active|in front)|am i (?:in|using|on))(?: (?:now|right now))?|"
                    r"where am i(?: right now)?|(?:ye|yeh) (?:kaun ?sa|konsa) app hai|यह कौन ?सा (?:ऐप|एप) है|हे कोणतं (?:ॲप|अॅप) आहे", low):
        return step("active_app")
    if re.fullmatch(r"read (?:the |my )?(?:selected text|selection|highlighted text)(?: (?:out loud|aloud|to me))?|read what i(?:'ve| have)? selected", low):
        return step("read_screen_text", part="selection")
    if re.fullmatch(r"read (?:this|the|me this)(?: (?:page|window|text|article|document))?(?: (?:out loud|aloud|to me|for me))?|(?:ye|yeh|isko) padho|(?:इसे|यह) पढ़ो|हे वाच", low) and low != "read the":
        return step("read_screen_text", part="all")
    m = re.fullmatch(r"scroll(?: (?:the page|it))?(?: (?:to the |all the way )?(up|down|top|bottom))?(?: (?:a (?:bit|little)|more|again|the page|to the (?:top|bottom)))?|"
                     r"(?:go|page) (up|down)|go to the (top|bottom)(?: of the page)?|(neeche|niche|upar) (?:scroll )?karo|(नीचे|ऊपर) (?:स्क्रॉल )?करो", low)
    if m:
        word = next((g for g in m.groups() if g), "down")
        if "bottom" in low: word = "bottom"
        elif "top" in low: word = "top"
        word = {"neeche": "down", "niche": "down", "upar": "up", "नीचे": "down", "ऊपर": "up"}.get(word, word)
        return step("scroll", direction=word)
    m = re.fullmatch(r"(?:press|hit|tap)(?: the)? (.+)", low)
    if m and normal_keys(m[1]):
        return step("press_keys", keys=normal_keys(m[1]))
    original = re.sub(_LEAD, "", said, flags=re.I)
    m = re.fullmatch(r"(?:click|tap|press|select|choose|tick|untick|check|uncheck)(?: on)?(?: the)? (.+)", original, re.I)
    if m and len(m[1].split()) <= 7 and not re.search(r"\b(?:and|then)\b.*\b(?:click|type|press|open)\b", m[1], re.I):
        verb = original.split()[0].casefold()
        if verb in ("click", "tap", "press", "tick", "untick") or re.search(r"\b(?:button|link|tab|box|option|checkbox|menu)\b", m[1], re.I):
            return step("click_control", name=m[1].strip(" \"“”'"))
    m = re.fullmatch(r"(?:type|enter|write)(?: in| out)? (.+?) (?:in|into|in to|inside)(?: the)? (.{2,40}?)(?: (box|field|bar))", original, re.I)
    if m and not _WRITE_REQUEST.match(m[1]):
        return step("type_text", text=m[1].strip("\"“”"), field=m[2])
    m = re.fullmatch(r"type(?: in| out)? (.+)", original, re.I)
    if m and not _WRITE_REQUEST.match(m[1]) and not re.match(r"(?:of|error|safety|\w+ of)\b", m[1], re.I):
        return step("type_text", text=re.sub(r"\s+(?:here|there)$", "", m[1], flags=re.I).strip("\"“”"))
    return None
