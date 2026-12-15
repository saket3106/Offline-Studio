import { expect, test } from '@playwright/test';

const rail = page => page.getByRole('navigation', { name: 'Primary destinations' });
const chat = (page, name) => page.locator('.history-item', { hasText: name }).first();
const selected = page => page.evaluate(() => [...document.querySelectorAll('.history-row')].filter(r => /\b(active|is-active|selected)\b/.test(r.className) || r.querySelector('[aria-current="page"],[aria-current="true"]')).map(r => r.innerText.trim()).join('|'));

test('Back and Forward walk through views and chats, also straight after a menu closes', async ({ page }) => {
  await page.goto('/?mock');
  await expect(page.locator('.assistant-message').first()).toBeVisible();
  await chat(page, 'Local research 1').click();
  await expect.poll(() => selected(page)).toContain('Local research 1');
  await chat(page, 'Local research 3').click();
  await expect.poll(() => selected(page)).toContain('Local research 3');
  await rail(page).getByRole('button', { name: 'Projects', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Project name' })).toBeVisible();
  await page.locator('.topbar-right button').last().click();
  await expect(page.getByRole('menu')).toBeVisible();
  await page.keyboard.press('Escape');
  await page.keyboard.press('Alt+ArrowLeft');
  await expect.poll(() => selected(page)).toContain('Local research 3');
  await page.evaluate(() => document.activeElement?.blur());
  await page.keyboard.press('Alt+ArrowLeft');
  await expect.poll(() => selected(page)).toContain('Local research 1');
  // Going back keeps the way forward.
  await page.evaluate(() => document.activeElement?.blur());
  await page.keyboard.press('Alt+ArrowRight');
  await expect.poll(() => selected(page)).toContain('Local research 3');
  await page.evaluate(() => document.activeElement?.blur());
  await page.keyboard.press('Alt+ArrowRight');
  await expect(page.getByRole('textbox', { name: 'Project name' })).toBeVisible();
});

test('a slow start never replaces the chat opened in the meantime', async ({ page }) => {
  await page.addInitScript(() => {
    let native;
    Object.defineProperty(window, '__offlineStudioFixture', { configurable: true, get: () => native, set: bridge => {
      native = bridge;
      const current = bridge.currentChat;
      bridge.currentChat = cb => setTimeout(() => { window.startAnswered = true; current(cb); }, 1500);
    } });
  });
  await page.goto('/?mock');
  await chat(page, 'Local research 3').click();
  await expect.poll(() => selected(page)).toContain('Local research 3');
  await page.waitForFunction(() => window.startAnswered);
  await page.waitForTimeout(400);
  expect(await selected(page)).toContain('Local research 3');
});

test('every Settings section opens', async ({ page }) => {
  const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('/?mock');
  await expect(page.locator('.composer-shell')).toBeVisible();
  await page.keyboard.press('Control+,');
  const nav = page.locator('.settings-nav button:visible');
  const count = await nav.count();
  expect(count).toBeGreaterThan(8);
  for (let i = 0; i < count; i++) {
    const name = (await nav.nth(i).innerText()).trim();
    await nav.nth(i).click();
    await expect(page.locator('#settings-page-title')).toHaveText(name);
    await expect(page.getByText(/couldn.t open/)).toHaveCount(0);
  }
  expect(errors).toEqual([]);
});
