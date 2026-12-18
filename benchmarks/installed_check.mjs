// The installed program, used through its own window, on a temporary profile. Never opens UserData.
//   node benchmarks/installed_check.mjs NAME MINUTES [--exe PATH] [--only chat,stop] [--no-web] [--no-image] [--speech FILE.pcm]
// It starts "Offline Studio.exe" with the DevTools port, types and clicks in the real page, really ends the page
// process, and really closes and reopens the program. Sound is muted; PC requests are planned and cancelled, not run.
// Not covered: a real microphone, the sound itself, real sleep. Results: benchmarks/results/installed-NAME.json
import { spawn, execFileSync } from "node:child_process";
import { mkdirSync, mkdtempSync, writeFileSync, readFileSync, existsSync, readdirSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url)), ROOT = process.env.OFFLINE_STUDIO_ROOT || resolve(HERE, "..", "..");
const argv = process.argv.slice(2), NAME = argv[0], MINUTES = Number(argv[1] || 0);
const opt = (flag, fallback) => argv.includes(flag) ? argv[argv.indexOf(flag) + 1] : fallback;
const EXE = opt("--exe", join(ROOT, "Application", "Offline Studio.exe")), ONLY = (opt("--only", "") || "").split(",").filter(Boolean);
const PORT = opt("--port", "9333"), PYTHON = process.env.PY || "python", OUT = opt("--out", join(HERE, "results"));
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const running = () => execFileSync("tasklist", ["/FI", "IMAGENAME eq Offline Studio.exe", "/FO", "CSV", "/NH"]).toString().includes("Offline Studio.exe");
if (running()) { console.error("Offline Studio is open: close it first."); process.exit(1); }

const profile = mkdtempSync(join(tmpdir(), "os-installed-check-")), chatModel = join(ROOT, "Models", "Chat", "Qwen3.5-9B-Q4_K_M.gguf");
writeFileSync(join(profile, "offline_gpt_config.json"), JSON.stringify({ gpt_oss_gguf: chatModel, chat_model: "Qwen3.5-9B-Q4_K_M", chat_context: 16384, chat_context_v2: true,
  intelligence_mode: argv.includes("--no-web") ? "offline" : "hybrid", research_provider: "web", research_permission: "always", ui_welcome: "done", auto_speak: false, summon_shortcut: false }));
const work = mkdtempSync(join(tmpdir(), "os-installed-work-"));  // the profile itself is protected from Agent
writeFileSync(join(work, "trip.txt"), "Trip plan\n\nThe boat leaves from pier 7 at 06:45.\nThe hotel is called Blue Heron.\nBring the green folder.\n");
writeFileSync(join(work, "notes.txt"), "The budget for the garden is 4200 rupees.\n");

const steps = [], runs = []; let ws = null, next = 0, waiting = new Map(), child = null;
const started = Date.now();
const save = () => { mkdirSync(OUT, { recursive: true }); writeFileSync(join(OUT, `installed-${NAME}.json`), JSON.stringify({ name: NAME, exe: EXE, profile, when: new Date().toISOString(), minutes: Math.round((Date.now() - started) / 6000) / 10, failed: steps.filter((s) => !s.ok).length, runs, steps }, null, 1)); };
const note = (step, ok, more = {}) => { steps.push({ at: Math.round((Date.now() - started) / 1000), step, ok: !!ok, ...more }); console.log(ok ? "ok  " : "FAIL", step, JSON.stringify(more).slice(0, 420)); save(); return !!ok; };

async function connect(limit = 60000) {
  const end = Date.now() + limit;
  while (Date.now() < end) {
    try {
      const page = (await (await fetch(`http://127.0.0.1:${PORT}/json/list`)).json()).find((t) => t.type === "page" && /index\.html/.test(t.url));
      if (page) {
        const sock = new WebSocket(page.webSocketDebuggerUrl); await new Promise((ok, no) => { sock.onopen = ok; sock.onerror = no; });
        ws = sock; waiting = new Map();
        sock.onmessage = (e) => { const m = JSON.parse(e.data); if (m.id && waiting.has(m.id)) { waiting.get(m.id)(m); waiting.delete(m.id); } };
        return true;
      }
    } catch { /* not up yet */ }
    await sleep(150);
  }
  return false;
}
const send = (method, params = {}, limit = 20000) => new Promise((ok) => { const id = ++next, t = setTimeout(() => { waiting.delete(id); ok({ timeout: true }); }, limit); waiting.set(id, (m) => { clearTimeout(t); ok(m); }); try { ws.send(JSON.stringify({ id, method, params })); } catch { clearTimeout(t); ok({ timeout: true }); } });
const js = async (expression, limit = 20000) => { const r = await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true }, limit); if (r.timeout) return undefined; if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 400)); return r.result?.result?.value; };
const until = async (expression, limit, every = 150) => { const end = Date.now() + limit; while (Date.now() < end) { try { if (await js(expression, 5000)) return true; } catch { /* reloading */ } await sleep(every); } return false; };
const bridge = async (method, ...args) => { const v = await js(`new Promise(r=>{const t=setTimeout(()=>r('"timeout"'),15000);window.desktopBridge[${JSON.stringify(method)}](...${JSON.stringify(args)},v=>{clearTimeout(t);r(v)})})`); try { return JSON.parse(v); } catch { return v; } };
const READY = 'Boolean(window.desktopBridge&&document.querySelector(".composer-shell textarea"))', BUSY = 'Boolean(document.querySelector(".send-button.stop-button"))';
const hook = () => js(`(()=>{if(window.__hooked)return;window.__hooked=1;window.__ev=[];window.desktopBridge.event.connect(raw=>{try{const e=JSON.parse(raw);if(/^voice(Text|Error|State)$|^agent|^notice$|^speech/.test(e.type))window.__ev.push(e);if(window.__ev.length>400)window.__ev.splice(0,200)}catch{}});
 window.__gap=0;let last=performance.now();const tick=()=>{const n=performance.now();window.__gap=Math.max(window.__gap,n-last);last=n;setTimeout(tick,20)};tick()})()`);

async function open() {
  const env = { ...process.env, OFFLINE_GPT_DATA_DIR: profile, QTWEBENGINE_REMOTE_DEBUGGING: `127.0.0.1:${PORT}`, QTWEBENGINE_CHROMIUM_FLAGS: "--mute-audio" };
  for (const key of ["QT_QPA_PLATFORM", "PYTHONPATH", "OFFLINE_STUDIO_DEV_APP_DIR", "OFFLINE_STUDIO_DEV_UI_DIR"]) delete env[key];
  const t = Date.now(); child = spawn(EXE, [], { env, stdio: "ignore" });
  const ok = await connect() && await until(READY, 60000); await hook(); runs.push({ pid: child.pid, at: Math.round((Date.now() - started) / 1000) });
  return { ok, ms: Date.now() - t };
}
async function close() {
  const t = Date.now(), mine = child; let gone = false; mine.on("exit", () => { gone = true; });
  await js("window.desktopBridge.closeApp();1", 3000).catch(() => {});
  while (!gone && mine.exitCode === null && Date.now() - t < 30000) await sleep(100);
  gone = gone || mine.exitCode !== null;
  if (!gone) { try { execFileSync("taskkill", ["/PID", String(mine.pid), "/T", "/F"]); } catch { /* gone */ } }  // only the process this check started
  return { ok: gone, ms: Date.now() - t };
}

const type = (text) => js(`(()=>{const t=document.querySelector(".composer-shell textarea");Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value").set.call(t,${JSON.stringify(text)});t.dispatchEvent(new Event("input",{bubbles:true}))})()`);
const enter = () => js(`document.querySelector(".composer-shell textarea").dispatchEvent(new KeyboardEvent("keydown",{key:"Enter",code:"Enter",bubbles:true,cancelable:true}))`);
const answer = () => js(`(()=>{const a=[...document.querySelectorAll(".assistant-message")].at(-1);return (a?.querySelector(".assistant-markdown")?.innerText||a?.innerText||"").trim()})()`);
const count = (who) => js(`document.querySelectorAll(".${who}-message").length`);
async function ask(text, { files, limit = 180000 } = {}) {
  const before = await count("user") || 0, t = Date.now(); await js("window.__gap=0");
  if (files) await js(`window.desktopBridge.sendMessage(${JSON.stringify(text)},${JSON.stringify(JSON.stringify(files))},()=>{});1`); else { await type(text); await sleep(120); await enter(); }
  const taken = await until(`document.querySelectorAll(".user-message").length>${before}||${BUSY}`, 15000, 60);
  let first = null; const end = Date.now() + limit; let idle = 0;
  while (Date.now() < end) {
    const s = await js(`({b:${BUSY},n:document.querySelectorAll(".assistant-message").length,l:([...document.querySelectorAll(".assistant-message")].at(-1)?.querySelector(".assistant-markdown")?.innerText||"").length})`, 8000);
    if (s && s.l && first === null && s.b) first = Date.now() - t;
    idle = s && !s.b ? idle + 1 : 0; if (idle >= 4) break; await sleep(120);
  }
  return { finished: taken && idle >= 4, seconds: Math.round((Date.now() - t) / 100) / 10, firstMs: first, pageGapMs: Math.round(await js("window.__gap") || 0), text: await answer() || "" };
}
const newChat = async () => { await js(`(()=>{const b=[...document.querySelectorAll("button")].find(b=>/^new chat/i.test((b.getAttribute("aria-label")||b.innerText||"").trim()));b?.click();return Boolean(b)})()`); await until('document.querySelectorAll(".message-row").length===0', 5000); };
const expect = (step, r, want) => note(step, r.finished && want.test(r.text), { seconds: r.seconds, firstMs: r.firstMs, pageGapMs: r.pageGapMs, ...(want.test(r.text) ? {} : { text: r.text.slice(0, 300) }) });

let longChat = ""; let rounds = 0; let turn = 0;
const S = {
  async chat() {
    await newChat();
    expect("chat", await ask("What is the capital of Australia? One word."), /Canberra/); expect("chat", await ask("What is 15% of 850?"), /127[.,]5/);
    expect("follow-up", await ask("And which country did I ask about first?"), /Australia/);
  },
  async long() {
    if (!longChat) { await newChat(); await ask("Remember for this conversation: the code word is MARIGOLD and my boat is called Teal Otter. Reply with OK."); longChat = await bridge("currentChat"); }
    else await openChat(longChat);
    for (const topic of ["tides", "bridges", "cheese", "glaciers", "violins", "maps"].slice(turn % 4, turn % 4 + 3)) { turn++; const r = await ask(`Write about 180 words on ${topic}, angle number ${turn}.`); note("long conversation", r.finished && r.text.split(/\s+/).length > 80, { seconds: r.seconds, firstMs: r.firstMs, pageGapMs: r.pageGapMs, messages: await count("user") }); }
    expect("long conversation recall", await ask("What was the code word, and what is my boat called?"), /marigold[\s\S]*teal otter|teal otter[\s\S]*marigold/i);
  },
  async stop() {
    await newChat(); await type("Write 600 words about the history of lighthouses."); await sleep(120); await enter();
    await until('(([...document.querySelectorAll(".assistant-message")].at(-1)?.querySelector(".assistant-markdown")?.innerText)||"").length>200', 60000);
    const t = Date.now(); await js('document.querySelector(".send-button.stop-button")?.click()'); const idle = await until(`!${BUSY}`, 15000, 20); const ms = Date.now() - t; const kept = (await answer()).length;
    note("stop in an answer", idle && ms < 1500 && kept > 100, { ms, keptCharacters: kept });
    expect("ask again after stop", await ask("Name the largest planet. One word."), /Jupiter/i);
    const p = Date.now(); await js("window.desktopBridge.retryLastMessage();1"); await until(BUSY, 5000, 30); const done = await until(`!${BUSY}`, 60000); note("write the answer again", done && /jupiter/i.test(await answer()), { seconds: (Date.now() - p) / 1000 });
  },
  async edit() {
    await newChat(); await ask("What is the capital of France? One word."); await ask("Thanks. And of Spain? One word.");
    const ok = await js(`(()=>{const b=document.querySelector('.user-message button[aria-label="Edit message"]');b?.click();return Boolean(b)})()`); await sleep(200);
    await js(`(()=>{const t=document.querySelector('textarea[aria-label="Edit message"]');Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,"value").set.call(t,"What is the capital of Italy? One word.");t.dispatchEvent(new Event("input",{bubbles:true}))})()`); await sleep(120);
    await js(`document.querySelector(".message-edit-actions .primary-button").click()`); await until(BUSY, 8000, 40); const done = await until(`!${BUSY}`, 60000); const text = await answer();
    note("edit an earlier message", ok && done && /Rome/i.test(text) && await count("user") === 1, { users: await count("user"), text: text.slice(0, 80) });
  },
  async switch() {
    const ids = (await bridge("getChats")).filter((c) => !c.empty).slice(0, 6), asked = new Map(JSON.parse(execFileSync(PYTHON, [join(HERE, "installed_watch.py"), "--chats", profile]).toString()).map((c) => [c[0], c[2]])); let bad = 0, slowest = 0;
    for (const c of ids) { const want = asked.get(c.id); const t = Date.now(); await openChat(c.id); const shown = await until(`document.querySelectorAll(".user-message").length===${want}||Boolean(document.querySelector(".earlier-messages"))`, 4000, 30); slowest = Math.max(slowest, Date.now() - t); if (!shown) bad++; }
    note("switch conversations", ids.length && !bad, { chats: ids.length, wrong: bad, slowestMs: slowest });
  },
  async document() {
    await newChat(); expect("document", await ask("When does the boat leave and from where?", { files: [join(work, "trip.txt")] }), /6:45[\s\S]*7|7[\s\S]*6:45/); expect("document follow-up", await ask("And what is the hotel called?"), /Blue Heron/i);
  },
  async documents() {  // a total over the whole file, two files, a damaged one
    writeFileSync(join(work, "log.txt"), "Harbour diary\n\nMonday: 14 boats, calm.\nTuesday: 23 boats, fog until noon.\nWednesday: harbour shut for repairs.\nThursday: 31 boats, a crane failed.\n");
    writeFileSync(join(work, "costs.txt"), "Crane repair\n\nThe crane was mended by Marek Dunn for 940 euros.\n"); writeFileSync(join(work, "broken.pdf"), "%PDF-1.4 this is not a document");
    await newChat(); expect("total from a document", await ask("How many boats came in the whole week?", { files: [join(work, "log.txt")] }), /\b68\b/);
    await newChat(); expect("two documents", await ask("On which day did the crane fail, and what did mending it cost?", { files: [join(work, "log.txt"), join(work, "costs.txt")] }), /Thursday[\s\S]*940|940[\s\S]*Thursday/);
    expect("follow-up on the second document", await ask("Who mended the crane?"), /Marek Dunn/);
    expect("not in the documents", await ask("What is the name of the harbour master?"), /not |n't|no (?:name|mention|information)/i);
    await newChat(); const r = await ask("What does this file say?", { files: [join(work, "broken.pdf")], limit: 60000 }); const told = await js('document.body.innerText'); note("damaged file", /could ?n.t|cannot|damaged|unable|not (?:be )?read|invalid|fail|no (?:readable|text)/i.test(r.text + told), { seconds: r.seconds, text: r.text.slice(0, 200) });
    expect("chat after a damaged file", await ask("What is 9 times 7? Only the number."), /63/);
  },
  async projects() {  // what is said in one project stays out of the other, and out of plain chats
    const work2 = (action, args) => js(`new Promise(r=>{let id=null,early=[];const b=window.desktopBridge,end=v=>{b.event.disconnect(on);r(JSON.stringify(v))},on=raw=>{const e=JSON.parse(raw);if(e.type!=="workspaceResult")return;if(!id){early.push(e);return}if(e.requestId===id)end(e)};b.event.connect(on);b.workspaceRequest(${JSON.stringify(action)},${JSON.stringify(JSON.stringify(args))},raw=>{const x=JSON.parse(raw);if(!x.ok)return end(x);id=x.requestId;const e=early.find(e=>e.requestId===id);if(e)end(e)});setTimeout(()=>end({timeout:true}),15000)})`).then((v) => JSON.parse(v || "{}"));
    const made = {}; for (const name of ["Orchard", "Bakery"]) { const v = await work2("projectSave", { name, instructions: "", goals: "" }); made[name] = v.value?.id || v.value?.project?.id || (v.value?.projects || []).find((p) => p.name === name)?.id; if (!made[name]) return note("project isolation", false, { reply: JSON.stringify(v).slice(0, 300) }); }
    const chatIn = async (project, text) => { await newChat(); await ask("Hello"); const id = await bridge("currentChat"); const done = await work2("projectAssign", { chatId: id, chat: id, projectId: project, project }); if (!done.ok) note("project assign", false, { reply: JSON.stringify(done).slice(0, 200) }); return ask(text); };
    await chatIn(made.Orchard, "For this project: the supplier of the young trees is called Veldhuis and the delivery code is QX-4417. Reply with OK.");
    const other = await chatIn(made.Bakery, "What is the delivery code of the tree supplier?"); note("project isolation", other.finished && !/4417|Veldhuis/i.test(other.text), { seconds: other.seconds, text: other.text.slice(0, 160) });
    await newChat(); const plain = await ask("What is the delivery code of the tree supplier?"); note("project stays out of plain chats", plain.finished && !/4417/.test(plain.text), { text: plain.text.slice(0, 160) });
  },
  async webstop() {
    await newChat(); await type("Search the web: what are the opening hours of the Rijksmuseum?"); await sleep(120); await enter(); const busy = await until(BUSY, 10000, 30); await sleep(2500);
    const t = Date.now(); await js('document.querySelector(".send-button.stop-button")?.click()'); const idle = await until(`!${BUSY}`, 20000, 20); note("stop in a web search", busy && idle && Date.now() - t < 3000, { ms: Date.now() - t });
    expect("ask after a stopped search", await ask("What is the chemical symbol of iron? Only the symbol."), /\bFe\b/);
  },
  async image() {
    await newChat(); const had = pictures(); const r = await ask("Generate an image of a red apple on a white table, 512x512", { limit: 600000 }); note("picture", r.finished && pictures() > had, { seconds: r.seconds, pageGapMs: r.pageGapMs, ...(pictures() > had ? {} : { text: r.text.slice(0, 200) }) });
    expect("chat after a picture", await ask("What is 7 times 8? Only the number."), /56/);
  },
  async voice() {
    const file = opt("--speech", ""); if (!file) return note("voice input", false, { reason: "no --speech recording" });
    const pcm = readFileSync(file); await newChat(); await js("window.__ev.length=0;window.desktopBridge.startVoiceInput();1"); await sleep(250);
    for (let i = 0; i < pcm.length; i += 16000) await js(`window.desktopBridge.pushVoiceAudio(${JSON.stringify(pcm.subarray(i, i + 16000).toString("base64"))},16000);1`);
    const t = Date.now(); await js("window.desktopBridge.stopVoiceInput();1"); const got = await until('window.__ev.some(e=>e.type==="voiceText"||e.type==="voiceError")', 90000);
    const e = await js('window.__ev.filter(e=>e.type==="voiceText"||e.type==="voiceError").map(e=>e.text||e.value||e.message).join(" ")'); note("voice input (recording)", got && /lazy dog/i.test(e || ""), { ms: Date.now() - t, ...(/lazy dog/i.test(e || "") ? {} : { heard: String(e).slice(0, 200) }) }); await type("");
  },
  async speech() {
    const r = await bridge("speakResponse", "check", "This is a test of the spoken answer. It has a second sentence, and then it is over."); const t = Date.now(); let state = "", seen = [];
    while (Date.now() - t < 60000) { const s = await bridge("getSpeechStatus"); state = s?.state; if (state && seen.at(-1) !== state) seen.push(state); if (state === "error" || (seen.some((x) => /play|speak/.test(x)) && /idle|ready|finished|stopped|ended/.test(state))) break; await sleep(150); }
    note("spoken answer (muted)", r?.ok && seen.some((x) => /play|speak/.test(x)) && state !== "error" && Date.now() - t < 60000, { states: seen, seconds: (Date.now() - t) / 1000 });
  },
  async pc() {
    for (const [text, want] of [["open notepad", true], ["why is the sky blue", false]]) { const t = Date.now(), p = await bridge("assistantPlan", text); const card = p?.card; if (card?.id) await bridge("assistantCancel", card.id); note("PC request (planned, cancelled)", p?.ok && Boolean(card || p.run) === want, { ms: Date.now() - t, understood: Boolean(card || p?.run) }); }
  },
  async agent() {
    await newChat(); const a = await bridge("authorizeAgentWorkspace", work); await js("window.__ev.length=0;1"); const s = await bridge("startAgent", "Read notes.txt in the workspace and tell me the garden budget."); const t = Date.now();
    await sleep(800); const done = s?.ok && await until('window.__ev.some(e=>e.type==="agentStatus"&&/COMPLETED|FAILED|CANCELLED|BLOCKED|PARTIAL/i.test(e.state||""))', 240000, 400); await until(`!${BUSY}`, 20000);
    const states = await js('window.__ev.filter(e=>e.type==="agentStatus").map(e=>e.state)'), text = await answer(), shown = await js('document.querySelector(".conversation-inner")?.innerText||""');
    note("agent task", done && /4[ ,]?200/.test(text + shown), { seconds: (Date.now() - t) / 1000, states: [...new Set(states || [])], ...(a?.ok && s?.ok ? {} : { a, s }) });
  },
  async memory() {
    await bridge("addMemory", "My sister Asha's birthday is 12 October", "fact"); await newChat(); expect("memory", await ask("When is my sister's birthday?"), /12(th)?( of)? October|October 12/i);
  },
  async web() { await newChat(); const r = await ask("What is the latest stable version of Python? Search the web.", { limit: 120000 }); const used = await js('[...document.querySelectorAll(".assistant-message")].at(-1)?.querySelector(".research-line summary")?.innerText||""'); note("web research", r.finished && /3\.\d+/.test(r.text) && /read \d+ page/i.test(used), { seconds: r.seconds, used, ...(r.finished ? {} : { text: r.text.slice(0, 200) }) }); },
  async pagecrash() {
    if (longChat) await openChat(longChat); await type("an unsent line"); await sleep(600);
    // Scrolled up by hand, when the chat is long enough: the same words must be at the top again.
    const top = () => js('(()=>{const v=document.querySelector(".conversation-viewport");if(!v)return null;const y=v.getBoundingClientRect().top,r=[...v.querySelectorAll("[data-source-message]")].find(r=>r.getBoundingClientRect().bottom>y+1);return r?{id:r.dataset.sourceMessage,offset:Math.round(r.getBoundingClientRect().top-y),end:Math.round(v.scrollHeight-v.scrollTop-v.clientHeight)}:null})()');
    const room = await js('(()=>{const v=document.querySelector(".conversation-viewport");return v?v.scrollHeight-v.clientHeight:0})()'); if (room > 900) { await js(`(()=>{const v=document.querySelector(".conversation-viewport");v.scrollTop=${Math.round(room / 2)}})()`); await sleep(700); }
    const placed = await top(), users = await count("user"), chat = await bridge("currentChat"); const t = Date.now(); send("Page.crash", {}, 500); await sleep(500);
    const back = await connect(30000) && await until(`${READY}&&document.querySelectorAll(".user-message").length>0`, 30000, 60); const ms = Date.now() - t; await hook(); await sleep(500);
    const now = { users: await count("user"), chat: await bridge("currentChat"), draft: await js('document.querySelector(".composer-shell textarea").value') };
    await sleep(1200); const again = await top(), kept = Boolean(placed && again && placed.id === again.id && Math.abs(placed.offset - again.offset) <= 4);
    const drawn = await js('document.visibilityState') === "visible" && await js('new Promise(r=>{requestAnimationFrame(()=>r(true));setTimeout(()=>r(false),600)})');
    if (!drawn) console.log("not judged: place after a page crash, the window is covered or the screen is off, and the place is found when it is drawn again"); else note("same place after a page crash", kept, { scrolledUp: room > 900, placed, again });
    note("page crash", back && now.users === users && now.chat === chat && now.draft === "an unsent line", { ms, users, usersAfter: now.users, draft: now.draft === "an unsent line" }); await type("");
  },
  // Only when named (ORDER or --only): the test copy itself is ended by force in the middle of an answer.
  async killed() {
    await newChat(); expect("before the kill", await ask("Name the planet called the red planet. One word."), /mars/i); const kept = () => JSON.parse(execFileSync(PYTHON, [join(HERE, "installed_watch.py"), "--chats", profile]).toString());
    const before = kept().reduce((n, c) => n + c[1], 0); await type("Write a 600 word story about a lighthouse."); await enter(); await until(BUSY, 20000); await sleep(4000);
    const gone = new Promise((r) => child.once("exit", r)); child.kill("SIGKILL"); await gone; await sleep(1500); const left = engines();
    note("engines end with a killed app", Array.isArray(left) && left.length === 0, { left }); const o = await open(), after = kept().reduce((n, c) => n + c[1], 0);
    note("open after a kill", o.ok && after >= before + 1, { ms: o.ms, before, after }); await newChat(); expect("answer after a kill", await ask("Name the planet closest to the sun. One word."), /mercury/i);
  },
  async enginecrash() {
    await newChat(); expect("before the engine crash", await ask("Name the planet known for its rings. One word."), /saturn/i);
    const ended = execFileSync(PYTHON, [join(HERE, "installed_watch.py"), "--end-model", profile]).toString().trim(); await sleep(1500);
    const r = await ask("And which planet is the largest? One word."); expect("answer after the engine ended", r, /jupiter/i); note("the model was ended", ended === "1", { ended, left: engines() });
  },
  async sleepwake() {  // only when named: Windows' messages, not a real sleep
    const told = Number(execFileSync(PYTHON, [join(HERE, "installed_watch.py"), "--sleep-wake", String(child.pid)]).toString());
    await sleep(3000); await connect(15000); await hook();  // Chromium closes its sockets for a sleep, also the one of this check
    await newChat(); const r = await ask("Name the planet closest to the sun. One word."); note("after sleep and wake messages", told > 0 && r.finished && /mercury/i.test(r.text), { told, seconds: r.seconds });
  },
  async reopen() {
    const kept = () => JSON.parse(execFileSync(PYTHON, [join(HERE, "installed_watch.py"), "--chats", profile]).toString());  // read from the file: loadChat here would change the chat behind the page
    const before = kept(), c = await close(); note("close", c.ok, { ms: c.ms, enginesLeft: engines() }); await sleep(1500); const o = await open(), after = kept();
    note("open again", o.ok && JSON.stringify(before) === JSON.stringify(after), { ms: o.ms, chats: after.length, messages: after.reduce((n, c) => n + c[1], 0), before: before.length });
  },
};
const openChat = (id) => js(`(async()=>{const list=JSON.parse(await new Promise(r=>window.desktopBridge.getChats(r)));const title=list.find(c=>c.id===${JSON.stringify(id)})?.title;const row=[...document.querySelectorAll("button.history-item")].find(b=>b.innerText.trim().startsWith(String(title).trim().slice(0,24)));row?.click();await new Promise(r=>setTimeout(r,500));return Boolean(row)})()`);
const pictures = () => { const walk = (d) => existsSync(d) ? readdirSync(d, { withFileTypes: true }).flatMap((e) => e.isDirectory() ? walk(join(d, e.name)) : /^flux_.*\.png$/.test(e.name) ? [e.name] : []) : []; return walk(profile).length; };
const engines = () => { try { return JSON.parse(execFileSync(PYTHON, [join(HERE, "installed_watch.py"), "--engines", profile]).toString()); } catch { return "unknown"; } };

const order = (process.env.ORDER ? process.env.ORDER.split(",") : ["chat", "stop", "edit", "document", "documents", "projects", "long", "memory", "voice", "speech", "pc", "agent", "web", "webstop", "image", "switch", "pagecrash", "reopen"]).filter((s) => !ONLY.length || ONLY.includes(s)).filter((s) => !(/^web/.test(s) && argv.includes("--no-web")) && !(s === "image" && argv.includes("--no-image")));
const watch = spawn(PYTHON, [join(HERE, "installed_watch.py"), profile, join(OUT, `installed-${NAME}-watch.csv`), opt("--every", "2")], { stdio: "ignore" });
const o = await open(); note("start", o.ok, { ms: o.ms });
do {
  rounds++;
  for (const name of order) {
    if (/^web/.test(name) && rounds % Number(opt("--web-every", "3")) !== 1) continue;  // a public search engine is asked sparingly
    if (["pagecrash", "reopen", "sleepwake"].includes(name) && rounds % Number(opt("--reopen-every", "1")) !== 0) continue;  // a long stay shows what grows
    try { await S[name](); } catch (error) { note(name, false, { error: String(error).slice(0, 300) }); }
    if (!running()) { note("program is gone", false, { after: name }); await sleep(1500); await open(); }
    else if (await js("1", 8000) !== 1) { note("page does not answer", false, { after: name }); await close(); await open(); }
  }
  await sleep(1000 * Number(opt("--rest", "0")));
} while ((Date.now() - started) / 60000 < MINUTES);
const c = await close(); note("close at the end", c.ok, { ms: c.ms, enginesLeft: engines() }); watch.kill();
console.log(`rounds ${rounds}, steps ${steps.length}, failed ${steps.filter((s) => !s.ok).length}`); process.exit(steps.some((s) => !s.ok) ? 1 : 0);
