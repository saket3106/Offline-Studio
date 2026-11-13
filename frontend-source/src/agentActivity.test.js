import test from "node:test";
import assert from "node:assert/strict";
import {describeTrace, summarizeTraces} from "./agentLogic.js";

// Shapes copied from real app traces (Route-20261113s battery on a throwaway project).
const listing = {tool:"list_workspace_files", status:"completed", output:{files:[{path:"README.md"},{path:"expenses/report.py"}], totalFiles:2}};
const failedTests = {tool:"run_command", status:"completed", input_args:{command:"python -m unittest -v"}, output:{exitCode:1, stdout:"", stderr:"FAILED (failures=2)"}};
const missedPatch = {tool:"apply_code_patch", status:"error", input_args:{path:"expenses/report.py", old:"a", new:"b"}, output:{error:"Local MCP tool failed: Error executing tool workspace_operation: Patch target must occur exactly once"}};
const edit = {tool:"edit_local_file", status:"completed", input_args:{path:"expenses/report.py", content:"fixed"}, output:{ok:true, path:"expenses/report.py", rollback_available:true}};
const passed = {tool:"run_python_tests", status:"completed", input_args:{test_path:"test_report.py"}, output:{path:"test_report.py", passed:true, completed:true, testsRun:2, failures:0, errors:0, stderr:"Ran 2 tests\nOK"}};

test("each step reads as a plain action on a file, folder or command", () => {
  assert.deepEqual([describeTrace(listing).verb, describeTrace(listing).target], ["Viewed folder", "2 files"]);
  const run = describeTrace(failedTests);
  assert.equal(run.verb, "Ran"); assert.equal(run.target, "python -m unittest -v"); assert.equal(run.status, "exit 1"); assert.equal(run.bad, true);
  assert.equal(run.detail.type, "terminal"); assert.match(run.detail.text, /FAILED/);
  assert.deepEqual([describeTrace(edit).verb, describeTrace(edit).target, describeTrace(edit).detail.added], ["Edited", "expenses/report.py", "fixed"]);
  assert.equal(describeTrace(passed).status, "2 tests passed");
  assert.equal(describeTrace({tool:"rename_local_file", status:"completed", input_args:{path:"a.csv", new_path:"csv/a.csv"}, output:{ok:true}}).target, "a.csv → csv/a.csv");
  assert.equal(describeTrace({tool:"inspect_image", status:"completed", input_args:{source:"assets/logo.jpg"}, output:{answer:"A blue gradient"}}).verb, "Analysed image");
  assert.equal(describeTrace({tool:"delete_local_file", status:"completed", input_args:{path:"tmp.log"}, output:{ok:true, rollback_available:true}}).note, "A backup was kept");
});

test("failures say what went wrong without tool plumbing", () => {
  const item = describeTrace(missedPatch);
  assert.equal(item.status, "failed"); assert.equal(item.bad, true);
  assert.equal(item.detail.text, "Patch target must occur exactly once");
});

test("the header counts real work, not attempts", () => {
  const summary = summarizeTraces([listing, failedTests, missedPatch, edit, passed]);
  assert.equal(summary.text, "Worked through 5 steps · edited 1 file · ran 2 commands");
  assert.equal(summary.failed, 1);
  assert.equal(summarizeTraces([listing]).text, "Worked through 1 step · viewed the folder");
  const made = [{tool:"write_local_file", status:"completed", input_args:{path:"CHANGELOG.md", content:"x"}, output:{ok:true, path:"CHANGELOG.md"}},
    {tool:"create_workspace_directory", status:"completed", input_args:{path:"csv"}, output:{path:"csv", created:true}}];
  assert.equal(summarizeTraces(made).text, "Worked through 2 steps · created 1 file · created 1 folder");
});

test("unknown tools still get a readable label", () => {
  assert.equal(describeTrace({tool:"frobnicate_thing", status:"completed", input_args:{path:"x"}}).verb, "Frobnicate thing");
});

test("failure notes keep what went wrong, not hints meant for the model", async () => {
  const {plainError} = await import("./agentLogic.js");
  assert.equal(plainError("No matching test plan was prepared in this task. Simpler: run the tests with run_command, e.g. python -m unittest -v"), "No matching test plan was prepared in this task.");
  assert.equal(plainError("Workspace file not found: 'test_report.py'"), "Workspace file not found: 'test_report.py'");
  assert.equal(plainError("Call prepare_code_patch first."), "Call prepare_code_patch first.");
});

test("the Agent desk footer names the chosen permission level", async () => {
  const {permissionFooter} = await import("./agentLogic.js");
  assert.equal(permissionFooter("full_access"), "Local tools · full access");
  assert.equal(permissionFooter("risky_only"), "Local tools · asks before risky steps");
  assert.equal(permissionFooter(undefined), "Local tools · asks before risky steps");
});

test("Agent desk activity and task history read as plain words", async () => {
  const {plainActivity, taskLine} = await import("./agentLogic.js");
  assert.equal(plainActivity("Running delete_local_file"), "Working: delete a file");
  assert.equal(plainActivity("Validating run_command"), "Getting ready to run a command");
  assert.equal(plainActivity("Received list_workspace_files"), "Finished: list the folder");
  assert.equal(plainActivity("Skipping a repeated step"), "Skipping a repeated step");
  assert.equal(plainActivity("Call prepare_code_patch first"), "Call “prepare an edit” first");
  assert.match(taskLine({state: "COMPLETED", step: 2, updated: 1794564288}), /^Completed · 2 steps · \d/);
  assert.equal(taskLine({state: "BUDGET_EXHAUSTED", step: 1}), "Stopped at the step limit · 1 step");
});
