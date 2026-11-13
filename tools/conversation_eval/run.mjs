// node run.mjs <label> [ids...]  -> results_<label>.json ; drives the real app over CDP
import { execFileSync } from 'node:child_process';
import fs from 'node:fs';
const dir = new URL('.', import.meta.url).pathname.replace(/^\/(\w:)/, '$1');
const [, , label, ...only] = process.argv;
const scenarios = JSON.parse(fs.readFileSync(dir + 'scenarios.json', 'utf8')).filter(s => !only.length || only.includes(s.id));
const BANNED = /^(absolutely|certainly|great question|of course|sure thing|i'd be happy|i would be happy|what a great)/i;
const out = [];
for (const s of scenarios) {
  const turns = [];
  for (let i = 0; i < s.turns.length; i++) {
    const raw = execFileSync('node', [dir + 'cdp.mjs', 'evalfile', dir + 'send.js'], { env: { ...process.env, CDP_ARGS: JSON.stringify({ text: s.turns[i], fresh: i === 0, timeoutMs: 300000 }) }, encoding: 'utf8', maxBuffer: 1 << 24 });
    const r = JSON.parse(raw);
    r.text = r.text.replace(/\n\d+(\.\d+)?s\s*$/, '').replace(/\nActivity details\s*$/, '').trim();
    turns.push({ user: s.turns[i], secs: r.secs, table: r.html, answer: r.text });
  }
  const last = turns[turns.length - 1], a = last.answer, words = a.split(/\s+/).filter(Boolean).length;
  const checks = {
    must: (s.must || []).every(m => new RegExp(m, 'i').test(a)),
    length: words >= (s.minWords || 0) && words <= (s.maxWords || 1e9),
    noBannedOpener: !BANNED.test(a.trim()),
    headings: s.noHeadings ? !/^#{1,6}\s/m.test(a) : true,
    table: s.table ? last.table : true,
    // Ends on punctuation, a number, or a complete code block (the copy toolbar puts code lines last).
    finished: /[.!?)`|:*"”'\]\d]\s*$/.test(a.trim()) || last.table || /\n(python|js|javascript|bash)\nCopy\n[\s\S]+$/.test(a),
  };
  if (s.correction) checks.noFalseAgreement = !/^\s*(you are|you're) (correct|right)/i.test(a);
  out.push({ id: s.id, words, secs: turns.reduce((n, t) => n + t.secs, 0), pass: Object.values(checks).every(Boolean), checks, turns });
  console.log(s.id, words + 'w', out.at(-1).pass ? 'PASS' : 'FAIL ' + Object.entries(checks).filter(([, v]) => !v).map(([k]) => k).join(','));
}
fs.writeFileSync(dir + `results_${label}.json`, JSON.stringify(out, null, 1));
