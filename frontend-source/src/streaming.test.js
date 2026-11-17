import test from "node:test";
import assert from "node:assert/strict";
import { stabilizeStreamingMarkdown, thoughtSeconds } from "./uiLogic.js";

test("an unclosed code fence renders as a code block while it streams", () => {
  assert.equal(stabilizeStreamingMarkdown("Run:\n```python\nprint(1)"), "Run:\n```python\nprint(1)\n```");
  assert.equal(stabilizeStreamingMarkdown("Run:\n```python\nprint(1)\n```\nDone."), "Run:\n```python\nprint(1)\n```\nDone.");
});

test("a fence that is still being typed never flashes as stray backticks", () => {
  assert.equal(stabilizeStreamingMarkdown("Here is the code:\n``"), "Here is the code:");
  assert.equal(stabilizeStreamingMarkdown("Here is the code:\n`"), "Here is the code:");
  assert.equal(stabilizeStreamingMarkdown("Use `x` here"), "Use `x` here");
});

test("thought-for shows only for reasoning answers that waited for their first word", () => {
  assert.equal(thoughtSeconds({ reasoning_effort: "high", first_visible_token_ms: 7400 }), 7);
  assert.equal(thoughtSeconds({ reasoning_effort: "low", first_visible_token_ms: 3000, model_identity: { modelName: "gpt-oss-20b" } }), 3);
  assert.equal(thoughtSeconds({ reasoning_effort: "low", first_visible_token_ms: 3000, model_identity: { modelName: "Qwen3-4B" } }), 0);
  assert.equal(thoughtSeconds({ reasoning_effort: "high", first_visible_token_ms: 400 }), 0);
  assert.equal(thoughtSeconds({}), 0);
  assert.equal(thoughtSeconds(undefined), 0);
});
