// F6 perf probe (mock tier): Explore first paint, opening the editor and mask brush latency, measured in the page.
//   node tools/qa/perf.mjs --cdp http://127.0.0.1:9445 --url "http://localhost:5179/?mock" --out <dir> [--runs 5]
// Times are performance.now() deltas from the click to the frame after the target appears (two rAFs), so they include
// React render and layout but not the real backend. The real-app tier repeats this over CDP on the installed build.
import { writeFileSync, mkdirSync } from "node:fs";
import path from "node:path";
import { connect } from "./cdp_driver.mjs";

const arg = (k, d) => { const i = process.argv.indexOf("--" + k); return i > 0 ? process.argv[i + 1] : d; };
const cdp = arg("cdp", "http://127.0.0.1:9445"), url = arg("url", "http://localhost:5179/?mock"), out = arg("out", "."), runs = Number(arg("runs", 5));

const IN_PAGE = String.raw`
window.__perf = {
  frame: () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
  until: async (test, ms = 8000) => { const t = performance.now(); while (performance.now() - t < ms) { if (test()) return true; await new Promise((r) => setTimeout(r, 0)); } return false; },
  button: (re, sel = "button") => [...document.querySelectorAll(sel)].find((b) => re.test((b.getAttribute("aria-label") || "").trim()) || re.test((b.textContent || "").trim())),
  async timeClick(el, ready) { const t = performance.now(); el.click(); const ok = await this.until(ready); await this.frame(); return ok ? performance.now() - t : null; },
};`;

const median = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : null; };
const p95 = (a) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.ceil(s.length * 0.95) - 1)] : null; };
const fmt = (v) => (v == null ? "n/a" : v.toFixed(1) + " ms");

const page = await connect(cdp);
const results = { explore: [], editor: [], brushHandler: [], brushFrame: [] };
for (let i = 0; i < runs; i++) {
  await page.navigate(url);
  await page.evaluate(IN_PAGE + ";true");
  // Explore: click Images in the rail; first paint = the first template tile with a laid-out image box.
  results.explore.push(await page.evaluate(`(async () => {
    const p = window.__perf, railSel = ".rail-button, button.nav-item";
    // Leave Images on its Explore tab (the tab is remembered), go Home, then time the trip back.
    p.button(/^Images$/, railSel).click(); await p.until(() => p.button(/^Explore$/, "[role=tab]")); p.button(/^Explore$/, "[role=tab]").click(); await p.frame();
    p.button(/^Home$/, railSel).click(); await p.until(() => !document.querySelector(".image-card img")); await p.frame();
    return p.timeClick(p.button(/^Images$/, railSel), () => { const t = document.querySelector(".image-card img"); return !!t && t.getBoundingClientRect().height > 0; });
  })()`));
  // Editor: My images, then Edit image on the first card, until the selection canvas is laid out.
  results.editor.push(await page.evaluate(`(async () => {
    const p = window.__perf; const tab = p.button(/^My images$/, "[role=tab]"); if (tab) { tab.click(); await p.until(() => p.button(/^Edit image$/)); await p.frame(); }
    const edit = p.button(/^Edit image$/); if (!edit) return null;
    const ms = await p.timeClick(edit, () => !!document.querySelector(".image-editor img, [alt='Image being edited']"));
    const sel = p.button(/^Select & edit$/); if (sel) { sel.click(); await p.until(() => document.querySelector("canvas.image-editor-mask")); await p.frame(); }
    return ms;
  })()`));
  // Brush: 60 pointer moves across the canvas; handler = synchronous dispatch cost, frame = move to the painted frame.
  const brush = await page.evaluate(`(async () => {
    const p = window.__perf; const c = document.querySelector("canvas.image-editor-mask"); if (!c) return null;
    const r = c.getBoundingClientRect(), opts = (x, y) => ({ bubbles: true, clientX: x, clientY: y, pointerId: 1, pointerType: "mouse", buttons: 1, isPrimary: true });
    c.dispatchEvent(new PointerEvent("pointerdown", opts(r.left + r.width * 0.2, r.top + r.height * 0.5)));
    const handler = [], frame = [];
    for (let i = 0; i < 60; i++) {
      const x = r.left + r.width * (0.2 + i * 0.01), y = r.top + r.height * (0.5 + Math.sin(i / 5) * 0.1);
      const t = performance.now(); c.dispatchEvent(new PointerEvent("pointermove", opts(x, y))); handler.push(performance.now() - t);
      await new Promise((res) => requestAnimationFrame(() => res())); frame.push(performance.now() - t);
    }
    c.dispatchEvent(new PointerEvent("pointerup", opts(r.right, r.bottom)));
    return { handler, frame };
  })()`);
  if (brush) { results.brushHandler.push(...brush.handler); results.brushFrame.push(...brush.frame); }
}
page.close();

const row = (name, values, budget) => { const m = median(values.filter((v) => v != null)); const pass = m != null && m < budget; return { name, median: m, p95: p95(values.filter((v) => v != null)), budget, pass, n: values.length }; };
const rows = [
  row("Explore page first paint", results.explore, 300),
  row("Opening the editor", results.editor, 400),
  row("Mask brush: handler per stroke segment", results.brushHandler, 16),
  row("Mask brush: move to painted frame", results.brushFrame, 16.7 + 16),
];
mkdirSync(out, { recursive: true });
writeFileSync(path.join(out, "perf.json"), JSON.stringify({ url: url.replace(/\?.*$/, "?mock"), runs, results, rows }, null, 1));
const md = ["# F6 performance (mock tier)", "", `Measured ${new Date().toISOString().slice(0, 10)} in headless Edge against the mock dev server, ${runs} runs each. Click → second animation frame after the target is laid out.`, "",
  "| Operation | Median | p95 | Budget | Result |", "|---|---|---|---|---|",
  ...rows.map((r) => `| ${r.name} | ${fmt(r.median)} | ${fmt(r.p95)} | < ${r.budget} ms | ${r.pass ? "PASS" : "MISS"} |`), "",
  "The move-to-frame row includes waiting for the next display frame (up to 16.7 ms at 60 Hz), so its budget is the 16 ms handler budget plus one frame.",
  "Not measured in this tier: first token (needs the real chat model), generate/edit/upscale times (need FLUX), and the 45-minute soak."];
writeFileSync(path.join(out, "perf.md"), md.join("\n") + "\n");
console.log(md.slice(4, 10).join("\n"));
