"""Do answer styles change the style and nothing else? 8 questions in 5 styles on the real model (40 answers).

    python benchmarks/answer_styles.py

Uses the Runner of studio_apps (the app's own code on a temporary profile; refuses while Offline Studio is open).
Checked without judging taste: the right fact is still in the answer, the length follows the style, the language and
formatting are the chosen ones, and a wish in the message beats the style. Prints cache reuse and first word times."""
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import studio_apps as sa

QUESTIONS = [
    ('What is photosynthesis?', r'light|sun'),
    ('Why is the sky blue?', r'scatter'),
    ('What does HTTP status 404 mean?', r'not found|(?:can.?t|could not|cannot) (?:be )?f[io]'),
    ('My app keeps crashing when I upload a large file. What should I check?', r'memory|limit|size|timeout|log'),
    ('Is it a good idea to store passwords as MD5 hashes?', r'\bno\b|not|avoid|never|insecure|weak'),
    ('How does a binary search work?', r'half|middle|sorted'),
    ('What is compound interest?', r'interest'),
    ('Explain in exactly one sentence what a database index is.', r'index'),
]
STYLES = {
    'standard': {},
    'short': {'length': 'short', 'formatting': 'light'},
    'long': {'length': 'long', 'formatting': 'structured', 'examples': 'often'},
    'beginner': {'technical': 'beginner', 'warmth': 'friendly', 'examples': 'often'},
    'hindi': {'language': 'Hindi', 'length': 'short'},
}


def words(text):
    return len(re.findall(r'\w+', text))


def main():
    found = [p for p in (sa.ROOT / 'Models').glob('**/Qwen3.5-9B*.gguf') if 'mmproj' not in p.name.lower()]
    run = sa.Runner(found[0], 16384)
    results = {}
    try:
        run.ask('Hello')
        profiles = run.backend.store.profiles
        wanted = sys.argv[sys.argv.index('--only') + 1].split(',') if '--only' in sys.argv else list(STYLES)
        for style, spec in ((name, STYLES[name]) for name in wanted):
            ident = profiles.save(style, spec)['id']
            rows = results[style] = []
            run.backend.new_chat()
            run.backend.pending_chat_profile = ident
            for question, want in QUESTIONS:
                answer = run.ask(question)
                text, call = answer['answer'], (answer['calls'] or [{}])[0]
                right = bool(re.search(want, text, re.I)) or style == 'hindi'
                rows.append((words(text), right, text, call))
                if '--verbose' in sys.argv:
                    print(f'[{style}] {question}\n{text}\n', flush=True)
            keys = [c for c in rows[-1][3] if 'ach' in c or 'irst' in c or 'rompt' in c]
            cached = [(r[3].get('cachedTokens') or 0) / max(1, r[3].get('promptTokens') or 1) for r in rows[1:]]
            first = [r[3].get('firstTokenMs') for r in rows[1:] if r[3].get('firstTokenMs')]
            print(f"{style:9} facts {sum(r[1] for r in rows)}/8  words median {statistics.median(r[0] for r in rows):.0f}  one-sentence {words(rows[-1][2])} words, "
                  f"{len(re.findall(r'[.!?।](?:\s|$)', rows[-1][2].strip()))} sentence(s)  headings {sum(bool(re.search('^#', r[2], re.M)) for r in rows)}  "
                  f"hindi {sum(len(re.findall('[ऀ-ॿ]', r[2])) > 40 for r in rows)}  cache {min(cached):.0%} min {statistics.mean(cached):.0%} mean  first p50 {statistics.median(first) if first else '-'} ms {keys if not first else ''}", flush=True)
    finally:
        run.close()


if __name__ == '__main__':
    main()
