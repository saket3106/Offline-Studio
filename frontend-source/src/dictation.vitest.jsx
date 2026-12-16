import React from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { Composer } from "./composer.jsx";

afterEach(cleanup);
const base = () => ({ chatId: "c", attachment: [], setAttachment: () => {}, onSend: vi.fn(async () => true), onVoiceToggle: vi.fn(), onVoiceInserted: () => {}, voiceState: "idle", voicePartial: null, voiceEvent: null });
const box = () => screen.getByLabelText("Message input");

describe("dictation in the message box", () => {
  it("writes the words while speaking and replaces them with the final text", () => {
    const p = base(), view = render(<Composer {...p} />);
    view.rerender(<Composer {...p} voiceState="listening" />);
    expect(screen.getByRole("img", { name: "Microphone sound" })).toBeTruthy();
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="write a" />);
    expect(box().value).toBe("write a"); expect(box().className).toContain("is-dictating");
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="write a letter" />);
    expect(box().value).toBe("write a letter");
    view.rerender(<Composer {...p} voiceState="completed" voicePartial={null} voiceEvent={{ id: 1, text: "Write a letter." }} />);
    expect(box().value).toBe("Write a letter."); expect(box().className).not.toContain("is-dictating");
  });
  it("draws the words in exactly the letters of the text field", () => {
    // 2026-12-17: 14 px words over 16 px text, so lines broke elsewhere and the caret stood in empty space.
    const p = base(), view = render(<Composer {...p} />);
    const letters = { fontSize: "16px", lineHeight: "24px", letterSpacing: "0.5px", fontFamily: "Inter" };
    Object.assign(box().style, letters);
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="write a letter" />);
    const layer = document.querySelector(".dictation-words");
    for (const name of Object.keys(letters)) expect([name, layer.style[name]]).toEqual([name, letters[name]]);
  });
  it("keeps what was typed before and while speaking", () => {
    const p = base(), view = render(<Composer {...p} />);
    fireEvent.change(box(), { target: { value: "Note:" } });
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="buy milk" />);
    expect(box().value).toBe("Note: buy milk");
    fireEvent.change(box(), { target: { value: "My Note: buy milk", selectionEnd: 3 } });
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="buy milk and eggs" />);
    expect(box().value).toBe("My Note: buy milk and eggs");
  });
  it("a correction stays and speech goes on after it, with only the new words marked", () => {
    const p = { ...base(), bridge: { keepDictatedWords: vi.fn() } }, view = render(<Composer {...p} />);
    const hear = (words, part, state = "listening") => view.rerender(<Composer {...p} voiceState={state} voicePartial={words} voicePart={part} />);
    view.rerender(<Composer {...p} voiceState="loading" />);
    hear("just like these types here, and now I stop", 0);
    expect(document.activeElement).toBe(box());
    fireEvent.change(box(), { target: { value: "just like these types here, and ", selectionEnd: 32 } });
    fireEvent.change(box(), { target: { value: "just like these types here, and not", selectionEnd: 35 } });
    expect(p.bridge.keepDictatedWords.mock.calls).toEqual([[1]]);
    hear("just like these types here, and now I stop it", 0);   // was on its way: belongs to the part before the correction
    expect(box().value).toBe("just like these types here, and not");
    hear("See, I can correct", 1);
    expect(box().value).toBe("just like these types here, and not See, I can correct");
    expect(document.querySelector(".dictation-words i").textContent).toBe("See, I can correct");
    view.rerender(<Composer {...p} voiceState="completed" voicePartial={null} voicePart={1} voiceEvent={{ id: 1, text: "See, I can correct the words." }} />);
    expect(box().value).toBe("just like these types here, and not See, I can correct the words.");
    expect(document.querySelector(".dictation-words")).toBeNull();
  });
  it("a word corrected in the middle does not pull the next words there", () => {
    const p = { ...base(), bridge: { keepDictatedWords: vi.fn() } }, view = render(<Composer {...p} />);
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="my sam idea" />);
    fireEvent.change(box(), { target: { value: "my same idea", selectionEnd: 7 } });
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="works" voicePart={1} />);
    expect(box().value).toBe("my same idea works");
  });
  it("a correction after stopping is not overwritten by the final text", () => {
    const p = base(), view = render(<Composer {...p} />);
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="by milk" />);
    view.rerender(<Composer {...p} voiceState="transcribing" voicePartial="by milk" />);
    fireEvent.change(box(), { target: { value: "buy milk", selectionEnd: 2 } });
    view.rerender(<Composer {...p} voiceState="completed" voicePartial={null} voiceEvent={{ id: 1, text: "By milk." }} />);
    expect(box().value).toBe("buy milk");
  });
  it("cancel takes the spoken words out again", () => {
    const p = base(), view = render(<Composer {...p} />);
    fireEvent.change(box(), { target: { value: "Note:" } });
    view.rerender(<Composer {...p} voiceState="listening" voicePartial="buy milk" />);
    view.rerender(<Composer {...p} voiceState="idle" voicePartial={null} />);
    expect(box().value).toBe("Note:");
  });
  it("sending while speaking waits for the last words", async () => {
    vi.useFakeTimers();
    try {
      const p = base(), view = render(<Composer {...p} />);
      view.rerender(<Composer {...p} voiceState="listening" voicePartial="call" />);
      fireEvent.click(screen.getByLabelText("Send message"));
      expect(p.onVoiceToggle).toHaveBeenCalledTimes(1); expect(p.onSend).not.toHaveBeenCalled();
      view.rerender(<Composer {...p} voiceState="completed" voicePartial={null} voiceEvent={{ id: 1, text: "Call Mom." }} />);
      await act(async () => { await vi.runAllTimersAsync(); });
      expect(p.onSend.mock.calls[0][0]).toBe("Call Mom.");
    } finally { vi.useRealTimers(); }
  });
});
