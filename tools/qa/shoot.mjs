// POLISH Step 0 screenshot driver. Usually started by tools/qa/shoot.py, which launches the mock UI and a headless
// browser. Direct use:
//   node tools/qa/shoot.mjs --cdp http://127.0.0.1:9444 --url "http://127.0.0.1:5199/?mock" --out <dir>
//        [--screens a,b] [--themes black,paper] [--sizes 1280x800@1,2560x1600@1.5] [--real]
// --real drives the installed app (CDP 9333) instead of the mock: user text and images are masked before capture.
import { mkdirSync, writeFileSync } from "node:fs";
import path from "node:path";
import { connect } from "./cdp_driver.mjs";
import { SCREENS, NOT_CAPTURED } from "./screens.mjs";

const arg = (k, d) => { const i = process.argv.indexOf("--" + k); return i > 0 ? process.argv[i + 1] : d; };
const real = process.argv.includes("--real");
const endpoint = arg("cdp", real ? "http://127.0.0.1:9333" : "http://127.0.0.1:9444");
const url = arg("url", "http://127.0.0.1:5199/?mock");
const out = arg("out", "docs/parity/qa/dev");
const only = arg("screens", "") ? new Set(arg("screens").split(",")) : null;
const THEMES = { black: "dark", paper: "light" };
const themes = arg("themes", "black,paper").split(",");
const sizes = arg("sizes", "1280x800@1,2560x1600@1.5").split(",").map((s) => { const [wh, dpr] = s.split("@"); const [w, hgt] = wh.split("x").map(Number); return { label: wh + (dpr === "1" ? "" : "@" + dpr), w, h: hgt, dpr: Number(dpr) }; });

// Privacy mask for --real: recents titles, message text and user images become grey bars before capture.
const MASK = `(() => { const s = document.createElement("style"); s.id = "qa-mask"; s.textContent = \`
  .sidebar .history-row *, .message-row :is(p,li,td,th,pre,code,h1,h2,h3,span), #main-content :is(figcaption,.my-image-caption,[class*=title],[class*=name]):not(button):not(h1):not(h2)
    { color: transparent !important; background: color-mix(in srgb, currentColor 0%, #8888 100%) !important; border-radius: 4px; text-shadow: none !important; }
  #main-content img, .lightbox-image, .image-editor img { filter: blur(24px) grayscale(1) !important; }\`; document.head.appendChild(s); return true; })()`;

const c = await connect(endpoint);
await c.send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }] }); // settled frames
const manifest = { created: new Date().toISOString(), mode: real ? "real" : "mock", url, themes, sizes: sizes.map((s) => s.label), shots: [], failures: [], notCaptured: NOT_CAPTURED };
for (const size of sizes) {
  await c.send("Emulation.setDeviceMetricsOverride", { width: Math.round(size.w / size.dpr), height: Math.round(size.h / size.dpr), deviceScaleFactor: size.dpr, mobile: false });
  for (const theme of themes) {
    for (const screen of SCREENS) {
      if (only && !only.has(screen.name)) continue;
      const file = path.join(out, theme, size.label, screen.name + ".png");
      if (process.argv.includes("--verbose")) process.stderr.write(`
${theme} ${size.label} ${screen.name} `);
      c.current = screen.name;
      try {
        if (!real) {
          // Same starting state for every screen: drop remembered UI state (sidebar, tabs, scroll), keep only the theme.
          await c.evaluate(`Object.keys(localStorage).filter(k => k.startsWith("offlinegpt-ui-")).forEach(k => localStorage.removeItem(k)); localStorage.setItem("offlinegpt-ui-themeMode", ${JSON.stringify(JSON.stringify(THEMES[theme]))}); true`).catch(() => {});
          await c.navigate(url + (screen.query || ""));
        }
        await c.run(screen.steps, screen.arg ?? null);
        const hover = await c.evaluate("window.__qaHover || null");
        if (hover) await c.mouseMove(hover[0], hover[1]);
        const drag = await c.evaluate("window.__qaDrag || null");
        for (const pts of drag || []) {
          await c.send("Input.dispatchMouseEvent", { type: "mousePressed", x: pts[0][0], y: pts[0][1], button: "left", buttons: 1, clickCount: 1 });
          for (const [x, y] of pts.slice(1)) await c.send("Input.dispatchMouseEvent", { type: "mouseMoved", x, y, button: "left", buttons: 1 });
          const [x, y] = pts[pts.length - 1];
          await c.send("Input.dispatchMouseEvent", { type: "mouseReleased", x, y, button: "left", buttons: 0, clickCount: 1 });
        }
        await new Promise((r) => setTimeout(r, 350));
        const resolved = await c.evaluate("document.documentElement.dataset.theme");
        if (real) await c.evaluate(MASK);
        const shot = await c.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: false });
        mkdirSync(path.dirname(file), { recursive: true });
        writeFileSync(file, Buffer.from(shot.data, "base64"));
        manifest.shots.push({ screen: screen.name, theme, size: size.label, file: path.relative(out, file).replace(/\\/g, "/"), ref: screen.ref || "", resolvedTheme: resolved, viewFailed: await c.evaluate("!!document.querySelector('.view-recovery')") });
        if (real) await c.evaluate("document.getElementById('qa-mask')?.remove(); window.__qaHover = window.__qaDrag = null; true");
        process.stdout.write(".");
      } catch (e) {
        manifest.failures.push({ screen: screen.name, theme, size: size.label, error: String(e.message || e).slice(0, 300) });
        if (/CDP timeout/.test(String(e.message))) { manifest.aborted = `page stopped responding on ${screen.name}`; break; }
        process.stdout.write("x");
      }
    }
  }
}
await c.send("Emulation.clearDeviceMetricsOverride");
c.close();
mkdirSync(out, { recursive: true });
manifest.dialogs = c.dialogs;
// Unique uncaught page errors, with the first screen that raised each.
manifest.exceptions = [...new Map(c.exceptions.map((e) => [e.message, e])).values()];
writeFileSync(path.join(out, "manifest.json"), JSON.stringify(manifest, null, 1));
console.log(`\n${manifest.shots.length} shots, ${manifest.failures.length} failures -> ${out}`);
