import { expect, test } from '@playwright/test';

// The page is lost (its process ended) and loaded again: the same chat, the same words at the top, the same draft.
async function open(page) {
  await page.addInitScript((lengths) => {
    const text = n => Array.from({ length: 1 + (n * 7) % 9 }, (_, i) => `Paragraph ${i + 1} of message ${n}, with enough words to wrap over more than one line in the middle column of the window.`).join('\n\n');
    const make = (count, from) => Array.from({ length: count }, (_, i) => ({ id: from + i, sourceMessageId: from + i, role: i % 2 ? 'assistant' : 'user', content: i % 2 ? text(from + i) : `Question ${from + i}?` }));
    const chats = { big: make(lengths.big, 1000), other: make(lengths.other, 5000) };
    let native;
    Object.defineProperty(window, '__offlineStudioFixture', { configurable: true, get: () => native, set: bridge => {
      native = bridge;
      bridge.getChats = cb => cb(JSON.stringify([{ id: 'big', title: 'Big chat', updated: 2 }, { id: 'other', title: 'Other chat', updated: 1 }]));
      bridge.loadChat = (id, cb) => { sessionStorage.setItem('test-current', id); cb(JSON.stringify(chats[id] || [])); };
      bridge.currentChat = cb => cb(sessionStorage.getItem('test-current') || 'big');
    } });
  }, { big: 300, other: 40 });
  await page.goto('/?mock');
  await expect(page.locator('.message-row').first()).toBeVisible();
  await page.waitForTimeout(600);
}
const place = page => page.evaluate(() => {
  const el = [...document.querySelectorAll('.conversation-scroll > div')].find(x => x.querySelector('.message-row')), top = el.getBoundingClientRect().top;
  const row = [...el.querySelectorAll('[data-source-message]')].find(r => r.getBoundingClientRect().bottom > top + 1);
  return { id: row?.dataset.sourceMessage, offset: Math.round(row.getBoundingClientRect().top - top), end: Math.round(el.scrollHeight - el.scrollTop - el.clientHeight), rows: el.querySelectorAll('.message-row').length };
});
const scrollBy = async (page, pixels) => {
  const box = await page.locator('.conversation-scroll').first().boundingBox();
  await page.mouse.move(box.x + box.width / 2, box.y + box.height / 2);
  for (let left = Math.abs(pixels); left > 0; left -= 600) { await page.mouse.wheel(0, Math.sign(pixels) * Math.min(600, left)); await page.waitForTimeout(40); }
  await page.waitForTimeout(500);
};
const same = (a, b) => { expect(b.id).toBe(a.id); expect(Math.abs(b.offset - a.offset)).toBeLessThanOrEqual(3); };
const lose = async (page) => { await page.reload(); await expect(page.locator('.message-row').first()).toBeVisible(); await page.waitForTimeout(1500); };

test('reading in the middle of a long chat comes back to the same words', async ({ page }) => {
  await open(page); await scrollBy(page, -7000);
  const before = await place(page); expect(before.end).toBeGreaterThan(1000);
  await lose(page); const after = await place(page); same(before, after); expect(after.rows).toBe(before.rows);
  await lose(page); same(before, await place(page));  // a second loss changes nothing
});

test('earlier messages that were asked for are shown again', async ({ page }) => {
  await open(page);
  await page.evaluate(() => { const el = [...document.querySelectorAll('.conversation-scroll > div')].find(x => x.querySelector('.message-row')); el.scrollTop = 0; });
  await page.locator('.earlier-messages button').click(); await page.waitForTimeout(800); await scrollBy(page, -2500);
  const before = await place(page); expect(Number(before.id)).toBeLessThan(1220);
  await lose(page); same(before, await place(page));
  const ids = await page.evaluate(() => [...document.querySelectorAll('[data-source-message]')].map(r => r.dataset.sourceMessage)); expect(new Set(ids).size).toBe(ids.length);
});

test('a chat read at its end stays at its end', async ({ page }) => {
  await open(page); expect((await place(page)).end).toBeLessThan(5);
  await lose(page); expect((await place(page)).end).toBeLessThan(5);
});

test('every chat keeps its own place, after a switch and after a lost page', async ({ page }) => {
  await open(page); await scrollBy(page, -5000); const big = await place(page);
  await page.locator('.history-item', { hasText: 'Other chat' }).first().click(); await page.waitForTimeout(700); await scrollBy(page, -1500); const other = await place(page); expect(Number(other.id)).toBeGreaterThanOrEqual(5000);
  await lose(page); same(other, await place(page));
  await page.locator('.history-item', { hasText: 'Big chat' }).first().click(); await page.waitForTimeout(1500); same(big, await place(page));
});

test('typing a draft does not move the saved place (the draft itself: installed_check.mjs), and the person can scroll during the return', async ({ page }) => {
  await open(page); await scrollBy(page, -4000); const before = await place(page);
  await page.getByRole('textbox', { name: 'Message input' }).fill('half a thought'); await page.waitForTimeout(900);
  const again = await place(page); same(before, again);
  await lose(page); same(before, await place(page));
  await page.reload(); await expect(page.locator('.message-row').first()).toBeVisible(); await scrollBy(page, 1200); await page.waitForTimeout(1200);
  const moved = await place(page); expect(moved.id === before.id && moved.offset === before.offset).toBe(false);
});

test('the view that was open comes back, a second loss within a minute shows the chat', async ({ page }) => {
  await open(page);
  await page.getByRole('navigation', { name: 'Primary destinations' }).getByRole('button', { name: 'Projects', exact: true }).click();
  await expect(page.getByRole('textbox', { name: 'Project name' })).toBeVisible(); await page.waitForTimeout(300);
  await page.reload(); await expect(page.getByRole('textbox', { name: 'Project name' })).toBeVisible(); await page.waitForTimeout(1200);
  await expect(page.getByRole('textbox', { name: 'Project name' })).toBeVisible();
  await page.reload(); await expect(page.locator('.message-row').first()).toBeVisible();
});

test('the "..." menu of an older answer is visible, and wide content still stops at the column', async ({ page }) => {
  await open(page); await scrollBy(page, -1500);
  const rows = page.locator('.assistant-message:not(:last-child)');
  const index = await rows.evaluateAll(list => { const v = document.querySelector('.conversation-viewport').getBoundingClientRect(); return list.findIndex(r => { const b = r.querySelector('.message-more-trigger')?.getBoundingClientRect(); return b && b.top > v.top + 40 && b.bottom < v.bottom - 250; }); });
  await rows.nth(index).hover(); await rows.nth(index).getByRole('button', { name: 'More actions', exact: true }).click();
  await expect(page.getByRole('menuitem', { name: 'Response details', exact: true })).toBeVisible();
  expect(await rows.nth(index).evaluate(r => getComputedStyle(r).contentVisibility)).toBe('auto');
});

test('a page lost while the screen is off finds its place as soon as it is drawn again', async ({ page }) => {
  // With the screen off no frame is drawn, so nothing that waits for one runs. held: frames wait, as they do then.
  await page.addInitScript(() => {
    const real = window.requestAnimationFrame.bind(window), waiting = []; let held = sessionStorage.getItem('test-dark') === '1';
    window.requestAnimationFrame = fn => held ? waiting.push(fn) : real(fn);
    window.testLight = () => { held = false; sessionStorage.removeItem('test-dark'); waiting.splice(0).forEach(fn => real(fn)); };
  });
  await open(page); await scrollBy(page, -7000); const before = await place(page);
  await page.evaluate(() => sessionStorage.setItem('test-dark', '1'));
  await lose(page); const dark = await place(page); expect(dark.id).not.toBe(before.id);
  await page.evaluate(() => window.testLight()); await page.waitForTimeout(1500); same(before, await place(page));
});
