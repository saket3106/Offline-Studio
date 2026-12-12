// Settings helpers without React, so tests can import them without starting the app.

// PARITY A1: Settings > Unload after idle (seconds; 0 = never).
export const IDLE_UNLOAD_OPTIONS = [[0, "Never"], [90, "90 seconds"], [600, "10 minutes"], [1800, "30 minutes"], [3600, "1 hour"]];
// A value saved before the preset list (or typed in settings.json) stays selectable instead of showing blank.
export function idleUnloadOptions(current) {
  const n = Number(current);
  if (current === "" || current == null || !Number.isFinite(n) || IDLE_UNLOAD_OPTIONS.some(([v]) => v === n)) return IDLE_UNLOAD_OPTIONS;
  return [...IDLE_UNLOAD_OPTIONS, [n, `${n} seconds`]].sort((x, y) => x[0] - y[0]);
}
// "Unload after idle" also carries the old Performance profile: low_ram = after each answer, fast = never.
export function keepLoadedOptions(current) {
  return [["low_ram", "After each answer · least memory"], ...idleUnloadOptions(current)];
}
export function keepLoadedValue(settings = {}) {
  const mode = String(settings.model_lifecycle_mode || "balanced").toLowerCase();
  if (mode === "low_ram") return "low_ram";
  if (mode === "fast") return 0;
  const n = Number(settings.model_keepalive_seconds);
  return settings.model_keepalive_seconds === "" || settings.model_keepalive_seconds == null || !Number.isFinite(n) ? 90 : n;
}
