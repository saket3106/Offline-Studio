import React from "react";
import { describe, expect, it, vi } from "vitest";
import { render, fireEvent, act, cleanup } from "@testing-library/react";
import { CommandPalette } from "./product.jsx";

Element.prototype.scrollIntoView = function () {};
const wait = (ms) => act(() => new Promise((r) => setTimeout(r, ms)));

// Ctrl+K finds words inside messages (2026-12-12): the sidebar filter only listed chat titles that matched.
describe("Ctrl+K message search", () => {
  it("lists matching messages with the match marked, and Enter opens the message", async () => {
    const hit = { chatId: "c1", title: "Trip plans", messageId: 42, role: "user", snippet: "…we should visit Kyoto in April…" };
    const searchMessages = vi.fn(async () => [hit]);
    const onOpenMessage = vi.fn();
    const onOpenChange = vi.fn();
    render(<CommandPalette open onOpenChange={onOpenChange} actions={[{ id: "a", label: "Images", run() {} }]} searchMessages={searchMessages} onOpenMessage={onOpenMessage} />);
    const input = document.querySelector("input");
    fireEvent.change(input, { target: { value: "kyoto" } });
    await wait(250);
    expect(searchMessages).toHaveBeenCalledWith("kyoto");
    expect(document.body.textContent).toContain("In your messages");
    expect(document.querySelector(".command-message-hit mark").textContent).toBe("Kyoto");
    expect(document.querySelector(".command-hit-title").textContent).toBe("Trip plansYou");
    fireEvent.keyDown(input, { key: "Enter" });
    expect(onOpenMessage).toHaveBeenCalledWith(hit);
    expect(onOpenChange).toHaveBeenCalledWith(false);
    cleanup();
  });
  it("waits for two letters and keeps working without the search", async () => {
    const searchMessages = vi.fn(async () => []);
    render(<CommandPalette open onOpenChange={() => {}} actions={[{ id: "a", label: "Images", run() {} }]} searchMessages={searchMessages} />);
    fireEvent.change(document.querySelector("input"), { target: { value: "k" } });
    await wait(250);
    expect(searchMessages).not.toHaveBeenCalled();
    cleanup();
    render(<CommandPalette open onOpenChange={() => {}} actions={[{ id: "a", label: "Images", run() {} }]} />);
    fireEvent.change(document.querySelector("input"), { target: { value: "ima" } });
    await wait(250);
    expect(document.body.textContent).toContain("Images");
    cleanup();
  });
  // Settings ▸ This PC long tasks (diagnostics 2026-12-14): every app update re-filtered one entry per chat while closed.
  it("does no work while closed and keeps its list while closing", async () => {
    let reads = 0;
    const actions = Array.from({ length: 300 }, (_, i) => ({ id: `chat-${i}`, get label() { reads++; return `Open chat: Notes ${i}`; }, run() {} }));
    const props = { onOpenChange() {}, actions };
    const { rerender } = render(<CommandPalette open={false} {...props} />);
    rerender(<CommandPalette open={false} {...props} actions={[...actions]} />);
    expect(reads).toBe(0);
    rerender(<CommandPalette open {...props} />);
    expect(reads).toBeGreaterThanOrEqual(300);
    expect(document.querySelectorAll(".command-results button").length).toBe(300);
    rerender(<CommandPalette open={false} {...props} actions={[...actions]} />);
    expect(document.querySelectorAll(".command-results button").length).toBeLessThan(2 * 300); // no empty flash, no refilter
    await wait(50);
    reads = 0;
    rerender(<CommandPalette open={false} {...props} actions={[...actions]} />);
    rerender(<CommandPalette open={false} {...props} actions={[...actions]} />);
    expect(reads).toBe(0);
    cleanup();
  });
});
