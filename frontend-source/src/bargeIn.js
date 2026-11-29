// Barge-in: while the assistant speaks, a lightweight level monitor (no transcription)
// listens for the user talking over playback and triggers the existing interrupt.
// TTS plays through Qt (outside Chromium), so the browser's echo canceller does not
// remove speaker leakage: the detector learns and tracks the leakage level itself.

const percentile = (values, p) => { const s = [...values].sort((a, b) => a - b); return s.length ? s[Math.min(s.length - 1, Math.floor(p * s.length))] : 0; };

// Speaker-to-microphone coupling learned during this app session (mic level / playback level), so
// each new spoken answer starts calibrated instead of relearning it. Conservative until learned.
let learnedCoupling = null, learnedDevice = null;
export const resetLearnedCoupling = () => { learnedCoupling = null; };

/** Pure decision logic, unit-tested. Feed RMS samples (0..1) with timestamps in ms.
 *  With `ref` (the level the page is playing right now, 0..1) the threshold follows the assistant's
 *  own loudness: k·ref·ratio while it speaks, and only the room-noise floor in the gaps between
 *  words and sentences. Without it (Qt playback), the older leakage envelope is used.
 *  Measured 2026-11-08: the reference-free rule needed ≥0.035 RMS and ≥2.2× leakage, while the
 *  capture VAD counts speech from 0.012-0.024; QA had boosted the interrupting voice 3× to pass. */
export class BargeInDetector {
  constructor({ floor = 0.035, ratio = 2.2, sustainMs = 250, calibrateMs = 500, maxEcho = 0.2, halfLifeMs = 3000,
    refFloor = 0.012, refRatio = 1.4, initialCoupling = 1.5, maxCoupling = 4, refHoldMs = 250, softRatio = 1.15, softSustainMs = 300 } = {}) {
    Object.assign(this, { floor, ratio, sustainMs, calibrateMs, maxEcho, halfLifeMs, refFloor, refRatio, initialCoupling, maxCoupling, refHoldMs, softRatio, softSustainMs });
    this.reset();
  }
  reset() { this.started = null; this.last = null; this.samples = []; this.echo = 0; this.speechMs = 0; this.fired = false; this.softMs = 0; this.softFire = false;
    this.ref = null; this.refHold = 0; this.softHold = 0; this.noise = 0.004; this.coupling = learnedCoupling ?? this.initialCoupling; this.couplingSamples = []; }
  /** After a fire that turned out to be the assistant's own voice: listen again, less sensitive to it. */
  rearm(factor = 1.5) {
    this.fired = false; this.speechMs = 0; this.softMs = 0; this.softFire = false;
    if (this.ref !== null) { this.coupling = Math.min(this.maxCoupling, Math.max(0.05, this.coupling) * factor); learnedCoupling = this.coupling; }
    else this.echo = Math.min(this.maxEcho, Math.max(this.echo, this.floor) * factor);
  }
  get threshold() {
    if (this.ref === null) return Math.max(this.floor, Math.min(this.maxEcho, this.echo) * this.ratio);
    return Math.max(this.refFloor, this.noise * 3.5, this.coupling * this.ref * this.refRatio + this.noise * 2);
  }
  /** Returns true exactly once, when sustained speech above the speaker-leakage level is detected. */
  push(rms, now, ref = null) {
    if (this.fired) return false;
    if (this.started === null) this.started = now;
    const dt = this.last === null ? 0 : Math.max(0, now - this.last); this.last = now;
    this.ref = Number.isFinite(ref) ? Math.max(0, ref) : null;
    if (this.ref !== null) return this.pushWithReference(rms, now, dt);
    if (now - this.started < this.calibrateMs) { this.samples.push(rms); this.echo = percentile(this.samples, 0.9); return false; }
    // Leakage envelope: decays slowly, follows playback that stays below the threshold.
    this.echo *= Math.pow(0.5, dt / this.halfLifeMs);
    // Speech dips between syllables, so "continuously above" never held in real tests
    // (peaks 0.68 vs threshold 0.04 without firing). Accumulate loud time instead: loud
    // frames add, quiet frames take it back at half speed; isolated clicks cannot add up.
    const step = Math.min(dt, 60);
    if (rms > this.threshold) {
      this.speechMs += step;
      if (this.speechMs >= this.sustainMs) { this.fired = true; return true; }
    } else {
      this.speechMs = Math.max(0, this.speechMs - step * 0.5);
      if (this.speechMs === 0) this.echo = Math.max(this.echo, rms);
    }
    return false;
  }
  pushWithReference(rms, now, dt) {
    // The room and the output device keep sounding after a sentence's samples end (reverb, speaker and
    // driver latency), while the reference drops to 0 at once: the threshold then fell to the noise
    // floor and the tail fired barge-in (peaks 0.15-0.53 at ref 0, measured 2026-11-26). The reference
    // used for the threshold therefore decays with a short half-life instead of vanishing.
    const live = this.ref; this.refHold = Math.max(live, (this.refHold || 0) * Math.pow(0.5, dt / this.refHoldMs));
    // The soft check below follows the playback level closely (100 ms half-life) instead of the 250 ms hold.
    this.softHold = Math.max(live, (this.softHold || 0) * Math.pow(0.5, dt / 100));
    const ref = this.ref = Math.max(live, this.refHold); const playing = live > 0.03; const echoPart = Math.max(0, rms - this.noise);
    if (now - this.started < this.calibrateMs) {
      // Learn the coupling from the first half second of playback (the user rarely speaks this early).
      if (playing) { this.couplingSamples.push(echoPart / live); this.coupling = Math.min(this.maxCoupling, Math.max(learnedCoupling ?? 0, percentile(this.couplingSamples, 0.9))); }
      else if (ref < 0.005) this.noise = Math.min(0.02, Math.max(0.001, this.noise * 0.9 + rms * 0.1));
      return false;
    }
    const step = Math.min(dt, 60); const threshold = this.threshold; const expected = this.coupling * ref + this.noise;
    // Talking over a loud answer (owner video 2026-11-29: the mic heard the voice at 1.1-1.8x the
    // expected leakage, never at the 1.4x-plus-margin hard bar): frames clearly above the leakage the
    // answer explains add up on their own. This soft fire only pauses the answer: BargeInConfirm then
    // stops it only if the person keeps talking in the silence, so a false soft fire is a short pause.
    if (rms > Math.max(this.refFloor, (this.coupling * this.softHold + this.noise) * this.softRatio)) {
      this.softMs += step;
      if (this.softMs >= this.softSustainMs) { this.fired = true; this.softFire = true; return true; }
    } else this.softMs = Math.max(0, this.softMs - step * 0.25);
    if (rms > threshold) {
      this.speechMs += step;
      if (this.speechMs >= this.sustainMs) { this.fired = true; this.softFire = false; return true; }
      return false;
    }
    // Overlapped speech is partly masked by playback: frames that are above the expected leakage
    // but below the threshold drain slowly; frames that look like plain leakage drain at half speed.
    const ambiguous = playing && rms > expected * 1.2;
    this.speechMs = Math.max(0, this.speechMs - step * (ambiguous ? 0.15 : 0.5));
    if (this.speechMs === 0 && !ambiguous) {
      if (playing) {
        // Leakage envelope on the coupling: only frames consistent with leakage update it, so the
        // user's quiet speech cannot ratchet it up; relaxes slowly.
        // It may rise by at most 15 %/s: a voice over the answer looked like leakage to this rule and drove
        // the coupling (and the bar) up while the person spoke (owner session 2026-11-29: 0.4 -> 2.0).
        const decayed = this.coupling * Math.pow(0.5, dt / (this.halfLifeMs * 3));
        this.coupling = Math.min(this.maxCoupling, Math.max(decayed, Math.min(echoPart / live, this.coupling * (1 + 0.15 * dt / 1000))));
        learnedCoupling = Math.max(0.05, this.coupling);
      } else if (ref < 0.005) this.noise = Math.min(0.02, Math.max(0.001, this.noise * 0.97 + rms * 0.03));
    }
    return false;
  }

}

/** Linear resampling of 16-bit PCM (the capture context may run at another rate than the monitor). */
export function resampleInt16(pcm, from, to) {
  if (!from || !to || from === to || !pcm.length) return Int16Array.from(pcm);
  const length = Math.max(1, Math.round(pcm.length * to / from)); const out = new Int16Array(length); const step = from / to;
  for (let i = 0; i < length; i++) { const x = i * step, j = Math.floor(x), f = x - j; const a = pcm[Math.min(j, pcm.length - 1)], b = pcm[Math.min(j + 1, pcm.length - 1)]; out[i] = Math.round(a + (b - a) * f); }
  return out;
}

/** Barge-in audio carry: the monitor records a rolling 2 s pre-roll (detection can lag speech onset by ~1 s) while the answer plays.
 *  When the user interrupts, it freezes (keeps everything from just before their first word)
 *  and keeps recording until the next turn's capture starts, so those words reach transcription. */
export class PcmCarry {
  constructor({ preMs = 2500, maxMs = 12000 } = {}) { Object.assign(this, { preMs, maxMs }); this.chunks = []; this.ms = 0; this.rate = 0; this.frozen = false; this.taken = false; }
  push(pcm, rate) {
    if (this.taken || !pcm?.length || !rate) return;
    if (rate !== this.rate) { if (this.frozen && this.rate) return; this.chunks = []; this.ms = 0; this.rate = rate; }
    if (this.frozen && this.ms >= this.maxMs) return;
    this.chunks.push(pcm); this.ms += 1000 * pcm.length / rate;
    if (!this.frozen) while (this.ms > this.preMs && this.chunks.length > 1) { const c = this.chunks.shift(); this.ms -= 1000 * c.length / rate; }
  }
  /** Stops trimming. With keepMs, first drops audio older than keepMs (the assistant's voice before the
   *  user's first word would otherwise be transcribed as theirs). */
  freeze(keepMs = Infinity) {
    while (this.ms > keepMs && this.chunks.length > 1) { const c = this.chunks.shift(); this.ms -= 1000 * c.length / this.rate; }
    this.frozen = true;
  }
  /** A fire that was not the user: go back to a rolling pre-roll. */
  unfreeze() {
    if (this.taken) return; this.frozen = false;
    while (this.ms > this.preMs && this.chunks.length > 1) { const c = this.chunks.shift(); this.ms -= 1000 * c.length / this.rate; }
  }
  /** Returns the carried audio once, as ~100 ms Int16Array chunks at targetRate ([] unless frozen). */
  take(targetRate) {
    if (!this.frozen || this.taken) return [];
    this.taken = true;
    const total = this.chunks.reduce((n, c) => n + c.length, 0); const all = new Int16Array(total); let o = 0;
    for (const c of this.chunks) { all.set(c, o); o += c.length; }
    this.chunks = [];
    const pcm = resampleInt16(all, this.rate, targetRate || this.rate); const size = Math.max(800, Math.round((targetRate || this.rate) * 0.1)); const out = [];
    for (let i = 0; i < pcm.length; i += size) out.push(pcm.slice(i, i + size));
    return out;
  }
}

/** Monitors a microphone stream (shared or its own); returns stop(). Calls onBargeIn({detectedAt, threshold, echo}).
 *  With a PcmCarry, also records audio (worklet engine only) and freezes it when barge-in fires. */
/** Confirms a fire while playback is paused: the assistant's own voice stops with it, a person keeps talking.
 *  Pure, unit-tested. push() returns "confirmed", "rejected" or null (still listening). */
export class BargeInConfirm {
  constructor({ startedAt, fireLevel = 0, noise = 0.004, settleMs = 220, windowMs = 1000, needMs = 150 } = {}) {
    // With playback paused the echo is gone after the settle time, so the bar only has to clear room noise:
    // a quiet speaking voice is ~0.03 RMS at the microphone (capture VAD counts speech from 0.012).
    Object.assign(this, { startedAt, settleMs, windowMs, needMs, last: startedAt, voicedMs: 0,
      threshold: Math.max(0.015, noise * 4, Math.min(0.025, fireLevel * 0.2)) });
  }
  push(rms, now) {
    const dt = Math.min(60, Math.max(0, now - this.last)); this.last = now; const age = now - this.startedAt;
    if (age < this.settleMs) return null; // the room and the output device are still ringing out
    if (rms > this.threshold) this.voicedMs += dt; else this.voicedMs = Math.max(0, this.voicedMs - dt * 0.25);
    if (this.voicedMs >= this.needMs) return "confirmed";
    return age >= this.settleMs + this.windowMs ? "rejected" : null;
  }
}

/** `reference()` returns the level the page is playing now (0..1), or null when speech is not played by the page.
 *  With page playback, `onHold()` pauses it when the detector fires and returns true if it did; the fire then
 *  becomes a barge-in only if speech continues in the silence (`onRelease(resume)` ends the pause either way).
 *  Measured 2026-11-26: without this, the read-aloud tail alone stopped answers mid-sentence and Whisper
 *  turned the echo into "Thank you." turns. Qt playback cannot be paused here and keeps the direct path. */
export async function startBargeInMonitor({ stream = null, deviceId = "", onBargeIn, detector = new BargeInDetector(), carry = null, reference = null,
  onHold = null, onRelease = null, carryKeepMs = 1200 } = {}) {
  let owned = null;
  if (!stream) {
    const audio = { echoCancellation: true, noiseSuppression: true, autoGainControl: false, channelCount: { ideal: 1 } };
    if (deviceId) audio.deviceId = { exact: deviceId };
    stream = owned = await navigator.mediaDevices.getUserMedia({ audio, video: false });
  }
  // The speaker-to-microphone coupling belongs to one microphone: a different device starts uncalibrated.
  const deviceKey = stream.getAudioTracks?.()[0]?.getSettings?.().deviceId || deviceId || "";
  if (learnedDevice !== null && learnedDevice !== deviceKey) { resetLearnedCoupling(); detector.reset?.(); }
  learnedDevice = deviceKey;
  const Context = window.AudioContext || window.webkitAudioContext;
  let context, source;
  try {
    // 16 kHz matches the capture context, so carried audio usually needs no resampling.
    try { context = new Context({ sampleRate: 16000, latencyHint: "interactive" }); } catch { context = new Context({ latencyHint: "interactive" }); }
    source = context.createMediaStreamSource(stream);
  } catch (error) {
    owned?.getTracks().forEach((t) => t.stop()); try { context?.close?.()?.catch?.(() => {}); } catch { /* never opened */ }
    throw error;
  }
  let stopped = false, timer = null, node = null, sink = null, workletUrl = null;
  if (context.state === "suspended") context.resume().catch(() => {});
  // QA diagnostics (read through DevTools): levels the detector saw during playback.
  const debug = { startedAt: performance.now(), samples: 0, peak: 0, threshold: 0, echo: 0, contextState: context.state, fired: false, engine: "" };
  try { (window.__offlineBargeInDebug ||= []).push(debug); if (window.__offlineBargeInDebug.length > 20) window.__offlineBargeInDebug.shift(); } catch { /* diagnostics only */ }
  let confirm = null;
  const bargeIn = (now, extra = {}) => { debug.fired = true; onBargeIn?.({ detectedAt: now, threshold: detector.threshold, echo: detector.echo, ...extra }); };
  const onLevel = (rms) => {
    if (stopped) return;
    const now = performance.now();
    if (confirm) {
      const verdict = confirm.push(rms, now); debug.confirmPeak = Math.max(debug.confirmPeak || 0, +rms.toFixed(4));
      if (!verdict) return;
      const held = confirm; confirm = null;
      if (verdict === "confirmed") { debug.confirmed = (debug.confirmed || 0) + 1; onRelease?.(false); bargeIn(now, { confirmedAfterMs: Math.round(now - held.startedAt) }); }
      else { debug.rejected = (debug.rejected || 0) + 1; carry?.unfreeze(); detector.rearm(); onRelease?.(true); }
      return;
    }
    let ref = null; try { ref = reference ? reference() : null; } catch { ref = null; }
    const fired = detector.push(rms, now, ref);
    debug.samples++; debug.peak = Math.max(debug.peak, +rms.toFixed(4)); debug.threshold = +detector.threshold.toFixed(4); debug.echo = +detector.echo.toFixed(4); debug.contextState = context.state;
    if (fired) debug.soft = !!detector.softFire;
    debug.ref = ref === null ? null : +ref.toFixed(4); debug.coupling = +detector.coupling.toFixed(3); debug.noise = +detector.noise.toFixed(4); if (ref !== null) debug.refFrames = (debug.refFrames || 0) + 1;
    if (!fired) return;
    carry?.freeze(carryKeepMs); debug.fireLevel = +rms.toFixed(4); debug.fireRef = debug.ref;
    let paused = false; if (ref !== null && onHold) { try { paused = onHold() === true; } catch { paused = false; } }
    if (paused) confirm = new BargeInConfirm({ startedAt: now, fireLevel: rms, noise: detector.noise });
    else if (detector.softFire) { debug.softSkipped = (debug.softSkipped || 0) + 1; carry?.unfreeze(); detector.fired = false; detector.softMs = 0; detector.softFire = false; }
    else bargeIn(now);
  };
  // Levels are measured on the audio thread: page timers are throttled to ~1/s while the
  // window is hidden (e.g. the user is in a game), audio-thread messages are not.
  try {
    if (!context.audioWorklet) throw new Error("no audio worklet");
    // Each 20 ms block posts its level and its 16-bit PCM (kept only by the carry).
    const code = `class BargeInLevel extends AudioWorkletProcessor{constructor(){super();this.sum=0;this.n=0;this.block=Math.round(sampleRate*0.02);this.pcm=new Int16Array(this.block)}
      process(inputs){const ch=inputs[0]&&inputs[0][0];if(ch){for(let i=0;i<ch.length;i++){const v=Math.max(-1,Math.min(1,ch[i]));this.pcm[this.n]=v<0?Math.round(v*32768):Math.round(v*32767);this.sum+=v*v;if(++this.n>=this.block){const pcm=this.pcm;this.port.postMessage({rms:Math.sqrt(this.sum/this.n),pcm:pcm.buffer},[pcm.buffer]);this.pcm=new Int16Array(this.block);this.sum=0;this.n=0}}}return true}}
      registerProcessor("barge-in-level",BargeInLevel);`;
    workletUrl = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
    await context.audioWorklet.addModule(workletUrl);
    node = new AudioWorkletNode(context, "barge-in-level", { numberOfInputs: 1, numberOfOutputs: 1, channelCount: 1, channelCountMode: "explicit" });
    sink = context.createGain(); sink.gain.value = 0; // keep the graph pulled without making sound
    node.port.onmessage = (event) => { const d = event.data; if (typeof d === "number") { onLevel(d); return; } if (!stopped && d?.pcm) carry?.push(new Int16Array(d.pcm), context.sampleRate); onLevel(d.rms); };
    debug.rate = context.sampleRate;
    source.connect(node); node.connect(sink); sink.connect(context.destination);
    debug.engine = "worklet";
  } catch {
    const analyser = context.createAnalyser(); analyser.fftSize = 1024; source.connect(analyser);
    const buffer = new Float32Array(analyser.fftSize);
    timer = setInterval(() => {
      analyser.getFloatTimeDomainData(buffer);
      let sum = 0; for (let i = 0; i < buffer.length; i++) sum += buffer[i] * buffer[i];
      onLevel(Math.sqrt(sum / buffer.length));
    }, 20);
    debug.engine = "timer";
  }
  return () => {
    if (stopped) return; stopped = true; clearInterval(timer);
    if (confirm) { confirm = null; try { onRelease?.(true); } catch { /* playback already gone */ } }
    try { if (node) { node.port.onmessage = null; node.disconnect(); } sink?.disconnect(); source.disconnect(); } catch { /* already disconnected */ }
    if (workletUrl) URL.revokeObjectURL(workletUrl);
    owned?.getTracks().forEach((t) => t.stop()); context.close().catch(() => {});
  };
}

/** Live-voice display: keep "speaking" while the backend briefly reports "thinking"
 *  between streamed sentences of the same answer, so the bar does not flicker. */
export function smoothLiveState(previousShown, next, spokeThisTurn) {
  if (next === "thinking" && spokeThisTurn) return "speaking";
  return next;
}
