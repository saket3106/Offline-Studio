(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const { text, timeoutMs = 300000, fresh = true } = globalThis.__ARGS;
  if (fresh) { document.querySelector('.side-primary .nav-item')?.click(); await sleep(300); [...document.querySelectorAll('button')].find(b => b.innerText.trim().startsWith('New chat'))?.click(); await sleep(800); }
  const ta = document.querySelector('textarea[aria-label="Message input"]');
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(ta, text);
  ta.dispatchEvent(new Event('input', { bubbles: true }));
  await sleep(300);
  ta.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', bubbles: true }));
  const t0 = Date.now(); await sleep(3000);
  const busy = () => [...document.querySelectorAll('button')].some(b => /^stop generation$/i.test((b.getAttribute('aria-label') || b.innerText).trim()));
  while (busy() && Date.now() - t0 < timeoutMs) await sleep(1000);
  await sleep(1500);
  const msgs = [...document.querySelectorAll('.message-row.assistant-message')];
  const last = msgs[msgs.length - 1];
  return { secs: Math.round((Date.now() - t0) / 1000), busy: busy(), count: msgs.length, html: last ? last.innerHTML.includes('<table') : null, text: last ? last.innerText.slice(0, 4000) : document.querySelector('main')?.innerText.slice(-4000) };
})()
