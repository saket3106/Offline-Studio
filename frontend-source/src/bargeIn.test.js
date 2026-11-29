import test from 'node:test';
import assert from 'node:assert/strict';
import { BargeInDetector, BargeInConfirm, smoothLiveState, PcmCarry, resampleInt16, resetLearnedCoupling } from './bargeIn.js';

// Feed [rms, count] runs every 20 ms; return the time it fired, or null.
const run = (d, samples, step = 20) => { let t = 0; for (const [rms, n] of samples) for (let i = 0; i < n; i++) { if (d.push(rms, t)) return t; t += step; } return null; };

test('steady speaker leakage alone never triggers', () => {
  assert.equal(run(new BargeInDetector(), [[0.03, 25], [0.05, 300]]), null);
});

test('leakage that varies between sentences and pauses never triggers', () => {
  const pattern = []; for (let k = 0; k < 20; k++) pattern.push([0.06, 40], [0.01, 15]);
  assert.equal(run(new BargeInDetector(), [[0.06, 25], ...pattern]), null);
});

test('user speech well above leakage triggers once after the 250 ms sustain window', () => {
  const d = new BargeInDetector();
  const at = run(d, [[0.03, 25], [0.03, 10], [0.25, 40]]);
  const onset = 35 * 20;
  assert.ok(at !== null && at >= onset + 220 && at <= onset + 280, `triggered at ${at}`);
  assert.equal(d.push(0.3, 9000), false); // fires only once
});

test('natural speech with dips between syllables still triggers quickly', () => {
  const syllables = []; for (let k = 0; k < 10; k++) syllables.push([0.3, 4], [0.01, 2]); // 80 ms loud, 40 ms dip
  const at = run(new BargeInDetector(), [[0.02, 25], ...syllables]);
  assert.ok(at !== null && at - 500 <= 450, `triggered at ${at}`);
});

test('short clicks or coughs below the sustain window are ignored', () => {
  assert.equal(run(new BargeInDetector(), [[0.02, 25], [0.3, 5], [0.02, 10], [0.3, 6], [0.02, 50]]), null);
});

test('very loud leakage raises the threshold but it is capped', () => {
  const d = new BargeInDetector();
  run(d, [[0.5, 25]]);
  assert.ok(Math.abs(d.threshold - 0.44) < 1e-9); // min(maxEcho 0.2, echo) * 2.2
});

test('bar keeps showing speaking between streamed sentences, not before speech', () => {
  assert.equal(smoothLiveState('speaking', 'thinking', true), 'speaking');
  assert.equal(smoothLiveState('transcribing', 'thinking', false), 'thinking');
  assert.equal(smoothLiveState('speaking', 'listening', true), 'listening');
});

// Barge-in audio carry: the interrupting words must reach the next turn.
const block = (value, n = 320) => new Int16Array(n).fill(value); // 20 ms at 16 kHz

test('carry keeps only a short pre-roll while the answer plays', () => {
  const c = new PcmCarry({ preMs: 100 });
  for (let i = 0; i < 50; i++) c.push(block(i), 16000);
  assert.ok(c.ms <= 100);
  assert.deepEqual(c.take(16000), [], 'nothing handed over without a barge-in');
});

test('after barge-in the carry keeps pre-roll plus everything until taken, once, in order', () => {
  const c = new PcmCarry({ preMs: 100, maxMs: 8000 });
  for (let i = 0; i < 50; i++) c.push(block(1), 16000);
  c.freeze();
  for (let i = 0; i < 40; i++) c.push(block(2), 16000); // 800 ms of the user's words
  const chunks = c.take(16000);
  const all = chunks.flatMap((x) => [...x]);
  assert.equal(all.length, 5 * 320 + 40 * 320);
  assert.equal(all[0], 1); assert.equal(all.at(-1), 2);
  assert.ok(chunks.every((x) => x.length <= 1600), '100 ms chunks');
  assert.deepEqual(c.take(16000), [], 'handed over only once');
  c.push(block(3), 16000); assert.equal(c.chunks.length, 0, 'no recording after hand-over');
});

test('frozen carry stops at its cap instead of dropping the first words', () => {
  const c = new PcmCarry({ preMs: 20, maxMs: 100 });
  c.push(block(7), 16000); c.freeze();
  for (let i = 0; i < 20; i++) c.push(block(8), 16000);
  const all = c.take(16000).flatMap((x) => [...x]);
  assert.equal(all[0], 7); assert.ok(all.length <= 6 * 320);
});

test('carry resamples to the capture rate', () => {
  const c = new PcmCarry({ preMs: 1000 }); c.push(block(100, 960), 48000); c.freeze();
  const all = c.take(16000).flatMap((x) => [...x]);
  assert.equal(all.length, 320); assert.ok(all.every((v) => v === 100));
  assert.equal(resampleInt16(new Int16Array([0, 100]), 16000, 32000).length, 4);
});

// Playback reference (page speech route): threshold follows the assistant's own loudness.
const runRef = (d, samples, step = 20) => { let t = 0; for (const [rms, ref, n] of samples) for (let i = 0; i < n; i++) { if (d.push(rms, t, ref)) return t; t += step; } return null; };
const answer = (k, frames) => { const out = []; for (let i = 0; i < frames; i++) { const ref = i % 15 < 11 ? 0.12 + 0.08 * Math.sin(i) : 0.0; out.push([k * ref + 0.004, ref, 1]); } return out; };

test('reference: speaker leakage that follows playback never triggers (strong coupling, no echo canceller)', () => {
  resetLearnedCoupling();
  assert.equal(runRef(new BargeInDetector(), answer(1.6, 1500)), null);
  assert.equal(runRef(new BargeInDetector(), answer(0.15, 1500)), null);
});

test('reference: a normal speaking voice (0.03 RMS) is caught in the gaps of a page-played answer', () => {
  resetLearnedCoupling();
  const d = new BargeInDetector();
  const speech = []; for (let i = 0; i < 60; i++) { const ref = i % 15 < 11 ? 0.14 : 0; speech.push([0.15 * ref + 0.03 + (i % 3 ? 0 : -0.01), ref, 1]); }
  const at = runRef(d, [...answer(0.15, 50), ...speech]);
  assert.ok(at !== null && at - 1000 <= 700, `triggered at ${at}`);
});

test('reference: the old rule misses that same quiet voice', () => {
  const d = new BargeInDetector(); const s = []; for (let i = 0; i < 60; i++) s.push([0.03 + (i % 3 ? 0 : -0.01), 1]);
  assert.equal(run(d, [[0.03, 25], ...s]), null);
});

test('reference: coupling learned on one answer carries to the next monitor', () => {
  resetLearnedCoupling();
  runRef(new BargeInDetector(), answer(0.3, 200));
  const next = new BargeInDetector();
  assert.ok(next.coupling >= 0.25 && next.coupling < 1, `coupling ${next.coupling}`);
});

test('reference: room noise in the gaps is not speech', () => {
  resetLearnedCoupling();
  const quiet = []; for (let i = 0; i < 600; i++) quiet.push([0.006 + (i % 7) * 0.001, 0, 1]);
  assert.equal(runRef(new BargeInDetector(), quiet), null);
});

test('reference: jittery leakage (±35 %, random gaps, 3 couplings, 5 answers each) never triggers', () => {
  let seed = 7; const rnd = () => ((seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648);
  for (const k of [0.1, 0.5, 1.4]) {
    resetLearnedCoupling();
    for (let a = 0; a < 5; a++) {
      const frames = []; let ref = 0;
      for (let i = 0; i < 900; i++) { if (rnd() < 0.06) ref = rnd() < 0.3 ? 0 : 0.05 + rnd() * 0.25; frames.push([k * ref * (0.65 + rnd() * 0.7) + 0.003 + rnd() * 0.004, ref, 1]); }
      assert.equal(runRef(new BargeInDetector(), frames), null, `coupling ${k} answer ${a}`);
    }
  }
});

// Read-aloud tail (2026-11-26 video): the reference drops to 0 when a sentence's samples end, but the room
// and the output device keep sounding for a few hundred ms. That tail alone used to fire barge-in.
const sentencesWithTail = (k, sentences, tailHalfLifeMs = 100) => {
  const out = [];
  for (let s = 0; s < sentences; s++) {
    let last = 0;
    for (let i = 0; i < 40; i++) { last = 0.12 + 0.06 * Math.sin(i + s); out.push([k * last + 0.004, last, 1]); }
    for (let i = 0; i < 15; i++) out.push([k * last * Math.pow(0.5, (i + 1) * 20 / tailHalfLifeMs) + 0.004, 0, 1]);
  }
  return out;
};

test('reference: the echo tail after each sentence never triggers', () => {
  for (const k of [0.3, 0.6, 1.2]) { resetLearnedCoupling(); assert.equal(runRef(new BargeInDetector(), sentencesWithTail(k, 12)), null, `coupling ${k}`); }
});

test('reference: without the hold the same tail would have fired (the 2026-11-26 failure)', () => {
  resetLearnedCoupling();
  assert.notEqual(runRef(new BargeInDetector({ refHoldMs: 1e-6 }), sentencesWithTail(0.6, 12)), null);
});

test('reference: a voice right after a sentence ends is still caught', () => {
  resetLearnedCoupling();
  const voice = []; for (let i = 0; i < 40; i++) voice.push([0.06 + (i % 3 ? 0 : -0.015), 0, 1]);
  const at = runRef(new BargeInDetector(), [...sentencesWithTail(0.3, 2), ...voice]);
  assert.ok(at !== null && at - 2200 <= 600, `triggered at ${at}`);
});

test('rearm after a rejected fire listens again with a higher coupling', () => {
  resetLearnedCoupling();
  const d = new BargeInDetector(); runRef(d, answer(0.3, 100)); const before = d.coupling;
  d.fired = true; d.rearm();
  assert.equal(d.fired, false); assert.ok(d.coupling > before * 1.4, `${before} -> ${d.coupling}`);
});

// Confirmation while playback is paused.
const confirmRun = (c, samples, start = 0) => { let t = start; for (const [rms, n] of samples) for (let i = 0; i < n; i++) { t += 20; const v = c.push(rms, t); if (v) return [v, t - start]; } return [null, t - start]; };

test('confirm: echo that stops with the playback is rejected within 1.35 s', () => {
  const [verdict, ms] = confirmRun(new BargeInConfirm({ startedAt: 0, fireLevel: 0.4, noise: 0.004 }), [[0.2, 8], [0.005, 100]]);
  assert.equal(verdict, 'rejected'); assert.ok(ms <= 1350, `${ms} ms`);
});

test('confirm: a person who keeps talking quietly (0.03 RMS) is confirmed in about half a second', () => {
  const speech = []; for (let i = 0; i < 100; i++) speech.push([i % 4 === 3 ? 0.01 : 0.03, 1]);
  const [verdict, ms] = confirmRun(new BargeInConfirm({ startedAt: 0, fireLevel: 0.3, noise: 0.004 }), speech);
  assert.equal(verdict, 'confirmed'); assert.ok(ms <= 650, `${ms} ms`);
});

test('confirm: room noise and a single click are rejected', () => {
  const noise = []; for (let i = 0; i < 80; i++) noise.push([i === 30 ? 0.3 : 0.006 + (i % 5) * 0.001, 1]);
  assert.equal(confirmRun(new BargeInConfirm({ startedAt: 0, fireLevel: 0.1, noise: 0.005 }), noise)[0], 'rejected');
});

test('carry: freeze keeps only the last part before the fire; unfreeze returns to a rolling pre-roll', () => {
  const c = new PcmCarry({ preMs: 2500 }); const chunk = () => new Int16Array(1600);
  for (let i = 0; i < 25; i++) c.push(chunk(), 16000);
  c.freeze(1200); assert.ok(c.ms <= 1200 && c.ms >= 1100, `${c.ms}`);
  for (let i = 0; i < 40; i++) c.push(chunk(), 16000);
  c.unfreeze(); assert.ok(c.ms <= 2500 && !c.frozen, `${c.ms}`);
  assert.deepEqual(c.take(16000), []);
});

// Owner video 2026-11-29: talking over a loud answer never interrupted it (voice 1.1-1.8x the leakage at the mic).
const overlap = (k, voice, frames) => { const out = []; for (let i = 0; i < frames; i++) { const ref = 0.12 + 0.06 * Math.sin(i * 0.7); const leak = k * ref; out.push([Math.sqrt(leak * leak + voice * voice) + 0.004, ref, 1]); } return out; };

test('soft fire: a voice talking over a loud answer (no gaps) pauses it within ~0.5 s', () => {
  for (const k of [0.4, 1.0, 2.0]) {
    resetLearnedCoupling(); const d = new BargeInDetector();
    const voice = k * 0.12; // as loud as the leakage: 1.15-1.6x the power sum, under the 1.4x-plus-margin hard bar
    const at = runRef(d, [...answer(k, 60), ...overlap(k, voice, 80)]);
    assert.ok(at !== null && at - 1200 <= 500, `coupling ${k}: triggered at ${at}`);
    assert.equal(d.softFire, true, `coupling ${k}: soft path`);
  }
});

test('soft fire: the same answer without a voice never fires', () => {
  for (const k of [0.4, 1.0, 2.0]) { resetLearnedCoupling(); assert.equal(runRef(new BargeInDetector(), overlap(k, 0, 1500)), null, `coupling ${k}`); }
});
