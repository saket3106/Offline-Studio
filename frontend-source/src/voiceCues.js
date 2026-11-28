// Short, quiet tones that mark when Live Voice is ready to hear you and when it has ended.
// Synthesised locally (no audio files); two soft sine notes, rising for start and falling for end,
// kept short and quiet so the microphone's speech detector never mistakes them for the user.
export const CUE_NOTES = { start: [659.25, 880], end: [880, 659.25] };
export const CUE_GAIN = 0.045;
export const NOTE_S = 0.085;

let context = null;
export function playVoiceCue(kind, { audioContext } = {}) {
  const notes = CUE_NOTES[kind];
  if (!notes) return false;
  try {
    const Ctor = typeof window !== 'undefined' && (window.AudioContext || window.webkitAudioContext);
    const ctx = audioContext || context || (Ctor ? (context = new Ctor()) : null);
    if (!ctx) return false;
    if (ctx.state === 'suspended') ctx.resume?.();
    const start = ctx.currentTime + 0.01;
    notes.forEach((frequency, index) => {
      const at = start + index * NOTE_S;
      const osc = ctx.createOscillator(), gain = ctx.createGain();
      osc.type = 'sine';
      osc.frequency.setValueAtTime(frequency, at);
      gain.gain.setValueAtTime(0.0001, at);
      gain.gain.exponentialRampToValueAtTime(CUE_GAIN, at + 0.012);
      gain.gain.exponentialRampToValueAtTime(0.0001, at + NOTE_S + 0.06);
      osc.connect(gain); gain.connect(ctx.destination);
      osc.start(at); osc.stop(at + NOTE_S + 0.08);
    });
    return true;
  } catch {
    return false;
  }
}
