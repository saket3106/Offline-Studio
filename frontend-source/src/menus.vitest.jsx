import { test } from "vitest";
import assert from "node:assert/strict";
import { menuModel, HELP_TOPICS } from "./menus.jsx";

const flat = (items) => items.flatMap(i => i === "-" ? [] : Array.isArray(i[1]) ? [i, ...flat(i[1])] : [i]);

test("window menus carry every item the brief lists, in order", () => {
  const model = menuModel({ theme: "dark" });
  assert.deepEqual(model.map(([name]) => name), ["File", "Edit", "View", "Help"]);
  const labels = Object.fromEntries(model.map(([name, items]) => [name, flat(items).map(i => i[0])]));
  assert.deepEqual(labels.File, ["New chat", "New temporary chat", "New project…", "New image", "Open folder…", "Import…", "Export conversation", "Close", "Quit"]);
  assert.deepEqual(labels.Edit, ["Undo", "Redo", "Cut", "Copy", "Paste", "Delete", "Select all", "Find…", "Settings…"]);
  for (const item of ["Toggle sidebar", "Toggle side panel", "Toggle status bar", "Command palette", "Back", "Forward", "Previous chat", "Next chat", "Zoom in", "Zoom out", "Actual size", "Toggle full screen", "Theme"]) assert.ok(labels.View.includes(item), item);
  assert.deepEqual(labels.Help, ["Documentation", "Keyboard shortcuts", "Welcome tour", "What’s new", "Troubleshooting", "System status", "Send feedback", "Check for updates", "About Offline Studio"]);
});

test("theme submenu marks the current theme and offers Ctrl+Shift+T", () => {
  const theme = flat(menuModel({ theme: "light" })[2][1]).find(i => i[0] === "Theme")[1];
  assert.equal(theme.find(i => i[0] === "Paper")[3], true);
  assert.equal(theme.find(i => i[0] === "Black")[3], false);
  assert.equal(theme.find(i => i[0] === "Switch theme")[2], "Ctrl+Shift+T");
});

test("help topics referenced by the menu exist and never mention online services", () => {
  for (const key of ["docs", "new", "troubleshoot", "feedback", "updates"]) assert.ok(HELP_TOPICS[key]?.[1]?.length, key);
  assert.doesNotMatch(JSON.stringify(HELP_TOPICS), /chatgpt|openai/i);
});
