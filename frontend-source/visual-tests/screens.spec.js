// Main screens in both themes, pixel-compared against ../docs/ui-visual-baseline (see playwright.visual.config.js).
import { expect, test } from "@playwright/test";

const FIXED = new Date("2026-12-12T10:00:00+05:30");
async function open(
  page,
  theme,
  query = "/?mock",
  size = { width: 1280, height: 800 },
) {
  await page.clock.install({ time: FIXED });
  await page.setViewportSize(size);
  await page.emulateMedia({ reducedMotion: "reduce", colorScheme: theme });
  await page.goto(query);
  await page.evaluate((t) => {
    document.documentElement.dataset.theme = t;
  }, theme);
  await expect(page.locator(".composer-shell")).toBeVisible();
  await page.evaluate(() => document.fonts.ready);
}
const rail = (page) =>
  page.getByRole("navigation", { name: "Primary destinations" });
// The mock settings say dark and the app re-applies them on render, so the theme is set again right before each shot.
async function shot(page, name) {
  const theme = name.endsWith("-light") ? "light" : "dark";
  await page.evaluate((t) => {
    document.documentElement.dataset.theme = t;
  }, theme);
  await page.evaluate(
    () =>
      new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))),
  );
  await expect(page).toHaveScreenshot(`${name}.png`, { fullPage: false });
}

for (const theme of ["dark", "light"]) {
  test.describe(theme, () => {
    test(`chat ${theme}`, async ({ page }) => {
      await open(page, theme);
      await expect(page.locator(".assistant-message").first()).toBeVisible();
      await shot(page, `chat-${theme}`);
    });
    test(`home ${theme}`, async ({ page }) => {
      await open(page, theme);
      await page.locator(".new-chat-button").first().click(); // full width: the expanded sidebar has New chat, not Home
      await expect(page.locator(".assistant-message")).toHaveCount(0);
      await page.waitForTimeout(300);
      await shot(page, `home-${theme}`);
    });
    for (const view of [
      "Images",
      "Library",
      "Projects",
      "Knowledge",
      "Assistant",
    ]) {
      test(`${view.toLowerCase()} ${theme}`, async ({ page }) => {
        await open(page, theme);
        await rail(page)
          .getByRole("button", { name: view, exact: true })
          .click();
        await page.waitForTimeout(400);
        await shot(page, `${view.toLowerCase()}-${theme}`);
      });
    }
    test(`settings ${theme}`, async ({ page }) => {
      await open(page, theme);
      await page.keyboard.press("Control+,");
      await expect(
        page.getByRole("dialog", { name: "Settings" }),
      ).toBeVisible();
      await page.waitForTimeout(300);
      await shot(page, `settings-${theme}`);
    });
    test(`voice ${theme}`, async ({ page }) => {
      await open(page, theme, "/?mock&voice=listening");
      await page.waitForTimeout(400);
      await shot(page, `voice-${theme}`);
    });
    test(`compact ${theme}`, async ({ page }) => {
      await open(page, theme, "/?mock", { width: 640, height: 400 });
      await shot(page, `compact-${theme}`);
    });
  });
}
