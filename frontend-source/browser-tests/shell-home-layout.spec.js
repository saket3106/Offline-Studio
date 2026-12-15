import { expect, test } from '@playwright/test';

for (const theme of ['dark', 'light']) {
  test(`sidebar and chat home stay clear in a compact ${theme} window`, async ({ page }, info) => {
    await page.setViewportSize({ width: 640, height: 400 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/?mock');
    await page.evaluate(themeName => { document.documentElement.dataset.theme = themeName; }, theme);

    const rail = page.getByRole('navigation', { name: 'Primary destinations' });
    await rail.getByRole('button', { name: 'Home', exact: true }).click();
    await expect(page.locator('.composer-shell')).toBeVisible();
    await rail.getByRole('button', { name: 'Open sidebar', exact: true }).click();
    const sidebar = page.locator('#workspace-sidebar');
    await expect(sidebar).toBeVisible();
    const newChat = sidebar.locator('.new-chat-button');
    await expect(newChat).toBeVisible();
    await page.screenshot({ path: info.outputPath('sidebar.png') });
    await sidebar.locator('.sidebar-close').click();

    // Home stays minimal: the greeting and the message box share even a very short window.
    for (const height of [400, 320]) {
      await page.setViewportSize({ width: 640, height });
      await expect(page.getByRole('textbox', { name: 'Message input' })).toBeInViewport();
      expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth)).toBeLessThanOrEqual(1);
      await page.screenshot({ path: info.outputPath(`home-${height}.png`) });
    }
  });
}
