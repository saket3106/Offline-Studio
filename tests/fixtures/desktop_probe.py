"""Runs on the hidden desktop beside desktop_window.py: uses that window through the real code and prints one JSON line."""
import json
import os
import subprocess
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
import desktop_awareness as da
import desktop_control as dc

here = os.path.dirname(os.path.abspath(__file__))
NATIVE = len(sys.argv) > 1 and sys.argv[1] == "native"
command = (["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", os.path.join(here, "desktop_window.ps1")] if NATIVE
           else [sys.executable, "-B", os.path.join(here, "desktop_window.py"), "90"])
child = subprocess.Popen(command, stdout=subprocess.PIPE, text=True)
out, times = {}, []
try:
    handle = int(child.stdout.readline())
    cfg = {"live_desktop": "on", "live_control": "on", "live_mouse": "off"}

    class Automation(da.UIAutomation):
        """Windows gives the keyboard focus only to the desktop on the screen: here the field Studio chose last has it."""
        last = None
        def focus(self, control): Automation.last = control.key
        def focused(self): return next((c for c in self.controls(see.front()["handle"])[0] if c.key == Automation.last), None)
    see = da.DesktopAwareness(lambda: cfg, reader=da.Reader(Automation))
    if NATIVE:  # the host program is PowerShell, which would count as a terminal
        windows = see.windows_fn
        see.windows_fn = lambda: [{**w, "process": "rows"} for w in windows()]
    time.sleep(1.0)
    front = {"handle": handle}

    class Keys:
        """SendInput reaches only the desktop on the screen, so here the text goes in through the field itself."""
        sent = []
        def foreground(self): return front["handle"]
        def keys(self, names): self.sent.append("+".join(names))
        def click(self, *a): self.sent.append("click")
        def text(self, text):
            see.reader.run(lambda uia: (lambda c: uia.set_value(c, (uia.value(c) or "") + text))(uia.focused()))
    act = dc.DesktopControl(see, inputs=Keys(), focus=lambda h: True)

    def do(name, fn, *a, **k):
        t = time.perf_counter()
        try: out[name] = fn(*a, **k)
        except Exception as exc:
            out[name] = {"error": str(exc), "kind": type(exc).__name__, "cause": repr(exc.__cause__)}
            if not isinstance(exc, RuntimeError): out[name]["where"] = traceback.format_exc()[-700:]
        times.append(round((time.perf_counter() - t) * 1000, 1))
    status = lambda: next((c.name for c in see.look(handle).controls if c.type == "text"), "")
    values = lambda field: see.reader.run(lambda uia: next(uia.value(c) for c in uia.controls(handle)[0] if c.name == field and c.type == "text box"))
    if NATIVE:
        shot = see.look(); out["look_ms"] = shot.ms; out["controls"] = [c.line() for c in shot.actionable]
        do("type", act.type_text, {"text": "hello there", "field": "Name"}); out["name_value"] = values("Name")
        do("scroll", act.scroll, {"direction": "down"}); do("scroll_end", act.scroll, {"direction": "bottom"}); do("scroll_end2", act.scroll, {"direction": "down"})
        do("scroll_top", act.scroll, {"direction": "top"}); do("item", act.click, {"name": "Row 3"})
        do("erase", act.click, {"name": "Clean up"}); time.sleep(.3)  # opens a message box and answers only when that closes
        front["handle"] = see.front()["handle"]; out["dialog_title"] = see.front()["title"]; out["dialog_is_other"] = front["handle"] != handle
        do("yes", act.click, {"name": "Yes"}); label = act.resolve("click_control", {"name": "Yes"})["label"]
        do("yes_ok", act.click, {"name": "Yes", "target": label}, confirmed=True); time.sleep(.4)
        out["after_yes"] = [c.name for c in see.look(handle).controls if c.type == "text"]; out["times"] = times
        raise SystemExit
    do("app", see.describe)
    shot = see.look(handle)
    out["look_ms"] = shot.ms; out["controls"] = [c.line() for c in shot.actionable]; out["password_listed"] = any(c.password for c in shot.actionable)
    out["has_password"] = any(c.password for c in shot.controls)
    do("save", act.click, {"name": "save button"}); out["after_save"] = status()
    do("delete", act.click, {"name": "Delete"}); out["after_delete"] = status()
    do("delete_yes_wrong", act.click, {"name": "Delete", "target": "Press Save in Python"}, confirmed=True)
    label = act.resolve("click_control", {"name": "Delete"})["label"]
    do("delete_yes", act.click, {"name": "Delete", "target": label}, confirmed=True); out["after_delete_yes"] = status()
    do("send", act.click, {"name": "Send message"})
    do("export", act.click, {"name": "Export"})
    do("nothing", act.click, {"name": "Does nothing"})
    do("missing", act.click, {"name": "Print"})
    do("tick", act.click, {"name": "dark mode"}); do("untick", act.click, {"name": "Dark mode"})
    do("tab", act.click, {"name": "the Lists tab"}); do("item", act.click, {"name": "Food"}); do("tab_back", act.click, {"name": "General"})
    do("type", act.type_text, {"text": "Asha Rao 😀 हिन्दी", "field": "name"}); out["name_value"] = values("Name")
    do("type_more", act.type_text, {"text": " and new", "field": "search box"}); out["search_value"] = values("Search")
    do("type_password", act.type_text, {"text": "x", "field": "Password"}); do("type_code", act.type_text, {"text": "123456", "field": "one-time code"})
    do("read_password", lambda: see.reader.run(lambda uia: uia.value(next(c for c in uia.controls(handle)[0] if c.password))))
    do("read", act.read_screen_text); out["password_in_text"] = "hunter2" in see.text()
    do("scroll", act.scroll, {"direction": "down"}); do("scroll_end", act.scroll, {"direction": "bottom"}); do("scroll_end2", act.scroll, {"direction": "down"})
    do("vanish", act.click, {"name": "Vanish"}); do("gone", act.click, {"name": "Short lived"})
    do("cleanup", act.click, {"name": "Clean up"}); time.sleep(.4)
    out["dialog_seen"] = see.front()["handle"] != handle
    do("ok", act.click, {"name": "OK"})
    do("enter", act.press, {"keys": "escape"}); out["keys"] = Keys.sent
    import desktop_vision as dv
    secret = next(c for c in see.look(handle).controls if c.password)
    front["handle"] = handle
    picture, rect = dv.capture(handle)
    box = (secret.rect[0] - rect[0], secret.rect[1] - rect[1], secret.rect[2] - rect[0], secret.rect[3] - rect[1])
    dv.hide_secrets(picture, rect, see.look(handle).controls)
    out["picture"] = list(picture.shape); out["secret_grey"] = bool((picture[box[1]:box[3], box[0]:box[2]] == 128).all())
    t = time.perf_counter(); do("picture_text", lambda: {"message": dv.read_picture(picture)}); out["picture_ms"] = round((time.perf_counter() - t) * 1000)
    cfg["live_control"] = "off"; do("off", act.click, {"name": "Save"})
    cfg["live_desktop"] = "off"; do("off_see", see.describe)
    cfg.update(live_desktop="on", live_control="on", live_excluded_apps="budget"); do("excluded", act.click, {"name": "Save"})
    out["times"] = times
except SystemExit:
    pass
finally:
    child.kill()
    print(json.dumps(out, ensure_ascii=True), flush=True)
