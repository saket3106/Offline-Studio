// A formula inside a list keeps the list whole. Kalman filter answer, 2026-12-04: the symbols explained under each formula were
// shown as a block of raw code, because the formula had ended the list.
import { describe, expect, it } from "vitest";
import React from "react";
import { render } from "@testing-library/react";
import ReactMarkdown from "react-markdown";
import { markMath } from "./uiLogic.js";

const raw = String.raw;
const shown = (text) => {
  const { container, unmount } = render(<ReactMarkdown>{markMath(text)}</ReactMarkdown>);
  const result = [...container.querySelectorAll("pre > code")].map((code) => {
    let depth = 0;
    for (let node = code; node && node !== container; node = node.parentElement) if (node.tagName === "UL" || node.tagName === "OL") depth += 1;
    return [code.className, depth];
  });
  unmount();
  return result;
};

describe("formulas in lists", () => {
  it.each([
    raw`*   **State**:
    $$
    x = F x
    $$
    *   **$\boldsymbol{F}$**: matrix
    *   **$G$**: input`,
    raw`*   **State**: $$x = F x$$
    *   $F_1$: matrix`,
    raw`*   **State**:
$$x = F x$$
    *   $F_1$: matrix`,
    raw`1. State:

   \[
   x = F x
   \]

   - $F_1$: matrix`,
  ])("stays in the item: %s", (text) => {
    expect(shown(text)).toEqual([["language-math", 1]]);
  });

  it("stays in a nested item", () => {
    expect(shown(raw`- one
    - State:
      $$x$$
        - $F_1$: m
- two`)).toEqual([["language-math", 2]]);
  });

  it("changes nothing outside a list", () => {
    expect(shown("The formula:\n    $$x$$\nand more")).toEqual([["language-math", 0]]);
    expect(shown("- done\n\nThe formula:\n\n$$x$$")).toEqual([["language-math", 0]]);
  });
});
