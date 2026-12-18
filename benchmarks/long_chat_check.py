"""Makes the profile for long_chat_check.mjs: chats of 50, 200 and 600 messages, one of long code answers, one about a
document. Rows are copied from an existing test profile's own answers, so sizes and stored details are real ones.
  python long_chat_check.py SOURCE_PROFILE TARGET_PROFILE      (never UserData)
  python long_chat_check.py --memory PID"""
import json, shutil, sqlite3, sys, time, uuid
from pathlib import Path

def make(source, target):
    source, target = Path(source), Path(target)
    if 'userdata' in (str(source) + str(target)).lower(): sys.exit('never the real profile')
    target.mkdir(parents=True)
    for name in ('offline_gpt.sqlite3', 'offline_gpt_config.json'): shutil.copy2(source / name, target / name)
    con = sqlite3.connect(target / 'offline_gpt.sqlite3')
    big = con.execute('SELECT chat_id FROM messages GROUP BY 1 ORDER BY count(*) DESC LIMIT 1').fetchone()[0]
    rows = con.execute("SELECT role,content,metrics FROM messages WHERE chat_id=? ORDER BY id", (big,)).fetchall()
    pairs = [(a, b) for a, b in zip(rows[::2], rows[1::2]) if a[0] == 'user' and b[0] == 'assistant']
    doc = con.execute("SELECT m.metrics FROM messages m WHERE m.role='assistant' AND m.id IN (SELECT id+1 FROM messages WHERE attachment!='') LIMIT 1").fetchone()
    for (cid,) in con.execute('SELECT id FROM chats').fetchall():
        con.execute('DELETE FROM messages WHERE chat_id=?', (cid,)); con.execute('DELETE FROM chats WHERE id=?', (cid,))
    code = ''.join(f'\n\nPart {p}:\n\n```python\n' + '\n'.join(f'def step_{p}_{i}(value, limit={i}):\n    """Add {i} and keep the result below the limit."""\n    return min(value + {i}, limit * 10)\n' for i in range(12)) + '```' for p in range(3))
    passage = ' '.join(f'Clause {i}: the supplier delivers part {i} within {i % 30 + 1} days and reports delays in writing.' for i in range(40))
    out = {}
    for n, (title, count) in enumerate((('Length 50', 50), ('Length 200', 200), ('Length 600', 600), ('Code 500', 500), ('Document 500', 500))):
        cid = str(uuid.uuid4()); now = time.time() - 1000 + n; out[title] = cid
        con.execute('INSERT INTO chats(id,title,updated) VALUES(?,?,?)', (cid, title, now))
        for i in range(count // 2):
            (_, question, _m), (_r, text, metrics) = pairs[i % len(pairs)]
            if title.startswith('Code'): text = f'Version {i} of the steps.' + code
            if title.startswith('Document'): text, metrics = f'According to the document, section {i}:\n\n' + passage, doc[0] if doc else metrics
            con.execute('INSERT INTO messages(chat_id,role,content,created,attachment,metrics) VALUES(?,?,?,?,?,?)', (cid, 'user', f'{question} ({i})', now + i, '', ''))
            con.execute('INSERT INTO messages(chat_id,role,content,created,attachment,metrics) VALUES(?,?,?,?,?,?)', (cid, 'assistant', text, now + i, '', metrics))
    con.commit(); con.execute('VACUUM'); con.close(); print(json.dumps(out))

def memory(pid):
    import psutil
    app = psutil.Process(int(pid)); page = [c for c in app.children() if '--type=renderer' in c.cmdline()]
    print(json.dumps({'appMb': app.memory_info().private >> 20, 'pageMb': sum(c.memory_info().private for c in page) >> 20}))

if __name__ == '__main__': memory(sys.argv[2]) if sys.argv[1] == '--memory' else make(*sys.argv[1:3])
