// Stop / interrupt fade out over 60 ms instead of cutting; a replacing sentence never overlaps (2026-11-28).
import test from 'node:test';
import assert from 'node:assert/strict';
import { createSpeechOutput } from './speechOutput.js';

class FakeParam { constructor() { this.value = 1; this.ramps = []; } cancelScheduledValues() {} setValueAtTime(v) { this.value = v; } linearRampToValueAtTime(v, t) { this.ramps.push([v, t]); } }
class FakeGain { constructor() { this.gain = new FakeParam(); } connect() {} }
class FakeSource { constructor() { this.playbackRate = { value: 1 }; this.stopAt = null; } connect() {} start() {} stop(t) { this.stopAt = t ?? 'now'; } }
class FakeContext {
  static last = null;
  constructor() { this.state = 'running'; this.currentTime = 2; this.destination = {}; this.sources = []; this.gains = []; FakeContext.last = this; }
  async resume() { this.state = 'running'; } async suspend() { this.state = 'suspended'; } async close() { this.state = 'closed'; }
  async decodeAudioData() { return { duration: 1 }; }
  createBufferSource() { const s = new FakeSource(); this.sources.push(s); return s; }
  createGain() { const g = new FakeGain(); this.gains.push(g); return g; }
}
const wav = Buffer.from('RIFF').toString('base64');
globalThis.atob ??= (b) => Buffer.from(b, 'base64').toString('binary');

test('stop fades the voice out and stops just after the fade', async () => {
  const out = createSpeechOutput(() => {}, FakeContext);
  await out.handle({ op: 'play', seq: 1, data: wav });
  out.handle({ op: 'stop', seq: 1 });
  const c = FakeContext.last;
  assert.deepEqual(c.gains[0].gain.ramps, [[0, 2.06]]);
  assert.equal(c.sources[0].stopAt, 2.07);
  assert.equal(out.playing, false);
  out.close();
});

test('the next sentence replaces the previous one without a fade, so voices never overlap', async () => {
  const out = createSpeechOutput(() => {}, FakeContext);
  await out.handle({ op: 'play', seq: 1, data: wav });
  await out.handle({ op: 'play', seq: 2, data: wav });
  const c = FakeContext.last;
  assert.equal(c.sources[0].stopAt, 'now');
  assert.deepEqual(c.gains[0].gain.ramps, []);
  out.close();
});
