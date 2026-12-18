// Where the person was reading in each chat: the message at the top of the view and how far into it, not a pixel
// height, because heights of messages that are not drawn yet are estimates and older messages may not be rendered.
// Kept in sessionStorage: it outlives a lost page (the window reloads it) and ends with the program, so a new start
// opens a chat at its newest message as before. A chat without an entry follows its newest message.
const KEY = "offline-studio-chat-scroll", LIMIT = 40, WRITE_AFTER_MS = 100, SETTLED_AFTER_MS = 250;

export function createChatScroll(storage, later = setTimeout) {
  const places = new Map(); let waiting = false;
  try {
    for (const [chat, place] of JSON.parse(storage?.getItem(KEY) || "[]"))
      if (typeof chat === "string" && Number.isFinite(place?.id) && Number.isFinite(place?.offset)) places.set(chat, place);
  } catch { /* unreadable: start empty */ }
  const write = () => {
    if (waiting) return; waiting = true;
    later(() => { waiting = false; try { storage?.setItem(KEY, JSON.stringify([...places].slice(-LIMIT))); } catch { /* full or blocked: memory only */ } }, WRITE_AFTER_MS);
  };
  const set = (chat, place) => { if (!chat || !place) return; places.delete(chat); places.set(chat, place); write(); };
  let settle = 0;
  return {
    get: (chat) => places.get(chat),
    set,
    // While scrolling, and once more when it has rested: messages above the view get their real heights after the last
    // scroll event and push the text along without another one. now(): the chat still read in the middle, or nothing.
    keep(chat, read, now) {
      set(chat, read()); clearTimeout(settle);
      settle = later(() => { if (now() === chat) set(chat, read()); }, SETTLED_AFTER_MS);
    },
    delete(chat) { if (places.delete(chat)) write(); },
  };
}

const rowsOf = (viewport) => viewport.querySelectorAll("[data-source-message]");

// The message at the top edge. part: how much of it is already above the edge (0..1), which survives a different width.
export function readPlace(viewport) {
  const rows = rowsOf(viewport), top = viewport.getBoundingClientRect().top; let low = 0, high = rows.length;
  while (low < high) { const mid = (low + high) >> 1; if (rows[mid].getBoundingClientRect().bottom > top + 1) high = mid; else low = mid + 1; }
  const row = rows[low]; const id = Number(row?.dataset.sourceMessage); if (!row || !Number.isFinite(id)) return null;
  const box = row.getBoundingClientRect(), offset = box.top - top;
  return { id, offset: Math.round(offset), part: offset < 0 && box.height ? Math.min(1, -offset / box.height) : 0 };
}

// Moves the view to that place; returns how far it had to move, or null when the message is not rendered.
export function applyPlace(viewport, place) {
  const row = viewport.querySelector(`[data-source-message="${Number(place.id)}"]`); if (!row) return null;
  const box = row.getBoundingClientRect(), wanted = place.part ? -place.part * box.height : place.offset;
  const move = box.top - viewport.getBoundingClientRect().top - wanted; const before = viewport.scrollTop;
  if (Math.abs(move) >= 1) viewport.scrollTop = before + move;
  return Math.abs(viewport.scrollTop - before);
}

// Holds the place while messages get their real heights (about a second), until it is still or the person takes over.
// showAll: the message is older than the rendered ones. done(found) is called exactly once.
export function restorePlace(viewport, place, { showAll, done, frame = requestAnimationFrame, frames = 60, still = 12 }) {
  let left = frames, calm = 0, asked = false, over = false;
  const taken = ["wheel", "touchstart", "pointerdown", "keydown"];
  const end = (found) => { if (over) return; over = true; taken.forEach((name) => viewport.ownerDocument.removeEventListener(name, stop, true)); done(found); };
  const stop = () => end(true);
  taken.forEach((name) => viewport.ownerDocument.addEventListener(name, stop, true));
  const step = () => {
    if (over) return;
    const moved = applyPlace(viewport, place);
    if (moved === null && !asked) { asked = true; showAll?.(); }
    calm = moved !== null && moved < 1 ? calm + 1 : 0;
    if (calm >= still || --left <= 0) return end(moved !== null);
    frame(step);
  };
  frame(step);
  return stop;
}

// The view (Projects, Settings, ...) that was open when the page was lost is shown again, unless it was just shown
// again: a view that takes the page down with it must not do so in a loop.
const SEEN = "offline-studio-page-seen", AGAIN_AFTER_MS = 60000;
export function keepsViewAfterLoss(storage, view, now = Date.now()) {
  try {
    const last = storage.getItem(SEEN); const lost = last !== null;
    const keep = lost && view !== "chat" && now - Number(last) > AGAIN_AFTER_MS;
    storage.setItem(SEEN, String(keep ? now : Number(last) || 0)); return keep;
  } catch { return false; }
}
