import test from 'node:test';
import assert from 'node:assert/strict';
import { WakeSegmenter, WakeTail, chunkPcm, pcmToBase64 } from './wakeWord.js';

const RATE = 16000;
const block = (level) => { const pcm = new Int16Array(320); for (let i = 0; i < pcm.length; i++) pcm[i] = Math.round((i % 2 ? 1 : -1) * level * 32767); return pcm; };
// Feeds [level, ms] runs as 20 ms blocks; returns every burst produced.
const feed = (seg, runs) => { const out = []; for (const [level, ms] of runs) for (let t = 0; t < ms; t += 20) { const b = seg.push(block(level), RATE); if (b) out.push(b); } return out; };

test('a spoken phrase becomes one burst with its pre-roll', () => {
  const bursts = feed(new WakeSegmenter(), [[0.002, 1000], [0.1, 900], [0.002, 600]]);
  assert.equal(bursts.length, 1);
  const ms = 1000 * bursts[0].pcm.length / RATE;
  assert.ok(ms >= 900 + 300 && ms <= 900 + 300 + 400 + 60, `burst ${ms} ms`);
  assert.equal(bursts[0].truncated, false);
});

test('clicks and short noises are not sent', () => {
  assert.equal(feed(new WakeSegmenter(), [[0.002, 1000], [0.2, 60], [0.002, 600], [0.2, 160], [0.002, 800]]).length, 0);
});

test('silence and steady room noise never make a burst', () => {
  assert.equal(feed(new WakeSegmenter(), [[0.002, 3000], [0.006, 5000]]).length, 0);
});

test('two phrases separated by a pause are two bursts', () => {
  assert.equal(feed(new WakeSegmenter(), [[0.002, 500], [0.1, 700], [0.002, 600], [0.1, 1200], [0.002, 600]]).length, 2);
});

test('long talk is cut at the limit, marked truncated, and the rest is skipped until a pause', () => {
  const bursts = feed(new WakeSegmenter({ maxMs: 3000 }), [[0.002, 500], [0.1, 9000], [0.002, 600]]);
  assert.equal(bursts.length, 1); assert.equal(bursts[0].truncated, true);
  assert.ok(bursts[0].pcm.length / RATE <= 3.02);
});

test('the tail keeps only the latest audio', () => {
  const tail = new WakeTail(1000);
  for (let i = 0; i < 100; i++) tail.push(block(0.01), RATE);
  assert.ok(tail.ms <= 1000 && tail.ms >= 980);
});

test('chunks and base64 round trip', () => {
  const pcm = new Int16Array(4000).map((_, i) => i - 2000);
  const chunks = chunkPcm(pcm, RATE); assert.equal(chunks.length, 3); assert.equal(chunks.reduce((n, c) => n + c.length, 0), 4000);
  const bytes = Buffer.from(pcmToBase64(pcm), 'base64'); assert.equal(bytes.length, 8000);
  assert.equal(new Int16Array(bytes.buffer, bytes.byteOffset, 4000)[0], -2000);
});

test('wake queue keeps short bursts and drops cut-off ones first', async () => {
  const { queueWakeBurst } = await import('./wakeWord.js');
  let q = [];
  q = queueWakeBurst(q, { id: 'noise', truncated: true });
  q = queueWakeBurst(q, { id: 'hey1', truncated: false });
  q = queueWakeBurst(q, { id: 'hey2', truncated: false });
  q = queueWakeBurst(q, { id: 'hey3', truncated: false });
  assert.deepEqual(q.map(b => b.id), ['hey1', 'hey2', 'hey3']);
  q = queueWakeBurst(q, { id: 'hey4', truncated: false });
  assert.deepEqual(q.map(b => b.id), ['hey2', 'hey3', 'hey4']);
});
