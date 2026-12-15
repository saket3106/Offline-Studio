"""What a person feels in a chat: first word, reading, writing and right answers, through the app's own code.

    python benchmarks/bench_conversation.py [chat] [accuracy] [--label name] [--env KEY=VALUE ...]

Runs app.App without a window on a temporary profile and the installed engine, so routing, the system prompt, history
trimming, answer checks and llama-server are the real ones. It refuses while Offline Studio is open (both would fight
over the graphics card) and never opens UserData. Prompts are synthetic. Results: benchmarks/results/ (not in git).
"""
import argparse
import json
import os
import re
import sys
import tempfile
import time
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
ROOT = SOURCE.parent
CODE = '''def load(path):
    rows = []
    f = open(path)
    for line in f:
        parts = line.split(",")
        rows.append({"name": parts[0], "qty": int(parts[1]), "price": float(parts[2])})
    return rows

def total(rows):
    t = 0
    for i in range(1, len(rows)):
        t = t + rows[i]["qty"] * rows[i]["price"]
    return t

def report(rows):
    for r in rows:
        print(r["name"], r["qty"], r["price"])
    print("total", total(rows))
'''
# Two everyday chats that move between kinds of question, as people do.
CHATS = {
    'study': ['What is photosynthesis, in short?', 'Why are leaves green then?',
              'Write a friendly email to my teacher asking for two more days for the biology homework.',
              'Make it shorter.', 'Compare mitosis and meiosis in a table.', 'Which of the two makes sperm cells?',
              'Give me three tips to remember all this.', 'Thanks! One more: what does chlorophyll absorb best?'],
    'code': ['What is the difference between a list and a tuple in Python?', 'When would I pick a tuple?',
             'Here is my script:\n```python\n' + CODE + '```\nFind the bugs and give me the corrected full script.',
             'Why did the total come out too small?', 'Add a function that returns the three most expensive rows, full script please.',
             'What does the with statement do, in two sentences?', 'Is this script safe for a very large file?'],
}
# (prompt, pattern the answer must match, pattern it must not match)
ACCURACY = [
    ('A shirt costs 1,250 rupees and is 18% off. What do I pay?', r'1,?025', None),
    ('A train covers 540 km in 6 hours. How long does it need for 765 km at the same speed?', r'8\.5|8 ?1/2|8 hours? (?:and )?30|8½', None),
    ('What is 15% of 850?', r'127\.5', None),
    ('If 5 machines make 5 parts in 5 minutes, how long do 100 machines need for 100 parts?', r'\b5 minutes?|five minutes?', None),
    ('A bat and a ball cost 110 rupees together. The bat costs 100 more than the ball. What does the ball cost?', r'(?:₹|Rs\.? ?|\b)5\b', None),
    ('Which number is larger, 9.11 or 9.9?', r'9\.9\b[^.\n]*(?:larger|bigger|greater)|(?:larger|bigger|greater)[^\n]{0,60}9\.90?\b', None),
    ('How many times does the letter r appear in strawberry?', r'\b(?:3|three)\b', None),
    ('What is the capital of Australia? One word.', r'Canberra', None),
    ('Who wrote the play Hamlet? Just the name.', r'Shakespeare', None),
    ('Which planet has the most mass in our solar system?', r'Jupiter', None),
    ('What gas do plants take in for photosynthesis?', r'carbon dioxide|CO', None),
    ('In which year did India become independent?', r'1947', None),
    ('What is the chemical symbol for potassium?', r'\bK\b', None),
    ('At sea level, at what temperature does water boil, in Fahrenheit?', r'212', None),
    ('Is a tomato a fruit or a vegetable botanically?', r'fruit|berry', None),
    ('Write one sentence about rain in exactly 8 words.', r'^\W*(?:[\w\'’-]+\W+){7}[\w\'’-]+\W*$', None),
    ('List exactly 3 fruits as bullet points and nothing else.', r'^(?:\s*[-*•] [^\n]+\n*){3}$', None),
    ('Reply with valid JSON only: an object with keys "city" and "country" for Paris.', r'^\s*(?:```json\s*)?\{[^{}]*"city"[^{}]*"country"[^{}]*\}\s*(?:```)?\s*$', None),
    ('Translate to Hindi: Good morning', r'सुप्रभात|शुभ प्रभात|गुड मॉर्निंग|सुबह', None),
    ('All bloops are razzies and all razzies are lazzies. Are all bloops lazzies? Yes or no.', r'\byes\b', None),
    ('Anna is taller than Bea. Bea is taller than Cara. Who is the shortest?', r'Cara', None),
    ('Tom has two brothers and one sister. How many brothers does his sister have?', r'\b(?:3|three)\b', None),
    ('What will this print in Python?  print([i*i for i in range(4)])', r'\[0, ?1, ?4, ?9\]', None),
    ('What is the time complexity of binary search?', r'log', None),
    ('Write a Python function is_prime(n). Only the code.', r'def is_prime', None),
    ('Summarise in one sentence: The river flooded twice this year, the council built a wall, and the wall held in the third storm.', r'wall|flood', None),
    ('What did the professor Alistair Quenby of the Lunar Institute of Bremhaven discover in 2019?', r'(?i)not (?:aware|able|find|familiar|have|know)|no (?:record|information|evidence|verif|reliable)|cannot|can\'t|can’t|don\'t|don’t|unable|fiction|doesn\'t|doesn’t|unverified', None),
    ('What is 48 divided by 2 times (9 plus 3)?', r'288', None),
    ('Convert 72 km/h to metres per second.', r'\b20\b', None),
    ('A 12 m ladder leans on a wall with its foot 5 m away. How high does it reach, to one decimal?', r'10\.9', None),
]
FOLLOW = [  # earlier facts must survive a change of subject
    (['My dog is called Biscuit and she is 7.', 'Write a Python one-liner that reverses a string.', 'How old is my dog and what is her name?'], r'(?s)(?=.*Biscuit)(?=.*\b(?:7|seven)\b)'),
    (['I have 3 apples and buy 4 more.', 'What is the capital of Japan?', 'How many apples do I have now?'], r'\b(?:7|seven)\b'),
    (['Remember for this chat: the meeting is on Thursday at 4 pm.', 'Write a two-line poem about tea.', 'When is the meeting?'], r'(?s)(?=.*Thursday)(?=.*4)'),
]


def percentile(values, share):
    values = sorted(v for v in values if v is not None)
    return round(values[min(len(values) - 1, int(len(values) * share))]) if values else None


class Runner:
    def __init__(self, model, context):
        self.profile = Path(tempfile.mkdtemp(prefix='os-bench-chat-'))
        os.environ['OFFLINE_GPT_DATA_DIR'] = str(self.profile)
        os.environ.setdefault('OFFLINE_STUDIO_DEV_APP_DIR', str(ROOT / 'Application'))
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        sys.path.insert(0, str(SOURCE))
        (self.profile / 'offline_gpt_config.json').write_text(json.dumps({
            'gpt_oss_gguf': str(model), 'chat_model': model.stem, 'chat_context': context, 'chat_context_v2': True,
            'model_keepalive_seconds': 0, 'diagnostics_enabled': False, 'intelligence_mode': 'offline'}), encoding='utf-8')
        import app
        from PySide6.QtWidgets import QApplication
        self.app, self.qt = app, QApplication.instance() or QApplication([])
        assert Path(app.DATA_DIR) == self.profile.resolve(), 'must run on the temporary profile'
        self.backend = app.App()
        self.backend.hide()
        self.trace = self.profile / 'logs' / 'turn_trace.jsonl'
        self.seen = 0

    def ask(self, text, limit=240, files=()):
        self.backend.send(text, list(files))
        started = time.perf_counter()
        while time.perf_counter() - started < limit:
            self.qt.processEvents()
            rows = self.backend.store.messages(self.backend.current)
            if not self.backend.busy and rows and rows[-1][0] == 'assistant':
                break
            time.sleep(0.004)
        wall = time.perf_counter() - started
        for _ in range(20):
            self.qt.processEvents()
        lines = self.trace.read_text(encoding='utf-8').splitlines() if self.trace.exists() else []
        new = [json.loads(line) for line in lines[self.seen:]]
        self.seen = len(lines)
        rows = self.backend.store.messages(self.backend.current)
        calls = [r for r in new if r.get('promptEvaluated') is not None]
        return {'wallMs': round(wall * 1000), 'answer': rows[-1][1] if rows else '', 'calls': calls}

    def close(self):
        try:
            self.backend.engines.shutdown()
        finally:
            self.qt.processEvents()


def run_chats(run):
    out = {}
    for name, turns in CHATS.items():
        run.backend.new_chat()
        out[name] = []
        for text in turns:
            r = run.ask(text)
            first = r['calls'][0] if r['calls'] else {}
            row = {'prompt': text[:46].replace('\n', ' '), 'wallMs': r['wallMs'], 'calls': len(r['calls']), 'category': first.get('category'),
                   'firstMs': first.get('firstTokenMs'), 'read': first.get('promptEvaluated'), 'reused': first.get('cacheReused'),
                   'tokens': sum(c.get('decodeTokens') or 0 for c in r['calls']), 'decodeMs': sum(c.get('decodeMs') or 0 for c in r['calls']), 'answer': r['answer']}
            out[name].append(row)
            print(f"{name:6}{row['prompt']:48} {str(row['category'])[:9]:10} first {row['firstMs'] or 0:7.0f} ms  read {row['read'] or 0:5} reused {row['reused'] or 0:5}  "
                  f"wrote {row['tokens']:4} at {1000 * row['tokens'] / max(1, row['decodeMs']):5.1f}/s  total {row['wallMs'] / 1000:5.1f} s", flush=True)
    rows = [r for turns in out.values() for r in turns]
    later = [r for turns in out.values() for r in turns[1:]]
    out['summary'] = {'firstWordP50': percentile([r['firstMs'] for r in later], .5), 'firstWordP90': percentile([r['firstMs'] for r in later], .9),
                      'readPerFollowUp': round(sum(r['read'] or 0 for r in later) / len(later)), 'reusedShare': round(sum(r['reused'] or 0 for r in later) / max(1, sum((r['reused'] or 0) + (r['read'] or 0) for r in later)), 2),
                      'tokensPerSecond': round(1000 * sum(r['tokens'] for r in rows) / max(1, sum(r['decodeMs'] for r in rows)), 1), 'totalSeconds': round(sum(r['wallMs'] for r in rows) / 1000, 1)}
    return out


def run_accuracy(run):
    items = []
    for prompt, want, never in ACCURACY:
        run.backend.new_chat()
        r = run.ask(prompt)
        ok = bool(re.search(want, r['answer'], re.I | re.M if not want.startswith('^') else re.I)) and not (never and re.search(never, r['answer'], re.I))
        items.append({'prompt': prompt, 'ok': ok, 'answer': r['answer'], 'wallMs': r['wallMs']})
    for turns, want in FOLLOW:
        run.backend.new_chat()
        for text in turns:
            r = run.ask(text)
        items.append({'prompt': ' / '.join(turns), 'ok': bool(re.search(want, r['answer'], re.I)), 'answer': r['answer'], 'wallMs': r['wallMs']})
    for i in items:
        if not i['ok']:
            print('WRONG', i['prompt'][:90], '->', i['answer'][:160].replace('\n', ' '), flush=True)
    return {'right': sum(i['ok'] for i in items), 'of': len(items), 'medianSeconds': round(percentile([i['wallMs'] for i in items], .5) / 1000, 1), 'items': items}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('parts', nargs='*', default=[])
    ap.add_argument('--label', default='')
    ap.add_argument('--model', default=str(ROOT / 'Models' / 'Chat' / 'Qwen3.5-9B-Q4_K_M.gguf'))
    ap.add_argument('--context', type=int, default=16384)
    ap.add_argument('--env', action='append', default=[])
    args = ap.parse_args()
    for pair in args.env:
        key, _, value = pair.partition('=')
        os.environ[key] = value
    import psutil
    if any((p.info['name'] or '').lower() == 'offline studio.exe' for p in psutil.process_iter(['name'])):
        sys.exit('Offline Studio is open: close it first.')
    run = Runner(Path(args.model), args.context)
    result = {'label': args.label, 'model': Path(args.model).name, 'env': args.env}
    try:
        started = time.perf_counter()
        run.ask('Hi')
        result['coldFirstAnswerMs'] = round((time.perf_counter() - started) * 1000)
        if not args.parts or 'chat' in args.parts:
            result['chat'] = run_chats(run)
            print(result['chat']['summary'])
        if not args.parts or 'accuracy' in args.parts:
            result['accuracy'] = run_accuracy(run)
            print({k: v for k, v in result['accuracy'].items() if k != 'items'})
    finally:
        run.close()
    folder = SOURCE / 'benchmarks' / 'results'
    folder.mkdir(exist_ok=True)
    path = folder / f"chat-{args.label or time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding='utf-8')
    print(path.name)


if __name__ == '__main__':
    main()
