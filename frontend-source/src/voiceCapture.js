// Lightweight endpointing over real PCM duration. No semantic/acoustic barge-in claim.
export const END_SILENCE_MS = 700;
// Settings > Voice input: how long a pause ends a turn, and how loud speech must be to count.
export const END_SILENCE_CHOICES = { quick: 500, balanced: 700, patient: 1100 };
// Who speaks longer than this is thinking while speaking: such a pause is mostly not the end. On the owner's voice (2026-12-17)
// pauses of 0.8 to 1.2 s cut one sentence into four turns, each heard alone and wrongly. Short commands keep the quick end.
export const LONG_SPEECH_MS = 2500, THINKING_MS = 500;
export const SENSITIVITY_SCALE = { low: 0.75, medium: 1, high: 1.35 }; // low = quieter speech still counts
// A turn never runs longer than this (steady fan / TV sound kept turns open for 22 s and 149 s, 2026-11-29);
// the audio-native model also hears at most 30 s.
export const MAX_TURN_MS = 30000;
// Inside a turn, sound well below the user's own speaking level is a pause, even above the room's noise.
export const PAUSE_OF_PEAK = 0.2;
export function endpointOptions(cfg = {}) {
  return { endSilenceMs: END_SILENCE_CHOICES[cfg.voice_end_silence] || END_SILENCE_MS, thresholdScale: SENSITIVITY_SCALE[cfg.voice_vad_sensitivity] || 1 };
}
// Dictation: this long without a word and the microphone is switched off.
export const DICTATION_IDLE_MS = 30000;

export class SpeechEndpoint {
  constructor(options = {}) { this.noise = .002; this.onset = 0; this.voiced = 0; this.lastVoice = null; this.speech = false; this.held = false; this.released = false; this.peak = 0; this.speechStart = null; this.holdMs = 0; this.configure(options); }
  configure({ endSilenceMs = END_SILENCE_MS, thresholdScale = 1 } = {}) {
    this.endSilenceMs = Math.max(300, Math.min(2000, Number(endSilenceMs) || END_SILENCE_MS));
    this.thresholdScale = Math.max(.5, Math.min(2, Number(thresholdScale) || 1));
    return this;
  }
  /** The words so far are not a whole sentence: this one pause may last `ms` before it ends the turn. */
  wait(ms) { if (this.speech) this.holdMs = Math.max(0, Math.min(3000, Number(ms) || 0)); }
  /** Push-to-talk: while held, silence never ends the turn; letting go ends it at once if speech was heard. */
  hold(on) { if (on) { this.held = true; this.released = false; } else if (this.held) { this.held = false; this.released = this.speech; } }
  push(pcm, rate, now) {
    let energy = 0, clipped = 0;
    for (const v of pcm) { const x = v / 32768; energy += x*x; if (Math.abs(x) > .98) clipped++; }
    const rms = Math.sqrt(energy / Math.max(1, pcm.length));
    const duration = 1000 * pcm.length / Math.max(8000, rate);
    const k = this.thresholdScale;
    const threshold = Math.max(.012 * k, Math.min(.04 * k, this.noise * 3 * k));
    const voiced = rms > (this.speech ? Math.max(threshold * .72, this.peak * PAUSE_OF_PEAK) : threshold);
    if (voiced) this.peak = Math.max(rms, this.peak * .995);
    if (voiced) {
      this.onset += duration;
      if (this.speech) { this.voiced += duration; this.lastVoice = now; this.holdMs = 0; }
      else if (this.onset >= (this.held ? 100 : 180)) { this.speech = true; this.voiced = this.onset; this.lastVoice = now; this.speechStart = now; }
    } else {
      if (!this.speech) this.onset = 0;
      this.noise = Math.max(.001, Math.min(.008, this.noise*.98 + rms*.02));
    }
    const long = this.speech && this.lastVoice !== null && this.lastVoice - this.speechStart >= LONG_SPEECH_MS;
    const pause = Math.max(this.endSilenceMs + (long ? THINKING_MS : 0), this.holdMs);
    const released = this.released && this.speech && this.voiced >= 150;
    if (released) this.released = false;
    return { rms, voiced, clipped: clipped / Math.max(1, pcm.length), speech: this.speech,
      discard: !this.held && this.speech && this.voiced < 300 && this.lastVoice !== null && now-this.lastVoice >= 1500,
      // The chosen pause (700 ms by default, 1200 ms after longer speech) ends the turn; a held key keeps it open until it is let go.
      finish: released || (!this.held && this.speech && this.voiced >= 300 && this.lastVoice !== null && now-this.lastVoice >= pause)
        || (!this.held && this.speech && this.speechStart !== null && now-this.speechStart >= MAX_TURN_MS) };
  }
}

export function acceptsSession(snapshot, current) {
  if (!snapshot || typeof snapshot.generation !== 'number') return false;
  if (!current?.sessionId) return true;
  return snapshot.generation > current.generation ||
    snapshot.sessionId === current.sessionId && snapshot.generation === current.generation &&
      (snapshot.revision || 0) >= (current.revision || 0);
}

export function voiceDeadline(promise, milliseconds, message, disposeLate) {
  let expired=false,timer;
  const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>{expired=true;reject(new Error(message));},milliseconds);});
  const operation=Promise.resolve(promise).then(value=>{if(expired)disposeLate?.(value);return value;});
  return Promise.race([operation,deadline]).finally(()=>clearTimeout(timer));
}
