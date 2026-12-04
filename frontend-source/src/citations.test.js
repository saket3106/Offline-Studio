import test from "node:test";
import assert from "node:assert/strict";
import { answerWithSources, citedSourceList, linkCitations, linkMarks } from "./uiLogic.js";

const packet = {
  sources: [
    { id: "K1", title: "Tower facts", url: "https://a.org/tower_(facts)", fetchStatus: "FETCHED" },
    { id: "K2", title: 'A "quoted" | title', url: "https://b.org/x", fetchStatus: "SEARCH_RESULT_SNIPPET" },
    { id: "K3", title: "notes.pdf", url: "", fetchStatus: "" },
  ],
  citationValidation: { marks: [{ sources: [1], support: "yes" }, { sources: [1, 2], support: "partly" }, { sources: [3], support: "yes" }] },
};

test("a checked mark becomes a link to the page beside its claim", () => {
  const out = linkMarks("It is 828 metres tall [1].", packet);
  assert.equal(out, 'It is 828 metres tall [[1]](https://a.org/tower_%28facts%29 "Tower facts").');
});

test("a search summary and a partly supported claim say so; a saved file stays a plain number", () => {
  const out = linkMarks("One [1]. Two [1][2]. Three [3].", packet);
  assert.match(out, /Two \[\[1\]\]\(\S+ "Partly supported · Tower facts"\)\[\[2\]\]\(https:\/\/b\.org\/x "Search summary only · A quoted title"\)/);
  assert.match(out, /Three \[3\]\./);
});

test("only marks the app placed become links; code, array indexes and real links stay as written", () => {
  assert.equal(linkMarks("The list [4] and [1](https://x.org).", packet), "The list [4] and [1](https://x.org).");
  const code = "Use `a [1]` here.\n```js\nconst b = a [1];\n```\nDone [1].";
  const out = linkMarks(code, packet);
  assert.ok(out.includes("`a [1]`") && out.includes("const b = a [1];"));
  assert.match(out, /Done \[\[1\]\]/);
  assert.equal(linkMarks("Old answer [1].", { sources: packet.sources }), "Old answer [1].");
  assert.equal(linkCitations("Old answer [1].", packet.sources), "Old answer [1].");
});

test("marks inside a table row keep the row intact", () => {
  const out = linkCitations("| Name | Height |\n|---|---|\n| Tower | 828 m [1] |\n| Other | 632 m [1][2] |", packet.sources, [], packet);
  const rows = out.split("\n");
  assert.equal(rows.length, 4);
  for (const row of rows) assert.equal(row.split("|").length, 4);
  assert.match(rows[2], /\[\[1\]\]\(https/);
});

test("a copied answer lists exactly the pages it cites", () => {
  assert.equal(citedSourceList({ ...packet, citationValidation: { marks: [{ sources: [2] }, { sources: [1] }] } }),
    '[1] Tower facts - https://a.org/tower_(facts)\n[2] A "quoted" | title - https://b.org/x');
  assert.match(answerWithSources("It is tall [1].", { intelligence: packet }), /It is tall \[1\]\.\n\nSources:\n\n- \[1\] Tower facts/);
  assert.equal(answerWithSources("Plain.", {}), "Plain.");
});
