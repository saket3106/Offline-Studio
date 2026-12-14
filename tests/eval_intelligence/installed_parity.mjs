// Installed-app parity: the eval's "installed" cases sent to the real installed Offline Studio (real models), on a test profile.
//   python -m tests.eval_intelligence.run_eval --export-installed cases.json
//   node tests/eval_intelligence/installed_parity.mjs --profile <test profile dir> --cases cases.json --out installed.json [--exe path]
//   python -m tests.eval_intelligence.run_eval --installed installed.json      (cat 8 then needs source AND installed to pass)
// Never point --profile at the real UserData. Close the owner's Offline Studio first (one GPU). Audio stays muted in the page.
import { spawn } from "node:child_process";
import { existsSync, readFileSync, writeFileSync, readdirSync, statSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const SOURCE = path.resolve(HERE, "../..");
const { connect } = await import("file:///" + path.join(SOURCE, "tools/qa/cdp_driver.mjs").replace(/\\/g, "/"));
const arg = (name, fallback = "") => { const i = process.argv.indexOf(name); return i > 0 ? process.argv[i + 1] : fallback; };
const PROFILE = arg("--profile"); const CASES = arg("--cases"); const OUT = arg("--out", "installed.json");
const EXE = arg("--exe", path.resolve(SOURCE, "../Application/Offline Studio.exe"));
const PY = arg("--python", process.env.EVAL_PYTHON || "python");
const PORT = Number(arg("--port", "9341"));
if (!PROFILE || !existsSync(path.join(PROFILE, "offline_gpt_config.json"))) throw new Error("--profile must be an existing test profile");
if (/\\UserData$|\/UserData$/i.test(PROFILE.replace(/[\\/]+$/, ""))) throw new Error("refusing the real UserData");
const cases = JSON.parse(readFileSync(CASES, "utf8"));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const log = (...a) => console.log(new Date().toISOString().slice(11, 19), ...a);

const env = { ...process.env, OFFLINE_GPT_DATA_DIR: PROFILE, QTWEBENGINE_REMOTE_DEBUGGING: `127.0.0.1:${PORT}` };
env.QTWEBENGINE_CHROMIUM_FLAGS = ((env.QTWEBENGINE_CHROMIUM_FLAGS || "") + " --remote-allow-origins=*").trim();
// An offscreen Qt platform (set for the Python evals) makes the real app's web view leak tens of GB of commit.
delete env.QT_QPA_PLATFORM;
const app = spawn(EXE, [], { env, cwd: path.dirname(EXE), stdio: "ignore" });
let exited = null; app.on("exit", (c) => { exited = c; });
let cdp;
for (let i = 0; i < 120 && !cdp; i++) {
  try { const list = await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json(); if (list.some((t) => t.type === "page" && /index\.html/.test(t.url))) cdp = await connect(`http://127.0.0.1:${PORT}`); } catch {}
  if (!cdp) await sleep(500);
}
if (!cdp) { app.kill(); throw new Error("DevTools never came up"); }
const ev = (expr) => cdp.evaluate(expr);
const SETUP = `(() => {
  if (!window.__muted) { window.__muted = true;
    const d = Object.getOwnPropertyDescriptor(BaseAudioContext.prototype, 'destination');
    Object.defineProperty(BaseAudioContext.prototype, 'destination', { configurable: true, get() {
      if (!this.__mute) { const g = this.createGain(); g.gain.value = 0; g.connect(d.get.call(this)); this.__mute = g; } return this.__mute; } });
    const play = HTMLMediaElement.prototype.play; HTMLMediaElement.prototype.play = function () { this.muted = true; this.volume = 0; return play.call(this); }; }
  if (window.offlineBridge && !window.__evHooked) { window.__evHooked = true; window.__ev = [];
    window.offlineBridge.event.connect((raw) => { try { const e = JSON.parse(raw); if (e.type === 'append') return;
      window.__ev.push({ n: window.__ev.length, at: Date.now(), type: e.type, value: e.value }); } catch {} }); }
  return !!window.__evHooked; })()`;
await cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: SETUP });
for (let i = 0; i < 60; i++) { if (await ev(`!!window.offlineBridge && !!document.querySelector('.composer-shell, textarea')`)) break; await sleep(500); }
await ev(SETUP);
const call = async (method, args = [], ms = 60000) => {
  const raw = await ev(`new Promise((res, rej) => { const t = setTimeout(() => rej(new Error('bridge timeout ${method}')), ${ms});
    window.offlineBridge[${JSON.stringify(method)}](...${JSON.stringify(args)}, (v) => { clearTimeout(t); res(v === undefined ? null : v); }); })`);
  if (typeof raw === "string") { try { return JSON.parse(raw); } catch { return raw; } }
  return raw;
};
const idOf = (c) => (typeof c === "string" || typeof c === "number" ? String(c) : String(c?.id || c?.chatId || c?.chat?.id || ""));
const lastAssistant = async (cid) => {
  const c = await call("loadChat", [String(cid)]);
  const msgs = Array.isArray(c) ? c : c?.messages || c?.chat?.messages || [];
  const a = [...msgs].reverse().find((m) => m.role === "assistant");
  return { text: String(a?.content || ""), count: msgs.length, attachment: String(a?.attachment || a?.path || "") };
};
const busyNow = () => ev(`(window.__ev.filter(x => x.type === 'busy').pop() || {value: false}).value`);
const lastBusyAt = () => ev(`(window.__ev.filter(x => x.type === 'busy').pop() || {}).at || 0`);
const newFiles = (root, exts, since) => {
  const out = [];
  const walk = (d) => { let list = []; try { list = readdirSync(d, { withFileTypes: true }); } catch { return; }
    for (const e of list) { const p = path.join(d, e.name); if (e.isDirectory()) walk(p); else if (!e.name.startsWith("~$") && exts.some((x) => p.toLowerCase().endsWith(x)) && statSync(p).mtimeMs > since) out.push(p); } };  // ~$ = an Office lock file
  walk(root); return out;
};
const py = (args) => new Promise((resolve) => {
  const c = spawn(PY, args, { cwd: SOURCE, env: { ...process.env, PYTHONUTF8: "1" } });
  let out = ""; c.stdout.on("data", (d) => (out += d)); c.stderr.on("data", (d) => (out += d)); c.on("exit", () => resolve(out.trim()));
});

const results = [];
for (const c of cases) {
  const since = Date.now(); const t = Date.now();
  let label = "chat", detail = "", file = "";
  try {
    const route = await call("routeMessage", [c.prompt, false]).catch(() => ({}));
    if (route?.route === "agent") { label = "agent"; detail = "page would start the Agent"; }
    else {
      const id = idOf(await call("newChat")); const prev = (await lastAssistant(id)).count;
      await call("sendMessage", [c.prompt, "[]", Date.now() / 1000]);
      const end = Date.now() + 600000; let a;
      while (Date.now() < end) {
        a = await lastAssistant(id);
        if (a.count > prev && a.text.trim() && !(await busyNow()) && Date.now() - (await lastBusyAt()) > 3000) break;
        await sleep(1000);
      }
      const docs = newFiles(PROFILE, [".docx", ".pdf", ".pptx", ".xlsx"], since);
      const pics = newFiles(path.join(PROFILE, "generated"), [".png", ".jpg", ".jpeg", ".webp"], since).filter((p) => !/thumb/i.test(p));
      if (docs.length) { file = docs[0]; label = "file:" + path.extname(file).toLowerCase(); }
      else if (pics.length) { label = "image"; file = pics[0]; }
      detail = (a?.text || "").slice(0, 300);
    }
  } catch (e) { label = "error"; detail = String(e.message || e).slice(0, 300); }
  let problems = [];
  const ok = [].concat(c.expect).includes(label);
  if (ok && file && (c.checks || []).length) {
    const out = await py(["-m", "tests.eval_intelligence.run_eval", "--check", file, "--checks", JSON.stringify(c.checks)]);
    try { problems = JSON.parse(out.split("\n").pop()); } catch { problems = ["check failed: " + out.slice(-300)]; }
  }
  const r = { id: c.id, prompt: c.prompt, label, expect: c.expect, ok: ok && !problems.length, problems, file: file ? path.basename(file) : "", secs: ((Date.now() - t) / 1000).toFixed(1), detail };
  results.push(r); log(r.ok ? "PASS" : "FAIL", c.id, label, r.secs + " s", problems.join("; ").slice(0, 200));
  writeFileSync(OUT, JSON.stringify(results, null, 1));
}
await call("closeApp").catch(() => {});
for (let i = 0; i < 60 && exited === null; i++) await sleep(500);
if (exited === null) app.kill();
console.log(`\ninstalled parity: ${results.filter((r) => r.ok).length}/${results.length} passed`);
process.exit(0);
