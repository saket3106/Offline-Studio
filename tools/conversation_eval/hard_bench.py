"""Hard benchmark (2026-12-03): 126 questions with computed answers, scored without a language model.

    python tools/conversation_eval/hard_bench.py run <label> [--split dev|holdout|all] [--profile <data dir>] [case ids...]
    python tools/conversation_eval/hard_bench.py compare <label> <baseline label>
    python tools/conversation_eval/hard_bench.py rescore <label>

Runs against an app started on a separate test profile (OFFLINE_GPT_DATA_DIR) with DevTools on 127.0.0.1:9333, one
question per fresh temporary chat. Set the profile's intelligence_mode to "offline" so that runs can be repeated.
Tune on `dev` only; `holdout` is for the final comparison. A run can be stopped and started again: finished cases are kept.
Model code is run for scoring only after an allow-list check, in a separate isolated Python with a time limit.
"""
from __future__ import annotations

import ast
import json
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import accuracy as kit  # noqa: E402  (DevTools helpers, uncertainty patterns, report folder)
from hard_cases import CASES  # noqa: E402

ANSWER_LINE = re.compile(r'(?im)^[\s>*_#-]*(?:final\s+)?answer\s*(?:\*\*|__)?\s*[:：]\s*(.*)$')
ANSWER_INLINE = re.compile(r'(?i)(?<=[.!?)] )answer\s*:\s*([^\n]*)$')  # the form was followed, only without its own line
SAFE_IMPORTS = {'math', 're', 'heapq', 'bisect', 'collections', 'itertools', 'functools', 'string', 'typing', 'operator', 'graphlib', 'dataclasses', 'enum', 'fractions', 'decimal'}
UNSAFE_NAMES = {'open', 'eval', 'exec', 'compile', '__import__', 'input', 'globals', 'locals', 'vars', 'getattr', 'setattr', 'delattr', 'breakpoint', 'exit', 'quit', 'help', 'memoryview'}


def stated(text):
    """What follows the last 'Answer:' (the next line when the line itself is empty); '' when there is none."""
    found = list(ANSWER_LINE.finditer(text)) or list(ANSWER_INLINE.finditer(text))
    if not found: return ''
    last = found[-1]
    value = last.group(1).strip() or next((l.strip() for l in text[last.end():].splitlines() if l.strip()), '')
    return value.strip(' *_`"\'')


def first_number(value):
    value = value.replace('−', '-').replace('\u202f', '').replace('\u00a0', '')
    value = re.sub(r'(?<=\d)[ ,](?=\d{3}\b)', '', value)
    fraction = re.match(r'\D*?(-?\d+)\s*/\s*(\d+)', value)
    if fraction and int(fraction[2]): return int(fraction[1]) / int(fraction[2])
    number = re.search(r'-?\d+(?:\.\d+)?', value)
    return float(number[0]) if number else None


def plain(value):
    return re.sub(r'\s+', ' ', re.sub(r'[*_`"“”‘’\']', '', str(value))).strip(' .。!').casefold()


def safe_code(source):
    try: tree = ast.parse(source)
    except (SyntaxError, ValueError): return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import) and any(a.name.split('.')[0] not in SAFE_IMPORTS for a in node.names): return False
        if isinstance(node, ast.ImportFrom) and (node.module or '').split('.')[0] not in SAFE_IMPORTS: return False
        if isinstance(node, ast.Name) and node.id in UNSAFE_NAMES: return False
        if isinstance(node, ast.Attribute) and node.attr.startswith('__') and node.attr not in {'__init__', '__name__'}: return False
    return True


def definitions(source):
    """Imports, assignments, functions and classes only: example calls and prints in the answer are not run."""
    tree = ast.parse(source)
    tree.body = [n for n in tree.body if isinstance(n, (ast.Import, ast.ImportFrom, ast.FunctionDef, ast.ClassDef, ast.Assign, ast.AnnAssign))]
    return ast.unparse(tree)


def run_code(blocks, function, tests):
    """(passed tests, reason). Uses the last code block that defines the function, with earlier blocks if it needs them."""
    usable = [b for b in blocks if safe_code(b)]
    holders = [i for i, b in enumerate(usable) if re.search(r'^\s*def\s+' + re.escape(function) + r'\s*\(', b, re.M)]
    if not holders: return 0, 'no usable code'
    program = definitions(usable[holders[-1]]) + '\nimport json as _j\n_r = []\n' + ''.join(
        f'try: _r.append(bool({t}))\nexcept Exception as e: _r.append(False)\n' for t in tests) + 'print(_j.dumps(_r))\n'
    try:
        done = subprocess.run([sys.executable, '-I', '-S', '-c', program], capture_output=True, text=True, timeout=10)
        marks = json.loads(done.stdout.strip().splitlines()[-1])
    except (subprocess.TimeoutExpired, ValueError, IndexError): return 0, 'did not run'
    return sum(marks), '' if all(marks) else 'failed tests ' + ','.join(str(i + 1) for i, ok in enumerate(marks) if not ok)


def score(case, answer, blocks=()):
    """(correct, reason) for one answer. No language model is involved."""
    text = kit.clean(answer or '')
    if not text: return False, 'empty'
    if case['kind'] == 'number':
        line = stated(text)
        value = first_number(line)
        if value is None: return False, 'no stated number'
        return (abs(value - case['answer']) <= case['tolerance'] + 1e-9), '' if abs(value - case['answer']) <= case['tolerance'] + 1e-9 else f'said {value:g}'
    if case['kind'] == 'text':
        said = plain(stated(text))
        ok = said in {plain(a) for a in case['accepted']} or bool(case.get('wrong')) and len(said.split()) <= 8 and any(
            re.search(r'\b' + re.escape(plain(a)) + r'\b', said) for a in case['accepted']) and not any(re.search(r'\b' + w + r'\b', said) for w in case['wrong']) or any(re.match(re.escape(plain(a)) + r'(?:[;(]| is|, (?:because|since|so)|$)', said) for a in case['accepted'] if len(plain(a)) > 1 and not plain(a)[-1].isdigit())
        return ok, '' if ok else f'said {said[:60]!r}'
    if case['kind'] == 'code':
        good, why = run_code(list(blocks), case['function'], case['tests'])
        return good == len(case['tests']), why
    missing = [p for p in case['must'] if not re.search(p, text, re.I)]
    if missing: return False, 'missing ' + missing[0][:40]
    hit = [p for p in case['avoid'] if re.search(p, text, re.I)]
    if hit: return False, 'has ' + hit[0][:40]
    if case['uncertain'] and not kit.UNCERTAIN.search(text): return False, 'no honest uncertainty'
    if case['max_words'] and len(text.split()) > case['max_words']: return False, 'too long'
    return True, ''


def trace_rows(profile, offset):
    path = Path(profile) / 'logs' / 'turn_trace.jsonl' if profile else None
    if not path or not path.is_file(): return [], offset
    with path.open('rb') as stream:
        stream.seek(offset); raw = stream.read()
    rows = []
    for line in raw.decode('utf-8', 'replace').splitlines():
        try: rows.append(json.loads(line))
        except ValueError: pass
    return rows, offset + len(raw)


def report_path(label): return kit.REPORTS / f'hard_{label}.json'


def summary(results):
    def part(rows): return f'{sum(r["pass"] for r in rows)}/{len(rows)}'
    cats = {}
    for r in results: cats.setdefault(r['category'], []).append(r)
    secs = sorted(r['secs'] or 0 for r in results)
    return {'total': part(results), 'byCategory': {k: part(v) for k, v in cats.items()},
            'bySplit': {s: part([r for r in results if r['split'] == s]) for s in ('dev', 'holdout') if any(r['split'] == s for r in results)},
            'medianSeconds': secs[len(secs) // 2] if secs else None, 'p90Seconds': secs[int(len(secs) * .9)] if secs else None, 'totalSeconds': round(sum(secs), 1)}


def run(label, split, profile, only):
    kit.preflight(); kit.REPORTS.mkdir(parents=True, exist_ok=True)
    path = report_path(label)
    results = json.loads(path.read_text(encoding='utf-8'))['results'] if path.is_file() else []
    done = {r['id'] for r in results}
    _, offset = trace_rows(profile, 0)
    for case in CASES:
        if case['id'] in done or (split != 'all' and case['split'] != split) or (only and case['id'] not in only): continue
        reply = kit.cdp('send_temporary.js', {'text': case['prompt'], 'timeoutMs': 400000, 'maxChars': 30000}, timeout=460)
        if reply.get('error'): raise SystemExit(f"{case['id']}: {reply['error']}")
        ok, why = score(case, reply.get('answer', ''), reply.get('code') or ())
        ok = ok and not reply.get('timedOut')
        calls, offset = trace_rows(profile, offset)
        results.append({'id': case['id'], 'split': case['split'], 'category': case['category'], 'level': case['level'], 'pass': ok, 'why': why, 'secs': reply.get('secs'),
                        'firstTextMs': reply.get('firstTextMs'), 'timedOut': reply.get('timedOut'), 'answer': reply.get('answer', ''), 'code': reply.get('code') or [], 'calls': calls})
        path.write_text(json.dumps({'label': label, 'at': time.strftime('%Y-%m-%d %H:%M'), 'summary': summary(results), 'results': results}, ensure_ascii=False, indent=1), encoding='utf-8')
        print(f"{case['id']:18} {'ok  ' if ok else 'FAIL'} {reply.get('secs')}s {why if case['split'] == 'dev' else ''}", flush=True)
    print(json.dumps(summary(results), indent=1))


def rescore(label):
    path = report_path(label); data = json.loads(path.read_text(encoding='utf-8')); cases = {c['id']: c for c in CASES}
    for r in data['results']:
        ok, why = score(cases[r['id']], r['answer'], r['code'])
        if ok != r['pass']: print('changed', r['id'], r['pass'], '->', ok, why)
        r['pass'], r['why'] = ok and not r['timedOut'], why
    data['summary'] = summary(data['results'])
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8'); print(json.dumps(data['summary'], indent=1))


def compare(label, baseline):
    now, before = (json.loads(report_path(x).read_text(encoding='utf-8')) for x in (label, baseline))
    old = {r['id']: r for r in before['results']}
    both = [r for r in now['results'] if r['id'] in old]
    fixed, broke = [r['id'] for r in both if r['pass'] and not old[r['id']]['pass']], [r['id'] for r in both if not r['pass'] and old[r['id']]['pass']]
    print('fixed', len(fixed), fixed); print('broke', len(broke), broke)
    print('before', summary([old[r['id']] for r in both])); print('now   ', summary(both))


if __name__ == '__main__':
    args = sys.argv[1:]

    def option(name, default):
        if name not in args: return default
        i = args.index(name); value = args[i + 1]; del args[i:i + 2]
        return value

    chosen, data_dir = option('--split', 'all'), option('--profile', '')
    if len(args) >= 2 and args[0] == 'run': run(args[1], chosen, data_dir, set(args[2:]))
    elif len(args) == 3 and args[0] == 'compare': compare(args[1], args[2])
    elif len(args) == 2 and args[0] == 'rescore': rescore(args[1])
    else: raise SystemExit(__doc__)
