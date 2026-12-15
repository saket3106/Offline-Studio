// "Hey Studio": a quiet microphone listener that cuts speech into short bursts. Each burst is
// checked on this computer (bridge.checkWakeWord -> local Whisper -> wakeResult event); nothing
// is kept unless the wake phrase was heard. Pure segmentation logic is unit-tested.

const FRAME_MS = 20;

/** Splits a stream of 16-bit PCM blocks into speech bursts. push() returns a burst
 *  {pcm: Int16Array, rate, ms, truncated} when one ends, else null. */
export class WakeSegmenter {
  constructor({ minVoicedMs = 250, maxMs = 7000, preMs = 300, endMs = 400, onsetMs = 100 } = {}) {
    Object.assign(this, { minVoicedMs, maxMs, preMs, endMs, onsetMs });
    this.noise = 0.003; this.pre = []; this.preLen = 0; this.burst = null; this.onset = 0; this.rate = 0; this.skip = false;
  }
  threshold() { return Math.max(0.012, Math.min(0.04, this.noise * 3)); }
  push(pcm, rate) {
    if (!pcm?.length || !rate) return null;
    if (rate !== this.rate) { this.rate = rate; this.pre = []; this.preLen = 0; this.burst = null; this.onset = 0; }
    let energy = 0; for (let i = 0; i < pcm.length; i++) { const x = pcm[i] / 32768; energy += x * x; }
    const rms = Math.sqrt(energy / pcm.length); const ms = 1000 * pcm.length / rate;
    const voiced = rms > (this.burst ? this.threshold() * 0.7 : this.threshold());
    const b = this.burst;
    if (b) {
      b.chunks.push(pcm); b.ms += ms;
      if (voiced) { b.voiced += ms; b.silence = 0; } else b.silence += ms;
      if (b.ms >= this.maxMs) { this.burst = null; this.skip = true; return this.finish(b, true); }
      if (b.silence >= this.endMs) { this.burst = null; return this.finish(b, false); }
      return null;
    }
    if (this.skip) { // after a cut-off burst, wait for silence before the next one
      if (!voiced) { this.onset = 0; this.silence = (this.silence || 0) + ms; if (this.silence >= this.endMs) { this.skip = false; this.silence = 0; } } else this.silence = 0;
      return null;
    }
    this.pre.push(pcm); this.preLen += ms;
    if (voiced) {
      this.onset += ms;
      if (this.onset >= this.onsetMs) {
        this.burst = { chunks: this.pre, ms: this.preLen, voiced: this.onset, silence: 0 };
        this.pre = []; this.preLen = 0; this.onset = 0;
      }
    } else {
      this.onset = 0; this.noise = Math.max(0.001, Math.min(0.008, this.noise * 0.98 + rms * 0.02));
    }
    // Pre-roll: what was said just before the level crossed the threshold (plus the onset itself).
    while (!this.burst && this.preLen - 1000 * this.pre[0].length / rate > this.preMs + this.onset) { this.preLen -= 1000 * this.pre.shift().length / rate; }
    return null;
  }
  finish(b, truncated) {
    if (b.voiced < this.minVoicedMs) return null;
    let total = 0; for (const c of b.chunks) total += c.length;
    const pcm = new Int16Array(total); let o = 0; for (const c of b.chunks) { pcm.set(c, o); o += c.length; }
    return { pcm, rate: this.rate, ms: Math.round(b.ms), truncated };
  }
  reset() { this.pre = []; this.preLen = 0; this.burst = null; this.onset = 0; this.skip = false; }
}

/** Rolling record of the audio after the last burst, so a request spoken while the check runs is not lost. */
export class WakeTail {
  constructor(maxMs = 10000) { this.maxMs = maxMs; this.clear(); }
  clear() { this.chunks = []; this.ms = 0; this.rate = 0; }
  push(pcm, rate) {
    if (rate !== this.rate) this.clear(); this.rate = rate;
    this.chunks.push(pcm); this.ms += 1000 * pcm.length / rate;
    while (this.ms > this.maxMs && this.chunks.length > 1) this.ms -= 1000 * this.chunks.shift().length / rate;
  }
}

/** Splits audio into ~100 ms chunks for the Live Voice capture's carry. */
export function chunkPcm(pcm, rate) {
  const size = Math.max(800, Math.round(rate * 0.1)); const out = [];
  for (let i = 0; i < pcm.length; i += size) out.push(pcm.slice(i, i + size));
  return out;
}

export function pcmToBase64(pcm) {
  const bytes = new Uint8Array(pcm.buffer, pcm.byteOffset, pcm.byteLength); let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

/** Opens the microphone (echo cancellation on) and calls onBurst(burst) for each speech burst.
 *  Resolves to {stop(), take(), alive()}: take() returns and clears the audio recorded since the last burst;
 *  alive() is false once audio has stopped arriving or the microphone track has ended or gone muted. */
export async function startWakeListener({ deviceId = "", onBurst, onError } = {}) {
  // No automatic gain control (DECISIONS 2026-12-01): on Windows, Chromium's AGC moves the Windows microphone level
  // itself. This listener runs all day, so the owner's mic array kept sliding down to 51% and 30%, and quiet bursts
  // then stayed under the segmenter's threshold. Live Voice and barge-in already open the mic without it.
  const audio = { channelCount: { ideal: 1 }, sampleRate: { ideal: 16000 }, echoCancellation: true, noiseSuppression: true, autoGainControl: false };
  if (deviceId) audio.deviceId = { exact: deviceId };
  const stream = await navigator.mediaDevices.getUserMedia({ audio, video: false });
  const Context = window.AudioContext || window.webkitAudioContext;
  let context; try { context = new Context({ sampleRate: 16000, latencyHint: "playback" }); } catch { try { context = new Context({ latencyHint: "playback" }); } catch (error) { stream.getTracks().forEach((t) => t.stop()); throw error; } }
  const segmenter = new WakeSegmenter(); const tail = new WakeTail();
  let stopped = false, node = null, sink = null, url = null;
  let source; try { source = context.createMediaStreamSource(stream); } catch (error) { stream.getTracks().forEach((t) => t.stop()); context.close().catch(() => {}); throw error; }
  const debug = { startedAt: performance.now(), bursts: 0, rate: context.sampleRate };
  try { window.__offlineWake = debug; } catch { /* diagnostics only */ }
  try {
    const code = `class WakePcm extends AudioWorkletProcessor{constructor(){super();this.block=Math.round(sampleRate*${FRAME_MS / 1000});this.n=0;this.pcm=new Int16Array(this.block)}
      process(inputs){const ch=inputs[0]&&inputs[0][0];if(ch){for(let i=0;i<ch.length;i++){const v=Math.max(-1,Math.min(1,ch[i]));this.pcm[this.n]=v<0?Math.round(v*32768):Math.round(v*32767);if(++this.n>=this.block){const p=this.pcm;this.port.postMessage(p.buffer,[p.buffer]);this.pcm=new Int16Array(this.block);this.n=0}}}return true}}
      registerProcessor("wake-pcm",WakePcm);`;
    url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
    await context.audioWorklet.addModule(url);
    node = new AudioWorkletNode(context, "wake-pcm", { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1, channelCountMode: "explicit" });
    sink = context.createGain(); sink.gain.value = 0;
    node.port.onmessage = (event) => {
      if (stopped) return;
      debug.frames = (debug.frames || 0) + 1; debug.lastFrameAt = performance.now();
      const pcm = new Int16Array(event.data); const rate = context.sampleRate;
      const burst = segmenter.push(pcm, rate);
      if (segmenter.burst) tail.clear(); else tail.push(pcm, rate);
      if (burst) { debug.bursts++; debug.lastMs = burst.ms; tail.clear(); try { onBurst?.(burst); } catch { /* listener only */ } }
    };
    source.connect(node); node.connect(sink); sink.connect(context.destination);
    // A blocked autoplay policy never settles resume(): bound the wait, the graph starts when allowed.
    if (context.state === "suspended") await Promise.race([context.resume().catch(() => {}), new Promise((resolve) => setTimeout(resolve, 800))]);
  } catch (error) {
    stream.getTracks().forEach((t) => t.stop()); context.close().catch(() => {}); if (url) URL.revokeObjectURL(url);
    throw error;
  }
  const track = stream.getAudioTracks()[0];
  track?.addEventListener?.("ended", () => { if (!stopped) onError?.(new Error("The microphone was disconnected.")); });
  return {
    rate: context.sampleRate,
    alive(now = performance.now(), quietMs = 6000) {
      if (stopped || !track || track.readyState === "ended" || track.muted) return false;
      return now - (debug.lastFrameAt || debug.startedAt) < quietMs;
    },
    take() { const chunks = tail.chunks; const rate = tail.rate; tail.clear(); return { chunks, rate }; },
    stop() {
      if (stopped) return; stopped = true;
      try { node.port.onmessage = null; node.disconnect(); sink.disconnect(); source.disconnect(); } catch { /* gone */ }
      if (url) URL.revokeObjectURL(url);
      stream.getTracks().forEach((t) => t.stop()); context.close().catch(() => {});
    },
  };
}

/** Short two-note chime played in the page (heard, not fed back: the wake listener is stopped first). */
export function playChime(kind = "wake") {
  try {
    const Context = window.AudioContext || window.webkitAudioContext; const ctx = new Context();
    const notes = kind === "wake" ? [660, 880] : [880, 587];
    const gain = ctx.createGain(); gain.connect(ctx.destination); const t0 = ctx.currentTime + 0.01;
    gain.gain.setValueAtTime(0, t0); gain.gain.linearRampToValueAtTime(0.08, t0 + 0.02); gain.gain.exponentialRampToValueAtTime(0.0005, t0 + 0.36);
    notes.forEach((f, i) => { const o = ctx.createOscillator(); o.type = "sine"; o.frequency.value = f; o.connect(gain); o.start(t0 + i * 0.11); o.stop(t0 + 0.38); });
    setTimeout(() => ctx.close().catch(() => {}), 700);
  } catch { /* sound is a courtesy */ }
}

/** How long to wait before reopening the wake microphone after it failed or went quiet: 2 s, 4 s, 8 s ... 30 s.
 *  Before this, a disconnect (sleep/resume, a driver reset, another app taking the device) left "Hey Studio" deaf
 *  until the setting was turned off and on again. */
export function wakeRetryDelay(attempt) {
  return Math.min(30000, 2000 * 2 ** Math.max(0, Math.min(10, attempt | 0)));
}
// How often the wake microphone is checked for audio still arriving.
export const WAKE_WATCHDOG_MS = 5000;

/** Follow-up window: after an answer, end the wake session if the person says nothing for this long. */
export const WAKE_FOLLOW_UP_MS = 8000;
/** What the follow-up timer does when it fires: milliseconds until the next look, "exit", or null (nothing to wait for).
 *  A call stays open while its PC task works (the microphone listens for "stop" and "cancel"); a question or a paused
 *  task does not hold it open. */
export function wakeFollowUp(live, speech, task) {
  if (!live?.active || !live.wake || live.state !== "listening") return null;
  if (speech) return 1500;
  return task?.voice && ["planning", "running"].includes(task.state) ? WAKE_FOLLOW_UP_MS : "exit";
}
// How long a wake-word session may show an error before it ends and "Hey Studio" listens again.
export const WAKE_ERROR_END_MS = 3000;
// How long a Live Voice turn waits for the previous sentence to finish transcribing before it clears it.
export const LIVE_START_WAIT_MS = 15000;

// Owner video 2026-11-29: "Hey Studio" was said four times before a call opened. While one burst was
// checked, a single pending slot kept only the newest burst, so a 7 s noise burst could replace the
// short one that held the phrase. Keep a few, and drop cut-off (truncated) bursts first.
export const WAKE_QUEUE_MAX = 3;
export function queueWakeBurst(queue, burst, max = WAKE_QUEUE_MAX) {
  const next = [...(queue || []), burst];
  while (next.length > max) {
    const cut = next.findIndex(item => item.truncated);
    next.splice(cut >= 0 ? cut : 0, 1);
  }
  return next;
}
