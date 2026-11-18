// F0.5 control probe (mock UI only). For every harness screen: open it, list each visible control by accessible
// name, then click each one in a fresh copy of that screen and record uncaught page errors, contract errors and
// page dialogs. Nothing here touches the real app or real data: the page must be the ?mock build.
//   node tools/qa/controls.mjs --cdp http://127.0.0.1:9445 --url "http://localhost:5179/?mock" --out ../docs/parity/qa/controls-probe
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { connect } from "./cdp_driver.mjs";
import { SCREENS } from "./screens.mjs";

const arg = (k, d) => { const i = process.argv.indexOf(k); return i > 0 ? process.argv[i + 1] : d; };
const cdp = arg("--cdp", "http://127.0.0.1:9445"), url = arg("--url", "http://localhost:5179/?mock"), out = arg("--out", "controls-probe");
const only = arg("--screens", "");
if (!/[?&]mock\b/.test(url)) throw new Error("controls.mjs runs against the mock UI only");
mkdirSync(out, { recursive: true });

// Controls that leave the page or would act outside the mock are listed but not clicked.
const SKIP = /^(Skip to content)$/;
const LIST = `(() => {
  const sel = "button,a[href],input,select,textarea,[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox],[role=tab],[role=radio],[role=option],[role=switch],[role=checkbox],[role=slider]";
  const vis = (el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden" && !el.closest("[inert],[aria-hidden=true]");
  const nm = (el) => (el.getAttribute("aria-label") || el.getAttribute("title") || el.getAttribute("placeholder") || el.textContent || el.name || "").replace(/\\s+/g, " ").trim().slice(0, 80);
  const seen = new Map();
  for (const el of document.querySelectorAll(sel)) {
    if (!vis(el)) continue;
    const n = nm(el); if (!n) continue;
    const k = el.tagName.toLowerCase() + "|" + n;
    seen.set(k, (seen.get(k) || 0) + 1);
  }
  return [...seen].map(([k, count]) => { const [tag, name] = k.split("|"); return { tag, name, count }; });
})()`;
const CLICK = (tag, name) => `(async () => {
  const sel = "button,a[href],input,select,textarea,[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox],[role=tab],[role=radio],[role=option],[role=switch],[role=checkbox],[role=slider]";
  const vis = (el) => el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden" && !el.closest("[inert],[aria-hidden=true]");
  const nm = (el) => (el.getAttribute("aria-label") || el.getAttribute("title") || el.getAttribute("placeholder") || el.textContent || el.name || "").replace(/\\s+/g, " ").trim().slice(0, 80);
  const el = [...document.querySelectorAll(sel)].find((e) => vis(e) && e.tagName.toLowerCase() === ${JSON.stringify(tag)} && nm(e) === ${JSON.stringify(name)});
  if (!el) return { found: false };
  if (el.tagName === "A" && /^https?:/.test(el.getAttribute("href") || "") && !/localhost|127\\.0\\.0\\.1/.test(el.href)) return { found: true, clicked: false, why: "external link" };
  const before = document.body.innerHTML.length + "|" + location.href + "|" + (document.activeElement?.outerHTML || "").length;
  let contract = 0; const onc = () => contract++; window.addEventListener("studio:contract-error", onc);
  el.scrollIntoView?.({ block: "nearest" });
  if (el.tagName === "INPUT" && /^(text|search|number|range|)$/.test(el.type || "")) { el.focus(); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set; set.call(el, el.type === "number" || el.type === "range" ? (el.min || "1") : "QA probe"); el.dispatchEvent(new Event("input", { bubbles: true })); el.dispatchEvent(new Event("change", { bubbles: true })); }
  else if (el.tagName === "TEXTAREA") { el.focus(); Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(el, "QA probe"); el.dispatchEvent(new Event("input", { bubbles: true })); }
  else if (el.tagName === "SELECT") { if (el.options.length > 1) { el.selectedIndex = (el.selectedIndex + 1) % el.options.length; el.dispatchEvent(new Event("change", { bubbles: true })); } }
  else el.click();
  await new Promise((r) => setTimeout(r, 400));
  window.removeEventListener("studio:contract-error", onc);
  const after = document.body.innerHTML.length + "|" + location.href + "|" + (document.activeElement?.outerHTML || "").length;
  return { found: true, clicked: true, changed: before !== after, contract };
})()`;

const c = await connect(cdp);
// Mute: the mock never plays audio, but keep any element that tries silent.
await c.send("Emulation.setEmulatedMedia", { media: "screen" }).catch(() => {});
const results = [];
const screens = only ? SCREENS.filter((s) => only.split(",").includes(s.name)) : SCREENS;
const open = async (screen) => {
  c.current = screen.name;
  await c.navigate(url + (screen.query || ""));
  await c.evaluate("document.querySelectorAll('audio,video').forEach(m=>{m.muted=true;m.pause?.()});true");
  try { await c.run(screen.steps, screen.arg ?? null); return true; } catch (e) { return String(e.message || e).slice(0, 160); }
};
const clickedOnce = new Set();
for (const screen of screens) {
  const ok = await open(screen);
  if (ok !== true) { results.push({ screen: screen.name, error: ok }); continue; }
  const controls = await c.evaluate(LIST);
  for (const ctl of controls) {
    const key = ctl.tag + "|" + ctl.name;
    const row = { screen: screen.name, ...ctl };
    if (SKIP.test(ctl.name) || clickedOnce.has(key)) { row.skipped = clickedOnce.has(key) ? "clicked on an earlier screen" : "leaves the page"; results.push(row); continue; }
    const errorsBefore = c.exceptions.length, dialogsBefore = c.dialogs.length;
    const reopened = await open(screen);
    if (reopened !== true) { row.error = reopened; results.push(row); continue; }
    try { Object.assign(row, await c.evaluate(CLICK(ctl.tag, ctl.name))); } catch (e) { row.error = String(e.message || e).slice(0, 160); }
    row.exceptions = c.exceptions.slice(errorsBefore).map((x) => x.message);
    row.dialogs = c.dialogs.slice(dialogsBefore);
    if (row.clicked) clickedOnce.add(key);
    results.push(row);
    process.stdout.write(row.exceptions.length || row.contract ? "x" : ".");
  }
  console.log(" " + screen.name);
}
c.close();
const clicked = results.filter((r) => r.clicked);
const bad = results.filter((r) => (r.exceptions && r.exceptions.length) || r.contract);
writeFileSync(path.join(out, "controls.json"), JSON.stringify({ url, screens: screens.length, results }, null, 1));
console.log(`controls listed ${results.length}, clicked ${clicked.length}, with errors ${bad.length}`);
for (const r of bad) console.log("  ", r.screen, r.tag, r.name, (r.exceptions || []).join(" / "), r.contract ? "contract:" + r.contract : "");
