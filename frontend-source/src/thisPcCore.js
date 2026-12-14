// Settings ▸ This PC names the startup code needs (the launch toast and the optimizer event) without loading the page:
// thisPc.jsx itself loads on first use (lazyParts.jsx, 2026-12-14).
export const OPTIMIZER_EVENT = "studio:optimizer";
export const THIS_PC_SECTION = "This PC";

/** The launch toast: only when a check failed or a suggestion waits (fixes done automatically do not count). */
export function selfCheckNotice(value) {
  const n = Number(value?.attention || 0);
  return n > 0 ? `Self-check found ${n} thing${n === 1 ? "" : "s"} to look at.` : "";
}
