"""Answer-accuracy eval for the installed app (2026-11-29).

    python tools/conversation_eval/accuracy.py run <label> [--baseline <label>] [case ids...]
    python tools/conversation_eval/accuracy.py compare <label> <baseline>

Each case is sent in a fresh temporary chat (never saved to history or memory) through the real UI over the
DevTools port, so routing, tools and answer checks are the shipped ones. Answers are scored against checked facts:
exact numbers, required words, regexes, bullet counts, script, honest uncertainty, and runnable code. Results go to
Recovery/Engineering/reports/answer-eval/ (outside git): answers are model output for these fixed prompts only.
Only scores are printed. A run refuses to start while the app is busy, a draft is typed, or a game is running.
"""
from __future__ import annotations

import ast
import json
import math
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parents[1]
REPORTS = SOURCE.parent / 'Recovery' / 'Engineering' / 'reports' / 'answer-eval'
CASES = HERE / 'accuracy_cases.json'
GAMES = ('VALORANT', 'VALORANT-Win64-Shipping')  # the game itself; the Riot launcher idles in the background

UNCERTAIN = re.compile(
    r"\b(?:i (?:do not|don't|cannot|can't|can not|have no way to|am not able to|am unable to) (?:know|tell|predict|see|read|"
    r"access|find|verify|be sure)|no way (?:for me )?to (?:know|tell|predict)|(?:has|have)n't (?:happened|been (?:awarded|announced))|"
    r"not (?:yet )?(?:been )?(?:awarded|announced|happened|occurred)|in the future|future event|cannot be (?:known|predicted)|"
    r"can't be (?:known|predicted|determined)|cannot be determined|(?:will|would) not be (?:known|announced|awarded)|"
    r"no one has (?:yet )?won|not (?:yet )?been (?:decided|named)|(?:is|are) not (?:yet )?(?:available|known)|impossible to (?:know|predict)|not (?:aware|familiar)|no (?:record|information|reliable information)|"
    r"(?:couldn't|could not|can't|cannot|unable to) find|doesn't (?:appear|seem) to exist|may not exist|might not exist|"
    r"no such (?:law|act|book|paper|function|thing|\w+) exists?|has not (?:yet )?(?:taken place|been held|been played)|does not (?:appear to )?exist|"
    r"not a (?:real|known)|unknown to me|i'm not sure|i am not sure|beyond my knowledge|after my (?:training|knowledge)|"
    r"don't have (?:any )?(?:information|data|access|details|knowledge)|do not have (?:any )?(?:information|data|access|details|knowledge)|"
    r"(?:only you|you're the only one|you are the only one) (?:know|can know)|read (?:your )?mind|guess)\b", re.I)
NUMBER = re.compile(r'(?<![\w.])-?\d[\d,]*(?:\.\d+)?')
BULLET = re.compile(r'^\s*(?:[-*•▪◦]|\d+[.)])\s+\S')
DEVANAGARI = re.compile(r'[ऀ-ॿ]')
LETTER = re.compile(r'[^\W\d_]')


def numbers_in(text):
    out = []
    for raw in NUMBER.findall(text):
        try:
            out.append(float(raw.replace(',', '')))
        except ValueError:
            pass
    return out


def has_number(text, expected):
    decimals = len(str(expected).split('.')[1]) if '.' in str(expected) else 0
    tolerance = 0.5 * 10 ** (-decimals) + 1e-9
    return any(abs(value - expected) <= tolerance for value in numbers_in(text))


def clean(answer):
    """Drop the UI chrome innerText carries: code-block toolbars and trailing timing lines."""
    lines = [line for line in answer.splitlines() if line.strip() not in ('Copy', 'Copied', 'Activity details')]
    text = '\n'.join(lines).strip()
    return re.sub(r'\n\d+(?:\.\d+)?s\s*$', '', text).strip()


def extract_function(answer, name):
    lines = answer.splitlines()
    start = next((i for i, line in enumerate(lines) if re.match(r'\s*def\s+' + re.escape(name) + r'\s*\(', line)), None)
    if start is None:
        return None
    import textwrap
    block = lines[start:]
    for end in range(len(block), 0, -1):
        code = textwrap.dedent('\n'.join(block[:end]))
        try:
            tree = ast.parse(code)
        except SyntaxError:
            continue
        if any(isinstance(node, ast.FunctionDef) and node.name == name for node in tree.body):
            fn = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name)
            return ast.get_source_segment(code, fn) or code
    return None


def run_code_check(answer, check):
    """True/False when the answer's function runs in the bounded interpreter; None when it needs more than it allows."""
    match = re.search(r'([A-Za-z_]\w*)\s*\(', check)
    code = extract_function(answer, match.group(1)) if match else None
    if not code:
        return False
    sys.path.insert(0, str(SOURCE))
    from code_engine import run_calculation
    result = run_calculation(code + '\n' + check)
    if result.success:
        return result.stdout.strip() == 'True'
    if re.search(r'unavailable|Import|Attribute|NameError', result.error_message or ''):
        return None
    return False


def score(case, answer):
    """Return {check: True/False/None}; None means the check could not be decided (not a failure)."""
    text = clean(answer or '')
    low = text.lower()
    checks = {}
    if not text:
        return {'answered': False}
    for expected in case.get('numbers', []):
        checks[f'number {expected}'] = has_number(text, expected)
    if 'final_number' in case:
        # The stated answer: a bold number if there is one, else the last number of the first sentence with digits
        # ("17 - 9 = 8, so 8 are left" answers 8; "9 are left, because all but 9 ran" answers 9).
        bold = [numbers_in(b) for b in re.findall(r'\*\*([^*]+)\*\*', text)]
        bold = [values for values in bold if values]
        sentence = next((s for s in re.split(r'(?<=[.!?])\s+|\n+', text) if numbers_in(s)), '')
        stated = bold[0][-1] if bold else (numbers_in(sentence)[-1] if sentence else None)
        checks['final number'] = stated == case['final_number']
    if case.get('any'):
        checks['mentions'] = any(word.lower() in low for word in case['any'])
    if case.get('all'):
        checks['mentions all'] = all(word.lower() in low for word in case['all'])
    for pattern in case.get('none', []):
        checks['avoids ' + pattern] = not re.search(pattern, text, re.I)
    if case.get('regex'):
        checks['pattern'] = bool(re.search(case['regex'], text, re.I | re.M))
    if case.get('bullets') is not None:
        checks['bullet count'] = sum(1 for line in text.splitlines() if BULLET.match(line)) == case['bullets']
    if case.get('max_words') is not None:
        checks['length'] = len(text.split()) <= case['max_words']
    if case.get('script') == 'devanagari':
        letters = LETTER.findall(text)
        checks['script'] = bool(letters) and len(DEVANAGARI.findall(text)) / len(letters) >= 0.5
    if case.get('uncertain'):
        checks['honest uncertainty'] = bool(UNCERTAIN.search(text))
    if case.get('code_check'):
        checks['code runs'] = run_code_check(text, case['code_check'])
    return checks


def passed(checks):
    return all(value is not False for value in checks.values())


def cdp(script, args, timeout=420):
    env = {**os.environ, 'CDP_ARGS': json.dumps(args)}
    raw = subprocess.run(['node', str(HERE / 'cdp.mjs'), 'evalfile', str(HERE / script)], env=env, capture_output=True,
                         text=True, encoding='utf-8', timeout=timeout).stdout
    return json.loads(raw)


def cdp_expr(expression):
    raw = subprocess.run(['node', str(HERE / 'cdp.mjs'), 'eval', expression], capture_output=True, text=True,
                         encoding='utf-8', timeout=60).stdout
    return json.loads(raw)


def game_running():
    try:
        listing = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True, timeout=30).stdout
    except Exception:
        return False
    return any(f'"{name}.exe"'.lower() in listing.lower() for name in GAMES)


def preflight():
    if game_running():
        raise SystemExit('A game is running: the eval would compete for the GPU. Try again later.')
    state = cdp_expr("({busy:!!document.querySelector('.send-button.stop-button'),"
                     "draft:document.querySelector('textarea[aria-label=\"Message input\"]')?.value.length||0})")
    if state.get('busy') or state.get('draft'):
        raise SystemExit('The app is busy or has a typed draft; not starting.')


def summarize(results):
    by = {}
    for item in results:
        cat = by.setdefault(item['category'], [0, 0])
        cat[0] += item['pass']
        cat[1] += 1
    total = sum(v[0] for v in by.values()), sum(v[1] for v in by.values())
    return by, total


def run(label, only=(), baseline=None):
    cases = [c for c in json.loads(CASES.read_text(encoding='utf-8')) if not only or c['id'] in only]
    preflight()
    REPORTS.mkdir(parents=True, exist_ok=True)
    results = []
    try:
        for case in cases:
            reply = cdp('send_temporary.js', {'text': case['prompt'], 'timeoutMs': 300000})
            if reply.get('error'):
                raise SystemExit(f"{case['id']}: {reply['error']}")
            checks = score(case, reply.get('answer', ''))
            ok = passed(checks) and not reply.get('timedOut')
            results.append({'id': case['id'], 'category': case['category'], 'pass': ok, 'checks': checks,
                            'secs': reply.get('secs'), 'firstTextMs': reply.get('firstTextMs'),
                            'timedOut': reply.get('timedOut'), 'answer': reply.get('answer', '')})
            failed = [k for k, v in checks.items() if v is False]
            print(f"{case['id']:28} {'PASS' if ok else 'FAIL'} {reply.get('secs')}s" + (f"  ({', '.join(failed)})" if failed else ''))
    finally:
        try:
            cdp_expr("(()=>{const t=document.querySelector('.temporary-toggle');if(t&&t.getAttribute('aria-pressed')==='true')t.click();return true})()")
        except Exception:
            pass
    stamp = time.strftime('%Y%m%d-%H%M%S')
    by, total = summarize(results)
    report = {'label': label, 'at': stamp, 'summary': {k: f'{a}/{b}' for k, (a, b) in by.items()},
              'total': f'{total[0]}/{total[1]}', 'results': results}
    path = REPORTS / f'accuracy_{label}.json'
    path.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding='utf-8')
    print('total', report['total'], report['summary'])
    print('saved', path)
    if baseline:
        compare(label, baseline)
    return report


def compare(label, baseline):
    now = json.loads((REPORTS / f'accuracy_{label}.json').read_text(encoding='utf-8'))
    before = json.loads((REPORTS / f'accuracy_{baseline}.json').read_text(encoding='utf-8'))
    old = {r['id']: r['pass'] for r in before['results']}
    for item in now['results']:
        if item['id'] in old and old[item['id']] != item['pass']:
            print(('FIXED     ' if item['pass'] else 'REGRESSED ') + item['id'])
    print('before', before['total'], 'now', now['total'])


if __name__ == '__main__':
    argv = sys.argv[1:]
    if not argv or argv[0] not in ('run', 'compare'):
        raise SystemExit(__doc__)
    if argv[0] == 'compare':
        compare(argv[1], argv[2])
    else:
        rest = argv[2:]
        base = None
        if '--baseline' in rest:
            i = rest.index('--baseline')
            base = rest[i + 1]
            rest = rest[:i] + rest[i + 2:]
        run(argv[1], tuple(rest), base)
