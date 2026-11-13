// usage: node cdp.mjs eval "<expr>"  |  node cdp.mjs evalfile file.js  |  node cdp.mjs shot out.png
const [, , mode, arg] = process.argv;
const fs = await import('node:fs');
const list = await (await fetch('http://127.0.0.1:9333/json')).json();
const page = list.find(t => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
let id = 0; const pending = new Map();
ws.onmessage = e => { const m = JSON.parse(e.data); if (m.id && pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); } };
await new Promise(r => ws.onopen = r);
const send = (method, params = {}) => new Promise(r => { const i = ++id; pending.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
if (mode === 'preload') {
  await send('Page.enable');
  await send('Page.addScriptToEvaluateOnNewDocument', { source: fs.readFileSync(arg, 'utf8') });
  await send('Page.reload', { ignoreCache: false });
  await new Promise(r => setTimeout(r, 8000)); console.log('reloaded with preload');
} else if (mode === 'shot') {
  const r = await send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(arg, Buffer.from(r.result.data, 'base64')); console.log('saved', arg);
} else {
  let expr = mode === 'evalfile' ? fs.readFileSync(arg, 'utf8') : arg;
  if (process.env.CDP_ARGS) expr = `globalThis.__ARGS=${process.env.CDP_ARGS};` + expr;
  const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true, timeout: 600000 });
  console.log(JSON.stringify(r.result?.result?.value ?? r.result, null, 1));
}
ws.close();
