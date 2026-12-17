// Photos in messages and the styles offered for an attached photo (owner video 2026-12-17).
import React, { useState } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { act, cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MessagePicture } from "./chatPicture.jsx";
import { PHOTO_STYLES } from "./images.jsx";
import { Composer } from "./composer.jsx";

afterEach(cleanup);
const bridgeWith = (first) => {
  const listeners = new Set();
  return { listeners, event: { connect: f => listeners.add(f), disconnect: f => listeners.delete(f) }, openImage: vi.fn(),
    chatPicture: vi.fn((path, done) => done(JSON.stringify({ path, ...first }))), say: value => listeners.forEach(f => f(JSON.stringify(value))) };
};

describe("a photo in a message", () => {
  it("shows the smaller copy when it is ready and keeps its space until then", async () => {
    const bridge = bridgeWith({ state: "making", src: "", width: 3000, height: 4000 });
    const { container } = render(<MessagePicture file={{ path: "C:/p/a.jpg", name: "a.jpg" }} bridge={bridge} />);
    await waitFor(() => expect(container.querySelector("button").style.aspectRatio).toBe("0.75"));
    expect(container.querySelector("img")).toBeNull();
    act(() => bridge.say({ type: "chatPicture", picture: { path: "C:/p/a.jpg", state: "ready", src: "C:/t/chat_1.webp", width: 3000, height: 4000 } }));
    expect(container.querySelector("img").getAttribute("src")).toBe("file:///C:/t/chat_1.webp");
    fireEvent.click(container.querySelector("button"));
    expect(bridge.openImage).toHaveBeenCalledWith("C:/p/a.jpg");
  });
  it("a picture that loads at once stays visible (it was left an empty grey box)", async () => {
    const proto = Object.getOwnPropertyDescriptor(window.HTMLImageElement.prototype, "src");
    Object.defineProperty(window.HTMLImageElement.prototype, "src", { ...proto, set(value) { proto.set.call(this, value); this.dispatchEvent(new Event("load")); } });
    const size = Object.getOwnPropertyDescriptor(window.HTMLImageElement.prototype, "naturalWidth"), done = Object.getOwnPropertyDescriptor(window.HTMLImageElement.prototype, "complete");
    Object.defineProperty(window.HTMLImageElement.prototype, "naturalWidth", { configurable: true, get: () => 900 });
    Object.defineProperty(window.HTMLImageElement.prototype, "complete", { configurable: true, get: () => true });
    try {
      const { container } = render(<MessagePicture file={{ path: "C:/p/now.jpg", name: "now.jpg" }} bridge={bridgeWith({ state: "ready", src: "C:/p/now.jpg", width: 900, height: 900 })} />);
      await waitFor(() => expect(container.querySelector("img")).toBeTruthy());
      await new Promise(r => setTimeout(r, 30));
      expect(container.querySelector("button").className).toContain("is-shown");
    } finally {
      Object.defineProperty(window.HTMLImageElement.prototype, "src", proto); Object.defineProperty(window.HTMLImageElement.prototype, "naturalWidth", size); Object.defineProperty(window.HTMLImageElement.prototype, "complete", done);
    }
  });
  it("says so when the picture is gone instead of a broken icon", async () => {
    render(<MessagePicture file={{ path: "C:/p/gone.jpg", name: "gone.jpg" }} bridge={bridgeWith({ state: "missing" })} />);
    await screen.findByText("This picture is no longer on this PC");
    expect(document.querySelector("img")).toBeNull();
  });
});

describe("styles for an attached photo", () => {
  const Box = ({ files, onSend = vi.fn() }) => { const [attachment, setAttachment] = useState(files); return <Composer bridge={{}} chatId="1" attachment={attachment} setAttachment={setAttachment} onSend={onSend} voiceState="idle" />; };
  it("appear as soon as one photo is attached, and one tap plus Send applies one", async () => {
    const onSend = vi.fn(async () => true);
    render(<Box files={[{ path: "C:/p/me.jpg", name: "me.jpg" }]} onSend={onSend} />);
    const strip = screen.getByRole("region", { name: "Styles for this photo" });
    fireEvent.click(strip.querySelector('[title^="Watercolour"]'));
    await screen.findByText("Watercolour: press Send to apply");
    fireEvent.click(screen.getByRole("button", { name: "Send message" }));
    await waitFor(() => expect(onSend).toHaveBeenCalled());
    const [text, files, studio] = onSend.mock.calls[0];
    expect(text).toBe("Restyle this photo as Watercolour");
    expect(files[0].path).toBe("C:/p/me.jpg");
    expect(studio.photo).toBe(true);
    expect(studio.brief.template.id).toBe("watercolour");
  });
  it("stay away for documents and several files, and can be hidden", () => {
    const { unmount } = render(<Box files={[{ path: "C:/p/a.pdf", name: "a.pdf" }]} />);
    expect(screen.queryByRole("region", { name: "Styles for this photo" })).toBeNull();
    unmount();
    render(<Box files={[{ path: "C:/p/a.jpg", name: "a.jpg" }]} />);
    fireEvent.click(screen.getByRole("button", { name: "Hide styles" }));
    expect(screen.queryByRole("region", { name: "Styles for this photo" })).toBeNull();
  });
  it("offer only styles that keep the photo, the anime one first", () => {
    expect(PHOTO_STYLES[0].id).toBe("hand-painted-anime");
    expect(PHOTO_STYLES.some(t => t.text_layer || t.id === "tshirt-mockup")).toBe(false);
    expect(PHOTO_STYLES.length).toBeGreaterThan(14);
  });
});
