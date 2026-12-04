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

import { markMath, MATH_MARK, tableToMarkdown, tableToCsv, codeFileName } from "./uiLogic.js";

test("math becomes typeset blocks and inline spans; code and prices stay as written", () => {
  assert.equal(markMath("Area: $$\\pi r^2$$ done"), "Area: \n\n```math\n\\pi r^2\n```\n\n done");
  assert.equal(markMath("so \\(x^2\\) grows"), "so `" + MATH_MARK + "x^2` grows");
  assert.equal(markMath("\\[\\frac{1}{2}\\]"), "\n\n```math\n\\frac{1}{2}\n```\n\n");
  assert.equal(markMath("cost $5 and $10"), "cost $5 and $10");
  assert.equal(markMath("when $a_1 = 2$ holds"), "when `" + MATH_MARK + "a_1 = 2` holds");
  assert.equal(markMath("```\n$$x$$\n```"), "```\n$$x$$\n```");
  assert.equal(markMath("`$x^2$`"), "`$x^2$`");
  // A lone variable ($f$, $b$) is math too (recording 2026-12-02 showed "$f$ the frame rate" left raw).
  assert.equal(markMath("$f$ the frame rate"), "`" + MATH_MARK + "f` the frame rate");
  assert.equal(markMath("from $A to $B"), "from $A to $B");
  assert.equal(markMath("data up to $k-1$."), "data up to `" + MATH_MARK + "k-1`.");
  assert.equal(markMath("from $5 - 10$ each"), "from $5 - 10$ each");
  assert.equal(markMath("$US$ dollars"), "$US$ dollars");
});

test("tables copy as Markdown and CSV", () => {
  const rows = [["Name", "Note"], ["a|b", 'say "hi", ok'], ["c"]];
  assert.equal(tableToMarkdown(rows), "| Name | Note |\n| --- | --- |\n| a\\|b | say \"hi\", ok |\n| c |  |");
  assert.equal(tableToCsv(rows), 'Name,Note\r\na|b,"say ""hi"", ok"\r\nc');
});

test("downloaded code gets a sensible file name", () => {
  assert.equal(codeFileName("Python"), "snippet.py");
  assert.equal(codeFileName("dockerfile"), "Dockerfile");
  assert.equal(codeFileName(""), "snippet.txt");
  assert.equal(codeFileName("zig"), "snippet.zig");
  assert.equal(codeFileName("../evil"), "snippet.txt");
});

import { isLongPaste, formatFileSize, lastEditableUserIndex, LONG_PASTE_CHARS } from "./uiLogic.js";

test("pastes over 2,000 characters become an attachment", () => {
  assert.equal(LONG_PASTE_CHARS, 2000);
  assert.equal(isLongPaste("x".repeat(2000)), false);
  assert.equal(isLongPaste("x".repeat(2001)), true);
  assert.equal(isLongPaste(null), false);
});

test("attachment sizes read naturally", () => {
  assert.equal(formatFileSize(0), "");
  assert.equal(formatFileSize(512), "512 B");
  assert.equal(formatFileSize(1536), "1.5 KB");
  assert.equal(formatFileSize(20 * 1024 * 1024), "20 MB");
});

test("arrow up edits the last answered user message only", () => {
  const msgs = [{ id: 1, role: "user" }, { id: 2, role: "assistant" }, { id: 3, role: "user" }, { id: 4, role: "assistant" }];
  assert.equal(lastEditableUserIndex(msgs), 2);
  assert.equal(lastEditableUserIndex([{ id: 1, role: "user" }]), -1);
  assert.equal(lastEditableUserIndex([{ id: "local-x", role: "user" }, { id: 2, role: "assistant" }]), -1);
  assert.equal(lastEditableUserIndex([]), -1);
});

import { sidePanelItems } from "./uiLogic.js";

test("side panel lists the chat's code, sources and files, newest first", () => {
  const items = sidePanelItems([
    { id: 1, role: "user", content: "hi", attachments: ["C:/a/report.pdf"] },
    { id: 2, role: "assistant", content: "```python\nprint(1)\n```\n$$x$$\n```math\nx\n```", intelligence: { id: "r1", sources: [{ id: "s1", title: "Docs", domain: "example.org", excerpt: "e" }, { id: "s2", title: "Docs" }] } },
    { id: 3, role: "assistant", content: "```js\nlet a\nlet b\n```", attachment: "C:/out/edited.docx" },
    { id: 4, role: "assistant", content: "```sh\nhalf", streaming: true },
  ]);
  assert.deepEqual(items.code.map(c => [c.lang, c.lines]), [["js", 2], ["python", 1]]);
  assert.deepEqual(items.sources.map(s => [s.packetId, s.sourceId]), [["r1", "s1"]]);
  assert.deepEqual(items.files.map(f => [f.name, f.from]), [["edited.docx", "answer"], ["report.pdf", "you"]]);
  assert.deepEqual(sidePanelItems(undefined), { code: [], sources: [], files: [] });
});

import { supportsThinking } from "./uiLogic.js";

test("the effort chip is offered for reasoning models only", () => {
  for (const name of ["Qwen3-4B-Q4_K_M.gguf", "C:/models/gpt-oss-20b-MXFP4.gguf", "DeepSeek-R1-Distill-Qwen-7B", "QwQ-32B", "", "Qwen3.5-9B"]) assert.equal(supportsThinking(name), true, name);
  for (const name of ["Llama-3.2-3B-Instruct", "gemma-3-4b-it", "Mistral-7B-Instruct-v0.3", "Phi-3.5-mini"]) assert.equal(supportsThinking(name), false, name);
});
