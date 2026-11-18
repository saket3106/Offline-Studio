"""PARITY B3: measure how long a UI transition takes by watching a window region (observation only: screen reads).

    python tools/ui_inventory/motion.py --app chatgpt --window ChatGPT --label sidebar-collapse --seconds 3
    -> after "go", trigger the transition once (click / shortcut); the tool reports onset and settle times.

It grabs the window (or --region x,y,w,h inside it, in pixels) every few ms with BitBlt, marks frames that differ from
the previous one, and takes the first burst of change as the transition: duration = last changed frame - first changed
frame of that burst (a burst ends after --quiet ms with no change). The compositor refreshes at the display rate, so
the resolution is about one frame (~16 ms at 60 Hz). Results are appended to <out>/<app>/motion.json.
Avoid regions with a blinking caret, spinner or streaming text; they never settle.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import sys
import time
from pathlib import Path

from inventory import DEFAULT_OUT


def find_window(process: str, title: str, handle: int) -> int:
    import win32gui
    import win32process
    if handle:return handle
    psapi = ctypes.windll.psapi;kernel = ctypes.windll.kernel32
    found = []

    def name_of(pid: int) -> str:
        h = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:return ''
        try:
            buf = ctypes.create_unicode_buffer(520);size = ctypes.c_ulong(520)
            ok = kernel.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size))
            return Path(buf.value).stem if ok else ''
        finally:
            kernel.CloseHandle(h)

    def visit(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd) or win32gui.GetParent(hwnd):return True
        if title and title.lower() not in win32gui.GetWindowText(hwnd).lower():return True
        if process:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            if name_of(pid).lower() != process.lower():return True
        x0, y0, x1, y1 = win32gui.GetWindowRect(hwnd)
        if x1 - x0 > 200 and y1 - y0 > 200:found.append(hwnd)
        return True
    del psapi
    win32gui.EnumWindows(visit, None)
    if not found:raise SystemExit('no matching visible window')
    return found[0]


def capture(rect: tuple[int, int, int, int], seconds: float):
    import numpy as np
    import win32con
    import win32gui
    import win32ui
    x, y, w, h = rect
    screen = win32gui.GetDC(0);src = win32ui.CreateDCFromHandle(screen);mem = src.CreateCompatibleDC()
    bmp = win32ui.CreateBitmap();bmp.CreateCompatibleBitmap(src, w, h);mem.SelectObject(bmp)
    times, changes, prev = [], [], None
    start = time.perf_counter()
    try:
        while (now := time.perf_counter()) - start < seconds:
            mem.BitBlt((0, 0), (w, h), src, (x, y), win32con.SRCCOPY)
            frame = np.frombuffer(bmp.GetBitmapBits(True), dtype=np.uint8).reshape(h, w, 4)[::3, ::3, :3].astype(np.int16)
            if prev is not None:
                moved = (np.abs(frame - prev).max(axis=2) > 12).mean()
                times.append((now - start) * 1000);changes.append(float(moved))
            prev = frame
    finally:
        mem.DeleteDC();src.DeleteDC();win32gui.ReleaseDC(0, screen);win32gui.DeleteObject(bmp.GetHandle())
    return times, changes


def first_burst(times: list[float], changes: list[float], quiet_ms: float, threshold: float = 0.0005):
    onset = settle = None
    for t, c in zip(times, changes):
        if c > threshold:
            if onset is None:onset = t
            settle = t
        elif onset is not None and t - settle > quiet_ms:
            break
    if onset is None:return None
    return {'onsetMs': round(onset, 1), 'settleMs': round(settle, 1), 'durationMs': round(settle - onset, 1)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--app', required=True)
    parser.add_argument('--label', required=True, help='transition name, e.g. sidebar-collapse, plus-menu-open')
    parser.add_argument('--window', default='', help='process name, e.g. ChatGPT or "Offline Studio"')
    parser.add_argument('--title', default='')
    parser.add_argument('--handle', type=int, default=0)
    parser.add_argument('--region', default='', help='x,y,w,h inside the window, in pixels')
    parser.add_argument('--seconds', type=float, default=3.0)
    parser.add_argument('--quiet', type=float, default=150.0, help='ms without change that ends the transition')
    parser.add_argument('--countdown', type=float, default=0.0, help='seconds before capture starts')
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args(argv)
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    import win32gui
    hwnd = find_window(args.window, args.title, args.handle)
    x0, y0, x1, y1 = win32gui.GetWindowRect(hwnd)
    rect = (x0, y0, x1 - x0, y1 - y0)
    if args.region:
        rx, ry, rw, rh = (int(v) for v in args.region.split(','))
        rect = (x0 + rx, y0 + ry, rw, rh)
    if args.countdown:time.sleep(args.countdown)
    print('go', flush=True)
    times, changes = capture(rect, args.seconds)
    result = first_burst(times, changes, args.quiet)
    fps = round(len(times) / args.seconds) if times else 0
    entry = {'label': args.label, 'measuredAt': time.strftime('%Y-%m-%dT%H:%M:%S'), 'samplesPerSecond': fps,
             'region': args.region or 'window', **(result or {'durationMs': None, 'note': 'no change seen'})}
    folder = args.out / args.app;folder.mkdir(parents=True, exist_ok=True)
    log = folder / 'motion.json'
    data = json.loads(log.read_text(encoding='utf-8')) if log.exists() else []
    data.append(entry);log.write_text(json.dumps(data, indent=1), encoding='utf-8')
    print(json.dumps(entry))
    return 0 if result else 2


if __name__ == '__main__':
    sys.exit(main())
