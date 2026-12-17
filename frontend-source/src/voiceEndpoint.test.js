// Live voice turn-taking (2026-11-28): chosen pause length, sensitivity, push-to-talk.
import test from 'node:test';
import assert from 'node:assert/strict';
import {SpeechEndpoint, endpointOptions, END_SILENCE_CHOICES, END_SILENCE_MS} from './voiceCapture.js';

const RATE = 16000, BLOCK = 1600; // 100 ms blocks, like the capture worklet
const block = (amp) => { const pcm = new Int16Array(BLOCK); for (let i = 0; i < BLOCK; i++) pcm[i] = Math.round(Math.sin(i / 5) * amp * 32767); return pcm; };
// Feeds `speechMs` of voice then silence; returns how many ms of silence passed before `finish`.
function silenceUntilFinish(endpoint, { speechMs = 800, amp = 0.2, maxSilenceMs = 3000 } = {}) {
  let now = 0, r;
  for (let t = 0; t < 500; t += 100) { endpoint.push(block(0), RATE, now); now += 100; } // room settles
  for (let t = 0; t < speechMs; t += 100) { r = endpoint.push(block(amp), RATE, now); now += 100; assert.equal(r.finish, false); }
  for (let t = 100; t <= maxSilenceMs; t += 100) { r = endpoint.push(block(0), RATE, now); if (r.finish) return t; now += 100; }
  return null;
}

test('defaults keep the measured 700 ms pause', () => {
  assert.deepEqual(endpointOptions({}), { endSilenceMs: END_SILENCE_MS, thresholdScale: 1 });
  const ms = silenceUntilFinish(new SpeechEndpoint());
  assert.ok(ms >= 700 && ms <= 800, `ended after ${ms} ms`);
});

test('quick and patient change how long a pause ends the turn', () => {
  const quick = silenceUntilFinish(new SpeechEndpoint(endpointOptions({ voice_end_silence: 'quick' })));
  const patient = silenceUntilFinish(new SpeechEndpoint(endpointOptions({ voice_end_silence: 'patient' })));
  assert.ok(quick >= END_SILENCE_CHOICES.quick && quick < 700, `quick ${quick}`);
  assert.ok(patient >= END_SILENCE_CHOICES.patient && patient <= 1200, `patient ${patient}`);
});

test('an unknown choice falls back to the default and values are clamped', () => {
  assert.equal(endpointOptions({ voice_end_silence: 'forever' }).endSilenceMs, END_SILENCE_MS);
  assert.equal(new SpeechEndpoint({ endSilenceMs: 50 }).endSilenceMs, 300);
  assert.equal(new SpeechEndpoint({ endSilenceMs: 99999 }).endSilenceMs, 2000);
});

test('sensitivity: quiet speech counts on Low and is ignored on High', () => {
  const quiet = 0.022; // just above the default 0.012 floor in RMS terms after the sine factor
  const low = new SpeechEndpoint(endpointOptions({ voice_vad_sensitivity: 'low' }));
  const high = new SpeechEndpoint(endpointOptions({ voice_vad_sensitivity: 'high' }));
  let now = 0, lowSpeech = false, highSpeech = false;
  for (let t = 0; t < 600; t += 100) { lowSpeech = low.push(block(quiet), RATE, now).speech || lowSpeech; highSpeech = high.push(block(quiet), RATE, now).speech || highSpeech; now += 100; }
  assert.equal(lowSpeech, true);
  assert.equal(highSpeech, false);
});

test('push-to-talk: silence never ends a held turn; letting go ends it at once', () => {
  const e = new SpeechEndpoint();
  e.hold(true);
  let now = 0, r;
  for (let t = 0; t < 600; t += 100) { r = e.push(block(0.2), RATE, now); now += 100; }
  for (let t = 0; t < 3000; t += 100) { r = e.push(block(0), RATE, now); now += 100; assert.equal(r.finish, false); assert.equal(r.discard, false); }
  e.hold(false);
  r = e.push(block(0), RATE, now);
  assert.equal(r.finish, true);
  assert.equal(e.released, false, 'the release is used up by the turn it ended');
});

test('push-to-talk: letting go before any speech does not send an empty turn', () => {
  const e = new SpeechEndpoint();
  e.hold(true); e.hold(false);
  let r = e.push(block(0), RATE, 0);
  assert.equal(r.finish, false);
  // Speech that starts afterwards follows the normal pause rule, not the old release.
  let now = 100;
  for (let t = 0; t < 400; t += 100) { r = e.push(block(0.2), RATE, now); now += 100; assert.equal(r.finish, false); }
});

// 2026-11-29: a steady fan / TV sound above the noise threshold kept turns open for 22 s and 149 s.
test('steady room sound well below the speaking level still ends the turn', () => {
  const e = new SpeechEndpoint();
  let now = 0, r;
  for (let t = 0; t < 500; t += 100) { e.push(block(0), RATE, now); now += 100; }
  for (let t = 0; t < 1500; t += 100) { r = e.push(block(0.2), RATE, now); now += 100; assert.equal(r.finish, false); }
  let ended = null;
  for (let t = 100; t <= 3000; t += 100) { r = e.push(block(0.03), RATE, now); now += 100; if (r.finish) { ended = t; break; } }
  assert.ok(ended !== null && ended <= 900, `ended after ${ended} ms of fan noise`);
});

test('speech at a normal level keeps the turn open; quieter trailing words still count', () => {
  const e = new SpeechEndpoint();
  let now = 0, r;
  for (let t = 0; t < 500; t += 100) { e.push(block(0), RATE, now); now += 100; }
  for (let t = 0; t < 1000; t += 100) { r = e.push(block(0.2), RATE, now); now += 100; }
  for (let t = 0; t < 1500; t += 100) { r = e.push(block(0.08), RATE, now); now += 100; assert.equal(r.finish, false); }
});

test('no turn runs longer than 30 s', () => {
  const e = new SpeechEndpoint();
  let now = 0, r, ended = null;
  for (let t = 0; t < 500; t += 100) { e.push(block(0), RATE, now); now += 100; }
  for (let t = 0; t <= 40000; t += 100) { r = e.push(block(0.2), RATE, now); if (r.finish) { ended = t; break; } now += 100; }
  assert.ok(ended !== null && ended >= 29000 && ended <= 30500, `capped at ${ended}`);
  const held = new SpeechEndpoint(); held.hold(true); now = 0; let finished = false;
  for (let t = 0; t <= 35000; t += 100) { r = held.push(block(0.2), RATE, now); now += 100; if (r.finish) finished = true; }
  assert.equal(finished, false, 'push-to-talk while held is never cut');
});

test('an unfinished sentence gets one longer pause, and the next one is normal again', () => {
  const loud = new Int16Array(1600).fill(9000), quiet = new Int16Array(1600), endpoint = new SpeechEndpoint();
  let now = 0; const feed = (pcm, times) => { let last; for (let i = 0; i < times; i++) { now += 100; last = endpoint.push(pcm, 16000, now); if (last.finish) return true; } return last.finish; };
  endpoint.wait(1700); assert.equal(endpoint.holdMs, 0, 'nothing was said yet');
  assert.equal(feed(loud, 8), false); assert.equal(feed(quiet, 4), false);
  endpoint.wait(1700);
  assert.equal(feed(quiet, 10), false, 'waits past 0.7 s');
  assert.equal(feed(loud, 5), false); assert.equal(endpoint.holdMs, 0);
  // Who has just paused to think keeps the longer pause of long speech (1.2 s), not the 1.7 s of the unfinished sentence.
  assert.equal(feed(quiet, 11), false); assert.equal(feed(quiet, 2), true);
});

// 2026-12-17, the owner's own voice: pauses of 0.8 to 1.2 s cut one sentence into four turns and each piece was misheard.
test('a thinking pause inside a long sentence does not cut it; a short command still ends quickly', () => {
  const long = silenceUntilFinish(new SpeechEndpoint(), { speechMs: 3500 });
  const short = silenceUntilFinish(new SpeechEndpoint(), { speechMs: 1500 });
  assert.ok(long >= 1200 && long <= 1300, `long ${long}`);
  assert.ok(short >= 700 && short <= 800, `short ${short}`);
});
