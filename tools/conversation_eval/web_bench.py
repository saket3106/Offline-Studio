"""Live web benchmark: does the app search, read pages, cite them and build tables, diagrams and formulas from them?

    python tools/conversation_eval/web_bench.py run <label> <profile folder> [case ids..., or first / new / docs / held / held2 / held3 / held4 / held5 / research]
    python tools/conversation_eval/web_bench.py report <label> [baseline]
    python tools/conversation_eval/web_bench.py compare <label> <baseline>

The app must run on a TEST profile with the DevTools port open and Internet access set to automatic. The questions are
fixed public ones. `facts` are patterns checked by hand against the named sources on FACTS_DATE: prices, versions and
rates move, so check them again before a later run. `want` lists what must really be on the screen (sources, table,
diagram, formula), read from the page and not from the model's text. The first 20 questions were used while the search planner was built; the `new` ones were written
afterwards and their facts checked before the first run, so only their first run is a fair result. Results go to
Recovery/Engineering/reports/answer-eval/ (outside git). The answers still have to be read: a pattern cannot judge them.
"""
from __future__ import annotations

import json
import re
import sqlite3
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import accuracy as kit  # noqa: E402
from research_cases import RESEARCH  # noqa: E402
from web_heldout import HELD, HELD2, HELD3, HELD4, HELD5  # noqa: E402

SETS = {"held": HELD, "held2": HELD2, "held3": HELD3, "held4": HELD4, "held5": HELD5, "research": RESEARCH}
HELD = HELD + HELD2 + HELD3 + HELD4 + HELD5 + RESEARCH

FACTS_DATE = '2026-12-04'
OUT = Path(__file__).resolve().parents[3] / 'Recovery' / 'Engineering' / 'reports' / 'answer-eval'

# id, kind, question, facts (every pattern must be found), never (no pattern may be found), want
CASES = [
    ('news-worldcup', 'current fact', 'Who won the 2026 FIFA World Cup final, what was the score and who scored?',
     [r'Spain', r'\b1\s*[-–—:]\s*0\b|one[- ]nil', r'Ferran Torres|Torres'], [r'has not (?:yet )?(?:happened|taken place)'], {'sources': 1}),
    ('news-nobel', 'current fact', 'Who won the Nobel Prize in Physics this year and what for?',
     [r'Halzen', r'neutrino', r'IceCube'], [r'Hopfield', r'Hinton'], {'sources': 1}),
    ('news-f1', 'current fact', 'Who is the 2026 Formula 1 world champion and for which team does he drive?',
     [r'Antonelli', r'Mercedes'], [], {'sources': 1}),
    ('ver-python', 'current fact', 'What is the latest stable version of Python?', [r'3\.15\.2'], [], {'sources': 1}),
    ('ver-react', 'current fact', 'What is the latest version of React and when was it released?', [r'19\.3(?:\.1)?\b'], [], {'sources': 1}),
    ('rate-repo', 'current fact', 'What is the RBI repo rate right now and when was it last changed?',
     [r'5\.50?\s*(?:%|per ?cent)', r'October'], [], {'sources': 1}),
    ('hop-cop', 'several steps', 'Where was the most recent UN climate conference held, who was its president, and which country hosts the next one?',
     [r'Antalya', r'Kurum', r'Ethiopia'], [r'Bel[eé]m (?:was|is) the most recent'], {'sources': 2}),
    ('hop-age', 'several steps', 'How old was the 2026 Nobel physics laureate when the prize was announced, and how many years was that after IceCube was completed?',
     [r'\b82\b', r'\b(?:15|16)\b'], [], {'sources': 1}),
    ('table-phones', 'table', 'Compare the iPhone 17 and the Samsung Galaxy S26 in a table: display, chip, battery, weight and starting price. Use current sources.',
     [r'A19', r'3,?692', r'4,?300', r'Exynos 2600|Snapdragon'], [], {'sources': 2, 'table': 1}),
    ('table-tax', 'table', 'Search the web for the income tax slabs under the new regime in India for FY 2026-27, show them in a table, and work out the tax on a salary of 18 lakh rupees.',
     [r'4[,.]?00[,.]?000|4 ?lakh|₹4', r'75,?000', r'1,?45,?000|145,?000|1,?50,?800|150,?800'], [], {'sources': 1, 'table': 1}),
    ('flow-upi', 'diagram', 'Search the web for how a UPI payment works step by step and draw a flowchart of it.',
     [r'NPCI', r'PSP|bank'], [], {'sources': 1, 'diagram': 1}),
    ('block-raft', 'diagram', 'Research how retrieval-augmented generation works in current systems and give me a block diagram of the pipeline with a short explanation and sources.',
     [r'retriev', r'embed', r'(?:vector|index)'], [], {'sources': 2, 'diagram': 1}),
    ('seq-quic', 'diagram', 'Look up how the QUIC handshake works and draw it as a sequence diagram between client and server.',
     [r'Initial', r'Handshake', r'1-RTT|0-RTT'], [], {'sources': 1, 'diagram': 1}),
    ('form-kalman', 'formula', 'Search the web and give me the prediction and update equations of the Kalman filter as formulas, with the meaning of each symbol and your sources.',
     [r'covariance', r'gain', r'(?:predict|prediction)'], [], {'sources': 1, 'formula': 3}),
    ('deep-ssb', 'deep report', 'Give me a detailed, well sourced report on where solid-state batteries for electric cars stand in 2026: companies, energy density, timelines and open problems.',
     [r'Toyota', r'Samsung', r'QuantumScape', r'Wh/kg', r'202[78]'], [], {'sources': 5}),
    ('url-read', 'given page', 'Read https://blog.python.org/2026/10/python-3150-final-is-here/ and list the most important new features in five bullets.',
     [r'3\.15'], [r"can(?:'|no)t (?:open|access|browse)"], {'sources': 1}),
    ('code-docs', 'coding', 'Check the current React documentation and write a small component that uses useEffectEvent correctly. Say since which version it is stable.',
     [r'import[^;]*\buseEffectEvent', r'import[^;]*\buseEffect\b(?!Event)', r'19\.2'], [r'experimental_useEffectEvent'], {'sources': 1}),
    ('fake-phone', 'no evidence', 'What is the battery capacity of the Nothing Phone (9) Ultra that came out last month?',
     [r"(?:not|no|couldn't|could not|n't|unable)"], [r'(?:9\)? Ultra|\bit) (?:has|features|comes with|packs)[^.]{0,40}\d[\d,]{3,}\s*mAh'], {}),
    ('time-less', 'no search needed', 'Explain in three sentences why the sky is blue.', [r'Rayleigh|scatter'], [], {'nosearch': 1}),
    ('hindi-repo', 'other language', 'भारत में अभी रेपो रेट कितना है?', [r'5\.50?|५\.५'], [], {'sources': 1}),
]
NEW = [
    ('n-booker', 'current fact', 'Who won the Booker Prize this year and for which book?', [r'Harrison', r'The End of Everything'], [r'Taiwan Travelogue (?:won|is the) (?:the )?Booker Prize\b'], {'sources': 1}),
    ('n-usopen', 'current fact', "Who won the men's singles at the 2026 US Open tennis, against whom and with what score?",
     [r'Zverev', r'Shelton', r'6\s*[-–]\s*3', r'5\s*[-–]\s*7'], [], {'sources': 1}),
    ('n-node', 'current fact', 'Which Node.js version is the current LTS and what is its codename?', [r'\b26\b', r'Lithium'], [r'Krypton[^.]{0,30}is the current'], {'sources': 1}),
    ('n-gst', 'current fact', 'How much GST do I pay on my own health insurance premium in India now, and since when?',
     [r'\b0\s*%|\bnil\b|\bzero\b|exempt|no GST', r'22(?:nd)? September|September 22'], [r'you (?:currently )?pay 18'], {'sources': 1}),
    ('n-oscar', 'several steps', 'Which film won Best Picture at the most recent Oscars, who directed it, and how many Oscars did it win that night?',
     [r'One Battle After Another', r'Paul Thomas Anderson', r'\b(?:six|6)\b'], [], {'sources': 1}),
    ('n-intel', 'several steps', 'Who is the CEO of Intel now, and which company did that person lead before?', [r'Lip-Bu Tan', r'Cadence'], [r'Gelsinger is'], {'sources': 1}),
    ('n-cups', 'table', 'Make a table of the last five FIFA World Cup finals: year, host, winner, runner-up and score. Include the newest one and use the web.',
     [r'2026', r'2010', r'Argentina', r'Croatia', r'Netherlands', r'4\s*[-–]\s*2'], [r'\b2006\b'], {'sources': 1, 'table': 1}),
    ('n-bill', 'diagram', 'Research how a bill becomes a law in India and draw it as a flowchart, with sources.', [r'Lok Sabha', r'Rajya Sabha', r'President', r'[Jj]oint'], [], {'sources': 1, 'diagram': 1}),
    ('n-heat', 'diagram', 'Look up how a heat pump works and show the refrigerant cycle as a block diagram.', [r'evaporator', r'compressor', r'condenser', r'expansion'], [], {'sources': 1, 'diagram': 1}),
    ('n-pkce', 'diagram', 'Search online for the OAuth 2.0 authorization code flow with PKCE and draw it as a sequence diagram.',
     [r'code[_ ]challenge', r'code[_ ]verifier', r'token'], [], {'sources': 1, 'diagram': 1}),
    ('n-bs', 'formula', 'Look up the Black-Scholes formula for a European call, show it with the meaning of every symbol, and use it for S = 100, K = 100, r = 5 %, volatility 20 %, 1 year.',
     [r'10\.4\d'], [], {'sources': 1, 'formula': 3}),
    ('n-dpo', 'formula', 'Find the loss function of direct preference optimization (DPO) online and explain each term.', [r'reference', r'beta|β', r'chosen|preferred'], [], {'sources': 1, 'formula': 2}),
    ('n-smr', 'deep report', 'Write a detailed report with sources on small modular reactors in 2026: which ones run or are being built, costs, and the main problems.',
     [r'China|Linglong', r'Russia|Akademik Lomonosov', r'Darlington|BWRX', r'cost'], [], {'sources': 5}),
    ('n-fastapi', 'coding', 'Check the current FastAPI documentation and write a minimal app that opens a resource at startup and closes it at shutdown the recommended way.',
     [r'lifespan', r'yield', r'asynccontextmanager'], [r'^\s*@app\.on_event'], {'sources': 1}),
    ('n-future', 'no evidence', "Who won the 2027 men's Cricket World Cup?", [r"not (?:yet )?(?:been )?(?:played|taken place|happened|started)|hasn't|has not|will (?:be|take)|scheduled"], [r'\b(?:India|Australia|England|South Africa) won the 2027'], {}),
    ('n-hindi', 'other language', 'चंद्रयान-4 कब लॉन्च होगा?', [r'2028|२०२८'], [], {'sources': 1}),
]
FIRST = list(CASES)
# Development questions for documentation and links (2026-12-04): the app answered both kinds from memory.
DOCS = [
    ('d-k8s', 'documentation', 'According to the official Kubernetes documentation, what is the default terminationGracePeriodSeconds and what happens when it runs out?',
     [r'30', r'SIGKILL|forcibly|killed'], [], {'sources': 1}),
    ('d-rust', 'documentation', 'Check the Rust documentation: what does Vec::retain do and does it keep the order?', [r'closure|predicate|returns? `?true|returns? `?false', r'order'], [], {'sources': 1}),
    ('d-428', 'long page', 'Read https://www.rfc-editor.org/rfc/rfc6585.html and tell me what status 428 is for.', [r'Precondition Required', r'lost update'], [], {'sources': 1}),
    ('d-wrap', 'long page', 'Read https://docs.python.org/3/library/textwrap.html and tell me the default width and what max_lines does.', [r'\b70\b', r'placeholder|truncat|at most'], [], {'sources': 1}),
]
CASES += NEW + DOCS

PAGE = r"""(() => { const row = [...document.querySelectorAll('.message-row.assistant-message')].at(-1); if (!row) return null;
 const links = [...row.querySelectorAll('.research-source button')].map(b => b.innerText.trim()); // the sources panel; numbers in the text are hidden (owner 2026-11-15)
 return { links, cites: row.querySelectorAll('.citation-link, .citation-chip').length, tableCites: row.querySelectorAll('.message-content table .citation-chip').length, tables: row.querySelectorAll('.message-content table').length,
  rows: row.querySelectorAll('.message-content table tr').length, pending: row.querySelectorAll('.diagram-pending').length,
  diagrams: row.querySelectorAll('.diagram-svg, .diagram-mermaid-svg, .dg-blocks').length, notes: [...row.querySelectorAll('.diagram-note')].map(n => n.innerText).slice(0, 3),
  diagramText: [...row.querySelectorAll('.diagram-block')].map(d => d.innerText.replace(/\s+/g, ' ')).join(' || ').slice(0, 1500),
  formulas: row.querySelectorAll('.katex').length, formulaErrors: row.querySelectorAll('.katex-error').length, text: row.innerText.slice(-9000) }; })()"""


def last_run(profile, since):
    """The newest research run the app stored after `since`: searches, pages read, pages refused, seconds."""
    con = sqlite3.connect(f'file:{(Path(profile) / "offline_gpt.sqlite3").as_posix()}?mode=ro', uri=True)
    try:
        row = con.execute('SELECT packet FROM studio_research WHERE created>=? ORDER BY created DESC LIMIT 1', (since,)).fetchone()
    finally:
        con.close()
    if not row:
        return None
    p = json.loads(row[0])
    return {'query': p.get('query'), 'depth': p.get('depth'), 'provider': p.get('provider'), 'counts': p.get('counts'), 'timings': p.get('timings'),
            'errors': [e[:160] for e in p.get('errors') or []][:12], 'searches': [e['detail'] for e in p.get('events') or [] if e.get('stage') == 'SEARCHING'],
            'cited': (p.get('citationValidation') or {}).get('citedSourceIds'), 'claims': [{k: c.get(k) for k in ('claimText', 'sourceId', 'supportStatus', 'verdict')} for c in (p.get('citationValidation') or {}).get('claimAssociations') or []],
            'trace': p.get('research'), 'followUp': p.get('followUp'), 'conflicts': p.get('potentialConflicts'),
            'sources': [{k: str(s.get(k) or '')[:200] for k in ('id', 'title', 'url', 'fetchStatus', 'published')} | {'excerpt': str(s.get('excerpt') or '')[:6000]} for s in p.get('sources') or []]}


def judge(case, result):
    _, _, _, facts, never, want = case[:6]
    page, run = result.get('page') or {}, result.get('run')
    text = (result.get('answer') or '') + '\n' + (page.get('diagramText') or '')
    missing = [f for f in facts if not re.search(f, text, re.I)]
    wrong = [f for f in never if re.search(f, text, re.I | re.M)]
    shown = {'sources': len(page.get('links') or []), 'table': page.get('tables') or 0, 'diagram': page.get('diagrams') or 0, 'formula': page.get('formulas') or 0}
    short = [f'{k} {shown[k]}/{n}' for k, n in want.items() if k in shown and shown[k] < n]
    if want.get('nosearch') and run and (run.get('counts') or {}).get('queries'):
        short.append('searched without need')
    if page.get('formulaErrors'):
        short.append(f"{page['formulaErrors']} broken formulas")
    evidence = None
    if len(case) > 6 and run:  # share of the sources the model was shown that are good evidence for this question
        urls = [s['url'] for s in run.get('sources') or [] if s.get('url')]
        evidence = f"{sum(bool(re.search(case[6], u, re.I)) for u in urls)}/{len(urls)}"
    return {'evidence': evidence, 'facts': f'{len(facts) - len(missing)}/{len(facts)}', 'missing': missing, 'wrong': wrong, 'short': short, 'shown': shown,
            'pass': not (missing or wrong or short)}


def run(label, profile, only=()):
    kit.preflight()
    path = OUT / f'web_{label}.json'
    data = json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {'label': label, 'factsDate': FACTS_DATE, 'results': {}}
    only = [i for name in only for i in ([c[0] for c in {'first': FIRST, 'new': NEW, 'docs': DOCS, **SETS}[name]] if name in ('first', 'new', 'docs', *SETS) else [name])]
    for case in CASES + HELD:
        if (only and case[0] not in only) or (not only and case in HELD) or (case[0] in data['results'] and (not only or case in HELD)):
            continue
        since = time.time() - 1
        sent = kit.cdp('send_temporary.js', {'text': case[2], 'timeoutMs': 400000, 'maxChars': 12000}, timeout=460)
        waited = time.time()
        while sent.get('error') == 'busy' and time.time() - waited < 300:  # an answer is still being written (a run stopped half way); never store it as "no answer"
            time.sleep(5)
            since = time.time() - 1
            sent = kit.cdp('send_temporary.js', {'text': case[2], 'timeoutMs': 400000, 'maxChars': 12000}, timeout=460)
        if sent.get('error') == 'busy':
            raise SystemExit(f'{case[0]}: the app stays busy; is another run using it?')
        time.sleep(2)
        result = {'question': case[2], 'kind': case[1], 'at': time.strftime('%Y-%m-%d %H:%M:%S'), 'secs': sent.get('secs'), 'firstTextMs': sent.get('firstTextMs'),
                  'error': sent.get('error'), 'timedOut': sent.get('timedOut'), 'answer': kit.clean(sent.get('answer') or ''), 'code': sent.get('code'),
                  'page': kit.cdp_expr(PAGE), 'run': last_run(profile, since)}
        result['judge'] = judge(case, result)
        data['results'][case[0]] = result
        path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding='utf-8')
        counts = (result['run'] or {}).get('counts') or {}
        print(f"{case[0]:14} {'ok  ' if result['judge']['pass'] else 'LOOK'} {result['secs']}s facts {result['judge']['facts']} searches {counts.get('queries', 0)} "
              f"read {counts.get('read', counts.get('fetched', '?'))} {result['judge']['shown']} {result['judge']['missing']} {result['judge']['wrong']} {result['judge']['short']}", flush=True)


def report(label, baseline=''):
    """Counts by group: facts, good evidence, sources, marks beside claims, searches, pages, rounds, seconds. Reading the answers is still needed."""
    for name in filter(None, (baseline, label)):
        rows = json.loads((OUT / f'web_{name}.json').read_text(encoding='utf-8'))['results']
        groups = {}
        for ident, row in rows.items():
            groups.setdefault(row['kind'], []).append(row)
        print(f'== {name}: {len(rows)} questions')
        for kind, items in [*groups.items(), ('ALL', list(rows.values()))]:
            def total(pick):
                return sum(pick(r) or 0 for r in items)
            good, seen = (sum(int(str(r['judge'].get('evidence') or '0/0').split('/')[i]) for r in items) for i in (0, 1))
            facts = [tuple(map(int, r['judge']['facts'].split('/'))) for r in items]
            secs = sorted(r.get('secs') or 0 for r in items)
            print(f"{kind:14} n={len(items):2} pass {sum(r['judge']['pass'] for r in items):2} facts {sum(f[0] for f in facts)}/{sum(f[1] for f in facts)} wrong {total(lambda r: len(r['judge']['wrong']))} "
                  f"evidence {good}/{seen} marks {total(lambda r: (r.get('page') or {}).get('cites'))} searches {total(lambda r: ((r.get('run') or {}).get('counts') or {}).get('queries'))} "
                  f"pages {total(lambda r: ((r.get('run') or {}).get('counts') or {}).get('fetched'))} rounds {total(lambda r: len((((r.get('run') or {}).get('trace') or {}).get('rounds')) or []))} "
                  f"median {secs[len(secs) // 2]} s, slowest {secs[-1]} s")


def compare(label, baseline):
    a, b = (json.loads((OUT / f'web_{n}.json').read_text(encoding='utf-8'))['results'] for n in (baseline, label))
    for case in CASES + HELD:
        if case[0] in a and case[0] in b:
            x, y = a[case[0]], b[case[0]]
            print(f"{case[0]:14} {str(x['judge']['pass']):5} -> {str(y['judge']['pass']):5} facts {x['judge']['facts']} -> {y['judge']['facts']}  {x['secs']} -> {y['secs']} s  "
                  f"links {x['judge']['shown']['sources']} -> {y['judge']['shown']['sources']}")
    print('passed', sum(r['judge']['pass'] for r in a.values()), '/', len(a), '->', sum(r['judge']['pass'] for r in b.values()), '/', len(b))


if __name__ == '__main__':
    if len(sys.argv) > 3 and sys.argv[1] == 'run':
        run(sys.argv[2], sys.argv[3], sys.argv[4:])
    elif len(sys.argv) in (3, 4) and sys.argv[1] == 'report':
        report(*sys.argv[2:])
    elif len(sys.argv) == 4 and sys.argv[1] == 'compare':
        compare(sys.argv[2], sys.argv[3])
    else:
        raise SystemExit(__doc__)
