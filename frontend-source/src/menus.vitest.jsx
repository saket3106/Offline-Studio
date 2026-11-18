import { test } from "vitest";
import assert from "node:assert/strict";
import { menuModel, HELP_TOPICS } from "./menus.jsx";

const flat = (items) => items.flatMap(i => i === "-" ? [] : Array.isArray(i[1]) ? [i, ...flat(i[1])] : [i]);

test("window menus carry every item the brief lists, in order", () => {
  const model = menuModel({ theme: "dark" });
  assert.deepEqual(model.map(([name]) => name), ["File", "Edit", "View", "Help"]);
  const labels = Object.fromEntries(model.map(([name, items]) => [name, flat(items).map(i => i[0])]));
  assert.deepEqual(labels.File, ["New Chat", "New Temporary Chat", "New Project…", "New Image", "Open Folder…", "Import…", "Export Conversation", "Close", "Quit"]);
  assert.deepEqual(labels.Edit, ["Undo", "Redo", "Cut", "Copy", "Paste", "Delete", "Select All", "Find…", "Settings…"]);
  for (const item of ["Toggle Sidebar", "Toggle Side Panel", "Toggle Status Bar", "Command Palette", "Back", "Forward", "Previous Chat", "Next Chat", "Zoom In", "Zoom Out", "Actual Size", "Toggle Full Screen", "Theme"]) assert.ok(labels.View.includes(item), item);
  assert.deepEqual(labels.Help, ["Documentation", "Keyboard Shortcuts", "What’s New", "Troubleshooting", "System Status", "Send Feedback", "Check for Updates", "About Offline Studio"]);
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
