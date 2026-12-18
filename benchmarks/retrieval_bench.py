"""Do the passages chosen from read pages contain the answer? Measured without a language model.

    python benchmarks/retrieval_bench.py collect NAME SET [SET ...]   search and read live, keep the pages (sets of web_bench.py)
    python benchmarks/retrieval_bench.py score NAME [METHOD ...]      compare passage choices on the kept pages

The reference facts judge a passage, no model does: its grade is the share of the question's facts it holds. Per read page:
NDCG@10 over the grades, MRR of the first passage with the page's best grade, P@3 (passages with any fact among the first 3),
R@3 (share of the page's facts held by the first 3). `evidence` is what counts in the end: the share of the facts that stand
in the text chosen from all pages, at the length the app allows. Facts no read page holds are `absent` (a search problem).
Pages are kept in benchmarks/results/pages-NAME.json (not in git)."""
import json
import math
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent / 'tools' / 'conversation_eval')]
RESULTS = HERE / 'results'
MODELS = HERE.parents[1] / 'Models'


def questions(names):
    import web_bench as w
    sets = {'first': w.FIRST, 'new': w.NEW, 'docs': w.DOCS, **w.SETS}
    return [case for name in names for case in sets[name]]


def collect(name, sets):
    import intelligence_engine as engine
    from research_network import NetworkGrant, PageCache
    from workspace_services import LocalWorkspace, migrate_database
    path = RESULTS / f'pages-{name}.json'
    data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}

    class Keep(PageCache):
        def __init__(self): super().__init__(400); self.seen = {}
        def put(self, url, page): self.seen[url] = page; super().put(url, page)

    import sqlite3
    folder = Path(tempfile.mkdtemp(prefix='os-retrieval-'))
    con = sqlite3.connect(folder / 'offline_gpt.sqlite3', check_same_thread=False)
    migrate_database(con, folder)
    workspace = LocalWorkspace(con, threading.RLock(), folder)
    config = {'intelligence_mode': 'hybrid', 'research_provider': 'web', 'research_permission': 'always', 'evidence_context': 16384}
    for case in questions(sets):
        if case[0] in data or not case[3] or 'no answer' in case[1] or case[1] in ('no evidence', 'no search needed'): continue
        keep, began = Keep(), time.time()
        try:
            packet = engine.IntelligenceEngine(workspace, config, page_cache=keep).prepare(case[2], grant=NetworkGrant.issue(case[0], case[2]), force_web=True)
            packet = {k: packet.get(k) for k in ('counts', 'timings', 'discovery', 'errors')}
        except Exception as exc: packet = {'error': str(exc)[:300]}
        pages = [{'url': url, 'title': page.get('title', ''), 'text': page['text'], 'published': page.get('published', '')} for url, page in keep.seen.items()]
        data[case[0]] = {'question': case[2], 'facts': case[3], 'kind': case[1], 'pages': pages, 'run': packet}
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
        print(f"{case[0]:14} {len(pages):2} pages {time.time() - began:5.1f} s {str(packet.get('error') or '')[:90]}", flush=True)
        time.sleep(2)  # the search services are public ones



def score(name, methods, scale=1.5):
    from knowledge_engine import LocalEmbedding
    from passage_ranker import PassageRanker, word_order
    folder = MODELS / 'Embedding' / 'all-MiniLM-L6-v2'
    from intelligence_engine import _LOOSE_WORDS, fitting_passages, page_blocks, tokens
    data = json.loads((RESULTS / f'pages-{name}.json').read_text(encoding='utf-8')); out = {}
    for method in methods:
        rows, lost, seconds, absent, began = [], [], 0.0, 0, 0.0
        for ident, case in data.items():
            ranker = PassageRanker(None if method == 'words' else LocalEmbedding(folder / 'onnx' / 'model_quint8_avx2.onnx', folder / 'vocab.txt'))
            facts = [re.compile(fact, re.I) for fact in case['facts']]; whole = '\n'.join(page['text'] for page in case['pages'])
            there = [fact for fact in facts if fact.search(whole)]; absent += len(facts) - len(there); shown = []
            if not there: continue
            for page in case['pages']:
                blocks = page_blocks(page['text'])
                if not blocks: continue
                words = set(tokens(case['question'])) - _LOOSE_WORDS; began = time.perf_counter()
                order = ranker.order([case['question']], blocks, words) or word_order(blocks, words)[0]; seconds += time.perf_counter() - began
                shown += fitting_passages(blocks, words, int(2400 * scale), int(6 * scale), order=order)
                grades = [sum(1 for fact in there if fact.search(blocks[i])) / len(there) for i in order]; best = max(grades)
                if not best: continue
                held = [fact for fact in there if fact.search(page['text'])]; first = '\n'.join(blocks[i] for i in order[:3])
                gain = lambda values: sum(value / math.log2(i + 2) for i, value in enumerate(values[:10]))  # noqa: E731
                rows.append((gain(grades) / gain(sorted(grades, reverse=True)), 1 / (grades.index(best) + 1), sum(1 for g in grades[:3] if g) / 3, sum(1 for fact in held if fact.search(first)) / len(held)))
            text = '\n'.join(shown); kept = sum(1 for fact in there if fact.search(text)); lost.append((kept / len(there), ident))
        mean = lambda i: round(sum(row[i] for row in rows) / len(rows), 3)  # noqa: E731
        out[method] = {'questions': len(lost), 'pages': len(rows), 'NDCG@10': mean(0), 'MRR': mean(1), 'P@3': mean(2), 'R@3': mean(3), 'evidence': round(sum(k for k, _ in lost) / len(lost), 3),
                       'complete': sum(1 for k, _ in lost if k == 1), 'absent': absent, 'secondsPerQuestion': round(seconds / len(lost), 2), 'incomplete': [i for k, i in lost if k < 1]}
        print(method, json.dumps({k: v for k, v in out[method].items() if k != 'incomplete'}), flush=True)
    (RESULTS / f'retrieval-{name}.json').write_text(json.dumps(out, indent=1), encoding='utf-8')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if sys.argv[1:2] == ['collect'] and len(sys.argv) > 3: collect(sys.argv[2], sys.argv[3:])
    elif sys.argv[1:2] == ['score'] and len(sys.argv) > 2: score(sys.argv[2], sys.argv[3:] or ['words', 'both'])
    else: raise SystemExit(__doc__)
