import { describe, expect, it, vi } from "vitest";
import { initFeedback, readFeedback, writeFeedback } from "./shell.jsx";

// 👍 / 👎 live in the app database; the web view's localStorage is not kept between launches.
describe("response feedback", () => {
  it("loads saved ratings, moves old browser ratings over once, and saves changes through the bridge", () => {
    localStorage.setItem("offlinegpt-ui-responseFeedback", JSON.stringify({ 7: "down", 9: "up" }));
    const saved = [];
    const bridge = {
      getMessageFeedback: (cb) => cb(JSON.stringify({ ok: true, feedback: { 7: "up", 8: "down" } })),
      setMessageFeedback: vi.fn((id, value, cb) => { saved.push([id, value]); cb(JSON.stringify({ ok: true, value })); }),
    };
    initFeedback(bridge);
    expect(readFeedback(7)).toBe("up");        // the database wins over an old browser value
    expect(readFeedback(8)).toBe("down");
    expect(readFeedback(9)).toBe("up");        // moved over from the browser
    expect(saved).toEqual([["9", "up"]]);
    expect(localStorage.getItem("offlinegpt-ui-responseFeedback")).toBeNull();

    writeFeedback(8, "");
    writeFeedback(10, "up");
    expect(readFeedback(8)).toBe("");
    expect(readFeedback(10)).toBe("up");
    expect(saved.slice(1)).toEqual([["8", ""], ["10", "up"]]);
  });
});
