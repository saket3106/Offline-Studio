// Single native boundary. Backend names, arguments, signals and callbacks stay unchanged.
// F0: every outgoing call and every incoming bridge event is checked against contracts.generated.js. In a development
// build a break throws; in the shipped app it goes to the app log and the user sees an error toast. Never silent.
import { checkCall, checkEvent } from "./contracts.generated.js";

const DEV = (() => { try { return !!import.meta.env?.DEV; } catch { return false; } })();
export const CONTRACT_ERROR_EVENT = "studio:contract-error";

// A4: a contract break is logged with full detail and recovered from. An event that fails the check is still delivered
// (listeners parse defensively), so the stream continues. Only an action the backend really refused tells the user,
// once, naming the action and offering Retry.
export function reportContract(native, problem, detail = null) {
  if (DEV) throw new Error("Bridge contract: " + problem);
  try { native?.logFrontendError?.(JSON.stringify({ kind: "contract", message: problem, ...(detail || {}) }), () => {}); } catch { /* logging must not throw */ }
}

// "setChatEffort" -> "set chat effort" for the toast.
export function actionLabel(name) { return String(name || "that action").replace(/([a-z])([A-Z])/g, "$1 $2").toLowerCase(); }

// The event signal: each listener receives the raw string as before, after the contract check.
function checkedSignal(native, signal) {
  if (!signal || typeof signal.connect !== "function") return signal;
  const wrapped = new WeakMap(); // listener -> every wrapper it was connected with
  // One event reaches every listener with the same string, and every message on screen listens: check it once, not once
  // per listener. A whole chat is an event of megabytes, and 80 checks of it stopped the page for seconds.
  let checked = null, found = null;
  const check = (raw) => {
    if (typeof raw !== "string") return checkEvent(raw);
    if (raw !== checked) { if (checked === null) queueMicrotask(() => { checked = found = null; }); found = checkEvent(raw); checked = raw; }
    return found;
  };
  return {
    connect(listener) {
      const fn = (raw, ...rest) => {
        const problem = check(raw);
        if (problem) reportContract(native, problem, { direction: "event", sample: String(raw).slice(0, 160) });
        return listener(raw, ...rest);
      };
      const list = wrapped.get(listener) || []; list.push(fn); wrapped.set(listener, list);
      return signal.connect(fn);
    },
    disconnect(listener) {
      const list = wrapped.get(listener);
      if (!list?.length) return signal.disconnect(listener);
      const fn = list.pop(); if (!list.length) wrapped.delete(listener);
      return signal.disconnect(fn);
    },
  };
}

// Run diagnostics (diagnostics.js) times every bridge round trip: observer(method, ms) when the answer arrives,
// observer(method, null) for a call without an answer.
let ipcObserver = null;
export function setIpcObserver(fn) { ipcObserver = typeof fn === "function" ? fn : null; }
const now = () => (globalThis.performance?.now?.() ?? Date.now());

const adapters = new WeakMap();
export function createDesktopAdapter(native) {
  if (!native) return null;
  if (adapters.has(native)) return adapters.get(native);
  const methods = new Map();
  let event;
  const adapter = new Proxy(native, {
    get(target, key) {
      const member = Reflect.get(target, key);
      if (key === "event") return event ??= checkedSignal(target, member);
      if (typeof member !== "function") return member;
      if (!methods.has(key))
        methods.set(key, (...args) => {
          const callArgs = typeof args[args.length - 1] === "function" ? args.slice(0, -1) : args;
          const problem = typeof key === "string" ? checkCall(key, callArgs) : null;
          if (problem) reportContract(target, problem, { direction: "call", method: key });
          // The backend refused a call that broke the contract: tell the user (the backend already logged it).
          const done = args[args.length - 1];
          const timed = !!ipcObserver, started = timed ? now() : 0;
          if (ipcObserver && typeof done !== "function") { try { ipcObserver(key, null); } catch { /* diagnostics never block a call */ } }
          if (typeof done === "function") args[args.length - 1] = (result, ...rest) => {
            if (timed && ipcObserver) { try { ipcObserver(key, now() - started); } catch { /* diagnostics never block a call */ } }
            if (typeof result === "string" && result.includes('"contractError": true')) { try { globalThis.dispatchEvent?.(new CustomEvent(CONTRACT_ERROR_EVENT, { detail: { problem: key + " refused by the backend", action: key, retry: () => member.apply(target, args) } })); } catch { /* no window */ } }
            return done(result, ...rest);
          };
          return member.apply(target, args);
        });
      return methods.get(key);
    },
  });
  adapters.set(native, adapter);
  return adapter;
}
export function desktopCall(bridge, method, ...args) {
  return new Promise((resolve, reject) => {
    if (!bridge?.[method]) return resolve(null);
    try {
      bridge[method](...args, resolve);
    } catch (error) {
      reject(error);
    }
  });
}
