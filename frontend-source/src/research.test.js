import test from "node:test";
import assert from "node:assert/strict";
import { researchStep, researchLabel } from "./uiLogic.js";

const play = (events) => events.reduce((state, event) => researchStep(state, event), null);

test("a web turn shows its query, the sites it reads and the source count", () => {
  const steps = [
    { stage: "LOCAL_RETRIEVAL" },
    { stage: "SEARCHING", detail: "av1 hardware support" },
    { stage: "READING", detail: "https://www.example.org/a" },
    { stage: "READING", detail: "https://docs.example.com/b", counts: { analyzed: 1 } },
    { stage: "READING", detail: "https://www.example.org/c", counts: { analyzed: 2 } },
  ];
  assert.equal(researchLabel(play(steps.slice(0, 1))), "Checking saved knowledge");
  assert.equal(researchLabel(play(steps.slice(0, 2))), "Searching the web");
  const reading = play(steps);
  assert.deepEqual(reading.queries, ["av1 hardware support"]);
  assert.deepEqual(reading.sites, ["example.org", "docs.example.com"]);
  assert.equal(researchLabel(reading), "Reading sources · 2 read");
  const done = play([...steps, { stage: "ANALYZED", counts: { analyzed: 3 } }, { stage: "READY_FOR_SYNTHESIS" }]);
  assert.equal(researchLabel(done), "Writing the answer from 3 sources");
});

test("a local-only turn never claims it searched or wrote from sources", () => {
  assert.equal(researchLabel(play([{ stage: "UNDERSTANDING" }])), "Understanding the question");
  assert.equal(researchLabel(play([{ stage: "READING", detail: "https://a.example/x" }, { stage: "CHECKING", counts: { analyzed: 2 } }])), "Checking what is still missing · 2 read");
  const local = play([{ stage: "LOCAL_RETRIEVAL" }, { stage: "READY_FOR_SYNTHESIS" }]);
  assert.equal(researchLabel(local), "");
  assert.equal(researchLabel(null), "");
});

test("internal follow-up queries stay hidden and lists stay short", () => {
  const state = play([
    { stage: "SEARCHING", detail: "Deep research: codecs" },
    { stage: "GAP_SEARCH", detail: "codec table values missing" },
    ...Array.from({ length: 6 }, (_, i) => ({ stage: "SEARCHING", detail: `query ${i}` })),
    ...Array.from({ length: 12 }, (_, i) => ({ stage: "READING", detail: `https://site${i}.example/x` })),
    { stage: "READING", detail: "not a url" },
  ]);
  assert.deepEqual(state.queries, ["query 2", "query 3", "query 4", "query 5"]);
  assert.equal(state.sites.length, 8);
});
