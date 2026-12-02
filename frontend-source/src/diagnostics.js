// Run diagnostics, page side (Settings ▸ Diagnostics; on by default). Collects what the Python side cannot see and
// sends it in small batches to reportDiagnostics: screen changes, long main-thread tasks (dropped frames), page errors
// and unhandled rejections, bridge round-trip times and call bursts, JS heap size, and which control was clicked.
// Privacy: never message text, chat titles, prompts or file names. Clicks are named by the control's CSS class, not
// its label (labels can contain a chat title); error messages are clipped and console lines keep their first part only.
import { setIpcObserver } from "./dataAccess.js";

const FLUSH_MS = 3000;
const IDLE_FLUSH_MS = 30000;          // while diagnostics are off: just ask whether they were turned back on
const MAX_EVENTS = 400;
const BURST_CALLS = 15;               // one bridge method called this often within 1 s: a render loop or N+1 calls
// Called once per audio chunk / burst / batch by design: timed, never flagged as repeated calls.
const STREAMING = new Set(["pushLiveVoiceAudio", "markLiveVoiceSpeech", "checkWakeWord", "reportDiagnostics", "getDiagnostics"]);
const SKIP_CONSOLE = /^View failed to render/;
// "ResizeObserver loop completed with undelivered notifications" is a layout notice browsers raise when a resize
// callback changes layout (diagrams, the composer); nothing failed and no frame was lost.
const BENIGN_ERROR = /^ResizeObserver loop (?:completed with undelivered notifications|limit exceeded)/;

let state = null;
let early = [];                       // events from before the bridge connected (the first screen of the run)

const clip = (value, limit = 200) => { const text = String(value ?? ""); return text.length > limit ? text.slice(0, limit - 1) + "…" : text; };
const fileOf = (url) => String(url || "").split(/[?#]/)[0].split("/").pop();
const frameLines = (error) => String(error?.stack || "").split("\n").map((s) => s.trim()).filter((s) => /\.(js|jsx)\b|@|^at /.test(s))
  .slice(0, 25).map((s) => clip(s.replace(/\(?(?:https?|file|qrc):\/\/[^)\s]*\/([^/)\s]+)\)?/g, "$1"), 200));
const placeOf = (error, file, line, col) => (file ? `${fileOf(file)}:${line || 0}:${col || 0}` : clip(frameLines(error)[0] || "page", 160));

function push(event) {
  if (!state) { if (early.length < 50) early.push(event); return; }
  if (!state.enabled || state.events.length >= MAX_EVENTS) return;
  state.events.push(event);
}

// Name a clicked control by its tag, role and classes only.
function controlName(target) {
  const el = target?.closest?.("button,[role=button],a,[role=tab],[role=menuitem],[role=switch],[role=checkbox],input,select,summary");
  if (!el) return "";
  const classes = String(el.getAttribute("class") || "").split(/\s+/).filter((c) => c && !/\d{3,}/.test(c)).slice(0, 3).join(".");
  const role = el.getAttribute("role");
  const kind = el.tagName.toLowerCase() + (role ? `[${role}]` : "") + (el.type && el.tagName === "INPUT" ? `[${el.type}]` : "");
  return clip(kind + (classes ? "." + classes : ""), 90);
}

function observeIpc(method, ms) {
  if (!state?.enabled || typeof method !== "string" || method === "reportDiagnostics") return;
  if (ms != null) {
    const row = state.ipc[method] ||= [0, 0, 0];
    row[0] += 1; row[1] += ms; row[2] = Math.max(row[2], ms);
  }
  if (STREAMING.has(method)) return;
  const now = performance.now();
  const recent = (state.recent[method] ||= []);
  recent.push(now);
  while (recent.length && now - recent[0] > 1000) recent.shift();
  if (recent.length >= BURST_CALLS && now - (state.flagged[method] || -1e9) > 30000) {
    state.flagged[method] = now;
    push({ type: "ipc_burst", method, calls_in_1s: recent.length });
  }
}

function flush() {
  if (!state) return;
  const { bridge } = state;
  const ipc = Object.fromEntries(Object.entries(state.ipc).map(([k, [n, total, max]]) => [k, [n, Math.round(total), Math.round(max)]]));
  const payload = { events: state.events, ipc };
  state.events = []; state.ipc = {};
  if (state.enabled && !payload.events.length && !Object.keys(ipc).length) return;
  try {
    bridge.reportDiagnostics(JSON.stringify(state.enabled ? payload : {}), (raw) => {
      try { const reply = JSON.parse(raw); if (typeof reply?.enabled === "boolean") setEnabled(reply.enabled); } catch { /* keep going */ }
    });
  } catch { /* diagnostics must never break the page */ }
}

function setEnabled(on) {
  if (!state || state.enabled === on) return;
  state.enabled = on;
  clearInterval(state.timer);
  state.timer = setInterval(flush, on ? FLUSH_MS : IDLE_FLUSH_MS);
}

export function installDiagnostics(bridge) {
  if (state || !bridge?.reportDiagnostics || typeof window === "undefined") return;
  state = { bridge, enabled: true, events: early, ipc: {}, recent: {}, flagged: {}, timer: 0 };
  early = [];
  setIpcObserver(observeIpc);
  try {
    const nav = performance.getEntriesByType?.("navigation")?.[0];
    if (nav) push({ type: "timing", name: "page.dom_ready", duration_ms: Math.round(nav.domContentLoadedEventEnd) });
    push({ type: "timing", name: "page.bridge_ready", duration_ms: Math.round(performance.now()) });
  } catch { /* old engine */ }
  try {
    new PerformanceObserver((list) => {
      for (const entry of list.getEntries()) if (entry.duration >= 50) push({ type: "long_task", duration_ms: Math.round(entry.duration) });
    }).observe({ type: "longtask", buffered: true });
  } catch { /* longtask timing unavailable */ }
  window.addEventListener("error", (event) => {
    if (!event?.message && event?.target && event.target !== window) return; // a failed <img>/<script>: not a script error
    if (BENIGN_ERROR.test(event?.message || "")) return; // the browser's own layout notice, not an app error
    push({ type: "js_error", message: clip(event.message || event.error?.message), place: placeOf(event.error, event.filename, event.lineno, event.colno), stack: frameLines(event.error) });
  });
  window.addEventListener("unhandledrejection", (event) => {
    const reason = event?.reason;
    push({ type: "rejection", message: clip(reason?.message || (typeof reason === "string" ? reason : reason?.constructor?.name || "rejected")), place: placeOf(reason), stack: frameLines(reason) });
  });
  for (const level of ["error", "warn"]) {
    const original = console[level];
    console[level] = (...args) => {
      try {
        const first = typeof args[0] === "string" ? args[0] : args[0]?.message || args[0]?.constructor?.name || "";
        if (!SKIP_CONSOLE.test(first)) push({ type: level === "error" ? "console_error" : "console_warn", message: clip(first, 160) });
      } catch { /* never block logging */ }
      return original.apply(console, args);
    };
  }
  document.addEventListener("click", (event) => { const label = controlName(event.target); if (label) push({ type: "click", label }); }, { capture: true, passive: true });
  if (performance.memory) setInterval(() => push({ type: "heap", used_mb: Math.round(performance.memory.usedJSHeapSize / 1048576) }), 15000);
  window.addEventListener("pagehide", flush);
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "hidden") flush(); });
  state.timer = setInterval(flush, FLUSH_MS);
}

// The visible screen ("view:chat", "settings/Diagnostics"): breadcrumbs and the screen each slowdown happened on.
export function diagNav(screen) { if (screen) push({ type: "nav", screen: clip(screen, 60) }); }
// A named step the user started (a fixed label from code, never user text).
export function diagAction(label) { if (label) push({ type: "action", label: clip(label, 80) }); }
export function diagFlush() { flush(); }
