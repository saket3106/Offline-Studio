// Override audit (run: CSS_AUDIT=redesign.css,parity.css npx playwright test --config playwright.visual.config.js important-audit).
// For the listed files it finds the `!important` flags that change no computed value on any covered screen,
// as one set: every candidate is switched off together, the ones whose elements change are put back, until
// stable on every screen; the final set is then checked again on all screens. Result: ../docs/css-audit.json.
// Settings is opened at every section (closed disclosures expanded); flags in styles.css cannot be audited (its
// Tailwind @import adds rules the source does not have). A flag is kept when its rule only applies on hover/focus/other states, never matched an element on any
// screen, sits in a container query, or is a transition/animation property: the audit cannot see those.
import { expect, test } from "@playwright/test";
import { readFileSync, writeFileSync } from "node:fs";
import { parseCss } from "./cssSource.js";

const FILES = (process.env.CSS_AUDIT || "").split(",").map((f) => f.trim()).filter(Boolean);
const FIXED = new Date("2026-12-12T10:00:00+05:30");
const VIEWS = ["chat", "home", "Images", "Library", "Projects", "Knowledge", "settings", "voice", "menu"];
const SIZES = [{ width: 1280, height: 800 }, { width: 640, height: 400 }, { width: 1600, height: 1000 }];
const THEMES = ["dark", "light"];

async function open(context, view, theme, size) {
  const page = await context.newPage();
  await page.clock.install({ time: FIXED });
  await page.setViewportSize(size);
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: theme });
  await page.goto(view === "voice" ? "/?mock&voice=listening" : "/?mock");
  await expect(page.locator(".composer-shell")).toBeVisible();
  const rail = page.getByRole("navigation", { name: "Primary destinations" });
  if (view === "home") await page.keyboard.press("Control+n").catch(() => {});
  else if (view.startsWith("settings")) {
    // "settings:N" opens section N with its closed disclosures expanded (the rules there are checked too).
    await page.keyboard.press("Control+,");
    const dialog = page.getByRole("dialog", { name: "Settings" });
    await expect(dialog).toBeVisible();
    await page.waitForFunction((el) => el.getAnimations({ subtree: true }).every((a) => a.playState !== "running"), await dialog.elementHandle());
    const n = Number(view.split(":")[1] || 0);
    await dialog.getByRole("navigation", { name: "Settings sections" }).getByRole("button").nth(n).click({ timeout: 3000 }).catch(() => {});
    await page.waitForTimeout(250);
    for (const d of await dialog.locator("details:not([open]) > summary, [aria-expanded='false']:not([aria-haspopup])").all()) await d.click({ timeout: 1000 }).catch(() => {});
  }
  else if (view === "menu") await page.locator(".rail-profile").first().click().catch(() => {});
  else if (/^[A-Z]/.test(view)) await rail.getByRole("button", { name: view, exact: true }).click().catch(() => {});
  await page.waitForTimeout(500);
  await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  return page;
}

// Runs in the page. Keys are "file#ruleOrdinal|longhand".
function audit({ files, sourceSelectors, candidates, mode }) {
  const DYNAMIC = /:(hover|focus|focus-visible|focus-within|active|target|visited|link|any-link|playing|paused|user-invalid|user-valid|placeholder-shown|autofill|open|popover-open|modal|checked|indeterminate)\b|::(placeholder|selection|-webkit-[\w-]+|marker|backdrop|file-selector-button|first-line|first-letter|cue|part|slotted|highlight|view-transition)/;
  const freeze = document.createElement("style");
  freeze.textContent = "*,*::before,*::after{transition:none!important;animation:none!important}";
  document.head.append(freeze);
  const norm = (sel) => {
    const s = new CSSStyleSheet();
    try { s.insertRule(sel + "{}"); return s.cssRules[0].selectorText; } catch { return null; }
  };
  const entries = new Map(); // key -> {rule, prop, value, els, pseudo}
  const alignment = {};
  for (const file of files) {
    const node = [...document.querySelectorAll("style[data-vite-dev-id]")].find((n) => n.getAttribute("data-vite-dev-id").replace(/\\/g, "/").endsWith("/src/" + file));
    if (!node) { alignment[file] = "not loaded"; continue; }
    const styleRules = [];
    const walk = (list, ctx) => {
      for (const r of list) {
        if (r instanceof CSSMediaRule) walk(r.cssRules, { ...ctx, active: ctx.active && matchMedia(r.media.mediaText).matches });
        else if (r instanceof CSSSupportsRule) walk(r.cssRules, { ...ctx, active: ctx.active && CSS.supports(r.conditionText) });
        else if (typeof CSSLayerBlockRule !== "undefined" && r instanceof CSSLayerBlockRule) walk(r.cssRules, ctx);
        else if (typeof CSSContainerRule !== "undefined" && r instanceof CSSContainerRule) walk(r.cssRules, { ...ctx, unknown: true });
        else if (r instanceof CSSStyleRule) styleRules.push({ rule: r, ...ctx });
      }
    };
    walk(node.sheet.cssRules, { active: true, unknown: false });
    const wanted = sourceSelectors[file] || [];
    if (wanted.length !== styleRules.length) { alignment[file] = `rule count ${styleRules.length} vs source ${wanted.length}`; continue; }
    const bad = wanted.findIndex((sel, i) => norm(sel) !== styleRules[i].rule.selectorText);
    if (bad >= 0) { alignment[file] = `rule ${bad}: ${styleRules[bad].rule.selectorText} vs ${wanted[bad]}`; continue; }
    alignment[file] = "ok";
    styleRules.forEach(({ rule, active, unknown }, ordinal) => {
      for (let k = 0; k < rule.style.length; k++) {
        const prop = rule.style[k];
        if (rule.style.getPropertyPriority(prop) !== "important") continue;
        const key = `${file}#${ordinal}|${prop}`;
        let reason = "";
        if (/^(transition|animation)/.test(prop)) reason = "motion";
        else if (unknown) reason = "container";
        else if (DYNAMIC.test(rule.selectorText)) reason = "state";
        else if (!active) reason = "inactive";
        const pseudo = /::?after\b/.test(rule.selectorText) ? "::after" : /::?before\b/.test(rule.selectorText) ? "::before" : null;
        let els = [];
        if (!reason) {
          try { els = [...document.querySelectorAll(rule.selectorText.replace(/::?(before|after)\b/g, ""))].slice(0, 120); } catch { reason = "selector"; }
          if (!reason && !els.length) reason = "nomatch";
        }
        entries.set(key, { rule, prop, value: rule.style.getPropertyValue(prop), els, pseudo, reason });
      }
    });
  }
  const read = (e) => e.els.map((el) => getComputedStyle(el, e.pseudo).getPropertyValue(e.prop) + (e.pseudo ? "|" + getComputedStyle(el).getPropertyValue(e.prop) : ""));
  const measurable = [...entries].filter(([key, e]) => !e.reason && candidates.includes(key));
  const baseline = new Map(measurable.map(([key, e]) => [key, read(e)]));
  const off = new Set(measurable.map(([key]) => key));
  const setAll = (flag) => { for (const [key, e] of measurable) e.rule.style.setProperty(e.prop, e.value, off.has(key) && !flag ? "" : "important"); };
  let changed = [];
  for (let round = 0; round < 12; round++) {
    setAll(false);
    changed = [...off].filter((key) => { const e = entries.get(key); return JSON.stringify(read(e)) !== JSON.stringify(baseline.get(key)); });
    if (!changed.length || mode === "verify") break;
    for (const key of changed) off.delete(key);
  }
  setAll(true);
  freeze.remove();
  const status = {};
  for (const [key, e] of entries) status[key] = e.reason || (off.has(key) && !changed.includes(key) ? "same" : candidates.includes(key) ? "diff" : "excluded");
  return { alignment, status, verifyFailures: mode === "verify" ? changed : [] };
}

test.skip(!FILES.length, "set CSS_AUDIT to a comma-separated list of src/*.css files");
test.setTimeout(90 * 60 * 1000);

test("important audit", async ({ context }) => {
  let page;
  const sources = {}, sourceSelectors = {};
  for (const file of FILES) {
    const text = readFileSync(new URL(`../src/${file}`, import.meta.url), "utf8");
    sources[file] = parseCss(text);
    sourceSelectors[file] = sources[file].map((r) => r.selector);
  }
  // Every Settings section is its own screen: before, only the first was seen and flags whose rules touch the
  // other sections had to be put back wholesale (restore-scan).
  page = await open(context, "settings", "dark", SIZES[0]);
  const sectionCount = await page.getByRole("navigation", { name: "Settings sections" }).getByRole("button").count();
  await page.close();
  const views = VIEWS.flatMap((v) => (v === "settings" ? Array.from({ length: sectionCount }, (_, i) => `settings:${i}`) : [v]));
  const screens = [];
  for (const theme of THEMES) for (const size of SIZES) for (const view of views) screens.push({ view, theme, size });
  const verdict = new Map(); // key -> "diff" | "same" (seen same at least once, never diff)
  let candidates = null, alignment = null;
  const all = new Set();
  // Pass 1: narrow the set screen by screen (a key that changes anywhere is out for good).
  for (const s of screens) {
    page = await open(context, s.view, s.theme, s.size);
    if (!candidates) {
      const probe = await page.evaluate(audit, { files: FILES, sourceSelectors, candidates: [], mode: "probe" });
      alignment = probe.alignment;
      candidates = Object.keys(probe.status);
      candidates.forEach((k) => all.add(k));
    }
    const res = await page.evaluate(audit, { files: FILES, sourceSelectors, candidates, mode: "narrow" });
    for (const [key, st] of Object.entries(res.status)) {
      if (st === "diff") verdict.set(key, "diff");
      else if (st === "same" && verdict.get(key) !== "diff") verdict.set(key, "same");
    }
    candidates = candidates.filter((k) => verdict.get(k) !== "diff");
    await page.close();
  }
  // Pass 2: the final set together, on every screen.
  let safe = [...verdict].filter(([, v]) => v === "same").map(([k]) => k);
  for (let attempt = 0; attempt < 4; attempt++) {
    const failures = new Set();
    for (const s of screens) {
      page = await open(context, s.view, s.theme, s.size);
      const res = await page.evaluate(audit, { files: FILES, sourceSelectors, candidates: safe, mode: "verify" });
      res.verifyFailures.forEach((k) => failures.add(k));
      await page.close();
    }
    if (!failures.size) break;
    safe = safe.filter((k) => !failures.has(k));
    if (attempt === 3) safe = [];
  }
  // Source declarations whose every longhand is safe.
  page = await open(context, "chat", "dark", SIZES[0]);
  const expand = await page.evaluate((props) => Object.fromEntries(props.map((p) => {
    if (p.startsWith("--")) return [p, [p]];
    const s = document.createElement("div").style; s.setProperty(p, "initial");
    return [p, [...Array(s.length).keys()].map((i) => s[i])];
  })), [...new Set(Object.values(sources).flatMap((rules) => rules.flatMap((r) => r.declarations.map((d) => d.property))))]);
  const safeSet = new Set(safe);
  const removable = {}, kept = {};
  for (const file of FILES) {
    removable[file] = [];
    sources[file].forEach((rule, ordinal) => {
      for (const d of rule.declarations) {
        if (!d.important) continue;
        const longhands = expand[d.property] || [];
        const ok = longhands.length && longhands.every((lh) => safeSet.has(`${file}#${ordinal}|${lh}`));
        if (ok) removable[file].push(d.start);
        else kept[file] = (kept[file] || 0) + 1;
      }
    });
  }
  const summary = Object.fromEntries(FILES.map((f) => [f, { removable: removable[f].length, kept: kept[f] || 0, alignment: alignment?.[f] }]));
  writeFileSync(new URL("../../docs/css-audit.json", import.meta.url), JSON.stringify({ summary, removable }, null, 1));
  console.log(JSON.stringify(summary));
  expect(Object.values(alignment || {}).every((a) => a === "ok"), JSON.stringify(alignment)).toBe(true);
});
