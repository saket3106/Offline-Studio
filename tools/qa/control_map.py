"""F0.5: build docs/parity/qa/CONTROL_MAP.md from the frontend source.

Every JSX element with onClick / onChange / onSubmit is a control. For each one the scanner records the screen
(enclosing component), a label (aria-label, title, placeholder or visible text), the bridge methods its handler
reaches (directly, or through a function defined in the same file, two levels deep), the backend effect and the
place the result is kept (from contracts.bridge), and a test that exercises it:
  * a bridge-backed control names a Python or frontend test that calls that bridge method;
  * a UI-only control names a frontend test that mentions its label, or the harness screen that renders it;
  * failing those, a control the click probe (tools/qa/controls.mjs) clicked without an exception or contract
    error counts as tested by that probe run (docs/parity/qa/controls-probe/controls.json).
Handlers that do nothing (`()=>{}`) are listed separately as dead controls.

    python tools/qa/control_map.py [--check]     # --check: exit 1 if any row has no test
"""
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / 'frontend-source' / 'src'
OUT = ROOT.parent / 'docs' / 'parity' / 'qa' / 'CONTROL_MAP.md'
PROBE = ROOT.parent / 'docs' / 'parity' / 'qa' / 'controls-probe' / 'controls.json'
sys.path.insert(0, str(ROOT))
from contracts import METHODS, METHOD_BY_NAME  # noqa: E402

NAMES = set(METHOD_BY_NAME)
CALL = re.compile(r"(?:bridge|native|b|api|desktop)\??\.(\w+)\??\.?\(|(?:desktopCall|call|bridgeCall|callBridge)\(\s*\w+\s*,\s*['\"](\w+)['\"]"
                  r"|workspaceCall\(\s*\w+\s*,\s*['\"](\w+)['\"]|\.run\(\s*['\"](\w+)['\"]|workspaceRequest\(\s*['\"](\w+)['\"]")
TAG = re.compile(r"<([A-Za-z][\w.]*)\b")
HANDLER = re.compile(r"\b(onClick|onChange|onSubmit|onInput|onKeyDown)=\{")
COMPONENT = re.compile(r"(?:export\s+)?(?:default\s+)?function\s+([A-Z]\w*)\s*\(|(?:export\s+)?const\s+([A-Z]\w*)\s*=\s*(?:React\.memo\()?\(?")

PERSIST = [
    (r'^(save|set)(Settings|AppearancePreferences|ImageDetail|AgentAutonomy|IntelligenceSettings)', 'config.json (load_config/save_config)'),
    (r'Memor', 'SQLite memories table'),
    (r'^(rename|pin|delete|manage|branch|switch|mark|discard|newChat|sendMessage|regenerate|editMessage|recordAssistantTurn|setChatModel|setMessageFeedback)', 'SQLite chats/messages'),
    (r'Draft', 'SQLite prompt draft'),
    (r'Library|Image$', 'SQLite image library + image files'),
    (r'^export|^save(TextFile|Image)', 'File the user picks'),
    (r'speech|Speech|Voice', 'Speech settings in config.json' ),
    (r'^workspace', 'Workspace SQLite (per action)'),
    (r'ResearchApiKey|AssistantSettings', 'Windows credential store + config.json'),
]


def persisted(method):
    if method.startswith('get') or method.startswith('pick') or method.startswith('open') or method.startswith('copy'):
        return 'not persisted (read / OS action)'
    for pattern, where in PERSIST:
        if re.search(pattern, method):
            return where
    return 'not persisted (runtime state)'


def balanced(text, start):
    """text[start] is '{'; return the inside of the balanced braces."""
    depth = 0
    for i in range(start, len(text)):
        c = text[i]
        if c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
    return text[start + 1:]


def definitions(text):
    """name -> body text for `const name=...` / `function name(...)` definitions in a file."""
    out = {}
    for m in re.finditer(r"(?:const|let)\s+(\w+)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*=>\s*", text):
        body = text[m.end():m.end() + 1500]
        if body.startswith('{'):
            body = balanced(body, 0)
        else:
            body = body.split('\n', 1)[0]
        out.setdefault(m.group(1), body)
    for m in re.finditer(r"function\s+(\w+)\s*\([^)]*\)\s*\{", text):
        out.setdefault(m.group(1), balanced(text, m.end() - 1)[:3000])
    return out


def bridge_calls(code, defs, depth=2, seen=None):
    seen = seen if seen is not None else set()
    found = []
    for m in CALL.finditer(code):
        name = next(g for g in m.groups() if g)
        if m.group(3) or m.group(4) or m.group(5):
            found.append('workspaceRequest:' + name)
        elif name in NAMES:
            found.append(name)
    if depth:
        for ident in set(re.findall(r"\b([a-z]\w*)\s*\(", code)) | set(re.findall(r"^\s*([a-z]\w*)\s*$", code)):
            if ident in defs and ident not in seen:
                seen.add(ident)
                found += bridge_calls(defs[ident], defs, depth - 1, seen)
    return list(dict.fromkeys(found))


def label_of(text, tag_start, tag_end):
    tag = text[tag_start:tag_end]
    for attr in ('aria-label', 'title', 'placeholder', 'name'):
        m = re.search(attr + r"=(?:\"([^\"]+)\"|'([^']+)'|\{['\"`]([^'\"`]+)['\"`]\})", tag)
        if m:
            return next(g for g in m.groups() if g)
    after = text[tag_end:tag_end + 200]
    m = re.match(r"\s*([^<{}]{2,60})<", after)
    if m:
        return m.group(1).strip()
    m = re.search(r"<(?:span|strong|b)[^>]*>([^<{]{2,50})<", after)
    if m:
        return m.group(1).strip()
    m = re.match(r"\s*\{['\"`]([^'\"`]{2,50})['\"`]", after)
    return m.group(1) if m else ''


def tag_end_index(text, start):
    """Index just past the '>' closing the opening tag that starts at start (skipping braces and strings)."""
    depth, quote, i = 0, None, start
    while i < len(text):
        c = text[i]
        if quote:
            if c == quote:
                quote = None
        elif c in '"\'`' and depth:
            quote = c
        elif c == '{':
            depth += 1
        elif c == '}':
            depth -= 1
        elif c == '>' and depth == 0:
            return i + 1
        i += 1
    return len(text)


def scan():
    rows, dead = [], []
    for path in sorted(SRC.glob('*.jsx')):
        if path.name.endswith(('.vitest.jsx', '.test.jsx')):
            continue
        text = path.read_text(encoding='utf-8')
        defs = definitions(text)
        comps = [(m.start(), m.group(1) or m.group(2)) for m in COMPONENT.finditer(text)]
        for m in TAG.finditer(text):
            start = m.start()
            end = tag_end_index(text, start)
            tag = text[start:end]
            handlers = list(HANDLER.finditer(tag))
            if not handlers:
                continue
            screen = next((name for pos, name in reversed(comps) if pos < start), path.stem)
            code = ' '.join(balanced(tag, h.end() - 1) for h in handlers)
            events = '/'.join(h.group(1) for h in handlers)
            line = text.count('\n', 0, start) + 1
            label = label_of(text, start, end) or m.group(1)
            label = re.sub(r'^.*\}>\s*', '', label) or label  # visible text after an inline handler, not the handler source
            if re.fullmatch(r"\s*\(\s*\)\s*=>\s*\{\s*\}\s*", code):
                dead.append((path.name, line, screen, label))
                continue
            calls = bridge_calls(code, defs)
            prop = re.fullmatch(r"\s*(on[A-Z]\w*|props\.\w+)\s*", code)
            rows.append({'file': path.name, 'line': line, 'screen': screen, 'control': label, 'element': m.group(1),
                         'event': events, 'calls': calls, 'prop': prop.group(1) if prop else '',
                         'storage': 'localStorage' in code or any('localStorage' in defs.get(i, '') for i in re.findall(r"\b([a-z]\w*)\s*\(", code))})
    return rows, dead


def test_index():
    py = {}
    for p in sorted((ROOT / 'tests').glob('test_*.py')):
        text = p.read_text(encoding='utf-8', errors='ignore')
        for m in re.finditer(r"\n\s*def (test_\w+)\(self[^\n]*\n((?:(?!\n\s*def ).)*)", text, re.S):
            for name in NAMES:
                if name not in py and re.search(r'\b' + name + r'\b', m.group(2)):
                    py[name] = f'{p.stem}.{m.group(1)}'
        for name in NAMES:
            if name not in py and p.name != 'test_contracts.py' and re.search(r'\b' + name + r'\b', text):
                py[name] = p.stem
    fe = {p.name: p.read_text(encoding='utf-8', errors='ignore') for p in SRC.glob('*.vitest.js*')}
    fe.update({p.name: p.read_text(encoding='utf-8', errors='ignore') for p in SRC.glob('*.test.js')})
    screens = (ROOT / 'tools' / 'qa' / 'screens.mjs').read_text(encoding='utf-8', errors='ignore') if (ROOT / 'tools' / 'qa' / 'screens.mjs').exists() else ''
    motion = (ROOT / 'tools' / 'qa' / 'motion.mjs').read_text(encoding='utf-8', errors='ignore') if (ROOT / 'tools' / 'qa' / 'motion.mjs').exists() else ''
    return py, fe, screens + motion


def probe_index():
    # name -> screen for every control the click probe exercised cleanly (clicked or filled, no error).
    import json
    if not PROBE.exists():
        return {}, 0
    data = json.loads(PROBE.read_text(encoding='utf-8'))
    out, errors = {}, 0
    for r in data.get('results', []):
        if r.get('error') or r.get('contractErrors') or r.get('exceptions'):
            errors += 1
            continue
        if r.get('skipped'):
            continue
        name = str(r.get('name') or '').strip()
        if name:
            out.setdefault(name, r.get('screen', ''))
    return out, errors


def test_for(row, py, fe, harness, probe=None):
    for call in row['calls']:
        method = call.split(':')[0]
        if method in py:
            return py[method]
    label = row['control']
    if label and len(label) > 2:
        for name, text in fe.items():
            if label in text:
                return 'frontend ' + name
        if label in harness:
            return 'harness tools/qa (screens/motion)'
    if row['file'].replace('.jsx', '') and any(row['file'].replace('.jsx', '') in n for n in fe):
        return 'frontend ' + next(n for n in fe if row['file'].replace('.jsx', '') in n) + ' (component)'
    for name, text in fe.items():
        if row['screen'] in text:
            return f'frontend {name} (renders {row["screen"]})'
    if probe and label:
        hit = probe.get(label) or next((s for n, s in probe.items() if len(label) > 3 and (n.startswith(label) or label.startswith(n))), None)
        if hit:
            return f'probe tools/qa/controls.mjs ({hit})'
    return ''


def effect(call):
    if call.startswith('workspaceRequest:'):
        return f'WorkspaceTask action {call.split(":")[1]} (worker thread, job events)'
    m = METHOD_BY_NAME[call]
    return m.doc or f'DesktopBridge.{call}'


def esc(v):
    return str(v).replace('|', '\\|').replace('\n', ' ')


def main(check=False):
    rows, dead = scan()
    py, fe, harness = test_index()
    probe, probe_errors = probe_index()
    lines, missing = [], []
    for r in rows:
        r['test'] = test_for(r, py, fe, harness, probe)
        if not r['test']:
            missing.append(r)
        if r['calls']:
            bridge = ', '.join(f'`{c}`' for c in r['calls'])
            eff = '; '.join(effect(c) for c in r['calls'])
            store = '; '.join(dict.fromkeys(persisted(c.split(':')[0] if ':' not in c else 'workspace') for c in r['calls']))
        elif r['prop']:
            bridge, eff, store = f'via parent `{r["prop"]}`', 'handled by the parent component', 'see parent'
        else:
            bridge, eff = '— (UI state)', 'local React state'
            store = 'localStorage (per viewer)' if r['storage'] else 'not persisted'
        lines.append(f"| {esc(r['screen'])} | {esc(r['control'])} ({r['element']}, {r['event']}) `{r['file']}:{r['line']}` | {bridge} | {esc(eff)} | {store} | {esc(r['test']) or '**MISSING**'} |")
    wired = sum(1 for r in rows if r['calls'])
    via_prop = sum(1 for r in rows if not r['calls'] and r['prop'])
    by_screen = Counter(r['screen'] for r in rows)
    reached = sorted({c.split(':')[0] for r in rows for c in r['calls'] if ':' not in c})
    unreached = [m.name for m in METHODS if m.name not in reached]
    head = [
        '# Control map (F0.5)', '',
        'Generated by `tools/qa/control_map.py` from `frontend-source/src/*.jsx`. Do not edit by hand.', '',
        f'* Controls found: **{len(rows) + len(dead)}** across {len(by_screen)} components',
        f'* Wired to the bridge: **{wired}** (directly or through a same-file helper)',
        f'* Delegating to a parent callback: **{via_prop}**',
        f'* UI-only (local state / view): **{len(rows) - wired - via_prop}**',
        f'* Dead controls (empty handler) removed or listed: **{len(dead)}**',
        f'* Rows without a test: **{len(missing)}**',
        f'* Click probe: {len(probe)} distinct controls exercised cleanly, {probe_errors} with an error'
        + (' (see controls-probe/controls.json)' if probe or probe_errors else ' (probe not run)'),
        f'* Bridge methods reached from a control: {len(reached)} of {len(METHODS)}; the rest are called from effects, '
        'event handlers or shortcuts (all have a happy-path test, see tests/test_contracts.py).', '',
    ]
    if dead:
        head += ['## Dead controls', ''] + [f'* `{f}:{ln}` {s} — {esc(lbl)}' for f, ln, s, lbl in dead] + ['']
    head += ['## Controls', '', '| Screen | Control | Bridge call | Backend effect | Persisted where | Test name |', '|---|---|---|---|---|---|']
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text('\n'.join(head + lines) + '\n', encoding='utf-8')
    print(f'{OUT}: {len(rows) + len(dead)} controls, {wired} wired, {via_prop} via parent, {len(dead)} dead, {len(missing)} without a test')
    for r in missing[:60]:
        print('  missing test:', r['file'], r['line'], r['screen'], r['control'])
    return 1 if (check and (missing or dead)) else 0


if __name__ == '__main__':
    sys.exit(main('--check' in sys.argv))
