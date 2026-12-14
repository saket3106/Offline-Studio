// Opened states the main-screen baseline does not show: every popup button (menus, pickers) on each screen,
// every Settings section, and the hover look of the last message. Pixel-compared like screens.spec.js, snapshots in
// ../docs/ui-visual-baseline/states. Record with the CSS you trust (--update-snapshots), then compare after a change.
import { expect, test } from "@playwright/test";

const FIXED = new Date("2026-12-12T10:00:00+05:30");
const SCREENS = ["chat", "Images", "Library", "Projects", "Knowledge"];

async function open(page, theme, view) {
  await page.clock.install({ time: FIXED });
  await page.setViewportSize({ width: 1280, height: 800 });
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: theme });
  await page.goto("/?mock");
  await expect(page.locator(".composer-shell")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
  if (view !== "chat") {
    await page.getByRole("navigation", { name: "Primary destinations" }).getByRole("button", { name: view, exact: true }).click();
    await page.waitForTimeout(400);
  }
}
async function shot(page, theme, name) {
  await page.evaluate((t) => { document.documentElement.dataset.theme = t; }, theme);
  await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
  await expect(page).toHaveScreenshot(`states/${name}-${theme}.png`, { fullPage: false });
}

for (const theme of ["dark", "light"]) {
  for (const view of SCREENS) {
    test(`popups ${view} ${theme}`, async ({ page }) => {
      await open(page, theme, view);
      const popups = page.locator("main [aria-haspopup]:visible, aside [aria-haspopup]:visible, header [aria-haspopup]:visible, .composer-shell [aria-haspopup]:visible");
      const count = Math.min(await popups.count(), 8);
      for (let i = 0; i < count; i++) {
        const button = popups.nth(i);
        if (!(await button.isVisible()) || !(await button.isEnabled())) continue;
        // Wait for the menu itself, not a fixed delay: under full-suite load a row menu sometimes was not open after 250 ms.
        const expands = (await button.getAttribute("aria-expanded")) !== null;
        await button.click();
        if (expands) await expect(button).toHaveAttribute("aria-expanded", "true");
        await page.waitForTimeout(250);
        await shot(page, theme, `${view.toLowerCase()}-popup${i}`);
        await page.keyboard.press("Escape");
        if (expands) await expect(button).not.toHaveAttribute("aria-expanded", "true");
        await page.waitForFunction(() => !document.querySelector("[data-ending-style]"));
        await page.waitForTimeout(150);
      }
    });
  }
  test(`settings tabs ${theme}`, async ({ page }) => {
    await open(page, theme, "chat");
    await page.keyboard.press("Control+,");
    const dialog = page.getByRole("dialog", { name: "Settings" });
    await expect(dialog).toBeVisible();
    // The dialog scales in; a click while it moves made Playwright scroll the section list by 85 px (flaky shots).
    await page.waitForFunction((el) => !el.hasAttribute("data-starting-style") && el.getAnimations({ subtree: true }).every((a) => a.playState !== "running"), await dialog.elementHandle());
    await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));
    // Wide windows list the sections as buttons in "Settings sections" (narrow ones use a select instead).
    const sections = dialog.getByRole("navigation", { name: "Settings sections" }).getByRole("button");
    const count = Math.min(await sections.count(), 14);
    for (let i = 0; i < count; i++) {
      await sections.nth(i).click();
      await page.waitForTimeout(300);
      await shot(page, theme, `settings-section${i}`);
    }
  });
  test(`message hover ${theme}`, async ({ page }) => {
    await open(page, theme, "chat");
    await page.waitForTimeout(600); // the chat settles at the bottom first
    await page.locator(".assistant-message").last().hover();
    await page.waitForTimeout(300);
    await shot(page, theme, "message-hover");
  });
}
