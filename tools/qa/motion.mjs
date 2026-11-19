// POLISH Step 0 motion probe. For each overlay, route and indicator it triggers the change, then records every
// running animation/transition (document.getAnimations()) and a screencast of the frames. A case fails when nothing
// animates or every animation has duration 0 (unless the app runs with reduced motion). Frame timestamps go to
// <out>/motion/<case>/ so tools/qa/motion_diff.py can measure the real on-screen duration and write motion.md.
//   node tools/qa/motion.mjs --cdp http://127.0.0.1:9444 --url "http://127.0.0.1:5199/?mock" --out <dir> [--cases a,b]
import { mkdirSync, writeFileSync, rmSync } from "node:fs";
import path from "node:path";
import { connect } from "./cdp_driver.mjs";

const arg = (k, d) => { const i = process.argv.indexOf("--" + k); return i > 0 ? process.argv[i + 1] : d; };
const endpoint = arg("cdp", "http://127.0.0.1:9444");
const url = arg("url", "http://127.0.0.1:5199/?mock");
const out = arg("out", "docs/parity/qa/dev");
const only = arg("cases", "") ? new Set(arg("cases").split(",")) : null;

// kind: what the brief calls it. setup puts the page in the "before" state; trigger makes the change (may set
// window.__qaHover for a real mouse move). Steps are serialised: use only h, arg and page globals.
const CASES = [
  { name: "menu_plus", kind: "Menu", setup: (h) => h.home(), trigger: (h) => h.click("Add files and tools", { settle: 0 }) },
  { name: "menu_effort", kind: "Menu", setup: (h) => h.home(), trigger: (h) => h.click(/^Thinking effort/, { settle: 0 }) },
  { name: "menu_profile", kind: "Menu", setup: (h) => h.home(), trigger: (h) => h.click("Profile and settings", { settle: 0 }) },
  { name: "menu_header_more", kind: "Menu", setup: (h) => h.home(), trigger: (h) => h.click("Workspace actions", { settle: 0 }) },
  { name: "menu_close", kind: "Menu", target: 150, setup: async (h) => { await h.home(); await h.click("Add files and tools"); }, trigger: (h) => h.key("Escape") },
  { name: "popover_model", kind: "Popover", setup: (h) => h.home(), trigger: (h) => h.click(/^Current model/, { settle: 0 }) },
  { name: "popover_status", kind: "Popover", setup: (h) => h.home(), trigger: (h) => h.click(/^Local runtime/, { settle: 0 }) },
  // Opened with Ctrl+, so the profile menu's exit does not overlap the dialog's entrance.
  { name: "dialog_settings_open", kind: "Dialog", setup: (h) => h.home(), trigger: (h) => h.key(",", { ctrlKey: true }) },
  { name: "dialog_settings_close", kind: "Dialog", target: 180, setup: (h) => h.settings("Appearance"), trigger: (h) => h.key("Escape") },
  { name: "tooltip_icon_button", kind: "Tooltip", setup: (h) => h.home(), trigger: async (h) => { h.hoverAt(h.find("Search commands")); } },
  { name: "toast_delete_undo", kind: "Toast", setup: (h) => h.rail("Home"), trigger: async (h) => { await h.click("Actions for Local research 3", { any: true, settle: 300 }); await h.click("Move to Recently deleted", { sel: "[role=menuitem]", settle: 0 }); } },
  { name: "route_home_to_images", kind: "Route", setup: (h) => h.home(), trigger: (h) => h.rail("Images") },
  { name: "route_images_to_library", kind: "Route", setup: (h) => h.rail("Images"), trigger: (h) => h.rail("Library") },
  { name: "route_library_to_projects", kind: "Route", setup: (h) => h.rail("Library"), trigger: (h) => h.rail("Projects") },
  { name: "route_chat_switch", kind: "Route", setup: (h) => h.rail("Home"), trigger: (h) => h.click(/^Local research 2$/, { sel: ".sidebar .history-item", settle: 0 }) },
  { name: "tab_images_indicator", kind: "Tab indicator", setup: (h) => h.images("Explore"), trigger: (h) => h.click("Templates", { sel: "[role=tab]", settle: 0 }) },
  { name: "segmented_theme", kind: "Segmented indicator", setup: (h) => h.settings("Appearance"), trigger: (h) => h.click("Paper", { sel: "[role=radio]", settle: 0 }) },
  { name: "message_action_reveal", kind: "Message actions", setup: async (h) => { await h.until(() => document.querySelector(".message-row"), 5000, "messages"); }, trigger: async (h) => { const rows = [...document.querySelectorAll(".message-row.assistant-message:not(:last-child)")]; const row = rows[0]; row.scrollIntoView({ block: "center" }); await h.wait(150); h.hoverAt(row); } },
  { name: "composer_grow", kind: "Composer height", setup: (h) => h.home(), trigger: (h) => h.type("QA line one\nQA line two\nQA line three\nQA line four") },
  { name: "send_stop_morph", kind: "Send/Stop morph", setup: (h) => h.home(), trigger: (h) => h.sendInEmptyChat("QA motion probe sample") },
];

const sampler = `(() => { const seen = new Map(); const desc = (a) => { const t = a.effect?.target; return (t ? t.tagName.toLowerCase() + (t.className && typeof t.className === "string" ? "." + t.className.trim().split(/\\s+/).slice(0, 2).join(".") : "") : "?") + " " + (a.transitionProperty || a.animationName || (a.constructor?.name === "Animation" ? "waapi" : "?")); };
  const start = performance.now(); window.__qaAnims = null;
  const tick = () => { for (const a of document.getAnimations()) { if (a.playState !== "running") continue; const k = desc(a); const d = Number(a.effect?.getTiming?.().duration) || 0; if (!seen.has(k) || seen.get(k) < d) seen.set(k, d); }
    if (performance.now() - start < 600) requestAnimationFrame(tick); else window.__qaAnims = [...seen].map(([k, d]) => ({ target: k, ms: Math.round(d) })); };
  requestAnimationFrame(tick); return true; })()`;

const c = await connect(endpoint);
await c.send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 800, deviceScaleFactor: 1, mobile: false });
await c.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "no-preference" }] });
const frames = [];
const results = [];
for (const kase of CASES) {
  if (only && !only.has(kase.name)) continue;
  const dir = path.join(out, "motion", kase.name);
  rmSync(dir, { recursive: true, force: true });
  mkdirSync(dir, { recursive: true });
  try {
    await c.evaluate(`Object.keys(localStorage).filter(k => k.startsWith("offlinegpt-ui-")).forEach(k => localStorage.removeItem(k)); localStorage.setItem("offlinegpt-ui-themeMode", '"dark"'); true`).catch(() => {});
    await c.navigate(url);
    await c.run(kase.setup);
    await new Promise((r) => setTimeout(r, 500));
    // 60 fps screencast of the change; frames are saved with their timestamps for motion_diff.py.
    let n = 0; const meta = [];
    c.onScreencast = (p) => { const f = `${String(n++).padStart(4, "0")}.jpg`; writeFileSync(path.join(dir, f), Buffer.from(p.data, "base64")); meta.push({ file: f, t: p.metadata.timestamp }); };
    await c.send("Page.startScreencast", { format: "jpeg", quality: 70, everyNthFrame: 1 });
    await new Promise((r) => setTimeout(r, 250));
    await c.evaluate(sampler);
    await c.run(kase.trigger);
    const hover = await c.evaluate("window.__qaHover || null");
    if (hover) { await c.mouseMove(hover[0], hover[1]); await c.evaluate("window.__qaHover = null; true"); }
    await new Promise((r) => setTimeout(r, 900));
    await c.send("Page.stopScreencast");
    c.onScreencast = null;
    const anims = (await c.evaluate("window.__qaAnims")) || [];
    const reduced = await c.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches");
    // Colour-only transitions (hover/state tints) are not motion; count opacity, transform, size and keyframes.
    const moving = anims.filter((a) => a.ms > 0 && !/(^| )(background-color|color|border-[a-z]+-color|outline-color|fill|stroke|box-shadow)$/.test(a.target));
    meta.sort((a, b) => a.t - b.t);
    writeFileSync(path.join(dir, "frames.json"), JSON.stringify(meta));
    results.push({ name: kase.name, kind: kase.kind, target: kase.target, pass: reduced || moving.length > 0, maxMs: Math.max(0, ...moving.map((a) => a.ms)), animations: anims, frames: meta.length });
    process.stdout.write(moving.length ? "." : "F");
  } catch (e) {
    results.push({ name: kase.name, kind: kase.kind, target: kase.target, pass: false, error: String(e.message || e).slice(0, 300), animations: [] });
    process.stdout.write("x");
  }
}
c.close();
writeFileSync(path.join(out, "motion.json"), JSON.stringify({ created: new Date().toISOString(), url, results }, null, 1));
const failed = results.filter((r) => !r.pass);
console.log(`\n${results.length - failed.length}/${results.length} cases animate; failing: ${failed.map((r) => r.name).join(", ") || "none"}`);
process.exit(failed.length ? 1 : 0);
