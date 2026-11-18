// Single native boundary. Backend names, arguments, signals and callbacks stay unchanged.
// F0: every outgoing call and every incoming bridge event is checked against contracts.generated.js. In a development
// build a break throws; in the shipped app it goes to the app log and the user sees an error toast. Never silent.
import { checkCall, checkEvent } from "./contracts.generated.js";

const DEV = (() => { try { return !!import.meta.env?.DEV; } catch { return false; } })();
export const CONTRACT_ERROR_EVENT = "studio:contract-error";

export function reportContract(native, problem) {
  if (DEV) throw new Error("Bridge contract: " + problem);
  try { native?.logFrontendError?.(JSON.stringify({ kind: "contract", message: problem }), () => {}); } catch { /* logging must not throw */ }
  try { globalThis.dispatchEvent?.(new CustomEvent(CONTRACT_ERROR_EVENT, { detail: { problem } })); } catch { /* no window in tests */ }
}

// The event signal: each listener receives the raw string as before, after the contract check.
function checkedSignal(native, signal) {
  if (!signal || typeof signal.connect !== "function") return signal;
  const wrapped = new WeakMap();
  return {
    connect(listener) {
      const fn = (raw, ...rest) => { const problem = checkEvent(raw); if (problem) reportContract(native, problem); return listener(raw, ...rest); };
      wrapped.set(listener, fn);
      return signal.connect(fn);
    },
    disconnect(listener) { const fn = wrapped.get(listener); wrapped.delete(listener); return signal.disconnect(fn || listener); },
  };
}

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
          if (problem) reportContract(target, problem);
          // The backend refused a call that broke the contract: tell the user (the backend already logged it).
          const done = args[args.length - 1];
          if (typeof done === "function") args[args.length - 1] = (result, ...rest) => {
            if (typeof result === "string" && result.includes('"contractError": true')) { try { globalThis.dispatchEvent?.(new CustomEvent(CONTRACT_ERROR_EVENT, { detail: { problem: key + " refused by the backend" } })); } catch { /* no window */ } }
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
