// In-page helpers for the QA harness (tools/qa/shoot.mjs, tools/qa/motion.mjs). Injected into the page by CDP.
// Finds controls by their accessible name, never by position, so a probe can't click the wrong chat row.
window.__qa = (() => {
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  const visible = (el) => !!el && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
  const name = (el) => (el.getAttribute("aria-label") || el.getAttribute("title") || el.textContent || "").trim();
  const esc = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const CONTROLS = "button,a,[role=menuitem],[role=menuitemradio],[role=tab],[role=radio],[role=option],[role=switch]";
  // any: also match controls hidden until hover (row action buttons), which a real user reaches by hovering.
  const find = (match, sel = CONTROLS, root = document, any = false) => {
    const rx = match instanceof RegExp ? match : new RegExp("^" + esc(match) + "(\\b|$)");
    return [...root.querySelectorAll(sel)].find((el) => (any || visible(el)) && rx.test(name(el)));
  };
  const until = async (fn, ms = 5000, what = "condition") => {
    const start = Date.now();
    while (Date.now() - start < ms) { const v = fn(); if (v) return v; await wait(50); }
    throw new Error("QA timeout waiting for " + what);
  };
  const click = async (match, { sel, root, settle = 350, any = false } = {}) => {
    const el = await until(() => find(match, sel, root, any), 5000, String(match));
    el.scrollIntoView?.({ block: "nearest" });
    el.click();
    await wait(settle);
    return el;
  };
  const rail = (label) => click(new RegExp("^" + esc(label) + "$"), { sel: ".rail-button, button.nav-item" , settle: 700 });
  const key = async (k, opts = {}) => {
    const t = document.activeElement || document.body;
    t.dispatchEvent(new KeyboardEvent("keydown", { key: k, bubbles: true, ...opts }));
    await wait(250);
  };
  const type = async (text) => {
    const ta = await until(() => document.querySelector('[aria-label="Message input"]'), 5000, "composer");
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, "value").set.call(ta, text);
    ta.dispatchEvent(new Event("input", { bubbles: true }));
    await wait(200);
  };
  // Point the real mouse here after the steps (the driver sends a CDP mouse move so :hover styles apply).
  const hoverAt = (el) => { const r = el.getBoundingClientRect(); window.__qaHover = [r.left + r.width / 2, r.top + r.height / 2]; };
  const scrollBottom = async (sel) => { const el = document.querySelector(sel); if (el) el.scrollTop = el.scrollHeight; await wait(250); };
  // Only for a chat this harness created: refuse to send unless the chat is empty and unsent.
  const sendInEmptyChat = async (text) => {
    if (!document.querySelector(".chat-workspace.is-empty") || document.querySelector(".message-row")) throw new Error("QA refuses to send: chat is not empty");
    await type(text);
    await click("Send message", { settle: 150 });
  };
  // Navigation shared by the screen list (tools/qa/screens.mjs).
  const home = async () => { await rail("Home"); await click("New chat", { sel: ".sidebar button:not(.history-item)" }); };
  const openChat = async (title) => { await rail("Home"); await click(new RegExp("^" + esc(title) + "$"), { sel: ".sidebar .history-item", settle: 700 }); };
  const plusPick = async (item) => { await home(); await click("Add files and tools"); await click(new RegExp("^" + esc(item)), { sel: "[role=menuitem],[role=menuitemcheckbox]" }); };
  const settings = async (section, bottom = false) => {
    await click("Profile and settings");
    await click(/^Settings/, { sel: "[role=menuitem]", settle: 600 });
    await click(new RegExp("^" + esc(section) + "$"), { sel: ".settings-nav button", settle: 500 });
    if (bottom) await scrollBottom("#settings-page");
  };
  const images = async (tab) => { await rail("Images"); if (tab) await click(tab, { sel: "[role=tab]", settle: 600 }); };
  return { wait, find, until, click, rail, key, type, hoverAt, scrollBottom, sendInEmptyChat, name, visible, home, openChat, plusPick, settings, images };
})();
