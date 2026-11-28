// Plays the assistant's spoken answers inside the web engine. Audio rendered by the page
// is the reference for Chromium's echo canceller, so the Live Voice microphone hears the
// user, not the assistant, and barge-in can work. The backend (voice_runtime.HybridPlayer)
// sends {op: play|pause|resume|stop|rate, seq, data(base64 wav), rate} and receives
// started / position / ended / error reports; it falls back to Qt playback on error/timeout.

const FRAME_S = 0.02;
/** 20 ms RMS frames of channel 0 (the playback reference for barge-in). */
export function levelFrames(buffer) {
  try {
    const data = buffer.getChannelData(0); const size = Math.max(1, Math.round(buffer.sampleRate * FRAME_S));
    const out = new Float32Array(Math.ceil(data.length / size));
    for (let i = 0, k = 0; i < data.length; i += size, k++) { let s = 0; const e = Math.min(data.length, i + size); for (let j = i; j < e; j++) s += data[j] * data[j]; out[k] = Math.sqrt(s / (e - i)); }
    return out;
  } catch { return new Float32Array(0); }
}

export function createSpeechOutput(report, AudioContextClass = globalThis.AudioContext || globalThis.webkitAudioContext) {
  let ctx = null, epoch = 0, current = null, latest = 0, stoppedUpTo = 0, positionTimer = null, activeAt = -1e9, fallbackAt = -1e9;
  // Barge-in hold: playback paused here while the monitor checks that a person is talking.
  // backendPaused tracks the backend's own pause so a released hold never resumes it.
  let held = false, releaseHeld = null, heldGate = null, backendPaused = false, previous = null;
  const clock = () => (globalThis.performance?.now?.() ?? Date.now());
  // QA counters (read through DevTools) proving which route played the speech.
  const stats = { plays: 0, started: 0, ended: 0, errors: 0, stops: 0, lastError: "" };
  try { globalThis.__offlineSpeechOutput = stats; } catch { /* diagnostics only */ }
  const rawReport = report;
  report = (seq, kind, value) => { if (kind in stats) stats[kind]++; else if (kind === "error") stats.errors++; rawReport(seq, kind, value); };

  const ensure = async (gen) => {
    if (gen !== epoch) throw new Error("audio output is closed");
    if (!ctx || ctx.state === "closed") ctx = new AudioContextClass({ latencyHint: "interactive" });
    if (ctx.state === "suspended") {
      // A blocked context never resolves resume(); fail fast so the backend falls back to Qt.
      await Promise.race([ctx.resume(), new Promise((resolve) => setTimeout(resolve, 800))]);
      if (gen !== epoch) throw new Error("audio output is closed");
    }
    return ctx;
  };
  // fade=true (stop / interrupt): a 60 ms fade instead of a hard cut, which clicks. A new sentence replacing
  // the old one never fades, so two voices never overlap.
  const halt = (fade = false) => {
    clearInterval(positionTimer); positionTimer = null;
    const playing = current; current = null; previous = null;
    if (!playing) return;
    playing.done = true;
    try {
      playing.src.onended = null;
      const c = ctx, g = playing.gain;
      if (fade && g && c && c.state === "running") { const now = c.currentTime; g.gain.cancelScheduledValues?.(now); g.gain.setValueAtTime?.(g.gain.value, now); g.gain.linearRampToValueAtTime?.(0, now + 0.06); playing.src.stop(now + 0.07); }
      else playing.src.stop();
    } catch { /* not started */ }
  };
  const decode = (base64) => { const raw = atob(base64); const bytes = new Uint8Array(raw.length); for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i); return bytes.buffer; };

  async function play({ seq, data, rate = 1 }) {
    const gen = epoch; latest = seq; halt(); stats.plays++; backendPaused = false;
    try {
      // The next sentence can arrive during a barge-in hold: wait for its verdict instead of reporting an
      // error (which would move speech to Qt), bounded in case the monitor is gone. A check lasts at most
      // 1.3 s; the backend's start watchdog (WEB_AUDIO_TIMEOUT_MS) is 2.5 s.
      if (held) { await Promise.race([heldGate, new Promise((resolve) => setTimeout(resolve, 1600))]); if (held) release(false); }
      if (gen !== epoch || latest !== seq || stoppedUpTo >= seq) return;
      const c = await ensure(gen);
      if (c.state !== "running") throw new Error(`audio output is ${c.state}`);
      const buffer = await c.decodeAudioData(decode(data));
      const frames = levelFrames(buffer);
      if (gen !== epoch || latest !== seq || stoppedUpTo >= seq) return; // superseded or stopped while decoding
      const src = c.createBufferSource(); src.buffer = buffer; src.playbackRate.value = rate || 1;
      const gain = c.createGain ? c.createGain() : null;
      if (gain) { src.connect(gain); gain.connect(c.destination); } else src.connect(c.destination);
      const entry = { seq, src, gain, startedAt: c.currentTime, offsetS: 0, offsetAt: c.currentTime, done: false, rate: rate || 1, frames };
      current = entry;
      src.onended = () => { activeAt = clock(); if (current === entry && !entry.done) { entry.done = true; current = null; previous = entry; clearInterval(positionTimer); report(seq, "ended", 0); } };
      src.start(); activeAt = clock();
      report(seq, "started", 0);
      positionTimer = setInterval(() => {
        if (current === entry && c.state === "running") report(seq, "position", Math.round(elapsed(entry, c.currentTime) * 1000));
      }, 250);
    } catch (error) {
      if (gen !== epoch) return;
      stats.lastError = String(error?.message || error).slice(0, 200);
      fallbackAt = clock();
      if (latest === seq) report(seq, "error", 0);
    }
  }

  function release(resume = true) {
    if (!held) return; held = false; const done = releaseHeld; releaseHeld = null; heldGate = null; done?.();
    if (resume && !backendPaused && ctx && ctx.state === "suspended") ctx.resume?.()?.catch?.(() => {});
  }
  // Seconds of the sound played so far: a rate change folds the time played at the old rate into offsetS.
  const elapsed = (entry, now) => entry.offsetS + Math.max(0, now - entry.offsetAt) * entry.rate;
  /** Peak level audible now for one entry: the device plays ctx.currentTime late by its output latency. */
  const entryLevel = (entry, c) => {
    const latency = Math.min(0.5, Math.max(0, (c.outputLatency || 0) + (c.baseLatency || 0)));
    const t = elapsed(entry, c.currentTime) - latency * entry.rate; const f = entry.frames;
    if (!f?.length || t > f.length * FRAME_S + 0.15) return 0;
    const end = Math.min(f.length - 1, Math.floor((t + 0.04) / FRAME_S)); let peak = 0;
    for (let i = Math.max(0, Math.floor((t - 0.15) / FRAME_S)); i <= end; i++) peak = Math.max(peak, f[i]);
    return peak;
  };

  return {
    /** Pauses page playback for a barge-in check; true if an answer is being read (also in the gap between
     *  two sentences, where the next one then waits) and is now paused. */
    hold() {
      if (held || !ctx || ctx.state !== "running" || !current && clock() - activeAt >= 4000) return false;
      held = true; stats.holds = (stats.holds || 0) + 1; heldGate = new Promise((resolve) => { releaseHeld = resolve; });
      ctx.suspend?.()?.catch?.(() => {});
      return true;
    },
    /** Ends a hold; resume=false leaves playback paused (the interrupt that follows stops it). */
    release,
    get held() { return held; },
    handle(message) {
      const { op, seq } = message || {};
      if (op === "play") return play(message);
      if (op === "stop") { stats.stops++; stoppedUpTo = Math.max(stoppedUpTo, seq || 0); if (!current || !seq || current.seq <= seq) halt(true); backendPaused = false; return; }
      if (op === "pause") { backendPaused = true; ctx?.suspend?.(); return; }
      if (op === "resume") { backendPaused = false; if (!held) ctx?.resume?.(); return; }
      if (op === "rate" && current) { const now = ctx?.currentTime ?? current.offsetAt; current.offsetS = elapsed(current, now); current.offsetAt = now; current.src.playbackRate.value = message.rate || 1; current.rate = message.rate || 1; }
    },
    get playing() { return !!current; },
    /** Barge-in reference: RMS audible now (max over the last 150 ms, shifted by the device's output latency,
     *  so a sentence's last syllable still counts after its samples were handed over), 0 in the gaps of a
     *  page-played answer, null when the page is not the speech route (Qt). */
    level() {
      const now = clock();
      if (now - fallbackAt < 30000) return null;
      if (!ctx || ctx.state !== "running") return current || now - activeAt < 4000 ? 0 : null;
      if (current) return entryLevel(current, ctx);
      if (now - activeAt >= 4000) return null;
      return previous ? entryLevel(previous, ctx) : 0;
    },
    close() { epoch++; release(false); halt(); ctx?.close?.(); ctx = null; },
  };
}
