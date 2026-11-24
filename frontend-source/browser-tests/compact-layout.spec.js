import { expect, test } from '@playwright/test';

const routes = ['Home', 'Images', 'Library', 'Projects', 'Knowledge', 'Assistant'];

for (const [theme, width, height] of [['dark', 640, 400], ['light', 960, 560]]) {
  test(`primary workspaces fit a ${width} × ${height} ${theme} window`, async ({ page }, info) => {
    await page.setViewportSize({width, height});
    await page.emulateMedia({reducedMotion: 'reduce'});
    await page.goto('/?mock');
    const rail = page.getByRole('navigation', {name: 'Primary destinations'});
    await expect(rail).toBeVisible();
    await page.evaluate(theme => { document.documentElement.dataset.theme = theme; }, theme);
    const defects = [];
    for (const label of routes) {
      await rail.getByRole('button', {name: label, exact: true}).click();
      await expect(rail.getByRole('button', {name: label, exact: true})).toHaveAttribute('aria-current', 'page');
      const layout = await page.evaluate(() => {
        const main = document.querySelector('.main-panel');
        const bar = document.querySelector('.topbar');
        const left = bar.querySelector('.topbar-left').getBoundingClientRect();
        const right = bar.querySelector('.topbar-right').getBoundingClientRect();
        const box = main.getBoundingClientRect();
        return {page: document.documentElement.scrollWidth - innerWidth,
          main: main.scrollWidth - main.clientWidth,
          header: left.right - right.left,
          headerContent: Math.max(0, ...[...bar.querySelector('.topbar-left').children].map(el => el.getBoundingClientRect().right - right.left)),
          rightEdge: right.right - box.right};
      });
      for (const [key, pixels] of Object.entries(layout)) if (pixels > 2) defects.push(`${label} ${key}: ${pixels}px`);
      if (label === 'Assistant') {
        const controls = await page.locator('.assistant-scroll-region').boundingBox();
        const composer = await page.locator('.assistant-composer-container').boundingBox();
        expect(controls.y + controls.height).toBeLessThanOrEqual(composer.y + 1);
        await expect(page.getByRole('textbox', {name: 'Tell the assistant what to do'})).toBeInViewport();
      }
      await page.mouse.move(width - 2, height - 2);
      await page.screenshot({path: info.outputPath(`${label.toLowerCase()}.png`)});
    }
    await page.keyboard.press('Control+,');
    const settings = page.locator('.settings-dialog');
    await expect(settings).toBeVisible();
    const bounds = await settings.boundingBox();
    expect(bounds.x).toBeGreaterThanOrEqual(0);
    expect(bounds.x + bounds.width).toBeLessThanOrEqual(width + 1);
    expect(bounds.y + bounds.height).toBeLessThanOrEqual(height + 1);
    await expect(settings.getByRole('button', {name: 'Done', exact: true})).toBeInViewport();
    await settings.screenshot({path: info.outputPath('settings.png')});
    expect(defects).toEqual([]);
  });
}

test('settings sections are directly reachable in compact windows and searchable by keyboard on desktop', async ({ page }, info) => {
  await page.setViewportSize({ width: 640, height: 400 });
  await page.goto('/?mock');
  await expect(page.locator('.composer-shell')).toBeVisible();
  await page.keyboard.press('Control+,');
  const dialog = page.getByRole('dialog', { name: 'Settings' });
  const picker = dialog.getByRole('combobox', { name: 'Settings section' });
  await picker.click();
  await page.getByRole('option', { name: 'Backup & recovery' }).click();
  await expect(dialog.getByRole('heading', { name: 'Backup & recovery' })).toBeInViewport();
  await expect(dialog.getByRole('button', { name: 'Done', exact: true })).toBeInViewport();
  await dialog.screenshot({ path: info.outputPath('settings-compact.png') });

  await page.setViewportSize({ width: 1280, height: 800 });
  const search = dialog.getByRole('textbox', { name: 'Search settings' });
  await search.fill('runtime status');
  await search.press('Enter');
  await expect(dialog.getByRole('region', { name: 'Models', exact: true })).toBeFocused();
  await search.fill('nonsense-query');
  await expect(dialog.getByText('No matching section.', { exact: false })).toBeVisible();
});

test('workspace tabs follow the keyboard and the project dialog keeps focus inside', async ({page}) => {
  await page.setViewportSize({width: 640, height: 400});
  await page.goto('/?mock');
  const rail = page.getByRole('navigation', {name: 'Primary destinations'});
  await rail.getByRole('button', {name: 'Knowledge', exact: true}).click();
  const tabs = page.getByRole('tablist', {name: 'Knowledge views'});
  await tabs.getByRole('tab', {name: 'Sources'}).focus();
  await page.keyboard.press('End');
  await expect(tabs.getByRole('tab', {name: 'Web search setup'})).toBeFocused();
  await expect(tabs.getByRole('tab', {name: 'Web search setup'})).toHaveAttribute('aria-selected', 'true');
  await page.keyboard.press('ArrowRight');
  await expect(tabs.getByRole('tab', {name: 'Sources'})).toBeFocused();
  await rail.getByRole('button', {name: 'Projects', exact: true}).click();
  await expect(page.getByRole('textbox', {name: 'Project name'})).toHaveValue('Synthetic research');
  const trigger = page.getByRole('button', {name: 'New', exact: true});
  await trigger.click();
  const dialog = page.getByRole('dialog', {name: 'New project'});
  await expect(dialog.getByRole('textbox', {name: 'Project name'})).toBeFocused();
  await page.keyboard.press('Shift+Tab');
  await expect(dialog.getByRole('button', {name: 'Cancel'})).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(dialog).toBeHidden();
  await expect(trigger).toBeFocused();
});

test('Knowledge labels empty results and clears them when the search changes', async ({page}) => {
  await page.goto('/?mock');
  await page.getByRole('navigation', {name: 'Primary destinations'}).getByRole('button', {name: 'Knowledge', exact: true}).click();
  const search = page.getByRole('textbox', {name: 'Search local knowledge'});
  await search.fill('mountain maps');
  await page.locator('.knowledge-search').getByRole('button', {name: 'Search'}).click();
  await expect(page.getByText('No matches for “mountain maps”.', {exact: false})).toBeVisible();
  await search.fill('coast');
  await expect(page.getByText('No matches for “mountain maps”.', {exact: false})).toBeHidden();
});

test('Library filters form a usable compact toolbar in both themes', async ({page}) => {
  await page.setViewportSize({width: 640, height: 400});
  await page.goto('/?mock');
  const rail = page.getByRole('navigation', {name: 'Primary destinations'});
  await rail.getByRole('button', {name: 'Library', exact: true}).click();
  await page.getByRole('navigation', {name: 'Library views'}).getByRole('button', {name: 'Images', exact: true}).click();
  for (const theme of ['dark', 'light']) {
    await page.evaluate(value => {document.documentElement.dataset.theme=value}, theme);
    const search = page.getByRole('textbox', {name: 'Search prompts, file names and details'});
    await expect(search).toBeVisible();
    const toolbar = await page.locator('.library-controls').evaluate(el => {
      const box = el.getBoundingClientRect();
      const controls = [...el.children].filter(child => getComputedStyle(child).display !== 'none').map(child => {
        const rect = child.getBoundingClientRect();
        return {x: rect.x, y: rect.y, right: rect.right, bottom: rect.bottom};
      });
      return {width: box.width, clientWidth: el.clientWidth, controls};
    });
    expect(toolbar.width).toBeGreaterThan(0);
    expect(toolbar.controls.every(control => control.x >= 0 && control.right <= 640 && control.bottom <= 400)).toBe(true);
  }
});


test('Images tabs and studio action keep their labels intact in a compact window', async ({page}) => {
  await page.setViewportSize({width: 640, height: 400});
  await page.goto('/?mock');
  await page.getByRole('navigation', {name: 'Primary destinations'}).getByRole('button', {name: 'Images', exact: true}).click();
  for (const theme of ['dark', 'light']) {
    await page.evaluate(value => {document.documentElement.dataset.theme=value}, theme);
    const tabs = page.getByRole('tablist', {name: 'Images sections'});
    const myImages = tabs.getByRole('tab', {name: 'My images'});
    const studio = page.getByRole('button', {name: 'Advanced studio'});
    await expect(myImages).toBeVisible();
    await expect(studio).toBeVisible();
    const heights = await Promise.all([myImages.boundingBox(), studio.boundingBox()]);
    expect(Math.round(heights[0].height)).toBe(28);
    expect(heights[1].x + heights[1].width).toBeLessThanOrEqual(640);
  }
});
