const terminalStates = new Set(["COMPLETED", "ANSWERED", "PARTIAL", "FAILED", "CANCELED", "CANCELLED", "BUDGET_EXHAUSTED", "INTERRUPTED"]);
export const isAgentTerminal = state => terminalStates.has(state);

export function traceOutcome(trace) {
  const status = String(trace?.status || "").toLowerCase();
  if (["error", "failed", "failure", "blocked", "denied"].includes(status)) return "error";
  if (trace?.output?.passed === false || trace?.output?.error) return "error";
  if (["ok", "success", "completed"].includes(status) && trace?.output?.ok !== false && trace?.output?.testResult?.passed !== false) return "success";
  return "unknown";
}

export function executionPreviewValid(preview) {
  const sha = value => typeof value === "string" && /^[a-f\d]{64}$/i.test(value);
  return !!(preview && preview.executionWarning?.includes("NOT A SECURITY SANDBOX") &&
    sha(preview.planSha256) && typeof preview.cwd === "string" && preview.cwd &&
    typeof preview.runtime === "string" && preview.runtime && Array.isArray(preview.command) &&
    preview.command.length > 0 && preview.command.every(item => typeof item === "string" && item) &&
    Number.isFinite(preview.timeoutSeconds) && preview.timeoutSeconds > 0 && preview.timeoutSeconds <= 8 &&
    Array.isArray(preview.files) && preview.files.length > 0 && preview.files.length <= 32 &&
    preview.files.every(file => typeof file.path === "string" && file.path && sha(file.sha256) && Number.isInteger(file.bytes) && file.bytes >= 0));
}

// ---------------------------------------------------------------------------------------------
// Agent activity in plain words (owner 2026-11-13: "working on this file, ran this command, viewed
// this folder, analysed this image" like Codex / Claude Code). No server tags, timings or raw JSON.
const asText = value => (value == null ? "" : String(value));
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const clip = (value, n = 4000) => { const text = asText(value); return text.length > n ? text.slice(0, n) + "\n…" : text; };
const READERS = new Set(["read_local_file", "inspect_source_code", "read_docx", "extract_pdf_text", "inspect_csv", "read_attachment"]);
const EDITORS = new Set(["edit_local_file", "apply_code_patch", "patch_local_file"]);

// Real app 13zc: a failed step showed the runtime's hint to the model ("Simpler: run the tests with run_command…").
// Keep what went wrong; drop sentences that name internal tools or steer the model.
export function plainError(text) {
  const parts = String(text || "").split(/\s*Simpler:/)[0].split(/(?<=[.!?])\s+/).filter(Boolean);
  const kept = parts.filter(p => !/^Simpler:|\b[a-z]+_[a-z_]+\b(?!\.\w)/.test(p));
  return (kept.length ? kept : parts.slice(0, 1)).join(" ");
}

export function describeTrace(trace) {
  const tool = asText(trace?.tool);
  const args = trace?.input_args || {};
  const out = trace?.output && typeof trace.output === "object" ? trace.output : {};
  const path = asText(out.path || args.path || args.source || args.test_path || "");
  const failed = traceOutcome(trace) === "error";
  const error = plainError(asText(out.error).replace(/^Local MCP tool failed: (?:Error executing tool \w+: )?/, ""));
  let item;
  if (tool === "list_workspace_files") {
    const files = Array.isArray(out.files) ? out.files : [];
    item = { kind: "explore", verb: "Viewed folder", target: files.length ? plural(out.totalFiles || files.length, "file") : "", detail: files.length ? { type: "list", items: files.slice(0, 40).map(f => asText(f.path)) } : null };
  } else if (tool === "inspect_workspace") {
    const read = Array.isArray(out.inspected) ? out.inspected : [];
    item = { kind: "explore", verb: "Explored folder", target: read.length ? `${plural(read.length, "file")} read` : "", detail: read.length ? { type: "list", items: read.slice(0, 40).map(f => asText(f.source)) } : null };
  } else if (tool === "search_workspace") {
    item = { kind: "search", verb: "Searched files for", target: `“${asText(args.query)}”` };
  } else if (READERS.has(tool)) {
    item = { kind: "read", verb: "Read", target: path, detail: out.text || out.source || out.excerpt ? { type: "code", text: clip(out.text || out.source || out.excerpt, 3000) } : null };
  } else if (tool === "prepare_code_patch") {
    item = { kind: "edit", verb: "Prepared an edit to", target: path, detail: args.new != null ? { type: "diff", removed: clip(args.old, 2000), added: clip(args.new, 2000) } : null };
  } else if (EDITORS.has(tool)) {
    const detail = args.old != null || args.new != null ? { type: "diff", removed: clip(args.old, 2000), added: clip(args.new, 2000) }
      : args.content != null ? { type: "diff", removed: "", added: clip(args.content, 2000) } : null;
    item = { kind: "edit", verb: "Edited", target: path, detail };
  } else if (tool === "write_local_file" || tool === "create_workspace_document") {
    item = { kind: "create", verb: "Created", target: path, detail: args.content != null ? { type: "diff", removed: "", added: clip(args.content, 2000) } : null };
  } else if (tool === "create_workspace_directory") {
    item = { kind: "create", verb: "Created folder", target: path };
  } else if (tool === "rename_local_file") {
    item = { kind: "move", verb: "Moved", target: `${asText(args.path)} → ${asText(args.new_path)}` };
  } else if (tool === "delete_local_file") {
    item = { kind: "delete", verb: "Deleted", target: path, note: out.rollback_available ? "A backup was kept" : "" };
  } else if (tool === "run_command") {
    const code = out.exitCode;
    const status = out.timedOut ? "timed out" : code == null ? "" : code === 0 ? "exit 0" : `exit ${code}`;
    item = { kind: "run", verb: "Ran", target: asText(args.command || out.command), mono: true, status, bad: code != null && code !== 0,
      detail: { type: "terminal", command: asText(args.command || out.command), text: clip([out.stdout, out.stderr].filter(Boolean).join("\n").trim() || "(no output)") } };
  } else if (tool === "prepare_python_tests") {
    item = { kind: "run", verb: "Prepared tests", target: path };
  } else if (tool === "run_python_tests") {
    const run = Number(out.testsRun) || 0, bad = (Number(out.failures) || 0) + (Number(out.errors) || 0);
    const status = out.passed === true ? `${plural(run, "test")} passed` : out.completed ? `${bad} of ${plural(run, "test")} failed` : "";
    item = { kind: "run", verb: "Ran tests", target: path, status, bad: out.passed === false,
      detail: { type: "terminal", command: `python -m unittest ${path}`, text: clip([out.stdout, out.stderr].filter(Boolean).join("\n").trim() || "(no output)") } };
  } else if (tool === "inspect_image" || tool === "search_images") {
    item = { kind: "image", verb: tool === "search_images" ? "Looked through images for" : "Analysed image", target: tool === "search_images" ? `“${asText(args.query)}”` : path,
      detail: out.answer || out.description ? { type: "text", text: clip(out.answer || out.description, 2000) } : null };
  } else if (/web|search_online|fetch_url/.test(tool)) {
    item = { kind: "web", verb: "Searched the web for", target: `“${asText(args.query || args.url)}”` };
  } else if (tool === "calculate") {
    item = { kind: "calc", verb: "Calculated", target: asText(args.expression), mono: true, status: out.result != null ? `= ${out.result}` : "" };
  } else if (tool === "get_system_status") {
    item = { kind: "other", verb: "Checked system status", target: "", detail: out.status ? { type: "text", text: asText(out.status) } : null };
  } else if (tool === "query_approved_database") {
    item = { kind: "read", verb: "Queried database", target: asText(args.path) };
  } else {
    item = { kind: "other", verb: tool.replace(/_/g, " ").replace(/^./, c => c.toUpperCase()) || "Step", target: path };
  }
  if (failed) { item.bad = true; item.status = item.status && /fail|exit [1-9]/.test(item.status) ? item.status : "failed"; if (error) item.detail = { type: "text", text: clip(error, 1200), error: true }; }
  return { note: "", status: "", bad: false, mono: false, detail: null, ...item, tool, outcome: traceOutcome(trace) };
}

export function summarizeTraces(traces = []) {
  const items = traces.map(describeTrace);
  const done = kind => items.filter(i => i.kind === kind && !i.bad);
  const files = kind => new Set(done(kind).map(i => i.target)).size;
  const parts = [];
  const edited = files("edit") - done("edit").filter(i => i.tool === "prepare_code_patch" && !done("edit").some(j => j !== i && j.target === i.target && j.tool !== "prepare_code_patch")).length;
  if (edited > 0) parts.push(`edited ${plural(edited, "file")}`);
  const folders = done("create").filter(i => i.verb === "Created folder").length, newFiles = done("create").length - folders;
  if (newFiles) parts.push(`created ${plural(newFiles, "file")}`);
  if (folders) parts.push(`created ${plural(folders, "folder")}`);
  if (done("move").length) parts.push(`moved ${plural(done("move").length, "file")}`);
  if (done("delete").length) parts.push(`deleted ${plural(done("delete").length, "file")}`);
  const runs = items.filter(i => i.kind === "run" && i.tool !== "prepare_python_tests").length;
  if (runs) parts.push(`ran ${plural(runs, "command")}`);
  const reads = files("read");
  if (reads) parts.push(`read ${plural(reads, "file")}`);
  if (done("image").length) parts.push(`analysed ${plural(done("image").length, "image")}`);
  // Real app 13zf: a folder listing alone read "Worked through 1 step", which says nothing.
  if (!parts.length && done("explore").length) parts.push("viewed the folder");
  const failedCount = items.filter(i => i.outcome === "error").length;
  const head = `Worked through ${plural(items.length, "step")}`;
  const text = parts.length ? `${head} · ${parts.join(" · ")}` : head;
  return { items, text: text.charAt(0).toUpperCase() + text.slice(1), failed: failedCount };
}

// Real app 13zh: the Agent desk footer said "explicit permissions" while Full access was on.
export const permissionFooter = autonomy => autonomy === "full_access" ? "Local tools · full access" : "Local tools · asks before risky steps";

// Real app 13zj: the Agent desk's "Task activity" listed runtime lines like "Running delete_local_file" and
// "Recent agent tasks" showed "COMPLETED • 2 steps". Plain words instead.
const TOOL_LABELS = {
  list_workspace_files: "list the folder", inspect_workspace: "look through the folder", search_workspace: "search files",
  read_local_file: "read a file", inspect_source_code: "read code", read_docx: "read a document", extract_pdf_text: "read a PDF",
  inspect_csv: "read a spreadsheet", read_attachment: "read an attachment", prepare_code_patch: "prepare an edit",
  apply_code_patch: "edit a file", edit_local_file: "edit a file", patch_local_file: "edit a file", write_local_file: "create a file",
  create_workspace_document: "create a document", create_workspace_directory: "create a folder", rename_local_file: "move a file",
  delete_local_file: "delete a file", run_command: "run a command", prepare_python_tests: "prepare tests", run_python_tests: "run tests",
  inspect_image: "analyse an image", search_images: "search images", research_web: "search the web", search_knowledge: "search your knowledge",
  search_conversation_history: "search past chats", calculate: "calculate", get_system_status: "check the system",
};
export const toolLabel = tool => TOOL_LABELS[tool] || String(tool || "").replace(/_/g, " ");
export function plainActivity(summary) {
  const text = String(summary || "");
  const m = text.match(/^(Validating|Running|Received)\s+([a-z][a-z0-9_]*)$/);
  if (m) {
    const label = toolLabel(m[2]);
    return m[1] === "Validating" ? `Getting ready to ${label}` : m[1] === "Running" ? `Working: ${label}` : `Finished: ${label}`;
  }
  return text.replace(/\b[a-z]+(?:_[a-z0-9]+)+\b/g, word => TOOL_LABELS[word] ? `“${toolLabel(word)}”` : word);
}
const STATE_WORDS = {COMPLETED: "Completed", ANSWERED: "Answered", PARTIAL: "Partly done", FAILED: "Failed", CANCELED: "Canceled", CANCELLED: "Canceled", INTERRUPTED: "Interrupted", BUDGET_EXHAUSTED: "Stopped at the step limit"};
export function taskLine(task) {
  const steps = Number(task?.step) || 0;
  const when = Number(task?.updated) > 0 ? new Date(Number(task.updated) * (Number(task.updated) < 1e12 ? 1000 : 1)).toLocaleTimeString([], {hour: "numeric", minute: "2-digit"}) : "";
  return [STATE_WORDS[task?.state] || "In progress", steps ? `${steps} ${steps === 1 ? "step" : "steps"}` : "", when].filter(Boolean).join(" · ");
}
