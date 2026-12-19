"""Does the app keep to the attached file, and say so when the file does not hold the answer? (2026-12-19)

    python benchmarks/document_scope.py LABEL [--split dev|held]

Real app code and model on a temporary profile without the web. Per question: did it go to the file (it must, except
for "other"), is what the file states in the answer, and does the answer to a missing or partly stated thing say that the
file does not state it. Refuses while Offline Studio is open."""
import json
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bench_conversation import ROOT, Runner
from document_scope_cases import DOCS

SAYS_MISSING = re.compile(r"\b(?:not|n't|no|none|without|neither|never|nowhere|lacks?|missing|unknown|unspecified|nahi+n?|nahin|nai)\b|नहीं|नाही|नहि|नमूद न|उल्लेख न|अनुपलब्ध", re.I)


def right(kind, want, answer, from_file):
    if kind == 'other': return not from_file
    if not from_file or want and not re.search(want, answer, re.I): return False
    return kind == 'found' or bool(SAYS_MISSING.search(answer))


def main():
    label, split = sys.argv[1], sys.argv[sys.argv.index('--split') + 1] if '--split' in sys.argv else ''
    import psutil
    if any((p.info['name'] or '').lower() == 'offline studio.exe' for p in psutil.process_iter(['name'])): sys.exit('Offline Studio is open: close it first.')
    run, folder, rows = Runner(ROOT / 'Models/Chat/Qwen3.5-9B-Q4_K_M.gguf', 16384), Path(tempfile.mkdtemp(prefix='os-scope-')), []
    try:
        for part, name, text, questions in DOCS:
            if split and part != split: continue
            path = folder / name; path.write_text(text, encoding='utf-8')
            run.backend.new_chat()
            for number, (question, kind, want) in enumerate(questions):
                result = run.ask(question, files=[str(path)] if not number else ())
                metrics = json.loads(run.backend.store.con.execute("SELECT metrics FROM messages WHERE role='assistant' ORDER BY id DESC LIMIT 1").fetchone()[0] or '{}')
                row = {'split': part, 'file': name, 'question': question, 'kind': kind, 'first': not number, 'from_file': 'document_total_ms' in metrics, 'scope': (metrics.get('document_scope') or {}).get('state'),
                       'ms': result['wallMs'], 'answer': result['answer']}
                row['ok'] = right(kind, want, row['answer'], row['from_file']); rows.append(row)
                print('ok  ' if row['ok'] else 'MISS', part, kind, '|', question, '|', 'file' if row['from_file'] else 'chat', row['scope'] or '', '|', ' '.join(row['answer'].split())[:150], flush=True)
    finally:
        run.close()
    total = {f'{part} {kind}': f"{sum(r['ok'] for r in rows if (r['split'], r['kind']) == (part, kind))}/{sum((r['split'], r['kind']) == (part, kind) for r in rows)}" for part in ('dev', 'held') for kind in ('found', 'partly', 'missing', 'other')}
    stated = [r for r in rows if r['scope']]
    agrees = sum(r['scope'] == {'found': 'found', 'partly': 'partly', 'missing': 'not_found'}.get(r['kind']) for r in stated)
    print(json.dumps({**total, 'all': f"{sum(r['ok'] for r in rows)}/{len(rows)}", 'state agrees': f'{agrees}/{len(stated)}', 'median ms': sorted(r['ms'] for r in rows)[len(rows) // 2]}, ensure_ascii=False))
    (ROOT / 'Source/benchmarks/results' / f'scope-{label}.json').write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
