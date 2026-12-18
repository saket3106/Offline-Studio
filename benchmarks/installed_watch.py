"""Memory, processor and graphics use of the Offline Studio started on one test profile (for installed_check.mjs).

    python installed_watch.py PROFILE OUT.csv [seconds]      one row every few seconds until it is ended
    python installed_watch.py --engines PROFILE              the engines of that profile that still run, as JSON
    python installed_watch.py --end-model PROFILE            end the model of that profile by force
    python installed_watch.py --sleep-wake PID               tell that program's windows that the PC sleeps and wakes
    python installed_watch.py --chats PROFILE                every stored chat: id, messages, messages of the person"""
import csv
import json
import os
import sqlite3
import subprocess
import sys
import time

import psutil

ENGINES = ('llama-server.exe', 'whisper-server.exe', 'sd-cli.exe')
known = {}


def mine(profile):
    """Processes whose environment names this profile (a child inherits it, also after its parent ended)."""
    want, found = os.path.normcase(os.path.abspath(profile)), []
    for p in psutil.process_iter(['pid', 'name', 'create_time']):
        key = (p.info['pid'], p.info['create_time'])
        if key not in known:
            name = (p.info['name'] or '').lower()
            if name not in (*ENGINES, 'offline studio.exe', 'qtwebengineprocess.exe'): known[key] = False
            else:
                try:
                    told = p.environ().get('OFFLINE_GPT_DATA_DIR')
                    if told is None: raise OSError  # the page's process gets a trimmed environment: its parent tells
                    known[key] = os.path.normcase(os.path.abspath(told)) == want
                except (psutil.Error, OSError): known[key] = any(known.get((q.pid, q.create_time())) for q in _parents(p))
                if not known[key] and time.time() - p.info['create_time'] < 20: del known[key]; continue  # just starting: its environment may not be readable yet
        if known[key]: found.append(p)
    return found


def _parents(p):
    try: return p.parents()
    except psutil.Error: return []


def gpu():
    try:
        out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used,utilization.gpu', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5, creationflags=0x08000000).stdout
        return [int(v) for v in out.split(',')]
    except Exception: return [0, 0]


if __name__ == '__main__':
    if sys.argv[1] == '--engines':
        time.sleep(1); print(json.dumps([p.name() for p in mine(sys.argv[2]) if p.name().lower() in ENGINES])); sys.exit()
    if sys.argv[1] == '--end-model':  # a crash of the model, on this test profile only
        models = [p for p in mine(sys.argv[2]) if p.name().lower() == 'llama-server.exe']
        for p in models: p.kill()
        print(len(models)); sys.exit()
    if sys.argv[1] == '--sleep-wake':  # Windows' own messages to the windows of one program; the PC does not sleep
        import ctypes
        user, found = ctypes.windll.user32, []
        kind = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def look(window, _):
            pid = ctypes.c_ulong(); user.GetWindowThreadProcessId(ctypes.c_void_p(window), ctypes.byref(pid))
            if pid.value == int(sys.argv[2]): found.append(window)
            return True
        user.EnumWindows(kind(look), None)
        for wait, code in ((2, 4), (0.5, 0x12), (0, 7)):  # going to sleep, awake, awake with the person there
            for window in found: user.PostMessageW(ctypes.c_void_p(window), 0x218, ctypes.c_void_p(code), None)
            time.sleep(wait)
        print(len(found)); sys.exit()
    if sys.argv[1] == '--chats':
        con = sqlite3.connect(f"file:{os.path.join(sys.argv[2], 'offline_gpt.sqlite3').replace(os.sep, '/')}?mode=ro", uri=True)
        print(json.dumps(con.execute("SELECT chat_id, COUNT(*), SUM(role='user') FROM messages GROUP BY chat_id ORDER BY chat_id").fetchall())); sys.exit()
    every = float(sys.argv[3]) if len(sys.argv) > 3 else 2
    with open(sys.argv[2], 'w', newline='') as out:
        rows = csv.writer(out); rows.writerow(['t', 'freeRamMB', 'appMB', 'pageMB', 'llamaMB', 'whisperMB', 'sdMB', 'appCpu', 'pcCpu', 'gpuMB', 'gpuUse', 'processes', 'twice'])
        start = time.time(); handles = {}
        while True:
            use, cpu, names = dict.fromkeys(('offline studio.exe', 'qtwebengineprocess.exe', *ENGINES), 0), 0, []
            for p in mine(sys.argv[1]):
                p = handles.setdefault((p.pid, p.info['create_time']), p)
                try: use[p.name().lower()] += p.memory_info().rss; cpu += p.cpu_percent(); names.append(p.name().lower())
                except psutil.Error: continue
            mb = [round(v / 1048576) for v in use.values()]
            rows.writerow([round(time.time() - start), psutil.virtual_memory().available // 1048576, *mb, round(cpu / psutil.cpu_count()), psutil.cpu_percent(), *gpu(), len(names), ' '.join(e for e in ENGINES if names.count(e) > 1)])
            out.flush(); time.sleep(every)
