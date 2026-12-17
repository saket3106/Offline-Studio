import {describe, expect, it} from "vitest";
import {askInBackground} from "./appCore.jsx";

const bridge = (answer) => {
  const heard = new Set();
  return {heard, event: {connect: f => heard.add(f), disconnect: f => heard.delete(f)},
    askInBackground: (id, method, args, done) => { done('{"ok":true}'); setTimeout(() => answer(id, raw => heard.forEach(f => f(raw)), JSON.parse(args)), 5); }};
};
describe("questions off the window's thread", () => {
  it("takes the reply with its own id and stops listening", async () => {
    const b = bridge((id, send, args) => { send(JSON.stringify({type: "backgroundReply", id: id + "-other", reply: '{"route":"agent"}'}));
      send(JSON.stringify({type: "backgroundReply", id, reply: JSON.stringify({route: "chat", args})})); });
    expect(JSON.parse(await askInBackground(b, "routeMessage", "hi", false))).toEqual({route: "chat", args: ["hi", false]});
    expect(b.heard.size).toBe(0);
  });
  it("asks directly when the app is older", async () => {
    expect(await askInBackground({routeMessage: (text, files, done) => done("direct")}, "routeMessage", "hi", false)).toBe("direct");
  });
});
