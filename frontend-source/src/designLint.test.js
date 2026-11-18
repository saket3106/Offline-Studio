// POLISH Step 3: the design-scale and copy sweep stays clean.
import { test } from "node:test";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import path from "node:path";

test("design lint: radius, control height, font weight and copy rules hold", () => {
  const r = spawnSync(process.execPath, [path.join(import.meta.dirname, "../scripts/design-lint.mjs")], { encoding: "utf8" });
  assert.equal(r.status, 0, r.stdout + r.stderr);
});
