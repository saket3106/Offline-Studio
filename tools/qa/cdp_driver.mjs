// Minimal CDP client shared by the QA harness (shoot.mjs, motion.mjs). Node 22+ (global WebSocket, fetch).
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import path from "node:path";

const HELPERS = readFileSync(path.join(path.dirname(fileURLToPath(import.meta.url)), "qa_helpers.js"), "utf8");

export async function connect(endpoint) {
  const targets = await (await fetch(endpoint.replace(/\/$/, "") + "/json/list")).json();
  const page = targets.find((t) => t.type === "page" && /index\.html|\?mock|127\.0\.0\.1:5|localhost:5/.test(t.url)) || targets.find((t) => t.type === "page");
  if (!page) throw new Error("No page target at " + endpoint);
  const ws = new WebSocket(page.webSocketDebuggerUrl);
  let id = 0;
  const waiting = new Map();
  const dialogs = [];
  const exceptions = [];
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); return; }
    // A page dialog (alert/confirm/beforeunload "Leave page?") blocks every later call: record it and accept it.
    if (m.method === "Page.javascriptDialogOpening") {
      dialogs.push({ type: m.params.type, message: String(m.params.message || "").slice(0, 120) });
      ws.send(JSON.stringify({ id: ++id, method: "Page.handleJavaScriptDialog", params: { accept: true } }));
    }
    // Uncaught page errors (e.g. a bridge contract break, which throws in dev builds) are kept for the report.
    if (m.method === "Runtime.exceptionThrown") {
      const d = m.params.exceptionDetails || {};
      exceptions.push({ screen: api.current || "", message: String(d.exception?.description || d.text || "").split("\n")[0].slice(0, 200) });
    }
    // Screencast frames (motion probe): hand to the listener, then ack so the next frame comes.
    if (m.method === "Page.screencastFrame") {
      try { api.onScreencast?.(m.params); } finally { ws.send(JSON.stringify({ id: ++id, method: "Page.screencastFrameAck", params: { sessionId: m.params.sessionId } })); }
    }
  };
  const api = {};
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  // Every call times out (45 s) so a hung page is reported by name instead of stalling the run.
  const send = (method, params = {}, ms = 45000) => new Promise((res, rej) => {
    const n = ++id;
    const timer = setTimeout(() => { waiting.delete(n); rej(new Error("CDP timeout: " + method)); }, ms);
    waiting.set(n, (m) => { clearTimeout(timer); m.error ? rej(new Error(method + ": " + m.error.message)) : res(m.result); });
    ws.send(JSON.stringify({ id: n, method, params }));
  });
  const evaluate = async (expression) => {
    const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true, timeout: 120000 });
    if (r.exceptionDetails) throw new Error((r.exceptionDetails.exception?.description || r.exceptionDetails.text || "eval failed").slice(0, 600));
    return r.result?.value;
  };
  const helpers = () => evaluate(HELPERS + ";true");
  // Run an async (h) => {...} function in the page with the helpers loaded.
  // Steps must be self-contained (no closures): they get the helpers and one JSON argument; their return value is dropped.
  const run = async (fn, arg = null) => { await helpers(); return evaluate(`(async () => { await (${fn.toString()})(window.__qa, ${JSON.stringify(arg)}); return true; })()`); };
  const navigate = async (url, readySelector = ".sidebar, .app-shell") => {
    await send("Page.navigate", { url });
    const start = Date.now();
    while (Date.now() - start < 20000) {
      try { if (await evaluate(`!!document.querySelector(${JSON.stringify(readySelector)}) && document.readyState === "complete"`)) break; } catch {}
      await new Promise((r) => setTimeout(r, 150));
    }
    await new Promise((r) => setTimeout(r, 500));
  };
  const mouseMove = (x, y) => send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y });
  const close = () => ws.close();
  await send("Page.enable");
  await send("Runtime.enable");
  return Object.assign(api, { send, evaluate, run, navigate, mouseMove, close, helpers, dialogs, exceptions });
}
