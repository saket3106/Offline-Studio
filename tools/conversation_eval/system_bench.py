"""Speed, memory and stability of one build on a separate test profile (2026-12-03). Nothing is sent or played.

    python tools/conversation_eval/system_bench.py <label> installed|source --profile <data dir> [--turns 20]

Starts the app with DevTools on 127.0.0.1:9333, measures, closes it again and writes
Recovery/Engineering/reports/answer-eval/system_<label>.json. Refuses to start while a game or another test window runs.
The profile should hold chats of a realistic size (search and start-up depend on it); its intelligence_mode should be "offline".
"""
from __future__ import annotations

import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import psutil

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import accuracy as kit  # noqa: E402
from hard_bench import trace_rows  # noqa: E402

SOURCE = HERE.parents[1]
APPLICATION = SOURCE.parent / 'Application'
PORT = 'http://127.0.0.1:9333/json'


def up():
    try: return any(p.get('type') == 'page' for p in json.loads(urllib.request.urlopen(PORT, timeout=2).read()))
    except Exception: return False


def start(kind, profile):
    """(process, seconds to the page, seconds until a message can be typed)"""
    env = dict(os.environ, OFFLINE_GPT_DATA_DIR=str(profile), QTWEBENGINE_REMOTE_DEBUGGING='127.0.0.1:9333')
    command, cwd = [str(APPLICATION / 'Offline Studio.exe')], APPLICATION
    if kind == 'source':
        env['OFFLINE_STUDIO_DEV_APP_DIR'] = str(APPLICATION)
        command, cwd = [sys.executable, '-B', str(SOURCE / 'app.py')], SOURCE
    began = time.perf_counter()
    process = subprocess.Popen(command, cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    while not up():
        if time.perf_counter() - began > 120: raise SystemExit('the app did not open its page')
        time.sleep(.05)
    page = time.perf_counter() - began
    while True:
        try:
            if kit.cdp_expr("!!(window.offlineBridge&&document.querySelector('textarea[aria-label=\"Message input\"]'))") is True: break
        except Exception: pass
        if time.perf_counter() - began > 120: raise SystemExit('the message box did not appear')
        time.sleep(.1)
    return process, round(page, 2), round(time.perf_counter() - began, 2)


def close(process):
    import win32con
    import win32gui
    import win32process
    family = {process.pid} | {c.pid for c in psutil.Process(process.pid).children(recursive=True)}

    def visit(handle, _):
        if win32process.GetWindowThreadProcessId(handle)[1] in family and win32gui.IsWindowVisible(handle):
            win32gui.PostMessage(handle, win32con.WM_CLOSE, 0, 0)
        return True
    began = time.perf_counter(); win32gui.EnumWindows(visit, None)
    try: code = process.wait(60)
    except subprocess.TimeoutExpired: return {'closed': False}
    secs = round(time.perf_counter() - began, 2)
    while any(psutil.pid_exists(p) for p in family) and time.perf_counter() - began < 20: time.sleep(.2)
    return {'closed': True, 'exitCode': code, 'secs': secs, 'allGoneSecs': round(time.perf_counter() - began, 2),
            'leftBehind': sum(psutil.pid_exists(p) for p in family - {process.pid})}


def memory(process):
    ram = engine = 0
    for p in [psutil.Process(process.pid), *psutil.Process(process.pid).children(recursive=True)]:
        try: size, name = p.memory_info().rss, p.name().lower()
        except psutil.Error: continue
        if 'llama' in name: engine += size
        else: ram += size
    try: vram = int(subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=20).stdout.split()[0])
    except Exception: vram = None
    return {'appMB': ram >> 20, 'engineMB': engine >> 20, 'gpuUsedMB': vram, 'freeRamMB': psutil.virtual_memory().available >> 20}


def idle_cpu(process, seconds=20):
    family = [psutil.Process(process.pid), *psutil.Process(process.pid).children(recursive=True)]
    for p in family:
        try: p.cpu_percent(None)
        except psutil.Error: pass
    time.sleep(seconds); total = 0.0
    for p in family:
        try: total += p.cpu_percent(None)
        except psutil.Error: pass
    return round(total / psutil.cpu_count(), 2)


def call(expression):
    """(milliseconds, value) of one backend call as the interface makes it."""
    out = kit.cdp_expr("(async()=>{const t=performance.now();const v=await new Promise(r=>{const p=" + expression
                       + ";});return {ms:Math.round((performance.now()-t)*10)/10,v:typeof v==='string'?v.slice(0,400):v}})()")
    return out['ms'], out['v']


def ask(profile, text, script='send_temporary.js', timeout=300000):
    trace = profile / 'logs' / 'turn_trace.jsonl'
    offset = trace.stat().st_size if trace.exists() else 0
    reply = kit.cdp(script, {'text': text, 'timeoutMs': timeout, 'fresh': False})  # send.js: stay in this chat
    if reply.get('error'): raise SystemExit(reply['error'])
    rows, _ = trace_rows(profile, offset)
    before = sum(r.get('durationMs') or 0 for r in rows[:-1])
    last = rows[-1] if rows else {}
    decode = sum(r.get('decodeMs') or 0 for r in rows); tokens = sum(r.get('decodeTokens') or 0 for r in rows)
    return {'secs': reply.get('secs'), 'modelCalls': len(rows),
            'firstWordMs': round(before + last['firstTokenMs'] + (rows[0].get('ensureMs') or 0)) if last.get('firstTokenMs') else None,
            'tokensPerSecond': round(tokens / decode * 1000, 1) if decode > 200 else None, 'promptTokens': last.get('promptTokens')}


CANCEL = """(async()=>{const sleep=ms=>new Promise(r=>setTimeout(r,ms));
 const ta=document.querySelector('textarea[aria-label="Message input"]');
 Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(ta,'Write a 900 word story about a lighthouse keeper.');
 ta.dispatchEvent(new Event('input',{bubbles:true}));await sleep(300);
 ta.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',code:'Enter',bubbles:true}));
 const stop=()=>document.querySelector('.send-button.stop-button');
 for(let i=0;i<100&&!stop();i++)await sleep(50);
 await sleep(5000);const t=performance.now();stop()?.click();
 while(stop()&&performance.now()-t<20000)await sleep(10);
 return {ms:Math.round(performance.now()-t),stopped:!stop()}})()"""


def main():
    label, kind = sys.argv[1], sys.argv[2]
    profile = Path(sys.argv[sys.argv.index('--profile') + 1]).resolve()
    turns = int(sys.argv[sys.argv.index('--turns') + 1]) if '--turns' in sys.argv else 20
    if kind not in ('installed', 'source') or profile == (SOURCE.parent / 'UserData').resolve(): raise SystemExit(__doc__)
    if up(): raise SystemExit('a test window is already open on port 9333')
    if kit.game_running(): raise SystemExit('a game is running')
    report = {'label': label, 'kind': kind, 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'before': {'freeRamMB': psutil.virtual_memory().available >> 20}}
    process, page, ready = start(kind, profile)
    report['startFirst'] = {'pageSecs': page, 'readySecs': ready}
    time.sleep(5); report['close'] = close(process)
    process, page, ready = start(kind, profile)
    try:
        report['startAgain'] = {'pageSecs': page, 'readySecs': ready}
        time.sleep(8); report['memoryNoModel'] = memory(process)
        report['firstAnswer'] = ask(profile, 'What is the capital of Japan? One sentence.')
        report['memoryModelLoaded'] = memory(process)
        simple = [ask(profile, q) for q in ('Why is the sky blue? Two sentences.', 'What does a carburettor do? Two sentences.',
                                            'Give me three tips for a good night of sleep.', 'What is photosynthesis? Two sentences.')]
        report['simple'] = {'firstWordMs': statistics.median(s['firstWordMs'] for s in simple), 'secs': statistics.median(s['secs'] for s in simple),
                            'tokensPerSecond': statistics.median(s['tokensPerSecond'] or 0 for s in simple), 'modelCalls': max(s['modelCalls'] for s in simple)}
        report['localAnswer'] = ask(profile, 'What is 48 * 17?')
        report['tool'] = ask(profile, 'How many integers from 1 to 500 are divisible by 4 or 6?')
        report['code'] = ask(profile, 'Write a Python function that returns the second largest distinct number in a list, or None.')
        report['stop'] = kit.cdp_expr(CANCEL)
        report['searchMs'] = statistics.median(call("window.offlineBridge.searchConversations('project',r)")[0] for _ in range(5))
        report['chatListMs'] = statistics.median(call('window.offlineBridge.getChats(r)')[0] for _ in range(5))
        report['idleCpuPercent'] = idle_cpu(process)
        long_chat = []
        kit.cdp_expr("(()=>{const t=document.querySelector('.temporary-toggle');if(t?.getAttribute('aria-pressed')==='true')t.click();return true})()")
        time.sleep(1)
        kit.cdp_expr("(()=>{document.querySelector('.side-primary .nav-item')?.click();return true})()"); time.sleep(1)
        for n in range(turns):
            long_chat.append(ask(profile, f'Tell me one fact about the number {n + 11} in two sentences.', script='send.js'))
        if long_chat:
            report['longChat'] = {'turns': turns, 'firstWordMsFirst5': statistics.median(t['firstWordMs'] or 0 for t in long_chat[:5]),
                                  'firstWordMsLast5': statistics.median(t['firstWordMs'] or 0 for t in long_chat[-5:]), 'promptTokensEnd': long_chat[-1]['promptTokens']}
        report['memoryAfter'] = memory(process)
        ms, value = call('window.offlineBridge.unloadModels(r)'); time.sleep(4)
        report['unload'] = {'ms': ms, 'ok': '"ok": true' in str(value), **memory(process)}
        report['answerAfterUnload'] = ask(profile, 'What is the capital of Peru? One sentence.')
        text = (profile / 'diagnostics' / 'latest_run' / 'summary.md')
        summary = text.read_text(encoding='utf-8', errors='replace') if text.exists() else ''
        report['diagnostics'] = re.findall(r'(?im)^.*\b(?:freezes?|errors?|spikes?)\b.*\d.*$', summary)[:8]
    finally:
        report['closeEnd'] = close(process)
        kit.REPORTS.mkdir(parents=True, exist_ok=True)
        path = kit.REPORTS / f'system_{label}.json'
        path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
        print(json.dumps(report, ensure_ascii=False, indent=1)); print('saved', path)


if __name__ == '__main__':
    main()
