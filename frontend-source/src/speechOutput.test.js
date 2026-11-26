import test from 'node:test';
import assert from 'node:assert/strict';
import { createSpeechOutput } from './speechOutput.js';

class FakeSource { constructor() { this.playbackRate = { value: 1 }; this.started = false; this.stopped = false; } connect() {} start() { this.started = true; } stop() { this.stopped = true; } }
class FakeContext {
  static last = null;
  constructor() { this.state = 'running'; this.currentTime = 0; this.destination = {}; this.sources = []; FakeContext.last = this; }
  async resume() { this.state = 'running'; } async suspend() { this.state = 'suspended'; } async close() { this.state = 'closed'; }
  async decodeAudioData() { return { duration: 1 }; }
  createBufferSource() { const s = new FakeSource(); this.sources.push(s); return s; }
}
const wav = Buffer.from('RIFF').toString('base64');
globalThis.atob ??= (b) => Buffer.from(b, 'base64').toString('binary');

test('plays a chunk, reports started then ended', async () => {
  const reports = []; const out = createSpeechOutput((...a) => reports.push(a), FakeContext);
  await out.handle({ op: 'play', seq: 1, data: wav, rate: 1 });
  assert.deepEqual(reports[0], [1, 'started', 0]); assert.ok(FakeContext.last.sources[0].started);
  FakeContext.last.sources[0].onended();
  assert.deepEqual(reports.at(-1), [1, 'ended', 0]); out.close();
});

test('stop halts playback immediately and never reports ended', async () => {
  const reports = []; const out = createSpeechOutput((...a) => reports.push(a), FakeContext);
  await out.handle({ op: 'play', seq: 2, data: wav });
  const src = FakeContext.last.sources[0];
  out.handle({ op: 'stop', seq: 2 });
  assert.ok(src.stopped); assert.equal(out.playing, false);
  assert.equal(reports.filter((r) => r[1] === 'ended').length, 0); out.close();
});

test('a chunk stopped while decoding never starts', async () => {
  const reports = []; const out = createSpeechOutput((...a) => reports.push(a), FakeContext);
  const pending = out.handle({ op: 'play', seq: 3, data: wav });
  out.handle({ op: 'stop', seq: 3 }); await pending;
  assert.equal(reports.length, 0); out.close();
});

test('blocked audio output reports error so the backend falls back to Qt', async () => {
  class Blocked extends FakeContext { constructor() { super(); this.state = 'suspended'; } async resume() {} }
  const reports = []; const out = createSpeechOutput((...a) => reports.push(a), Blocked);
  await out.handle({ op: 'play', seq: 4, data: wav });
  assert.deepEqual(reports, [[4, 'error', 0]]); out.close();
});

// Barge-in hold: playback pauses while the monitor checks that a person is talking.
const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

test('hold pauses playback; release resumes it, release(false) leaves it paused', async () => {
  const out = createSpeechOutput(() => {}, FakeContext);
  assert.equal(out.hold(), false, 'nothing played yet');
  await out.handle({ op: 'play', seq: 1, data: wav });
  assert.equal(out.hold(), true); assert.equal(FakeContext.last.state, 'suspended'); assert.equal(out.held, true);
  out.release(true); await flush(); assert.equal(FakeContext.last.state, 'running'); assert.equal(out.held, false);
  assert.equal(out.hold(), true); out.release(false); await flush(); assert.equal(FakeContext.last.state, 'suspended');
  out.close();
});

test('a hold in the gap between sentences pauses the next one instead of reporting an error', async () => {
  const reports = []; const out = createSpeechOutput((...a) => reports.push(a), FakeContext);
  await out.handle({ op: 'play', seq: 1, data: wav }); FakeContext.last.sources[0].onended();
  assert.equal(out.hold(), true);
  const next = out.handle({ op: 'play', seq: 2, data: wav }); await flush();
  assert.equal(reports.filter((r) => r[0] === 2).length, 0, 'waits for the verdict');
  out.release(true); await next;
  assert.deepEqual(reports.at(-1), [2, 'started', 0]); assert.equal(reports.filter((r) => r[1] === 'error').length, 0);
  out.close();
});

test('releasing a hold never resumes speech the backend paused', async () => {
  const out = createSpeechOutput(() => {}, FakeContext);
  await out.handle({ op: 'play', seq: 1, data: wav });
  assert.equal(out.hold(), true); out.handle({ op: 'pause', seq: 1 }); out.release(true); await flush();
  assert.equal(FakeContext.last.state, 'suspended');
  out.handle({ op: 'resume', seq: 1 }); await flush(); assert.equal(FakeContext.last.state, 'running');
  out.close();
});

test('level follows what is audible: shifted by output latency and kept through the tail of a sentence', async () => {
  class Loud extends FakeContext {
    constructor() { super(); this.outputLatency = 0.1; }
    async decodeAudioData() { const data = new Float32Array(8000).fill(0.2); return { sampleRate: 16000, duration: 0.5, getChannelData: () => data }; }
  }
  const out = createSpeechOutput(() => {}, Loud); const c = () => Loud.last;
  await out.handle({ op: 'play', seq: 1, data: wav });
  c().currentTime = 0.05; assert.equal(out.level(), 0, 'not audible yet');
  c().currentTime = 0.3; assert.ok(out.level() > 0.19);
  c().sources[0].onended(); c().currentTime = 0.62; assert.ok(out.level() > 0.19, 'tail still audible');
  c().currentTime = 1.2; assert.equal(out.level(), 0);
  out.close();
});
