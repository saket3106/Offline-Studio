import test from 'node:test';
import assert from 'node:assert/strict';
import {applyPlace, createChatScroll, keepsViewAfterLoss, readPlace, restorePlace} from './chatScroll.js';

const store = () => { const m = new Map(); return {getItem: (k) => m.has(k) ? m.get(k) : null, setItem: (k, v) => m.set(k, v)}; };
// A view 600 high over messages with the given heights, like the real one: only rendered messages can be found.
function view(heights, first = 0) {
  const v = {scrollTop: 0, first, heights, clientHeight: 600, getBoundingClientRect: () => ({top: 50}), listeners: {}};
  const row = (i) => ({dataset: {sourceMessage: String(i + 1)}, getBoundingClientRect: () => { let y = 50 - v.scrollTop; for (let n = v.first; n < i; n++) y += v.heights[n]; return {top: y, bottom: y + v.heights[i], height: v.heights[i]}; }});
  v.querySelectorAll = () => v.heights.map((_, i) => row(i)).slice(v.first);
  v.querySelector = (s) => { const i = Number(/"(\d+)"/.exec(s)[1]) - 1; return i >= v.first && i < v.heights.length ? row(i) : null; };
  v.ownerDocument = {addEventListener: (n, f) => { v.listeners[n] = f; }, removeEventListener: (n) => { delete v.listeners[n]; }};
  return v;
}
const run = (v, place, more = {}) => { const queue = [], out = []; const stop = restorePlace(v, place, {frame: (f) => queue.push(f), done: (found) => out.push(found), ...more}); return {queue, out, stop, all: () => { while (queue.length) queue.shift()(); }}; };

test('the place is the message at the top and how much of it has passed', () => {
  const v = view([200, 400, 900]); v.scrollTop = 300;
  assert.deepEqual(readPlace(v), {id: 2, offset: -100, part: .25});
  v.scrollTop = 0; assert.equal(readPlace(v).id, 1);
  assert.equal(readPlace(view([])), null);
});
test('a lost page comes back to the same words although every height was only guessed at first', () => {
  const v = view([200, 400, 900, 500]); v.scrollTop = 850; const place = readPlace(v);
  const fresh = view([240, 240, 240, 240]); const r = run(fresh, place);
  for (let i = 0; i < 3; i++) r.queue.shift()();
  fresh.heights = [200, 400, 900, 500]; r.all();
  assert.equal(fresh.scrollTop, 850); assert.deepEqual(r.out, [true]);
});
test('a message older than the rendered ones asks for all of them', () => {
  const v = view(Array(200).fill(100), 120); let asked = 0; const r = run(v, {id: 5, offset: 0, part: 0}, {showAll: () => { asked++; v.first = 0; }}); r.all();
  assert.equal(asked, 1); assert.equal(v.scrollTop, 400); assert.deepEqual(r.out, [true]);
});
test('the person takes over at once, and a message that is gone is reported', () => {
  const v = view([500, 500, 500]); const r = run(v, {id: 2, offset: 0, part: 0}); r.queue.shift()(); v.listeners.wheel(); v.scrollTop = 10; r.all();
  assert.equal(v.scrollTop, 10); assert.deepEqual(r.out, [true]); assert.deepEqual(v.listeners, {});
  const gone = run(view([500]), {id: 99, offset: 0, part: 0}); gone.all(); assert.deepEqual(gone.out, [false]);
});
test('places outlive the page, not a broken store', () => {
  const s = store(), now = (f) => f(); const a = createChatScroll(s, now); a.set('c1', {id: 4, offset: -20, part: .1}); a.set('c2', {id: 9, offset: 0, part: 0}); a.set('c1', null); a.delete('c2');
  const b = createChatScroll(s, now); assert.deepEqual(b.get('c1'), {id: 4, offset: -20, part: .1}); assert.equal(b.get('c2'), undefined);
  s.setItem('offline-studio-chat-scroll', 'not json'); assert.equal(createChatScroll(s, now).get('c1'), undefined);
  assert.equal(createChatScroll(undefined, now).get('x'), undefined);
});
test('the open view is kept once after a lost page, never in a loop, and not on a new start', () => {
  const s = store(), t = 1e12;
  assert.equal(keepsViewAfterLoss(s, 'projects', t), false);          // a new start of the program
  assert.equal(keepsViewAfterLoss(s, 'projects', t + 1000), true);    // the page was lost
  assert.equal(keepsViewAfterLoss(s, 'projects', t + 5000), false);   // and lost again at once: the chat instead
  assert.equal(keepsViewAfterLoss(s, 'chat', t + 99999), false);
});
test('applyPlace leaves a place that is already right alone', () => { const v = view([300, 300]); v.scrollTop = 300; assert.equal(applyPlace(v, {id: 2, offset: 0, part: 0}), 0); });
test('the place is read again after the scrolling rests, unless the chat was left meanwhile', () => {
  const s = store(), waiting = []; const places = createChatScroll(s, (f) => waiting.push(f)); let offset = -94, chat = 'a';
  places.keep('a', () => ({id: 1, offset, part: 0}), () => chat); offset = -278; waiting.splice(0).forEach((f) => f()); assert.equal(places.get('a').offset, -278);
  places.keep('a', () => ({id: 1, offset, part: 0}), () => chat); offset = 5; chat = 'b'; waiting.splice(0).forEach((f) => f()); assert.equal(places.get('a').offset, -278);
});
