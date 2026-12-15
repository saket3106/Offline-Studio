import {pageSource} from './pageSource.testutil.js';
import { describe, expect, it } from "vitest";
import { readFileSync } from "node:fs";

const main = pageSource();

// 2026-12-12 audit: turning on a temporary chat said "not saved" twice (footnote under the box and a toast).
describe("temporary chat notice", () => {
  it("is said once, by the screen itself, when it turns on", () => {
    expect(main).toContain('{temporary&&<p className="chat-editorial-subtitle">Not saved to history or memory. Deleted when you leave it.</p>}');
    expect(main).not.toContain("Temporary chat: not saved to history or memory.");
    expect(main).toContain('if(!next)showToast(hadChat?"Temporary chat ended and deleted.":"Temporary chat off.");');
  });
});
