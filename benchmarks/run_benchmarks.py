"""Offline Studio benchmarks: idle cost, chat database at 10,000 chats, engine overhead, Stop latency, orphaned servers.

    python benchmarks/run_benchmarks.py [idle] [db] [engine] [zombie]      (no names = all that can run now)

Rules it keeps (ENGINEERING_PROTOCOL, owner rules):
- idle only reads the running app (CPU, RAM, VRAM); it never talks to it.
- db builds a synthetic database in a temporary profile. It never opens UserData.
- engine and zombie start their own llama-server, so they refuse while Offline Studio is open (the two would fight
  over the graphics card) and they kill only processes they started.
Prompts are synthetic. Results go to benchmarks/results/<time>.json (ignored by git) and a summary is printed.
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
from pathlib import Path
from types import SimpleNamespace

import psutil

SOURCE = Path(__file__).resolve().parents[1]
ROOT = SOURCE.parent
APP_DIR = Path(os.environ.get('OFFLINE_STUDIO_DEV_APP_DIR') or ROOT / 'Application')
MODEL = Path(os.environ.get('BENCH_MODEL') or ROOT / 'Models' / 'Chat' / 'Qwen3.5-9B-Q4_K_M.gguf')
RESULTS = SOURCE / 'benchmarks' / 'results'
APP_NAME = 'Offline Studio.exe'
PARA = ('The river town kept a ledger of every boat that passed the lock, noting cargo, crew size, weather and the hour. '
        'Clerks compared the ledger with the toll receipts each evening and wrote short remarks about delays. ')
WORDS = ('ledger cargo harbour invoice lantern meadow orbit pepper quartz saddle timber velvet walnut yonder zephyr '
         'anchor bramble cobalt dynamo ember falcon granite hazel indigo juniper kettle lilac marble nectar').split()


def app_processes():
    return [p for p in psutil.process_iter(['name', 'pid']) if (p.info['name'] or '').lower() == APP_NAME.lower()]


def gpu_query(fields):
    try:
        out = subprocess.run(['nvidia-smi', f'--query-gpu={fields}', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=5).stdout.strip().splitlines()[0]
        return [float(v) for v in out.split(',')]
    except Exception:
        return None


def gpu_apps():
    try:
        out = subprocess.run(['nvidia-smi', '--query-compute-apps=pid,used_memory', '--format=csv,noheader,nounits'],
                             capture_output=True, text=True, timeout=5).stdout.strip().splitlines()
        return {int(a): float(b) for a, b in (line.split(',') for line in out if line.strip())}
    except Exception:
        return {}


# ----------------------------------------------------------------------------------------------------------- idle
def bench_idle(seconds=20):
    """The running app, untouched for `seconds`: CPU of the whole process tree, RAM per process, GPU use."""
    roots = app_processes()
    if not roots:
        return {'skipped': 'Offline Studio is not running'}
    root = roots[0]
    tree = [root] + root.children(recursive=True)
    for p in tree:
        try: p.cpu_percent(None)
        except Exception: pass
    util = []
    stop = time.time() + seconds
    while time.time() < stop:
        g = gpu_query('utilization.gpu')
        if g: util.append(g[0])
        time.sleep(1)
    rows, cpu_total = [], 0.0
    vram = gpu_apps()
    for p in tree:
        try:
            cpu = p.cpu_percent(None) / psutil.cpu_count()
            m = p.memory_info()
            cpu_total += cpu
            rows.append({'name': p.name(), 'pid': p.pid, 'cpuPct': round(cpu, 3), 'workingSetMb': m.rss // 2**20,
                         'privateMb': m.private // 2**20, 'vramMb': vram.get(p.pid)})
        except Exception:
            pass
    gui = next((r for r in rows if r['pid'] == root.pid), {})
    web = [r for r in rows if 'QtWebEngine' in r['name']]
    return {'seconds': seconds, 'cpuPctOfMachine': round(cpu_total, 3), 'gpuUtilPctAvg': round(sum(util) / len(util), 2) if util else None,
            'gpuUtilPctMax': max(util) if util else None, 'guiWorkingSetMb': gui.get('workingSetMb'),
            'webEngineWorkingSetMb': sum(r['workingSetMb'] for r in web), 'treeWorkingSetMb': sum(r['workingSetMb'] for r in rows),
            'helpers': [r for r in rows if r['name'].lower() in ('llama-server.exe', 'whisper-server.exe', 'sd-server.exe')],
            'processes': rows}


# ------------------------------------------------------------------------------------------------------------- db
def bench_db(chats=10000, per_chat=10):
    """A synthetic profile with `chats` chats: open time, chat list, Ctrl+K message search, FTS5 search for comparison."""
    profile = Path(tempfile.mkdtemp(prefix='os-bench-db-'))
    code = r'''
import json, random, sqlite3, sys, time
from types import SimpleNamespace
chats, per_chat, words, para = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3].split(), sys.argv[4]
t = time.perf_counter(); import app; import_s = time.perf_counter() - t
store = app.Store(); con = store.con
rng = random.Random(7); now = time.time()
rows_c, rows_m = [], []
for c in range(chats):
    cid = f'bench-{c:05d}'; rows_c.append((cid, ' '.join(rng.sample(words, 3)).title(), now - c * 60))
    for m in range(per_chat):
        text = ' '.join(rng.choices(words, k=40)) + ' ' + para
        rows_m.append((cid, 'user' if m % 2 == 0 else 'assistant', text, now - c * 60 + m, '', ''))
t = time.perf_counter()
with con:
    con.executemany('INSERT INTO chats(id,title,updated) VALUES(?,?,?)', rows_c)
    con.executemany('INSERT INTO messages(chat_id,role,content,created,attachment,metrics) VALUES(?,?,?,?,?,?)', rows_m)
fill_s = time.perf_counter() - t
con.close()
app.Store(background_discovery=True).con.close()  # one-time title migrations run on the first open of new data
t = time.perf_counter(); store = app.Store(background_discovery=True); open_s = time.perf_counter() - t  # as at launch
t = time.perf_counter(); listed = store.chats(); list_s = time.perf_counter() - t
bridge = SimpleNamespace(backend=SimpleNamespace(store=store))
search = getattr(app.DesktopBridge.searchMessages, '__wrapped__', app.DesktopBridge.searchMessages)
times = {}
for q in ('zephyr juniper', 'toll receipts', 'nothing-matches-this'):
    t = time.perf_counter(); hits = json.loads(search(bridge, q)); times[q] = [round((time.perf_counter() - t) * 1000, 1), len(hits)]
con = store.con
t = time.perf_counter()
con.execute("CREATE VIRTUAL TABLE bench_fts USING fts5(content, content='messages', content_rowid='id')")
con.execute("INSERT INTO bench_fts(bench_fts) VALUES('rebuild')"); fts_build_s = time.perf_counter() - t
fts = {}
for q in ('zephyr juniper', 'toll receipts', 'nothingmatchesthis'):
    t = time.perf_counter()
    n = len(con.execute('SELECT rowid FROM bench_fts WHERE bench_fts MATCH ? ORDER BY rowid DESC LIMIT 80', ('"' + q + '"',)).fetchall())
    fts[q] = [round((time.perf_counter() - t) * 1000, 2), n]
import os
print(json.dumps({'chats': chats, 'messages': chats * per_chat, 'importAppS': round(import_s, 2), 'fillS': round(fill_s, 2),
                  'storeOpenMs': round(open_s * 1000, 1), 'chatListMs': round(list_s * 1000, 1), 'chatListRows': len(listed),
                  'ctrlKSearchMs': times, 'fts5BuildS': round(fts_build_s, 2), 'fts5SearchMs': fts,
                  'dbMb': round(os.path.getsize(app.DB_PATH) / 2**20, 1)}))
'''
    env = dict(os.environ, OFFLINE_GPT_DATA_DIR=str(profile), QT_QPA_PLATFORM='offscreen', PYTHONUTF8='1')
    out = subprocess.run([sys.executable, '-c', code, str(chats), str(per_chat), ' '.join(WORDS), PARA], cwd=str(SOURCE),
                         env=env, capture_output=True, text=True, timeout=1800)
    line = next((l for l in reversed(out.stdout.splitlines()) if l.startswith('{')), None)
    return json.loads(line) if line else {'error': (out.stderr or out.stdout)[-800:]}


# --------------------------------------------------------------------------------------------------------- engine
def _server(profile):
    os.environ.setdefault('OFFLINE_STUDIO_DEV_APP_DIR', str(APP_DIR))
    os.environ['OFFLINE_GPT_DATA_DIR'] = str(profile)
    sys.path.insert(0, str(SOURCE))
    from integrated_runtime import _LocalLlamaServer
    rt = _LocalLlamaServer(profile)
    t = time.perf_counter()
    rt.start(str(MODEL), 16384, 'auto', lambda _s: None, memory_profile={'batch': 512, 'ubatch': 512, 'threads': 4, 'cache_ram_mb': 512})
    return rt, time.perf_counter() - t


_RUN = [0]
_SENT = {}


def _prompt(words):
    # A new opening line each run, so neither side reuses the other's prompt cache for the notes.
    _RUN[0] += 1
    return [{'role': 'user', 'content': f'Request {_RUN[0]}. Read these notes, then write a long summary of the ledger practice.\n'
             + PARA * (words // 36 + 1)}]


def _spy_requests():
    """Record the JSON body the app sends, so the raw run can replay exactly the same request."""
    import http.client
    original = http.client.HTTPConnection.request
    if getattr(original, '_bench_spy', False):
        return
    def spy(self, method, url, body=None, headers={}, **kw):
        try:
            data = json.loads(body) if body and url.endswith('/chat/completions') else None
            if isinstance(data, dict) and 'messages' in data:
                _SENT['body'] = data
        except Exception:
            pass
        return original(self, method, url, body, headers, **kw)
    spy._bench_spy = True
    http.client.HTTPConnection.request = spy


def _raw_stream(rt, messages, max_tokens):
    """Straight to llama-server with the app's own request body: the reference with no app code in the way."""
    body = dict(_SENT.get('body') or {'temperature': 0, 'stream': True, 'chat_template_kwargs': {'enable_thinking': False}})
    sent = body.get('messages') or []
    body.update(messages=[m for m in sent if m.get('role') == 'system'] + messages, max_tokens=max_tokens, stream=True)
    req = urllib.request.Request(f'http://127.0.0.1:{rt.port}/v1/chat/completions', json.dumps(body).encode(),
                                 {'Content-Type': 'application/json', 'Authorization': 'Bearer ' + rt.api_key})
    t0 = time.perf_counter(); first = None; n = 0
    with urllib.request.urlopen(req, timeout=300) as r:
        for raw in r:
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:') or line.endswith('[DONE]'):
                continue
            delta = (json.loads(line[5:]).get('choices') or [{}])[0].get('delta') or {}
            if delta.get('content'):
                n += 1
                first = first or time.perf_counter()
    end = time.perf_counter()
    return {'ttftMs': round((first - t0) * 1000, 1) if first else None, 'chunks': n,
            'chunksPerS': round((n - 1) / (end - first), 1) if first and n > 1 else None}


def _slots_busy(rt):
    try:
        with urllib.request.urlopen(urllib.request.Request(f'http://127.0.0.1:{rt.port}/slots',
                                    headers={'Authorization': 'Bearer ' + rt.api_key}), timeout=2) as r:
            return any(s.get('is_processing') for s in json.loads(r.read()))
    except Exception:
        return None


def _app_stream(rt, messages, max_tokens, stop_after=None, stop_at_s=None):
    """Through the app's own engine client (_LocalLlamaServer.complete): what a chat turn pays."""
    _spy_requests()
    cancel = threading.Event(); marks = {'first': None, 'n': 0, 'cancelAt': None}
    def stop_now():
        if not marks['cancelAt']:
            marks['cancelAt'] = time.perf_counter(); cancel.set()
    def on_token(_text):
        marks['n'] += 1
        marks['first'] = marks['first'] or time.perf_counter()
        if stop_after and marks['n'] >= stop_after:
            stop_now()
    if stop_at_s:
        threading.Timer(stop_at_s, stop_now).start()
    t0 = time.perf_counter()
    try:
        rt.complete(messages, 16384, max_tokens, 0.0, cancel, on_token, lambda _s: None, reasoning_effort='low')
    except Exception as exc:
        marks['error'] = type(exc).__name__
    end = time.perf_counter()
    out = {'ttftMs': round((marks['first'] - t0) * 1000, 1) if marks['first'] else None, 'chunks': marks['n']}
    if marks['cancelAt']:
        out['stopReturnMs'] = round((end - marks['cancelAt']) * 1000, 1)
        alive = bool(rt.process and rt.process.poll() is None and rt.port)
        out['engineKept'] = alive
        if alive:  # Stop is complete when the engine is free for the next request
            if getattr(rt, '_release_due', None) is not None:
                rt.settle_after_cancel()  # what the app's next use does after a Stop mid-prompt (asking at once kept it busy)
            while _slots_busy(rt) and time.perf_counter() - marks['cancelAt'] < 10:
                time.sleep(0.01)
            out['engineIdleMs'] = round((time.perf_counter() - marks['cancelAt']) * 1000, 1)
    elif marks['first'] and marks['n'] > 1:
        out['chunksPerS'] = round((marks['n'] - 1) / (end - marks['first']), 1)
    if 'error' in marks and marks['error'] != 'RuntimeError': out['error'] = marks['error']
    return out


def bench_engine():
    if app_processes():
        return {'skipped': 'Offline Studio is open: close it first (a test engine would compete for the graphics card)'}
    if not MODEL.is_file():
        return {'skipped': f'model not found: {MODEL}'}
    profile = Path(tempfile.mkdtemp(prefix='os-bench-engine-'))
    rt, load_s = _server(profile)
    try:
        res = {'model': MODEL.name, 'loadS': round(load_s, 2), 'loadMode': getattr(rt, 'load_mode', None)}
        _app_stream(rt, _prompt(200), 16)  # warm the graphs and record the app's request body
        for label, words in (('short', 200), ('long', 1900)):
            app_, raw = [], []
            for _ in range(3):
                app_.append(_app_stream(rt, _prompt(words), 200))
                raw.append(_raw_stream(rt, _prompt(words), 200))
            best = lambda runs, k: min(r[k] for r in runs if r.get(k) is not None) if any(r.get(k) for r in runs) else None
            top = lambda runs, k: max(r[k] for r in runs if r.get(k) is not None) if any(r.get(k) for r in runs) else None
            res[label] = {'raw': raw, 'app': app_, 'ttftOverheadMs': round(best(app_, 'ttftMs') - best(raw, 'ttftMs'), 1)
                          if best(app_, 'ttftMs') and best(raw, 'ttftMs') else None,
                          'throughputOverheadPct': round(100 * (1 - top(app_, 'chunksPerS') / top(raw, 'chunksPerS')), 2)
                          if top(app_, 'chunksPerS') and top(raw, 'chunksPerS') else None}
        res['stopMidAnswer'] = [_app_stream(rt, _prompt(1900), 1500, stop_after=40) for _ in range(3)]
        res['stopMidPrompt'] = [_app_stream(rt, _prompt(7500), 1500, stop_at_s=0.4) for _ in range(2)]
        after = _raw_stream(rt, _prompt(200), 32)
        res['nextRequestAfterStop'] = {'ttftMs': after['ttftMs'], 'engineStillLoaded': bool(rt.process and rt.process.poll() is None)}
        return res
    finally:
        rt.stop()


# --------------------------------------------------------------------------------------------------------- zombie
def bench_zombie():
    """A host process that owns a llama-server is killed hard (as a crash would): does its server outlive it?"""
    if app_processes():
        return {'skipped': 'Offline Studio is open: close it first'}
    profile = Path(tempfile.mkdtemp(prefix='os-bench-zombie-'))
    code = r'''
import os, sys, time
sys.path.insert(0, sys.argv[1])
from integrated_runtime import _LocalLlamaServer
rt = _LocalLlamaServer(sys.argv[2])
rt.start(sys.argv[3], 2048, 0, lambda _s: None, memory_profile={'batch': 64, 'ubatch': 32, 'threads': 2})
print('PID', rt.process.pid, flush=True)
time.sleep(600)
'''
    small = MODEL.parent / 'Qwen3-4B-Q4_K_M.gguf'
    env = dict(os.environ, OFFLINE_GPT_DATA_DIR=str(profile), OFFLINE_STUDIO_DEV_APP_DIR=str(APP_DIR), PYTHONUTF8='1')
    host = subprocess.Popen([sys.executable, '-c', code, str(SOURCE), str(profile), str(small if small.is_file() else MODEL)],
                            stdout=subprocess.PIPE, text=True, env=env, cwd=str(SOURCE))
    server_pid = None; t = time.time()
    while time.time() - t < 180 and server_pid is None:
        line = host.stdout.readline()
        if line.startswith('PID'): server_pid = int(line.split()[1])
        if host.poll() is not None: break
    if not server_pid:
        host.kill(); return {'error': 'the host never reported its server'}
    psutil.Process(host.pid).kill()  # TerminateProcess: no cleanup code runs, like a crash
    host.wait(10); time.sleep(3)
    survived = psutil.pid_exists(server_pid) and psutil.Process(server_pid).name().lower() == 'llama-server.exe'
    result = {'serverOutlivedCrashedHost': survived}
    if survived:
        p = psutil.Process(server_pid)
        result['orphanWorkingSetMb'] = p.memory_info().rss // 2**20
        sys.path.insert(0, str(SOURCE))
        from integrated_runtime import stop_orphaned_helpers
        t = time.perf_counter(); stop_orphaned_helpers(APP_DIR)
        time.sleep(1)
        result['cleanedAtNextStart'] = not psutil.pid_exists(server_pid)
        result['cleanupMs'] = round((time.perf_counter() - t) * 1000)
        if psutil.pid_exists(server_pid): psutil.Process(server_pid).kill()  # ours: never left behind
    return result


SECTIONS = {'idle': bench_idle, 'db': bench_db, 'engine': bench_engine, 'zombie': bench_zombie}

if __name__ == '__main__':
    names = [a for a in sys.argv[1:] if a in SECTIONS] or list(SECTIONS)
    report = {'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'machine': {'cpuCores': psutil.cpu_count(logical=False),
              'cpuThreads': psutil.cpu_count(), 'ramGb': round(psutil.virtual_memory().total / 2**30, 1),
              'gpu': subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total', '--format=csv,noheader'],
                                    capture_output=True, text=True).stdout.strip() or None}}
    for name in names:
        t = time.perf_counter()
        try:
            report[name] = SECTIONS[name]()
        except Exception as exc:
            report[name] = {'error': f'{type(exc).__name__}: {exc}'}
        report[name]['_seconds'] = round(time.perf_counter() - t, 1)
        print(name, json.dumps(report[name])[:1500], flush=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / (time.strftime('%Y%m%d-%H%M%S') + '.json')
    path.write_text(json.dumps(report, indent=1), encoding='utf-8')
    print('saved', path)
