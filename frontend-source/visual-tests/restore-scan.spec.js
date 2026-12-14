// Finds `!important` flags removed since HEAD (git) whose rule applies to an element inside the Settings dialog in any
// section and either theme, and writes them to ../docs/css-restore.json for apply-css-restore.mjs.
// Run: npx playwright test --config playwright.visual.config.js restore-scan
// CSS_BASE=<folder> compares against copies of src/*.css saved in that folder instead of HEAD (for a second pass after
// rules were merged or removed, when the rule counts no longer match HEAD).
import { expect, test } from "@playwright/test";
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { parseCss } from "./cssSource.js";

const BASE = process.env.CSS_BASE;
const current = (file) => readFileSync(new URL(`../src/${file}`, import.meta.url), "utf8").replace(/\r\n/g, "\n");
const baseText = (file) => (BASE ? readFileSync(join(BASE, file), "utf8")
  : execFileSync("git", ["show", `HEAD:frontend-source/src/${file}`], { cwd: new URL("..", import.meta.url), encoding: "utf8", maxBuffer: 64 << 20 })).replace(/\r\n/g, "\n");
const FILES = BASE ? readdirSync(BASE).filter((f) => f.endsWith(".css") && baseText(f) !== current(f))
  : execFileSync("git", ["diff", "--name-only", "--", "src/"], { cwd: new URL("..", import.meta.url), encoding: "utf8" })
    .split(/\r?\n/).filter((f) => f.endsWith(".css")).map((f) => f.replace(/^frontend-source\//, "").replace(/^src\//, ""));

function removedFlags() {
  const out = [];
  for (const file of FILES) {
    const before = parseCss(baseText(file));
    const after = parseCss(current(file));
    if (before.length !== after.length) throw new Error(`${file}: rule count changed`);
    before.forEach((rule, ordinal) => {
      if (rule.selector !== after[ordinal].selector) throw new Error(`${file}: rule ${ordinal} changed`);
      rule.declarations.forEach((d, k) => {
        const now = after[ordinal].declarations[k];
        if (d.important && now && !now.important && now.property === d.property) out.push({ file, ordinal, index: k, selector: rule.selector, property: d.property });
      });
    });
  }
  return out;
}

test.setTimeout(30 * 60 * 1000);
test("restore scan", async ({ page }) => {
  const flags = removedFlags();
  const hit = new Set();
  for (const theme of ["dark", "light"]) {
    await page.setViewportSize({ width: 1280, height: 800 });
    await page.emulateMedia({ reducedMotion: "reduce", colorScheme: theme });
    await page.goto("/?mock");
    await expect(page.locator(".composer-shell")).toBeVisible();
    await page.keyboard.press("Control+,");
    const dialog = page.getByRole("dialog", { name: "Settings" });
    await expect(dialog).toBeVisible();
    const sections = dialog.getByRole("navigation", { name: "Settings sections" }).getByRole("button");
    const count = await sections.count();
    for (let i = 0; i < count; i++) {
      await sections.nth(i).click();
      await page.waitForTimeout(250);
      await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
      // Open every closed disclosure in the section so its contents are checked too.
      for (const d of await dialog.locator("details:not([open]) > summary, [aria-expanded='false']:not([aria-haspopup])").all()) await d.click({ timeout: 1000 }).catch(() => {});
      const found = await page.evaluate((list) => {
        const root = document.querySelector('[role="dialog"]');
        const els = [root, ...root.querySelectorAll("*")];
        return list.map((f, n) => {
          let sel = f.selector.replace(/::?(before|after|placeholder|selection|marker|backdrop|-webkit-[\w-]+)\b/g, "")
            .replace(/:(hover|focus|focus-visible|focus-within|active)\b/g, "");
          // Whole selector list: commas also appear inside :is()/:not(), so it is never split by hand.
          // A selector the browser cannot test here (stripped pseudo leaves it invalid) is restored to be safe.
          try { return els.some((el) => el.matches(sel)) ? n : -1; } catch { return n; }
        }).filter((n) => n >= 0);
      }, flags);
      found.forEach((n) => hit.add(n));
    }
  }
  const restore = [...hit].map((n) => flags[n]);
  writeFileSync(new URL("../../docs/css-restore.json", import.meta.url), JSON.stringify(restore, null, 1));
  console.log(`removed flags ${flags.length}, applying inside Settings ${restore.length}`);
});
