import { expect, test } from '@playwright/test';

for (const theme of ['dark', 'light']) {
  test(`sidebar and chat home stay clear in a compact ${theme} window`, async ({ page }, info) => {
    await page.setViewportSize({ width: 640, height: 400 });
    await page.emulateMedia({ reducedMotion: 'reduce' });
    await page.goto('/?mock');
    await page.evaluate(themeName => { document.documentElement.dataset.theme = themeName; }, theme);

    const rail = page.getByRole('navigation', { name: 'Primary destinations' });
    await rail.getByRole('button', { name: 'Home', exact: true }).click();
    await expect(page.locator('.home-footer')).toBeVisible();
    await rail.getByRole('button', { name: 'Open sidebar', exact: true }).click();
    const sidebar = page.locator('#workspace-sidebar');
    await expect(sidebar).toBeVisible();
    const newChat = sidebar.locator('.new-chat-button');
    await expect(newChat).toBeVisible();
    await page.screenshot({ path: info.outputPath('sidebar.png') });
    await sidebar.locator('.sidebar-close').click();

    const checkHomeClearance = async height => {
      await page.setViewportSize({ width: 640, height });
      return page.evaluate(() => {
        const actionRow = document.querySelector('.home-quick-actions').getBoundingClientRect();
        const privacyLine = document.querySelector('.home-footer').getBoundingClientRect();
        const actionStyle = getComputedStyle(document.querySelector('.new-chat-button'));
        return {
          actionFooterGap: privacyLine.top - actionRow.bottom,
          buttonBackground: actionStyle.backgroundColor,
          buttonBorder: actionStyle.borderTopStyle,
          horizontalOverflow: document.documentElement.scrollWidth - innerWidth,
        };
      });
    };

    const normal = await checkHomeClearance(400);
    expect(normal.buttonBackground).not.toBe('rgba(0, 0, 0, 0)');
    expect(normal.buttonBorder).toBe('solid');
    expect(normal.actionFooterGap).toBeGreaterThanOrEqual(8);
    expect(normal.horizontalOverflow).toBeLessThanOrEqual(1);
    await page.screenshot({ path: info.outputPath('compact-home.png') });

    const short = await checkHomeClearance(320);
    expect(short.actionFooterGap).toBeGreaterThanOrEqual(8);
    expect(short.horizontalOverflow).toBeLessThanOrEqual(1);
    await page.screenshot({ path: info.outputPath('short-home.png') });
  });
}
