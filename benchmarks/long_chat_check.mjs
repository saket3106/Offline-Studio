// How the real program behaves with long chats. Never opens UserData.
//   node benchmarks/long_chat_check.mjs NAME --exe PATH --from TEST_PROFILE [--no-ask]
// For every chat: open it (click in the list), scroll it with the wheel, ask one short question. Measured in the page:
// the time until the newest message is drawn, every block of the main thread, frames while scrolling, memory.
import { spawn, execFileSync } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url)), argv = process.argv.slice(2), NAME = argv[0], PY = process.env.PY || "python";
const opt = (f, d) => argv.includes(f) ? argv[argv.indexOf(f) + 1] : d, EXE = opt("--exe"), PORT = "9333";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
if (execFileSync("tasklist", ["/FI", "IMAGENAME eq Offline Studio.exe", "/FO", "CSV", "/NH"]).toString().includes("Offline Studio.exe")) { console.error("Offline Studio is open: close it first."); process.exit(1); }
const profile = join(mkdtempSync(join(tmpdir(), "os-long-chat-")), "profile"), tool = (...a) => JSON.parse(execFileSync(PY, [join(HERE, "long_chat_check.py"), ...a]).toString());
const chats = tool(opt("--from"), profile);
const env = { ...process.env, OFFLINE_GPT_DATA_DIR: profile, QTWEBENGINE_REMOTE_DEBUGGING: `127.0.0.1:${PORT}`, QTWEBENGINE_CHROMIUM_FLAGS: "--mute-audio --disable-features=CalculateNativeWinOcclusion --disable-backgrounding-occluded-windows --disable-renderer-backgrounding" };
for (const k of ["QT_QPA_PLATFORM", "PYTHONPATH", "OFFLINE_STUDIO_DEV_APP_DIR", "OFFLINE_STUDIO_DEV_UI_DIR"]) delete env[k];
const child = spawn(EXE, [], { env, stdio: "ignore" });
let ws, n = 0; const waiting = new Map();
const send = (method, params = {}) => new Promise((ok) => { const id = ++n; waiting.set(id, ok); ws.send(JSON.stringify({ id, method, params })); });
const js = async (expression) => { const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 300)); return r.result?.result?.value; };
for (let i = 0; i < 400 && !ws; i++) { try { const p = (await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()).find((t) => t.type === "page" && /index\.html/.test(t.url)); if (p) { const s = new WebSocket(p.webSocketDebuggerUrl); await new Promise((a, b) => { s.onopen = a; s.onerror = b; }); ws = s; ws.onmessage = (e) => { const m = JSON.parse(e.data); waiting.get(m.id)?.(m); waiting.delete(m.id); }; } } catch { /* not up */ } if (!ws) await sleep(150); }
const until = async (e, limit) => { const end = Date.now() + limit; while (Date.now() < end) { if (await js(e)) return true; await sleep(100); } return false; };
await until('Boolean(window.desktopBridge&&document.querySelector(".composer-shell textarea")&&document.querySelector(".history-item"))', 60000); await sleep(6000); await send("Page.bringToFront");
await js(`(()=>{window.__long=[];new PerformanceObserver(l=>{for(const e of l.getEntries())window.__long.push([e.startTime,e.duration])}).observe({entryTypes:["longtask"]});
 window.__painted=()=>new Promise(r=>{const t=setTimeout(()=>r(false),3000);requestAnimationFrame(()=>requestAnimationFrame(()=>{clearTimeout(t);r(true)}))})})()`);
const blocks = async () => { await sleep(300); const l = await js("window.__long.splice(0).map(x=>Math.round(x[1]))"); return { longestBlockMs: Math.max(0, ...l), blockedMs: l.reduce((a, b) => a + b, 0) }; };
const BUSY = 'Boolean(document.querySelector(".send-button.stop-button"))', result = { name: NAME, exe: EXE, sha256: execFileSync("certutil", ["-hashfile", EXE, "SHA256"]).toString().split(/\r?\n/)[1].trim(), when: new Date().toISOString(), drawn: await js("window.__painted()"), chats: {} };
for (const [title, id] of Object.entries(chats)) {
  const row = {};
  await js(`[...document.querySelectorAll("button")].find(b=>/^new chat/i.test((b.getAttribute("aria-label")||b.innerText||"").trim()))?.click()`); await until('!document.querySelector(".message-row")', 10000); await blocks();
  row.openMs = Math.round(await js(`(async()=>{const t=performance.now();const b=[...document.querySelectorAll(".history-item")].find(b=>b.innerText.includes(${JSON.stringify(title)}));b.click();while(performance.now()-t<60000){if(document.querySelectorAll(".message-row").length>20)break;await new Promise(r=>setTimeout(r,5))}await window.__painted();return performance.now()-t})()`));
  Object.assign(row, { rows: await js('document.querySelectorAll(".message-row").length') }); await sleep(1200); row.open = await blocks();
  const box = await js('(()=>{const b=document.querySelector(".conversation-viewport").getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]})()');
  await js('(()=>{window.__f=[];let l=performance.now();window.__on=true;const s=()=>{const n=performance.now();window.__f.push(n-l);l=n;if(window.__on)requestAnimationFrame(s)};requestAnimationFrame(s)})()');
  for (let i = 0; i < 60; i++) { send("Input.dispatchMouseEvent", { type: "mouseWheel", x: box[0], y: box[1], deltaX: 0, deltaY: i < 40 ? -240 : 240 }); await sleep(25); }
  await sleep(400); const f = (await js("(()=>{window.__on=false;return window.__f.slice(1)})()")).sort((a, b) => a - b);
  row.scroll = { frames: f.length, middleMs: Math.round(f[f.length >> 1] || 0), p95Ms: Math.round(f[Math.floor(f.length * 0.95)] || 0), longestMs: Math.round(f.at(-1) || 0), ...(await blocks()) };
  if (!argv.includes("--no-ask")) {
    const users = await js('document.querySelectorAll(".user-message").length'), t = Date.now();
    await js('window.__echo=0;(()=>{const t=document.querySelector(".composer-shell textarea");Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value").set.call(t,"Reply with one short sentence about rain.");t.dispatchEvent(new Event("input",{bubbles:true}))})()'); await sleep(150);
    row.sentVisibleMs = Math.round(await js(`(async()=>{const t=performance.now(),last=()=>[...document.querySelectorAll(".user-message")].at(-1)?.textContent||"";document.querySelector(".composer-shell textarea").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",code:"Enter",bubbles:true,cancelable:true}));while(performance.now()-t<30000){if(last().includes("about rain"))break;await new Promise(r=>setTimeout(r,5))}await window.__painted();return performance.now()-t})()`));
    await until(BUSY, 10000); await until(`!${BUSY}`, 180000); await sleep(1500); row.ask = await blocks(); row.askSeconds = Math.round((Date.now() - t) / 100) / 10; row.answered = /rain|water|drop/i.test(await js('[...document.querySelectorAll(".assistant-message")].at(-1)?.textContent||""'));
  }
  await send("HeapProfiler.collectGarbage"); row.heapMb = Math.round((await js("performance.memory?.usedJSHeapSize||0")) / 1048576); Object.assign(row, tool("--memory", String(child.pid)));
  result.chats[title] = row; console.log(title.padEnd(13), JSON.stringify(row)); writeFileSync(join(HERE, "results", `long-chat-${NAME}.json`), JSON.stringify(result, null, 1));
}
let gone = false; child.on("exit", () => { gone = true; }); js("window.desktopBridge.closeApp();1").catch(() => {}); for (let i = 0; i < 200 && !gone; i++) await sleep(100);
console.log("drawn", result.drawn, "closed", gone); if (!gone) execFileSync("taskkill", ["/PID", String(child.pid), "/T", "/F"]); process.exit(0);
