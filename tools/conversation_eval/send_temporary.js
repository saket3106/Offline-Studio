// Accuracy eval: send one question in a fresh temporary chat (never saved to history or memory) and return the answer.
(async () => {
  const sleep = ms => new Promise(r => setTimeout(r, ms));
  const { text, timeoutMs = 300000, maxChars = 6000 } = globalThis.__ARGS;
  const busy = () => !!document.querySelector('.send-button.stop-button');
  if (busy()) return { error: 'busy' };
  const toggle = () => document.querySelector('.temporary-toggle');
  if (!toggle()) { document.querySelector('.side-primary .nav-item')?.click(); await sleep(500); }
  if (!toggle()) return { error: 'no temporary toggle' };
  // Off then on: the previous temporary chat is deleted and a new empty one starts.
  if (toggle().getAttribute('aria-pressed') === 'true') { toggle().click(); await sleep(700); }
  toggle().click(); await sleep(700);
  if (toggle().getAttribute('aria-pressed') !== 'true') return { error: 'temporary chat did not start' };
  const ta = document.querySelector('textarea[aria-label="Message input"]');
  if (!ta) return { error: 'no message input' };
  Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(ta, text);
  ta.dispatchEvent(new Event('input', { bubbles: true }));
  await sleep(300);
  ta.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: 'Enter', bubbles: true }));
  const t0 = Date.now();
  let firstText = null;
  const lastAnswer = () => [...document.querySelectorAll('.message-row.assistant-message .message-content')].at(-1);
  while (Date.now() - t0 < 4000 && !busy()) await sleep(100);
  while (busy() && Date.now() - t0 < timeoutMs) {
    if (firstText == null && (lastAnswer()?.innerText || '').trim().length > 2) firstText = Date.now() - t0;
    await sleep(150);
  }
  await sleep(1200);
  const node = lastAnswer();
  // innerText drops list markers: mark each list item so bullet-count checks see the rendered list.
  let answer = "", code = [];
  if (node) {
    code = [...node.querySelectorAll("pre")].map(p => (p.querySelector("code") || p).textContent);
    const copy = node.cloneNode(true);
    copy.querySelectorAll('li').forEach(li => li.insertBefore(document.createTextNode(li.parentElement?.tagName === 'OL' ? '1. ' : '- '), li.firstChild));
    copy.style.position = 'absolute'; copy.style.left = '-99999px'; document.body.appendChild(copy);
    answer = copy.innerText.slice(-maxChars); copy.remove();
  }
  return { secs: Math.round((Date.now() - t0) / 100) / 10, firstTextMs: firstText, timedOut: busy(), answer, code };
})()
