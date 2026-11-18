"""PARITY B1: inventory one window's UI Automation tree + a PNG of it. Observation only (read-only UIA, a screenshot).

    python tools/ui_inventory/inventory.py --app chatgpt --window ChatGPT --label home
    python tools/ui_inventory/inventory.py --app offline_studio --window "Offline Studio" --label home

--window is a process name (wildcards allowed, e.g. "ChatGPT*"); --title narrows by a window-title substring (the
title itself is never written or printed). Output: <out>/<app>/<label>.json and <label>.png, where <out> defaults to
OfflineGPT/docs/parity/inventory (git-ignored).

Privacy (on by default, --no-redact turns it off): text typed into edit/document controls is stored as its length only;
names inside chat-history lists (Recents, Today, Yesterday, Previous 7 days, ...) and any name longer than 60 characters
are replaced by "<redacted N chars>". The PNG is not masked: keep it local.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_OUT = HERE.parents[2] / 'docs' / 'parity' / 'inventory'
HISTORY = re.compile(r'^(chat history|history|recents?|recent chats|your chats|chats|conversations|today|yesterday|'
                     r'previous \d+ days|last \d+ days|this (week|month)|older|pinned|projects?)$', re.I)
TYPED_ROLES = {'Edit', 'Document', 'ComboBox'}
# "Actions for <chat title>", "Open conversation options for <title>": keep the verb, hide the item.
ITEM_LABEL = re.compile(r'^((?:open )?(?:more )?(?:actions|options|conversation options|rename|delete|share|archive|pin|'
                        r'unpin|move|menu)\s+for)\s+(.+)$', re.I)
LABEL = re.compile(r'^[a-z0-9][a-z0-9_.-]{0,60}$')


def redact(rows: list[dict]) -> list[dict]:
    """Hide what could be the owner's content; keep the structure and every control label."""
    by_id = {row['id']: row for row in rows}
    private: set[int] = set()
    for row in rows:
        parent = by_id.get(row.get('parent'))
        if parent is not None and (parent['id'] in private or HISTORY.match(str(parent.get('name') or '').strip())):
            private.add(row['id'])
    for row in rows:
        name = row.get('name')
        if isinstance(name, str) and name and (row['id'] in private or len(name) > 60):
            row['name'] = f'<redacted {len(name)} chars>'
        elif isinstance(name, str) and ITEM_LABEL.match(name):
            head, item = ITEM_LABEL.match(name).groups()
            row['name'] = f'{head} <redacted {len(item)} chars>'
        value = row.get('value')
        if isinstance(value, str) and value and (row.get('role') in TYPED_ROLES or len(value) > 60 or row['id'] in private):
            row['value'] = f'<typed {len(value)} chars>'
    return rows


def walk(window: str, title: str, depth: int, timeout: float, handle: int = 0) -> list[dict]:
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / 'tree.json'
        command = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(HERE / 'walk.ps1'),
                   '-Depth', str(depth), '-Out', str(out)]
        if handle:command += ['-Handle', str(handle)]
        if window:command += ['-Process', window]
        if title:command += ['-Title', title]
        try:
            done = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            raise SystemExit(f'UIA walk did not finish within {timeout:.0f} s (try a smaller --depth)')
        if done.returncode != 0 or not out.exists():
            message = (done.stderr or done.stdout or '').strip().splitlines()
            raise SystemExit('UIA walk failed: ' + (message[0] if message else f'exit {done.returncode}'))
        data = json.loads(out.read_text(encoding='utf-8-sig'))
        return data if isinstance(data, list) else [data]


def screenshot(bbox: list[int] | None, target: Path) -> bool:
    if not bbox or bbox[2] <= 0 or bbox[3] <= 0:return False
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    from PIL import ImageGrab
    x, y, w, h = bbox
    ImageGrab.grab(bbox=(x, y, x + w, y + h), all_screens=True).save(target)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--app', required=True, help='output folder name, e.g. chatgpt or offline_studio')
    parser.add_argument('--window', default='', help='process name of the window (wildcards allowed)')
    parser.add_argument('--title', default='', help='window-title substring (never written out)')
    parser.add_argument('--handle', type=int, default=0, help='window handle instead of --window/--title')
    parser.add_argument('--label', required=True, help='state name, e.g. home, plus-menu, settings-general')
    parser.add_argument('--depth', type=int, default=40)
    parser.add_argument('--timeout', type=float, default=20.0)
    parser.add_argument('--delay', type=float, default=0.0, help='seconds to wait first (time to open a menu)')
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--no-png', action='store_true')
    parser.add_argument('--no-redact', action='store_true')
    args = parser.parse_args(argv)
    if not LABEL.match(args.label):parser.error('label: lowercase letters, digits, - _ . only')
    if not re.match(r'^[a-z0-9_]{1,40}$', args.app):parser.error('app: lowercase letters, digits, _ only')
    if not (args.window or args.title or args.handle):parser.error('give --window, --title or --handle')
    if args.delay > 0:time.sleep(args.delay)
    started = time.perf_counter()
    rows = walk(args.window, args.title, args.depth, args.timeout, args.handle)
    elapsed = time.perf_counter() - started
    if not args.no_redact:rows = redact(rows)
    folder = args.out / args.app;folder.mkdir(parents=True, exist_ok=True)
    png = folder / f'{args.label}.png'
    has_png = False if args.no_png else screenshot(rows[0].get('bbox') if rows else None, png)
    document = {'app': args.app, 'label': args.label, 'capturedAt': time.strftime('%Y-%m-%dT%H:%M:%S'),
                'walkSeconds': round(elapsed, 2), 'depthLimit': args.depth, 'redacted': not args.no_redact,
                'png': png.name if has_png else None, 'elementCount': len(rows), 'elements': rows}
    (folder / f'{args.label}.json').write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{args.app}/{args.label}: {len(rows)} elements in {elapsed:.1f} s' + (' + png' if has_png else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
