"""One command for answer quality and speed: right answers per category, first word, memory, and a comparison.

    python benchmarks/quality.py run <label> [--split dev|holdout|varied|all] [--runs 3] [--only easy,tools] [--context 16384]
    python benchmarks/quality.py compare <label> <baseline label>

Questions: quality_cases.py (188 short chats; tune on `dev`, score `holdout` once). They go through app.App without a
window, on a temporary profile and the installed engine (bench_conversation.Runner), so routing, documents, tools and
answer checks are the real ones. It refuses while Offline Studio is open. Grading uses patterns and executed code, never
a language model. A stopped run continues where it was. Results: benchmarks/results/quality-<label>.json (not in git).
"""
import argparse
import json
import math
import re
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / 'tools' / 'conversation_eval')]
from bench_conversation import ROOT, Runner, percentile  # noqa: E402
from quality_cases import CASES, build_files  # noqa: E402
import varied_cases  # noqa: E402  (adds the split 'varied')

RESULTS = HERE / 'results'
DIGITS = str.maketrans('०१२३४५६७८९', '0123456789')
BLOCK = re.compile(r'```[\w+-]*\n(.*?)```', re.S)


def plain_text(answer):
    """Markdown and LaTeX marks off, so that a pattern sees what a person reads."""
    text = str(answer or '').translate(DIGITS).replace('**', '').replace('−', '-').replace('\\,', '').replace('{,}', ',')
    return re.sub(r'\\(?:text|mathrm|boxed)\{([^{}]*)\}', r'\1', text)


def grade(case, answers):
    """(right, reason) for the answers to all turns of one case."""
    for number, ((_, must, never), answer) in enumerate(zip(case['turns'], answers), 1):
        if must is None: continue
        text = plain_text(answer)
        if not text.strip(): return False, f'turn {number}: empty'
        for pattern in must:
            if not re.search(pattern, text, re.I | re.M): return False, f'turn {number}: missing {pattern[:60]}'
        for pattern in never:
            if re.search(pattern, text, re.I | re.M): return False, f'turn {number}: has {pattern[:60]}'
    if case['function']:
        from hard_bench import run_code
        good, why = run_code(BLOCK.findall(answers[-1]), case['function'], case['tests'])
        return good == len(case['tests']), why
    return True, ''


class Memory(threading.Thread):
    """Peak memory of the graphics card and of this program with its engine, every two seconds."""
    def __init__(self):
        super().__init__(daemon=True); self.stop = threading.Event(); self.vram = self.ram = 0

    def run(self):
        import psutil
        me = psutil.Process()
        while not self.stop.wait(2):
            try:
                self.ram = max(self.ram, sum(p.memory_info().rss for p in [me, *me.children(recursive=True)]) // 2 ** 20)
                out = subprocess.run(['nvidia-smi', '--query-gpu=memory.used', '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5, creationflags=0x08000000).stdout
                self.vram = max(self.vram, int(out.split()[0]))
            except (OSError, ValueError, IndexError, psutil.Error, subprocess.SubprocessError): pass


def totals(rows):
    part = lambda rs: {'right': sum(r['ok'] for r in rs), 'of': len(rs), 'seconds': round((percentile([t['wallMs'] for r in rs for t in r['turns']], .5) or 0) / 1000, 1)}
    cats = sorted({r['category'] for r in rows})
    later = [t for r in rows for t in r['turns'][1:] if t.get('read') is not None]
    read, reused = sum(t['read'] or 0 for t in later), sum(t['reused'] or 0 for t in later)
    plain = [r for r in rows if r.get('plain')]
    walls = [t['wallMs'] for r in rows for t in r['turns']]
    return {'all': part(rows), 'byCategory': {c: part([r for r in rows if r['category'] == c]) for c in cats}, 'firstWordMs': percentile([t.get('firstMs') for r in rows for t in r['turns']], .5),
            'followUpFirstWordMs': percentile([t.get('firstMs') for t in later], .5), 'followUpReused': round(reused / max(1, read + reused), 2),
            'p90Seconds': round((percentile(walls, .9) or 0) / 1000, 1), 'totalMinutes': round(sum(walls) / 60000, 1),
            'headingsInEverydayAnswers': f"{sum(bool(re.search(r'(?m)^#{1,4} ', r['turns'][-1]['answer'])) for r in plain)}/{len(plain)}"}


def show(summary):
    for name, row in {**summary['byCategory'], 'ALL': summary['all']}.items(): print(f"  {name:28} {row['right']:3}/{row['of']:<3} median {row['seconds']:5.1f} s")
    print(' ', {k: v for k, v in summary.items() if k not in ('byCategory', 'all')})


def run(args):
    import psutil
    if any((p.info['name'] or '').lower() == 'offline studio.exe' for p in psutil.process_iter(['name'])): sys.exit('Offline Studio is open: close it first.')
    RESULTS.mkdir(exist_ok=True)
    path = RESULTS / f'quality-{args.label}.json'
    data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'label': args.label, 'context': args.context, 'model': Path(args.model).name, 'rows': []}
    done = {(r['id'], r['run']) for r in data['rows']}
    only = [x for x in args.only.split(',') if x]
    chosen = [c for c in CASES if args.split == c['split'] or args.split == 'all' and c['split'] != 'varied' and (not only or any(c['category'].startswith(o) or c['id'] == o for o in only))]
    runner = Runner(Path(args.model), args.context)
    folder = Path(tempfile.mkdtemp(prefix='os-quality-')); files = {**build_files(folder), **varied_cases.build_files(folder)}
    store = runner.backend.store
    watch = Memory(); watch.start()
    try:
        runner.ask('Hi')
        for repeat in range(1, args.runs + 1):
            for case in chosen:
                if (case['id'], repeat) in done: continue
                for row in store.all_memories(): store.delete_memory(row[0])
                for text in case['saved']: store.add_memory(text, 'instruction', None)
                runner.backend.new_chat()
                turns = []
                for number, (text, _, _) in enumerate(case['turns']):
                    r = runner.ask(text, files=[str(files[f]) for f in case['files']] if number == 0 else [])
                    call = r['calls'][0] if r['calls'] else {}
                    turns.append({'wallMs': r['wallMs'], 'firstMs': call.get('firstTokenMs'), 'read': call.get('promptEvaluated'), 'reused': call.get('cacheReused'), 'calls': len(r['calls']),
                                  'tokens': sum(c.get('decodeTokens') or 0 for c in r['calls']), 'answer': r['answer']})
                ok, why = grade(case, [t['answer'] for t in turns])
                data['rows'].append({'id': case['id'], 'run': repeat, 'split': case['split'], 'category': case['category'], 'plain': case['plain'], 'ok': ok, 'why': why, 'turns': turns})
                data.update(summary=totals(data['rows']), peakVramMB=max(watch.vram, data.get('peakVramMB', 0)), peakRamMB=max(watch.ram, data.get('peakRamMB', 0)))
                path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
                print(f"{case['id']:18} {'ok  ' if ok else 'FAIL'} {sum(t['wallMs'] for t in turns) / 1000:6.1f} s  {why if case['split'] == 'dev' else ''}", flush=True)
    finally:
        watch.stop.set(); runner.close()
    show(data['summary']); print('  peak graphics memory', data.get('peakVramMB'), 'MB, program and engine', data.get('peakRamMB'), 'MB')


def regrade(label):
    """Grade saved answers again after a pattern was corrected."""
    path = RESULTS / f'quality-{label}.json'; data = json.loads(path.read_text(encoding='utf-8')); cases = {c['id']: c for c in CASES}
    for r in data['rows']:
        ok, why = grade(cases[r['id']], [t['answer'] for t in r['turns']])
        if ok != r['ok']: print('changed', r['id'], r['ok'], '->', ok, why if r['split'] == 'dev' else '')
        r['ok'], r['why'] = ok, why
    data['summary'] = totals(data['rows']); path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8'); show(data['summary'])


def compare(label, baseline):
    now, old = (json.loads((RESULTS / f'quality-{x}.json').read_text(encoding='utf-8'))['rows'] for x in (label, baseline))
    share = lambda rows: {i: sum(r['ok'] for r in rows if r['id'] == i) / sum(r['id'] == i for r in rows) for i in {r['id'] for r in rows}}
    a, b = share(now), share(old)
    both = set(a) & set(b)
    now, old = [r for r in now if r['id'] in both], [r for r in old if r['id'] in both]
    for split in ('dev', 'holdout', 'varied'):
        x, y = [r for r in now if r['split'] == split], [r for r in old if r['split'] == split]
        if x: print(f'== {split}: before'); show(totals(y)); print(f'== {split}: now'); show(totals(x))
    better, worse = sorted(i for i in both if a[i] > b[i]), sorted(i for i in both if a[i] < b[i])
    names = lambda ids: [i for i in ids if not i.endswith('-h')] + [f"+{sum(i.endswith('-h') for i in ids)} held-out"]
    print('better', len(better), names(better)); print('worse ', len(worse), names(worse))
    n, k = len(better) + len(worse), min(len(better), len(worse))
    if n: print(f'chance of a split at least this uneven without a real change: {min(1, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n):.2f}')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('action', choices=['run', 'compare', 'regrade']); ap.add_argument('label'); ap.add_argument('baseline', nargs='?')
    ap.add_argument('--split', default='all', choices=['dev', 'holdout', 'varied', 'all']); ap.add_argument('--runs', type=int, default=1); ap.add_argument('--only', default='')
    ap.add_argument('--model', default=str(ROOT / 'Models' / 'Chat' / 'Qwen3.5-9B-Q4_K_M.gguf')); ap.add_argument('--context', type=int, default=16384)
    chosen = ap.parse_args()
    if chosen.action == 'run': run(chosen)
    elif chosen.action == 'regrade': regrade(chosen.label)
    elif chosen.baseline: compare(chosen.label, chosen.baseline)
    else: ap.error('compare needs a baseline label')
