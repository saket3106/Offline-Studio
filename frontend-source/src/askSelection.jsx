// "Ask about this" (2026-12-12): select words in an answer and a small button quotes them into the message box, so a
// follow-up can point at exactly the part it is about.
import React, { useEffect, useState } from "react";
import { MessageSquareQuote } from "lucide-react";

export const QUOTE_LIMIT = 1500;

// The selection as a Markdown quote above whatever is already typed.
export function quoteForComposer(selected, typed = "") {
  const words = String(selected || "").replace(/\r\n?/g, "\n").replace(/\n{3,}/g, "\n\n").trim().slice(0, QUOTE_LIMIT);
  if (!words) return String(typed || "");
  const quote = words.split("\n").map((line) => (line.trim() ? "> " + line : ">")).join("\n");
  return quote + "\n\n" + String(typed || "").replace(/^\n+/, "");
}

// The answer text a selection lies in, or null (user messages, code editors and half-written answers do not count).
export function answerSelection(selection) {
  if (!selection || selection.isCollapsed || !selection.rangeCount) return null;
  const text = selection.toString().trim();
  if (text.length < 2) return null;
  const range = selection.getRangeAt(0);
  const host = (node) => (node?.nodeType === 1 ? node : node?.parentElement)?.closest?.(".assistant-markdown");
  const start = host(range.startContainer), end = host(range.endContainer);
  if (!start || start !== end || start.classList.contains("streaming-active")) return null;
  const box = range.getBoundingClientRect();
  return { text, x: box.left + box.width / 2, y: box.top };
}

export function AskAboutSelection() {
  const [spot, setSpot] = useState(null);
  useEffect(() => {
    let frame = 0;
    const update = () => { cancelAnimationFrame(frame); frame = requestAnimationFrame(() => setSpot(answerSelection(window.getSelection?.()))); };
    const hide = () => setSpot(null);
    const onKey = (event) => { if (event.key === "Escape") hide(); };
    document.addEventListener("mouseup", update);
    document.addEventListener("keyup", update);
    document.addEventListener("scroll", hide, true);
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", hide);
    return () => {
      cancelAnimationFrame(frame);
      document.removeEventListener("mouseup", update);
      document.removeEventListener("keyup", update);
      document.removeEventListener("scroll", hide, true);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", hide);
    };
  }, []);
  if (!spot) return null;
  const ask = () => {
    window.dispatchEvent(new CustomEvent("studio:composer-quote", { detail: { text: spot.text } }));
    window.getSelection?.()?.removeAllRanges?.();
    setSpot(null);
  };
  return (
    <button type="button" className="ask-selection" style={{ left: Math.round(spot.x), top: Math.round(Math.max(8, spot.y - 8)) }}
      onMouseDown={(event) => event.preventDefault()} onMouseUp={(event) => event.stopPropagation()} onClick={ask}>
      <MessageSquareQuote size={14} aria-hidden="true" />Ask about this
    </button>
  );
}
