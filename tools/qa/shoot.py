"""POLISH Step 0 screenshot harness.

Captures every screen in tools/qa/screens.mjs in Black and Paper at 1280x800 @100% and 2560x1600 @150% into
docs/parity/qa/<build>/<theme>/<size>/<screen>.png, then writes docs/parity/qa/<build>/index.html showing each
screen next to the closest reference frame in docs/parity/reference/chatgpt/.

Default mode uses the mock UI (Vite dev server, ?mock) in a headless Edge with a throwaway profile, so no user data
appears and the installed app is never touched. --real drives the installed app over QtWebEngine remote debugging
(127.0.0.1:9333) and masks user text and images before each capture.

    python tools/qa/shoot.py --build Route-20261118x [--screens a,b] [--themes black] [--sizes 1280x800@1]
    python tools/qa/shoot.py --build Route-20261118x --index-only
"""
import argparse
import html
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[2]
DOCS = SOURCE.parent / 'docs' / 'parity'
REFS = DOCS / 'reference' / 'chatgpt'
EDGE = [Path(os.environ.get('ProgramFiles(x86)', r'C:\Program Files (x86)')) / 'Microsoft/Edge/Application/msedge.exe',
        Path(os.environ.get('ProgramFiles', r'C:\Program Files')) / 'Microsoft/Edge/Application/msedge.exe']


def _wait_http(url, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=2):
                return True
        except Exception:
            time.sleep(0.4)
    return False


def _free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def build_index(out):
    manifest = json.loads((out / 'manifest.json').read_text(encoding='utf-8'))
    rel_refs = os.path.relpath(REFS, out).replace('\\', '/')
    shots = {}
    for s in manifest['shots']:
        shots.setdefault(s['screen'], {})[(s['theme'], s['size'])] = s
    cols = [(t, z) for z in manifest['sizes'] for t in manifest['themes']]
    rows = []
    for screen, by in shots.items():
        ref = next(iter(by.values())).get('ref') or ''
        cells = ''.join(f'<td>{"<a href=" + chr(34) + by[c]["file"] + chr(34) + "><img loading=lazy src=" + chr(34) + by[c]["file"] + chr(34) + "></a>" if c in by else "<span class=miss>missing</span>"}</td>' for c in cols)
        refcell = f'<td><img loading=lazy src="{rel_refs}/{html.escape(ref)}"><div class=cap>{html.escape(ref)}</div></td>' if ref else '<td class=miss>no reference</td>'
        rows.append(f'<tr><th>{html.escape(screen)}</th>{refcell}{cells}</tr>')
    fails = ''.join(f'<li>{html.escape(f["screen"])} ({f["theme"]}, {f["size"]}): {html.escape(f["error"])}</li>' for f in manifest['failures'])
    errs = ''.join(f'<li>{html.escape(e["screen"])}: {html.escape(e["message"])}</li>' for e in manifest.get('exceptions', []))
    notcap = ''.join(f'<li>{html.escape(n)}</li>' for n in manifest.get('notCaptured', []))
    head = ''.join(f'<th>{t} · {z}</th>' for t, z in cols)
    page = f'''<!doctype html><meta charset=utf-8><title>QA screens · {html.escape(out.name)}</title>
<style>body{{font:13px system-ui;margin:16px;background:#111;color:#ddd}}table{{border-collapse:collapse}}td,th{{border:1px solid #333;padding:6px;vertical-align:top;text-align:left}}
img{{width:300px;display:block}}.cap{{color:#888;font-size:11px}}.miss{{color:#a66}}th{{position:sticky;top:0;background:#111}}</style>
<h1>{html.escape(out.name)} · {manifest["mode"]} · {len(manifest["shots"])} shots, {len(manifest["failures"])} failures</h1>
<p>Created {html.escape(manifest["created"])}. Left column: closest reference frame.</p>
{"<h2>Failures</h2><ul>" + fails + "</ul>" if fails else ""}{"<h2>Page errors</h2><ul>" + errs + "</ul>" if errs else ""}{"<h2>Not captured yet</h2><ul>" + notcap + "</ul>" if notcap else ""}
<table><tr><th>screen</th><th>reference</th>{head}</tr>{"".join(rows)}</table>'''
    (out / 'index.html').write_text(page, encoding='utf-8')
    return manifest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--build', required=True)
    ap.add_argument('--screens', default='')
    ap.add_argument('--themes', default='black,paper')
    ap.add_argument('--sizes', default='1280x800@1,2560x1600@1.5')
    ap.add_argument('--real', action='store_true')
    ap.add_argument('--url', default='', help='use an already running mock UI (e.g. http://localhost:5179/?mock)')
    ap.add_argument('--index-only', action='store_true')
    a = ap.parse_args(argv)
    out = DOCS / 'qa' / a.build
    if a.index_only:
        build_index(out)
        return 0
    procs, profile = [], None
    try:
        if a.real:
            cdp, url = 'http://127.0.0.1:9333', ''
        else:
            url = a.url
            if not url:
                port = _free_port()
                procs.append(subprocess.Popen(['node', str(SOURCE / 'frontend-source/node_modules/vite/bin/vite.js'), str(SOURCE / 'frontend-source'),
                                               '--host', '127.0.0.1', '--port', str(port), '--strictPort'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
                url = f'http://127.0.0.1:{port}/?mock'
                if not _wait_http(url.split('?')[0]):
                    print('mock UI did not start', file=sys.stderr)
                    return 2
            edge = next((p for p in EDGE if p.is_file()), None)
            if not edge:
                print('Microsoft Edge not found', file=sys.stderr)
                return 2
            dbg = _free_port()
            profile = tempfile.mkdtemp(prefix='offline-studio-qa-edge-')
            procs.append(subprocess.Popen([str(edge), '--headless=new', f'--remote-debugging-port={dbg}', f'--user-data-dir={profile}', '--no-first-run',
                                           '--no-default-browser-check', '--disable-background-networking', '--disable-component-update', '--disable-sync',
                                           '--disable-extensions', '--mute-audio', url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            cdp = f'http://127.0.0.1:{dbg}'
            if not _wait_http(cdp + '/json/version'):
                print('headless Edge did not start', file=sys.stderr)
                return 2
        cmd = ['node', str(SOURCE / 'tools/qa/shoot.mjs'), '--cdp', cdp, '--out', str(out), '--themes', a.themes, '--sizes', a.sizes]
        if url:
            cmd += ['--url', url]
        if a.screens:
            cmd += ['--screens', a.screens]
        if a.real:
            cmd.append('--real')
        code = subprocess.call(cmd, cwd=SOURCE)
        manifest = build_index(out)
        print(f'{len(manifest["shots"])} shots, {len(manifest["failures"])} failures; index: {out / "index.html"}')
        return code or (1 if manifest['failures'] else 0)
    finally:
        for p in procs:  # whole process tree: Edge and Vite start child processes
            if os.name == 'nt':
                subprocess.call(['taskkill', '/T', '/F', '/PID', str(p.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            else:
                p.kill()
        if profile:
            time.sleep(1)
            shutil.rmtree(profile, ignore_errors=True)


if __name__ == '__main__':
    sys.exit(main())
