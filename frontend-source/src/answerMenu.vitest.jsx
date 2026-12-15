import {pageSource} from './pageSource.testutil.js';
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";

const main = pageSource();

// 2026-12-12: the answer "..." menu held only Response details; branch and PDF were hidden (PDF only inside details,
// branch only on stopped answers, where it sent the composite "chat:N" id that branchChat cannot read).
describe("answer menu", () => {
  const menu = main.slice(main.indexOf('className="message-more-trigger"'), main.indexOf("Response details</ActionMenu.Item>"));
  it("offers bookmark, branch from here, plain-text copy and Save as PDF before Response details", () => {
    const order = ['"Bookmark"', "Branch from here", "Copy as plain text", "Save as PDF"].map((s) => menu.indexOf(s));
    expect(order.every((i) => i > 0)).toBe(true);
    expect([...order].sort((a, b) => a - b)).toEqual(order);
    expect(menu).toMatch(/onClick=\{handlePlainCopy\}/);
    expect(menu).toMatch(/onClick=\{handleExportPdf\}/);
  });
  it("every branch request sends the stored message number, never the composite row id", () => {
    const dispatches = main.match(/new CustomEvent\("studio:branch-from",\s*\{\s*detail:\s*\{\s*messageId:\s*[^}]+\}/g) || [];
    expect(dispatches.length).toBe(2);
    for (const d of dispatches) expect(d).toMatch(/messageId:\s*sourceMessage\.sourceMessageId/);
  });
  it("plain-text copy strips Markdown before copying", () => {
    expect(main).toMatch(/copyLocalText\(bridge, markdownToPlainText\(responseText\)\)/);
  });
});
