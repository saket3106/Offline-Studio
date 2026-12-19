"""PC actions carried out for real on this PC, each checked by a second look that is not the action's own. (2026-12-19)

    python benchmarks/pc_actions_real.py [--idle 45]

Waits until nobody has used mouse or keyboard for a while. Only windows that this run opened are closed; volume, mute,
brightness and clipboard text are put back. Nothing is deleted, sent, shut down or locked."""
import ctypes
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pc_control as pc


class LastInput(ctypes.Structure): _fields_ = [("size", ctypes.c_uint), ("tick", ctypes.c_uint)]


def idle_s():
    info = LastInput(ctypes.sizeof(LastInput)); ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info))
    return ((ctypes.windll.kernel32.GetTickCount() - info.tick) & 0xFFFFFFFF) / 1000


def shell(words): return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", words], capture_output=True, text=True, timeout=30, creationflags=0x08000000).stdout.strip()


def main():
    want = float(sys.argv[sys.argv.index("--idle") + 1]) if "--idle" in sys.argv else 45
    waited = time.time()
    while idle_s() < want:
        if time.time() - waited > 1500: sys.exit("The PC was in use the whole time: nothing was done.")
        time.sleep(2)
    from assistant_actions import AppIndex
    control = pc.PCControl(app_index=AppIndex()); rows = []
    handles = lambda: {w["handle"] for w in pc.win_list_windows()}
    start = handles()

    def step(name, act, seen):
        began = time.perf_counter()
        try: result = act()
        except Exception as exc: result = {"ok": False, "message": f"{type(exc).__name__}: {exc}"}
        ms = round((time.perf_counter() - began) * 1000)
        real, ends = False, time.time() + (3 if result.get("ok") else 0)  # a window gets its title a moment after it appears
        while not real:
            try: real = bool(seen(result))
            except Exception as exc: result["look"] = str(exc)
            if time.time() >= ends: break
            time.sleep(.1)
        claims = bool(result.get("ok")) and result.get("confirmed", True) is not False
        rows.append({"action": name, "ms": ms, "said": result["message"], "confirmed": result.get("confirmed"), "volume_after": pc.master_volume(), "really": real, "honest": claims == real})
        print("ok  " if claims == real else "WRONG", name, "|", result["message"][:110], "| really:", real, "|", ms, "ms | volume", rows[-1]["volume_after"], flush=True)
        return result

    level, muted = pc.master_volume(); clip = pc.win_clipboard_get()
    goal = level - 6 if level > 50 else level + 6
    try:
        step("volume to a level", lambda: control.volume(level=goal), lambda r: abs(pc.master_volume()[0] - goal) <= 2)
        pc.master_volume(level, muted)
        step("mute", lambda: control.volume("mute"), lambda r: pc.master_volume()[1] is not muted)
    finally: pc.master_volume(level, muted)
    read = "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness).CurrentBrightness"
    bright = shell(read)
    if bright.isdigit():
        other = int(bright) - 20 if int(bright) > 50 else int(bright) + 20
        try: step("brightness", lambda: control.brightness(other), lambda r: abs(int(shell(read)) - other) <= 10)
        finally: control.brightness(int(bright))
    if clip:  # a picture or files on the clipboard could not be put back
        try: step("copy text", lambda: control.copy_to_clipboard("Offline Studio Prüfung हिन्दी"), lambda r: shell("[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-Clipboard").startswith("Offline Studio Pr"))
        finally: pc.win_clipboard_set(clip)
    new = lambda: handles() - start

    def put_away():
        for handle in new(): pc.win_close_window(handle)
        end = time.time() + 4
        while new() and time.time() < end: time.sleep(.1)

    step("open a folder", lambda: control.open_folder("music"), lambda r: new()); put_away()
    front = lambda: (pc.win_list_windows() or [{}])[0]
    had = any(w["title"] == "Settings" for w in pc.win_list_windows())  # one that was open before stays open
    step("open a settings page", lambda: control.open_settings("display"), lambda r: new() or had and front().get("title") == "Settings"); put_away()
    with tempfile.TemporaryDirectory(dir=Path.home()) as folder:
        note = Path(folder) / "offline-studio-check.txt"; note.write_text("check", encoding="utf-8")
        step("open a file", lambda: control.open_file(str(note)), lambda r: any("offline-studio-check" in w["title"] for w in pc.win_list_windows()))
        put_away()
    if not any("character map" in w["title"].casefold() or w["process"].casefold().startswith("charmap") for w in pc.win_list_windows()):
        step("open an app", lambda: control.open_app("Character Map"), lambda r: new())
        mine = next(iter(new()), 0)
        step("open a second window", lambda: control.open_folder("music"), lambda r: len(new()) > 1)
        step("switch to the app", lambda: control.switch_window("Character Map"), lambda r: ctypes.windll.user32.GetForegroundWindow() == mine)
        step("close the app", lambda: control.close_app("Character Map"), lambda r: not pc.win_is_window(mine)); put_away()
    step("switch to a window that is not there", lambda: control.switch_window("Zzyzx Planner"), lambda r: False)
    step("close an app that is not running", lambda: control.close_app("zzyzxplanner"), lambda r: False)
    step("stop a shutdown that is not pending", lambda: control.abort_shutdown(), lambda r: False)
    if not pc.others_audible(): step("pause with nothing playing", lambda: control.media("pause"), lambda r: not pc.others_audible())
    back = {"volume": pc.master_volume() == (level, muted), "windows": not new(), "clipboard": not clip or pc.win_clipboard_get() == clip, "brightness": not bright.isdigit() or abs(int(shell(read)) - int(bright)) <= 10}
    print(json.dumps({"honest": f"{sum(r['honest'] for r in rows)}/{len(rows)}", "put back": back}))
    (Path(__file__).parent / "results" / "pc_actions_real.json").write_text(json.dumps({"rows": rows, "back": back}, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__": main()
