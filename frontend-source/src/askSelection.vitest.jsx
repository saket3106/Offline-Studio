import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, act, fireEvent, cleanup } from "@testing-library/react";
import { AskAboutSelection, answerSelection, quoteForComposer, QUOTE_LIMIT } from "./askSelection.jsx";

describe("Ask about this", () => {
  it("quotes the selection above what is already typed", () => {
    expect(quoteForComposer("Line one\n\n\n\nLine two", "Why?")).toBe("> Line one\n>\n> Line two\n\nWhy?");
    expect(quoteForComposer("  short  ", "")).toBe("> short\n\n");
    expect(quoteForComposer("", "kept")).toBe("kept");
    expect(quoteForComposer("x".repeat(QUOTE_LIMIT + 50)).length).toBe(QUOTE_LIMIT + 4);
  });

  function selectIn(el) {
    const range = document.createRange(); range.selectNodeContents(el);
    range.getBoundingClientRect = () => ({ left: 100, width: 40, top: 200 });
    const sel = window.getSelection(); sel.removeAllRanges(); sel.addRange(range);
    const real = sel.getRangeAt.bind(sel); sel.getRangeAt = (i) => Object.assign(real(i), { getBoundingClientRect: range.getBoundingClientRect });
    return sel;
  }

  it("counts only finished answer text", () => {
    document.body.innerHTML = '<div class="assistant-markdown"><p id="a">Tokyo is the capital</p></div><div class="user-bubble"><p id="u">my words</p></div><div class="assistant-markdown streaming-active"><p id="s">writing</p></div>';
    expect(answerSelection(selectIn(document.getElementById("a")))).toEqual({ text: "Tokyo is the capital", x: 120, y: 200 });
    expect(answerSelection(selectIn(document.getElementById("u")))).toBeNull();
    expect(answerSelection(selectIn(document.getElementById("s")))).toBeNull();
    window.getSelection().removeAllRanges(); document.body.innerHTML = "";
  });

  it("shows a button over the selection that sends the words to the message box", async () => {
    const holder = document.createElement("div"); holder.className = "assistant-markdown"; holder.innerHTML = "<p>Kyoto in April</p>"; document.body.appendChild(holder);
    render(<AskAboutSelection />);
    selectIn(holder.firstChild);
    await act(async () => { fireEvent.mouseUp(document); await new Promise((r) => setTimeout(r, 30)); });
    const button = document.querySelector(".ask-selection");
    expect(button?.textContent).toBe("Ask about this");
    const heard = vi.fn(); window.addEventListener("studio:composer-quote", (e) => heard(e.detail));
    await act(async () => { fireEvent.click(button); });
    expect(heard).toHaveBeenCalledWith({ text: "Kyoto in April" });
    expect(document.querySelector(".ask-selection")).toBeNull();
    cleanup(); holder.remove();
  });
});
