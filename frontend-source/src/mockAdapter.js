// Imported only by Vite DEV with ?mock. Never contacts native tools or the network.
import { RICH_ANSWER, DIAGRAM_GALLERY, BLOCKS_GALLERY } from "./fixtures/richAnswer.js";
import { markdownToPlainText } from "./uiLogic.js";
const signal = () => {
  const listeners = new Set();
  return {
    connect: (f) => listeners.add(f),
    disconnect: (f) => listeners.delete(f),
    emit: (v) => listeners.forEach((f) => f(v)),
  };
};
const encode = (value) => JSON.stringify(value);
export function createMockAdapter({
  stress = new URLSearchParams(location.search).has("stress"),
  // QA screenshot harness: ?mock&empty shows first-run empty states (one unsent chat, no images).
  empty = new URLSearchParams(location.search).has("empty"),
} = {}) {
  const event = signal(),
    historyChanged = signal(),
    statusChanged = signal();
  const illustration =
    "data:image/svg+xml," +
    encodeURIComponent(
      '<svg xmlns="http://www.w3.org/2000/svg" width="640" height="360"><rect width="640" height="360" fill="#26262b"/><circle cx="320" cy="180" r="85" fill="#a3a3ab"/><text x="30" y="330" fill="white" font-size="20">Synthetic preview · UI fixture</text></svg>',
    );
  const trashed = new Map();
  const archived = new Set();
  let speechCacheBytes = 31457280;
  const account = { enabled: false, autoLowRisk: true, email: "", name: "", smtpHost: "", smtpPort: 587, smtpUser: "", passwordStored: false, outbox: [] };
  const chats = Array.from({ length: empty ? 1 : stress ? 5000 : 48 }, (_, i) => ({
    id: "fixture-" + i,
    title: i % 7 ? "Local research " + i : "New chat",
    updated: Date.now() / 1000 - i * 18000,
    pinned: i === 2,
  }));
  const images = Array.from({ length: empty ? 0 : stress ? 5000 : 103 }, (_, i) => ({
    id: "image-" + i,
    path: illustration + "#" + i,
    thumbnail: illustration,
    displayName: "Synthetic landscape " + i,
    model: "UI fixture",
    finalDimensions: "640 × 360",
    created: Date.now() / 1000 - i,
    fileSize: 2048,
    fileExists: true,
  }));
  const status = {
    modelName: "Qwen3-4B-Q4_K_M",
    modelPath: "fixture://model.gguf",
    modelExists: true,
    runtimePresent: true,
    freeRamBytes: 6 * 1024 ** 3,
    freeGpuBytes: 5 * 1024 ** 3,
    totalRamBytes: 16 * 1024 ** 3,
    loaded: false,
    backend: "UI fixture — no inference",
    effectiveContext: 16384,  // the real status always reports the chat window (live context meter)
    context: 16384,
    // A5: ?mock&resident shows the per-model memory rows in the status popover.
    residentModels: /[?&]resident\b/.test(globalThis.location?.search || "") ? [
      { id: "chat", kind: "chat", name: "Qwen3.5-9B-Q4_K_M", ramBytes: 1.4 * 1024 ** 3, vramBytes: 5.9 * 1024 ** 3, vramEstimated: true, unloadable: true },
      { id: "speech", kind: "speech", name: "Whisper (CUDA)", ramBytes: 0.3 * 1024 ** 3, vramBytes: null, vramEstimated: false, unloadable: true },
    ] : [],
  };
  let voice = { active: false, state: "idle" };
  let studioTask = null, studioRevision = 0;
  const downloads = [];
  let downloadTimer = null;
  let current = chats[0].id,
    sequence = 0,
    timer,
    live = null,
    viewing = null;
  const drafts = new Map(),
    messages = new Map(),
    forks = new Map(),
    settings = { theme: "dark", chat_backend: "bundled", voice_vad_sensitivity: "medium", voice_end_silence: "balanced", model_warm_start: "on" };
  const prefs = {
    theme: "dark",
    ui_density: "comfortable",
    ui_chat_font_size: 15,
    ui_content_width: 860,
    ui_sidebar: "expanded",
    ui_motion: "system",
    ui_message_details: "minimal",
    ui_code_wrap: false,
    ui_welcome: "pending",
  };
  if (chats[2]) messages.set(chats[2].id, [
    { id: 11, role: "user", content: "Generate an image of a red fox sitting in snow at sunset, photorealistic" },
    { id: 12, role: "assistant", type: "image", images: [location.origin + "/src/fixtures/sample-image.jpg"], attachment: location.origin + "/src/fixtures/sample-image.jpg",
      dimensions: "1600 x 900", duration: 55, userPrompt: "Generate an image of a red fox sitting in snow at sunset, photorealistic",
      prompt: "A photorealistic red fox sitting in fresh snow at golden-hour sunset, soft rim light, shallow depth of field." },
  ]);
  messages.set(current, [
    {
      id: 1,
      role: "user",
      content: "Please interact with these documents a little.",
    },
    {
      id: 2,
      role: "assistant",
      content:
        "This is a **synthetic UI fixture**, not an inference result.\n\n| Check | State |\n|---|---|\n| Offline | Fixture only |\n\n```python\nprint(19 * 23)\n```",
      metrics: {
        model_identity: {
          outputSource: "ui_fixture",
          modelName: "Fixture model",
          headerMetadataSha256: "abcdef0123456789".repeat(4),
        },
        tokens_per_second: 23,
        reasoning_effort: "high",
        first_visible_token_ms: 6200,
        document_coverage: [{ source: "lease.pdf", complete: false, pages: [2, 5, 6], sections: 6, of: 31 }], document_check: { checked: 3, missing: [], pages: { "lease.pdf": [5] } },
        shaped: { profile: { id: "developer", name: "Developer", lines: ["Direct: say what you think and recommend one option.", "Expert level: precise terms, no basics."] }, situation: "troubleshooting", memories: [{ id: "m:1", h: "x" }, { id: "m:2", h: "y" }], project: null },
      },
      duration: 1.2,
    },
    { id: 3, role: "user", content: "gather all info about llm models" },
    {
      id: 4,
      role: "assistant",
      content:
        "**General Overview** Large language models have evolved into general-purpose foundation models K5379ff5a635b7b44.\n\n- **Grok:** a chatbot with a \"Think\" mode [K4760e53a0e72714d](https://en.wikipedia.org/wiki/Grok_(chatbot%29).\n- Unresolved id Kffffffffffffffff is dropped.",
      metrics: {
        intelligence: {
          id: "run-ok", state: "COMPLETED", mode: "hybrid",
          counts: { queries: 2, discovered: 8, fetched: 4, analyzed: 4, cited: 2 },
          sources: [
            { id: "K5379ff5a635b7b44", title: "Survey of LLMs (fixture)", url: "https://example.org/survey", domain: "example.org", fetchStatus: "FETCHED", excerpt: "Synthetic excerpt." },
            { id: "K4760e53a0e72714d", title: "Grok (chatbot) — fixture", url: "https://en.wikipedia.org/wiki/Grok_(chatbot%29", domain: "en.wikipedia.org", fetchStatus: "FETCHED", excerpt: "Synthetic excerpt." },
          ],
        },
        validation_status: "passed",
      },
      duration: 12,
    },
    // A6 fixture (?mock&error): the error card for a chat failure with a diagnostic ID.
    ...(new URLSearchParams(location.search).has("error") ? [
      { id: 7, role: "user", content: "Explain LLM and SLM in a short table." },
      { id: 8, role: "assistant", error: true, content: "Error: The local model exhausted its response budget. Diagnostic: tools-6dae6de77e60" },
    ] : []),
    // Block diagram fixture (?mock&blocks): block flows, an architecture, a Mermaid state chart and highlighted code.
    ...(new URLSearchParams(location.search).has("blocks") ? [
      { id: 9, role: "user", content: "Show the pipeline, the architecture and the reranking code." },
      { id: 10, role: "assistant", content: BLOCKS_GALLERY },
    ] : []),
    // Rendering fixture (?mock&render): KaTeX math, a long code block with line numbers, a table toolbar.
    ...(new URLSearchParams(location.search).has("render") ? [
      { id: 5, role: "user", content: "Show math, a long function and a table." },
      { id: 6, role: "assistant", content: "The area is $$A = \\pi r^2$$ and inline \\(e^{i\\pi} + 1 = 0\\) holds when $a_1 = 2$.\n\n```python\n" +
        Array.from({ length: 20 }, (_, i) => `value_${i} = ${i} * 2`).join("\n") + "\n```\n\n| Model | Size |\n|---|---|\n| Qwen3 | 4B |\n| GPT-OSS | 20B |" },
    ] : []),
  ]);
  const intelligence = {
    settings: {
      intelligence_mode: "offline",
      research_provider: "public",
      research_permission: "ask",
      research_max_pages: 4,
      research_max_queries: 2,
      research_timeout: 75,
      embedding_model_path: "fixture://minilm.onnx",
      embedding_vocab_path: "fixture://vocab.txt",
    },
    providerConfigured: true,
    providerHealth: "CONFIGURED_NOT_PROBED",
    semantic: "LOCAL_ONNX_CONFIGURED",
    embeddingAvailable: true,
    embeddingModel: { modelExists: true, vocabExists: true, path: "fixture://minilm.onnx" },
    referenceConditioning: { referenceEditing: "AVAILABLE_REQUIRES_NATIVE_ACCEPTANCE" },
  };
  const researchRuns = [
    {
      id: "run-ok",
      query: "Compare two product variants (synthetic fixture)",
      state: "COMPLETED",
      packet: {
        state: "COMPLETED",
        mode: "web",
        counts: { queries: 2, discovered: 8, fetched: 3, analyzed: 3, cited: 2 },
        sources: [
          { id: "S1", title: "Fixture source one", domain: "example.org", fetchStatus: "FETCHED", excerpt: "Synthetic excerpt for UI verification only." },
        ],
      },
    },
    ...[1, 2, 3].map((i) => ({
      id: "run-failed-" + i,
      query: "gather every information from internet and explain what are llm models",
      state: "FAILED",
      packet: { state: "FAILED", counts: {}, sources: [], errors: ["Synthetic failure fixture " + i] },
    })),
  ];
  // Adds ‹ n / m › info to user messages that have other versions.
  const decorate = (list) => list.map((m, i) => {
    const fork = forks.get(current + ":" + i);
    return fork && m.role === "user" ? { ...m, branch: { forkIndex: i, slot: fork.active, count: fork.tails.length } } : m;
  });
  const reply = (callback, value) =>
    queueMicrotask(() =>
      callback?.(typeof value === "string" ? value : encode(value)),
    );
  const bridge = {
    event,
    historyChanged,
    statusChanged,
    filesDropped: signal(),
    fileDragState: signal(),
    getSettings: (cb) => reply(cb, settings),
    // Settings autosave, confirmed the way the desktop does it (statusChanged "Settings saved locally"); kept in memory only.
    saveSettings: (raw) => { Object.assign(settings, JSON.parse(raw || "{}")); queueMicrotask(() => statusChanged.emit("Settings saved locally")); },
    // Like the backend (POLISH 1.3): a chat with no messages is flagged empty so Recents hides it.
    getChats: (cb) => reply(cb, chats.filter((c) => !trashed.has(c.id)).map((c) => ({ ...c, archived: archived.has(c.id), empty: c.title === "New chat" && !(messages.get(c.id) || []).length }))),
    archiveChats: (raw, on, cb) => { const ids = JSON.parse(raw || "[]"); let count = 0; for (const id of ids) { if (on ? !archived.has(id) && archived.add(id) : archived.delete(id)) count++; } reply(cb, { ok: true, count }); historyChanged.emit(); },
    getStorageUsage: (cb) => { const places = [["conversations", "Conversations", 76546048], ["images", "Images", 3865470566], ["thumbnails", "Image previews", 6186598], ["attachments", "Attachments", 0], ["speech", "Voice cache", speechCacheBytes], ["editCache", "Edit cache", 23068672], ["logs", "Logs", 90177536], ["backups", "Backups", 142606336], ["models", "Models", 21474836480]].map(([key, label, bytes]) => ({ key, label, bytes, files: bytes ? 12 : 0, exists: key !== "attachments" })); reply(cb, { ok: true, places, total: places.filter((p) => p.key !== "models").reduce((a, p) => a + p.bytes, 0), free: 182536110080, capacity: 511101108224 }); },
    openDataFolder: (key, cb) => reply(cb, { ok: true }),
    clearSpeechCache: (cb) => { const freed = speechCacheBytes; speechCacheBytes = 0; reply(cb, { ok: true, freed }); },
    emptyTrash: (cb) => { const ids = [...trashed.keys()]; for (const id of ids) { const i = chats.findIndex((c) => c.id === id); if (i >= 0) chats.splice(i, 1); trashed.delete(id); archived.delete(id); } reply(cb, { ok: true, count: ids.length }); historyChanged.emit(); },
    // Recently deleted, like the real store: delete moves a chat to the trash, manageChats(ids, true) restores it.
    deleteChat: (cid, cb) => { const ok = chats.some((c) => c.id === cid) && !trashed.has(cid); if (ok) trashed.set(cid, Date.now() / 1000); reply(cb, { ok }); historyChanged.emit(); },
    manageChats: (raw, restore, cb) => { const ids = JSON.parse(raw || "[]"); let count = 0; for (const id of ids) { if (restore ? trashed.delete(id) : (!trashed.has(id) && trashed.set(id, Date.now() / 1000))) count++; } reply(cb, { ok: true, count }); historyChanged.emit(); },
    // Email account fixture: same shape as AssistantHost.settings(); nothing is ever sent from the mock.
    assistantSettings: (cb) => reply(cb, account),
    // Assistant run fixture: nothing touches the PC. "steam" shows clarifying choices, "shut down" waits for Allow.
    assistantCommand: (text, cb) => {
      const runs = (window.__mockRuns ||= {});
      const id = "run-" + Date.now(), lower = String(text).toLowerCase();
      const tool = /shut ?down/.test(lower) ? "shutdown_pc" : /steam/.test(lower) ? "open_app" : /play/.test(lower) ? "play_music" : "open_app";
      const run = { id, request: text, source: "assistant", status: "running", startedAt: Date.now() / 1000, reply: "", route: "rules",
        steps: [{ tool, args: tool === "play_music" ? { query: text.replace(/^play\s+/i, ""), source: "youtube" } : tool === "open_app" ? { name: text.replace(/^open\s+/i, "") } : {}, risk: tool === "shutdown_pc" ? "confirm" : "low", status: tool === "shutdown_pc" ? "awaiting" : "running", message: "" }] };
      if (tool === "shutdown_pc") run.status = "awaiting";
      runs[id] = run;
      reply(cb, { ok: true, run });
      if (tool !== "shutdown_pc") setTimeout(() => {
        const done = tool === "open_app" && /steam/.test(lower)
          ? { ...run, status: "done", reply: "Which app did you mean?", choices: ["Open Steam", "Open Steam VR"], steps: [{ ...run.steps[0], status: "error", message: "Which app did you mean: Steam or Steam VR? Say its full name." }] }
          : { ...run, status: "done", reply: tool === "play_music" ? `Playing ${run.steps[0].args.query} on YouTube.` : `Opened ${run.steps[0].args.name}.`, steps: [{ ...run.steps[0], status: "done", message: "Done." }] };
        runs[id] = done; event.emit(encode({ type: "assistantRun", run: done }));
      }, 700);
    },
    assistantDecide: (runId, index, allow, cb) => {
      const run = (window.__mockRuns || {})[runId]; if (!run) return reply(cb, { ok: false });
      const done = { ...run, status: "done", reply: allow ? "Shutting down in 60 seconds. Say cancel shutdown to stop it." : "Skipped.", steps: run.steps.map((s, i) => i === index ? { ...s, status: allow ? "done" : "skipped", message: allow ? "Shutdown scheduled." : "Skipped." } : s) };
      window.__mockRuns[runId] = done; reply(cb, { ok: true }); event.emit(encode({ type: "assistantRun", run: done }));
    },
    assistantStop: (runId, cb) => reply(cb, { ok: true }),
    assistantQuick: (tool, raw, cb) => reply(cb, { ok: true, message: "Done." }),
    saveAssistantSettings: (raw, cb) => { const d = JSON.parse(raw || "{}"); if (d.disconnect) Object.assign(account, { email: "", smtpHost: "", smtpUser: "", passwordStored: false }); else for (const k of ["enabled", "email", "name", "smtpHost", "smtpPort", "smtpUser", "autoLowRisk", "speakReplies"]) if (k in d) account[k] = d[k]; reply(cb, { ok: true, settings: account }); },
    getTrashedChats: (cb) => reply(cb, chats.filter((c) => trashed.has(c.id)).map((c) => ({ id: c.id, title: c.title, deleted: trashed.get(c.id) }))),
    getLibraryVersions: (id, cb) => { const base = images.find((i) => i.id === id) || images[0]; reply(cb, { ok: true, images: base ? [base, { ...base, id: base.id + "-edit", parentId: base.id, displayName: base.displayName + " (edited)", operation: "edit" }] : [] }); },
    getBookmarks: (cb) => reply(cb, [{ messageId: 2, chatId: chats[0]?.id ?? 1, title: chats[0]?.title || "Mock chat", content: "A bookmarked mock answer." }]),
    currentChat: (cb) => reply(cb, current),
    getModelStatus: (cb) => reply(cb, status),
    unloadModel: (kind, cb) => { status.residentModels = (status.residentModels || []).filter((r) => r.id !== kind); reply(cb, { ok: true, status }); },
    getModelLibraryVersion: (cb) => reply(cb, "1"),
    getModels: (cb) => reply(cb, []),
    getMessageFeedback: (cb) => reply(cb, { ok: true, feedback: { ...(window.__mockFeedback ||= {}) } }),
    setMessageFeedbackReason: (id, reason, cb) => { (window.__mockFeedback ||= {})[id] = "down"; (window.__mockFeedbackReason ||= {})[id] = reason; reply(cb, { ok: true, value: "down" }); },
    setMessageFeedback: (id, value, cb) => { const all = (window.__mockFeedback ||= {}); if (value) all[id] = value; else delete all[id]; reply(cb, { ok: true, value }); },
    memoryAction: (raw, cb) => {
      const a = JSON.parse(raw || "{}"), off = (window.__mockHidden ||= {});
      if (a.op === "hide") off[a.id] = true;
      if (a.op === "show") delete off[a.id];
      reply(cb, { ok: true, suggestions: [], items: (a.items || []).map((m, i) => ({ id: m.id, text: i ? "" : "I use Windows 11 on my laptop", forgotten: !!i, hidden: !!off[m.id] })) });
    },
    answerStyles: (raw, cb) => {
      const a = JSON.parse(raw || "{}"), s = (window.__mockStyles ||= { default: "standard", own: "", list: [["standard", "Standard"], ["developer", "Developer"], ["teacher", "Teacher"]].map(([id, name]) => ({ id, name, memory: true, builtin: true, spec: { length: "default", warmth: "default", extra: "" } })) });
      let id = a.id || "";
      if (a.op === "default") s.default = id;
      if (a.op === "choose") s.own = id;
      if (a.op === "save") { if (!String(a.name || "").trim()) return reply(cb, { ok: false, error: "Give the style a name." }); id ||= "own-" + s.list.length; s.list = [...s.list.filter((x) => x.id !== id), { id, name: a.name, memory: a.memory !== false, builtin: false, spec: a.spec }]; }
      if (a.op === "delete") s.list = s.list.filter((x) => x.id !== id);
      reply(cb, { ok: true, id, own: s.own, default: s.default, current: s.own || s.default, styles: s.list, extraLimit: 200, fields: [{ id: "length", label: "Length", choices: ["default", "short", "long"] }, { id: "warmth", label: "Tone", choices: ["default", "friendly", "neutral"] }] });
    },
    getChatEffort: (cid, cb) => { const own = (window.__mockEffort ||= {})[cid || ""] || ""; reply(cb, { ok: true, level: own || "auto", own, default: "auto" }); },
    setChatEffort: (cid, level, cb) => { (window.__mockEffort ||= {})[cid || ""] = level === "auto" ? "" : level; reply(cb, { ok: true, level }); },
    getChatModel: (id, cb) => reply(cb, window.__mockChatModel || ""),
    // Regenerate menu fixture: two selectable local models; retries are recorded for UI checks.
    listLocalModels: (cb) => reply(cb, { ok: true, models: [{ id: "m-qwen", name: "Qwen3-4B-Q4_K_M", path: "fixture://qwen", quantizationLabel: "Q4_K_M", selectable: true, fileState: "present" }, { id: "m-oss", name: "gpt-oss-20b-MXFP4", path: "fixture://oss", quantizationLabel: "MXFP4", selectable: true, fileState: "present" }] }),
    setChatModel: (cid, model, cb) => { window.__mockChatModel = model; reply(cb, { ok: true, chatId: cid, model }); },
    retryLastMessage: () => { (window.__mockRetries ||= []).push("retry"); },
    retryLastMessageLighter: (cb) => { (window.__mockRetries ||= []).push("lighter"); reply(cb, { ok: true, model: "Qwen3-4B-Q4_K_M.gguf" }); },
    retryLastMessageStyled: (style, cb) => { (window.__mockRetries ||= []).push(style); reply(cb, { ok: true }); },
    listSystemFonts: (cb) => reply(cb, { ok: true, fonts: ["Arial", "Calibri", "Cambria", "Cascadia Code", "Consolas", "Georgia", "Segoe UI", "Times New Roman", "Verdana"] }),
    reportDiagnostics: (raw, cb) => { (window.__mockDiagnostics ||= []).push(JSON.parse(raw)); reply(cb, { ok: true, enabled: window.__mockDiagOn !== false }); },
    // PDF editor pane (shaped like pdf_editor.py answers): a two-page form kept in memory, one snapshot per version.
    pdfEditor: (raw, cb) => {
      const req = JSON.parse(raw || "{}");
      const op = req.op;
      const send = (payload) => setTimeout(() => event.emit(encode({ type: "pdfEditor", req: req.req, ...payload })), 60);
      if (op === "pickImage") return reply(cb, { ok: true, path: "C:\\Mock\\signature.png" });
      if (op === "pickPdfs") return reply(cb, { ok: true, paths: ["C:\\Mock\\annex.pdf"] });
      const m = window.__mockPdf || (window.__mockPdf = { at: 0, versions: [{ label: "Original", time: Date.now() / 1000, pages: [
        { rotation: 0, images: [], spans: [
          { text: "APPLICATION FORM", rect: [72, 64, 262, 84], size: 16, bold: true, color: "#000000", kind: "text" },
          { text: "Full Name: Rahul Sharma", rect: [72, 118, 230, 133], size: 11, bold: false, color: "#000000", kind: "text" },
          { text: "Date of Birth: 12/03/1994", rect: [72, 153, 236, 168], size: 11, bold: false, color: "#000000", kind: "text" }] },
        { rotation: 0, images: [], spans: [{ text: "Page two", rect: [72, 64, 140, 80], size: 12, bold: false, color: "#000000", kind: "text" }] }] }] });
      const pages = () => m.versions[m.at].pages;
      const size = (p) => (p.rotation % 180 ? [792, 612] : [612, 792]);
      const state = () => ({ id: "0123456789ab", name: "Application form.pdf", source: "C:\\Mock\\Application form.pdf", at: m.at,
        versions: m.versions.map((v, n) => ({ n, label: v.label, time: v.time })),
        pages: pages().map((p, i) => ({ n: i + 1, width: size(p)[0], height: size(p)[1], rotation: p.rotation, scanned: false })),
        file: "C:\\Mock\\v" + m.at + ".pdf" });
      const picture = (p) => {
        const [w, h] = size(p);
        const esc = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;");
        const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}"><rect width="100%" height="100%" fill="#fff"/>` +
          p.spans.map((s) => `<text x="${s.rect[0]}" y="${s.rect[3] - 3}" font-family="Helvetica,Arial" font-size="${s.size}" font-weight="${s.bold ? 700 : 400}" fill="${s.color}">${esc(s.text)}</text>`).join("") +
          p.images.map((r) => `<rect x="${r[0]}" y="${r[1]}" width="${r[2] - r[0]}" height="${r[3] - r[1]}" fill="#1e3a8a" opacity="0.6"/>`).join("") + "</svg>";
        return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
      };
      const commit = (label, change) => {
        const next = JSON.parse(JSON.stringify(pages()));
        change(next);
        m.versions = m.versions.slice(0, m.at + 1).concat([{ label, time: Date.now() / 1000, pages: next }]);
        m.at = m.versions.length - 1;
      };
      try {
        if (op === "open" || op === "state") send({ ok: true, value: state() });
        else if (op === "page") {
          const p = pages()[(req.page || 1) - 1];
          if (!p) throw new Error("That page is not in this PDF.");
          send({ ok: true, value: { n: req.page || 1, image: picture(p), width: size(p)[0], height: size(p)[1], rotation: p.rotation, spans: p.spans } });
        } else if (op === "apply") {
          const e = req.edit || {}; const n = (e.page || 1) - 1;
          if (e.type === "edit_text") commit(`Changed “${e.old}” to “${e.new}”`, (ps) => { const s = ps[n].spans.find((x) => x.text === e.old); if (!s) throw new Error("That text could not be found at the place you clicked any more."); s.text = e.new; });
          else if (e.type === "delete_text") commit(`Removed “${e.old}”`, (ps) => { ps[n].spans = ps[n].spans.filter((x) => x.text !== e.old); });
          else if (e.type === "add_text") commit(`Added “${e.text}”`, (ps) => { ps[n].spans.push({ text: e.text, rect: [e.x, e.y - 11, e.x + e.text.length * 6, e.y + 3], size: 11, bold: false, color: "#000000", kind: "text" }); });
          else if (e.type === "place_image") commit("Placed the picture where you drew it on page " + (n + 1), (ps) => { ps[n].images.push(e.rect || [400, 680, 560, 740]); });
          else if (e.type === "rotate") commit("Rotated page " + (n + 1), (ps) => { ps[n].rotation = (ps[n].rotation + (e.degrees || 90)) % 360; });
          else if (e.type === "delete_pages") { if (pages().length < 2) throw new Error("A PDF needs at least one page. Keep one or more pages."); commit("Deleted page " + (n + 1), (ps) => { ps.splice(n, 1); }); }
          else if (e.type === "move_page") commit(`Moved page ${n + 1} to position ${e.to}`, (ps) => { const [p] = ps.splice(n, 1); ps.splice(e.to - 1, 0, p); });
          else if (e.type === "merge") commit("Added annex.pdf", (ps) => { ps.push({ rotation: 0, images: [], spans: [{ text: "Annex", rect: [72, 64, 120, 80], size: 12, bold: false, color: "#000000", kind: "text" }] }); });
          else throw new Error("Unknown edit.");
          send({ ok: true, value: state() });
        } else if (op === "undo") { if (!m.at) throw new Error("Nothing to undo: this is the original."); m.at -= 1; send({ ok: true, value: state() }); }
        else if (op === "redo") { if (m.at >= m.versions.length - 1) throw new Error("Nothing to redo."); m.at += 1; send({ ok: true, value: state() }); }
        else if (op === "restore") { m.at = req.version || 0; send({ ok: true, value: state() }); }
        else if (op === "save" || op === "extract") send({ ok: true, value: { path: "C:\\Mock\\Application form_" + (op === "save" ? "edited" : "pages") + ".pdf" } });
        else return reply(cb, { ok: false, error: "Unknown request." });
      } catch (e) { send({ ok: false, error: e.message }); }
      reply(cb, { ok: true, started: req.req });
    },
    // Settings ▸ This PC (demo data shaped like system_optimizer.py answers).
    optimizerRequest: (raw, cb) => {
      const req = JSON.parse(raw || "{}"); const op = req.op || "status";
      const o = window.__mockOptimizer || (window.__mockOptimizer = {
        optimizedAt: null, changes: [], hardware: [], canUndo: false, auto: false, checkedAt: "2026-12-13 14:02", measured: {}, dismissed: [],
        checks: [
          { id: "models", label: "Models", state: "ok", detail: "4 models present and readable." },
          { id: "engines", label: "Engines", state: "ok", detail: "Chat, speech and image engines are in place." },
          { id: "driver", label: "Graphics driver", state: "warn", detail: "NVIDIA driver 537.58 is older than 551.61, which the bundled engines need. They run on the processor until it is updated.", link: "https://www.nvidia.com/en-us/drivers/", linkLabel: "Get the NVIDIA driver" },
          { id: "disk", label: "Free disk space", state: "ok", detail: "112 GB free." },
          { id: "database", label: "Chat database", state: "ok", detail: "Integrity check passed." },
          { id: "runtimes", label: "Bundled runtimes", state: "ok", detail: "Visual C++ and CUDA libraries are in place." },
          { id: "housekeeping", label: "Logs and previews", state: "warn", detail: "3 image previews are damaged.", repair: { id: "thumbnails", label: "Rebuild previews" } },
        ],
        cards: [
          { id: "library:a1b2", severity: "warn", title: "This made the app slower: opening Images", detail: "Images paused the window for up to 1.0 s. Rebuilding the previews removes damaged ones and makes them again in the background.", fix: { id: "thumbnails", label: "Rebuild previews" } },
          { id: "low_ram:a1b2", severity: "warn", title: "This made the app slower: memory ran low", detail: "Free memory fell to 671 MB 27 times during your last session. Low RAM mode unloads models sooner so Windows has room.", fix: { id: "settings", label: "Use Low RAM mode", settings: { model_lifecycle_mode: "low_ram" } } },
          { id: "freeze:a1b2:view:library", severity: "info", title: "The window froze on Images", detail: "2 times, the longest 0.8 s. No setting changes this. Copy the diagnostic report and share it, so it can be fixed.", open: "Backup & Diagnostics", openLabel: "Open diagnostics" },
        ],
      });
      const status = () => ({ ...o, cards: o.cards.filter(c => !o.dismissed.includes(c.id)), running: false });
      const send = (payload) => event.emit(encode({ type: "optimizer", op, ...payload }));
      if (op === "status") return reply(cb, { ok: true, status: status() });
      if (op === "dismiss") { o.dismissed.push(req.target); return reply(cb, { ok: true, status: status() }); }
      if (op === "cancel") return reply(cb, { ok: true });
      reply(cb, { ok: true, started: op });
      if (op === "optimize") {
        const steps = [["Reading graphics card, processor and memory", 0.05], ["Timing the processor", 0.2], ["Timing the disk your models load from", 0.6], ["Choosing settings", 0.9]];
        steps.forEach(([message, fraction], i) => setTimeout(() => send({ state: "progress", message, fraction }), 300 * (i + 1)));
        setTimeout(() => {
          Object.assign(o, { optimizedAt: "2026-12-13 14:05", canUndo: true, measured: { seconds: 6.8 },
            hardware: ["NVIDIA GeForce RTX 4060 Laptop GPU · 8 GB · driver 566.36", "Intel(R) Core(TM) i7-14650HX · 16 cores, 24 threads", "15.7 GB memory, 6.1 GB free now", "Disk: models load at 1,840 MB/s, 112.8 GB free"],
            changes: [
              { key: "hardware_profile", label: "Assistant resources", before: "Balanced", after: "Performance", why: "16 cores and 16 GB of memory" },
              { key: "voice_threads", label: "Speech processor threads", before: "4", after: "12", why: "the measured sweet spot of this processor (24 threads)" },
              { key: "flux_threads", label: "Image processor threads", before: "4", after: "16", why: "the measured sweet spot of this processor (24 threads)" },
            ] });
          send({ state: "done", value: { changes: o.changes, hardware: o.hardware, seconds: 6.8, changed: 3 }, status: status() });
        }, 1600);
        return;
      }
      setTimeout(() => {
        if (op === "repair") { o.cards = o.cards.filter(c => c.id !== req.target); o.checks = o.checks.map(c => c.id === req.target || (req.target.startsWith("library") && c.id === "housekeeping") ? { ...c, state: "ok", detail: "Logs use 18 MB; image previews are fine.", repair: undefined } : c); }
        if (op === "undo") Object.assign(o, { changes: [], canUndo: false });
        if (op === "check") o.checkedAt = "2026-12-13 14:06";
        send({ state: "done", value: {}, status: status() });
      }, 500);
    },
    getDiagnostics: (cb) => reply(cb, { ok: true, diagnostics: window.__mockDiagOn === false ? { enabled: false } : { enabled: true, session_id: "a1b2c3d4", duration_s: 754, errors: 2, warnings: 5, unique_issues: 4, slow_ops: 3, ui_blocks: 1, ui_freezes: 1, frontend_long_tasks: 2, resource_spikes: 0, peak_ram_mb: 612, peak_helpers_mb: 7140, gpu: { used_mb: 6120, total_mb: 8188 }, screen: "settings/Diagnostics", tasks: [] } }),
    setDiagnosticsEnabled: (on, cb) => { window.__mockDiagOn = on; bridge.getDiagnostics(cb); },
    exportDiagnostics: (cb) => { window.__mockDiagExports = (window.__mockDiagExports || 0) + 1; reply(cb, { ok: true, path: "C:/fixture/UserData/diagnostics/latest_run/summary.md", folder: "C:/fixture/UserData/diagnostics/latest_run", characters: 4200 }); },
    openDiagnosticsFolder: (cb) => reply(cb, { ok: true, folder: "C:/fixture/UserData/diagnostics/latest_run" }),
    getDesktopPreferences: (cb) => reply(cb, { ok: true, preferences: (window.__mockDesktop ||= { summon_shortcut: true, summon_label: "Ctrl+Alt+Space", summon_active: true, summon_error: "", start_at_login: false, start_at_login_available: true }) }),
    saveDesktopPreferences: (raw, cb) => {
      const d = (window.__mockDesktop ||= { summon_shortcut: true, summon_label: "Ctrl+Alt+Space", summon_active: true, summon_error: "", start_at_login: false, start_at_login_available: true });
      const v = JSON.parse(raw);
      if ("summon_shortcut" in v) { d.summon_shortcut = v.summon_shortcut; d.summon_active = v.summon_shortcut; }
      if ("start_at_login" in v) d.start_at_login = v.start_at_login;
      reply(cb, { ok: true, preferences: { ...d } });
    },
    getAppearancePreferences: (cb) =>
      reply(cb, { ok: true, preferences: prefs }),
    saveAppearancePreferences: (raw, cb) => {
      Object.assign(prefs, JSON.parse(raw));
      reply(cb, { ok: true, preferences: prefs });
      event.emit(encode({ type: "appearancePreferences", preferences: prefs }));
    },
    resetAppearancePreferences: (cb) => {
      Object.assign(prefs, { ui_accent: "neutral", ui_density: "comfortable", ui_chat_font_size: 15, ui_content_width: 860, ui_motion: "system", ui_message_details: "minimal", ui_code_wrap: false, ui_reasoning_summary: "collapsed", ui_user_name: "", ui_font: "", ui_chat_font: "", ui_code_font_size: 13 });
      reply(cb, { ok: true, preferences: prefs });
      event.emit(encode({ type: "appearancePreferences", preferences: prefs }));
    },
    getLibraryImages: (cb) => reply(cb, images),
    getLibraryView: (view, cb) =>
      reply(cb, {
        ok: true,
        images: view === "hidden" ? [] : images,
        recovery: { operations: [], pendingCount: 0 },
      }),
    refreshLibrary: () => {},
    pickAttachment: (kind, cb) => reply(cb, [{ path: location.origin + "/src/fixtures/sample-image.jpg", name: "sample-image.jpg", kind: "image" }]),
    getPromptDraft: (id, cb) =>
      reply(cb, drafts.get(id) || { text: "", attachments: [] }),
    savePromptDraft: (id, raw, cb) => {
      drafts.set(id, JSON.parse(raw));
      reply(cb, { ok: true });
    },
    // Ctrl+K "In your messages": same shape as the desktop searchMessages slot.
    searchMessages: (query, cb) => {
      const needle = String(query || "").trim().toLowerCase(), hits = [];
      if (needle.length >= 2) for (const [chatId, list] of messages) for (const m of list) {
        const text = markdownToPlainText(m.content).replace(/\s+/g, " "), at = text.toLowerCase().indexOf(needle);
        if (at < 0 || hits.length >= 12) continue;
        const start = Math.max(0, at - 60), end = Math.min(text.length, at + needle.length + 100);
        hits.push({ chatId, title: chats.find((c) => c.id === chatId)?.title || "New chat", messageId: m.sourceMessageId ?? m.id, role: m.role,
          snippet: (start ? "…" : "") + text.slice(start, end) + (end < text.length ? "…" : ""), created: Date.now() / 1000 });
      }
      reply(cb, hits);
    },
    loadChat: (id, cb) => {
      if (live) {
        viewing = id === live.owner ? null : id;
        const list = decorate(messages.get(id) || []);
        reply(cb, id === live.owner ? [...list, { ...live.message }] : list);
        return;
      }
      current = id;
      reply(cb, decorate(messages.get(id) || []));
    },
    newChat: (cb) => {
      current = "draft-" + ++sequence;
      chats.unshift({
        id: current,
        title: "New chat",
        updated: Date.now() / 1000,
      });
      reply(cb, current);
      historyChanged.emit();
    },
    sendMessage: (text) => {
      clearInterval(timer);
      // Same order as the real app: busy first, then the answer (text stream, or an image job with step progress).
      event.emit(encode({ type: "busy", chatId: current, value: true, status: "Thinking…" }));
      if (/^(?:create|generate|draw|make|paint|render|design)\b.*\b(?:image|picture|photo|illustration|drawing|logo|poster|wallpaper|art)\b/i.test(String(text))) {
        const total = 8;
        let step = 0;
        const base = { id: 100, role: "assistant", content: "", taskType: "image", activeKind: "image", status: "Generating image", userPrompt: String(text), targetDimensions: "1024 x 1024" };
        event.emit(encode({ type: "chat", id: 100, message: { ...base, imageProgress: { state: "PREPARING" } } }));
        timer = setInterval(() => {
          step += 1;
          if (step <= total) {
            event.emit(encode({ type: "messageUpdate", id: 100, message: { ...base, imageProgress: { state: "SAMPLING", completedSteps: step, totalSteps: total, percent: Math.round((step / total) * 100) } } }));
            return;
          }
          clearInterval(timer);
          const image = location.origin + "/src/fixtures/sample-image.jpg";
          event.emit(encode({ type: "messageUpdate", id: 100, message: { id: 100, role: "assistant", type: "image", content: "", images: [image], attachment: image, dimensions: "1024 x 1024", userPrompt: String(text), duration: 9 } }));
          event.emit(encode({ type: "busy", value: false, status: "Ready" }));
        }, 1200);
        return;
      }
      // "mock:rich" streams the sample answer that exercises every block the answer renderer draws.
      // "mock:search" first plays the live research steps the real engine emits (intelligenceProgress), then that answer.
      const searching = /^mock:search\b/.test(text);
      const words = /^mock:(?:rich|search)\b/.test(text) ? RICH_ANSWER.split(" ") : /^mock:diagrams\b/.test(text) ? DIAGRAM_GALLERY.split(" ") : /^mock:blocks\b/.test(text) ? BLOCKS_GALLERY.split(" ") : (
        "This response is streamed by the development mock adapter. No model or tool is running. " +
        text +
        " "
      )
        .repeat(50)
        .split(" ");
      let i = 0;
      const owner = current;
      if (searching) {
        event.emit(encode({ type: "busy", chatId: owner, value: true, status: "Preparing research and local knowledge…" }));
        const steps = [
          ["LOCAL_RETRIEVAL", "", { analyzed: 0 }],
          ["SEARCHING", "AV1 hardware decoding support 2026", { analyzed: 0 }],
          ["READING", "https://www.example.org/av1-support", { analyzed: 0 }],
          ["READING", "https://docs.example.com/codecs/av1", { analyzed: 1 }],
          ["READING", "https://news.example.net/gpu-av1-encode", { analyzed: 2 }],
          ["ANALYZED", "", { analyzed: 3 }],
          ["READY_FOR_SYNTHESIS", "", { analyzed: 3 }],
        ];
        let step = 0;
        timer = setInterval(() => {
          const [stage, detail, counts] = steps[step++];
          event.emit(encode({ type: "intelligenceProgress", runId: "mock-run", chatId: owner, stage, detail, counts, elapsedMs: step * 700 }));
          if (step >= steps.length) { clearInterval(timer); timer = setTimeout(startReply, 700); }
        }, 700);
        return;
      }
      startReply();
      function startReply() {
      const replyId = ++sequence + 5000;
      live = { owner, message: { id: replyId, role: "assistant", content: "", streaming: true } };
      event.emit(encode({ type: "chat", chatId: owner, id: replyId, message: { ...live.message } }));
      // ?slowreply streams slowly so navigation while answering can be tried by hand.
      const pace = /[?&]slowreply\b/.test(location.search) ? 400 : 30;
      timer = setInterval(() => {
        const chunk = words.slice(i, i + 5).join(" ") + " ";
        live.message.content += chunk;
        event.emit(encode({ type: "append", chatId: owner, id: replyId, text: chunk }));
        i += 5;
        if (i >= words.length) {
          clearInterval(timer);
          messages.set(owner, [...(messages.get(owner) || []), { ...live.message, streaming: false }]);
          live = null;
          if (viewing) { current = viewing; viewing = null; }
          event.emit(encode({ type: "busy", chatId: owner, value: false, status: "Ready" }));
        }
      }, pace);
      }
    },
    // Long paste fixture: answers after a short delay so the chip shows its progress state.
    attachPastedText: (text, cb) => setTimeout(() => reply(cb, { ok: true, file: { path: "C:/mock/pasted-text-" + Date.now() + ".txt", name: "pasted-text.txt", kind: "Pasted text", size: new Blob([String(text)]).size, lines: String(text).split("\n").length, chars: String(text).length } }), 600),
    // Agent approval fixture (?approval): an inline card asks to write one file.
    approveAgent: (task, rid, digest, allow, cb) => { reply(cb, { ok: true }); event.emit(encode({ type: "agentStatus", chatId: current, taskId: task, state: allow ? "EXECUTING_TOOL" : "PROCESSING_RESULT", traces: [] })); },
    approveAgentAlways: (task, rid, digest, cb) => { reply(cb, { ok: true }); event.emit(encode({ type: "agentStatus", chatId: current, taskId: task, state: "EXECUTING_TOOL", traces: [] })); },
    // Branching fixture: one level of versions per edited message (the real store also keeps nested ones).
    branchFromMessage: (sourceId, text, cb) => {
      const list = messages.get(current) || [];
      const at = list.findIndex((m) => String(m.sourceMessageId ?? m.id) === String(sourceId));
      if (at < 0 || list[at].role !== "user" || !String(text || "").trim()) return reply(cb, { ok: false, error: "That message cannot be edited." });
      const key = current + ":" + at, fork = forks.get(key) || { active: 0, tails: [null] };
      fork.tails[fork.active] = list.slice(at);
      fork.active = fork.tails.length;
      fork.tails.push(null);
      forks.set(key, fork);
      const next = [...list.slice(0, at), { id: ++sequence + 1000, role: "user", content: String(text).trim() }, { id: ++sequence + 1000, role: "assistant", content: "Mock answer to the edited message." }];
      messages.set(current, next);
      reply(cb, { ok: true, forkIndex: at, count: fork.tails.length, messages: decorate(list.slice(0, at)) });
    },
    switchBranch: (forkIndex, slot, cb) => {
      const list = messages.get(current) || [], fork = forks.get(current + ":" + forkIndex);
      if (!fork || slot < 0 || slot >= fork.tails.length) return reply(cb, { ok: false, error: "That version does not exist." });
      fork.tails[fork.active] = list.slice(forkIndex);
      const next = [...list.slice(0, forkIndex), ...(fork.tails[slot] || [])];
      fork.tails[slot] = null;
      fork.active = slot;
      messages.set(current, next);
      reply(cb, { ok: true, messages: decorate(next) });
    },
    stop: () => {
      clearInterval(timer);
      const owner = live?.owner || current;
      if (live) { messages.set(owner, [...(messages.get(owner) || []), { ...live.message, streaming: false }]); live = null; }
      if (viewing) { current = viewing; viewing = null; }
      event.emit(encode({ type: "busy", chatId: owner, value: false, status: "Stopped" }));
    },
    getIntelligenceState: (cb) => reply(cb, { ok: true, value: intelligence }),
    setIntelligenceSettings: (raw, cb) => {
      Object.assign(intelligence.settings, JSON.parse(raw));
      reply(cb, { ok: true, value: intelligence });
    },
    // Live Voice fixture: drive the composer voice bar through its states.
    // ?voice=thinking|speaking|transcribing|error picks the starting state.
    setAssistantVoiceMode: (next, cb) => bridge.setLiveVoiceMode(next, cb),
    startWakeVoice: (cb) => bridge.setLiveVoiceMode(true, (raw) => { voice = { ...voice, wake: true }; reply(cb, { ...JSON.parse(raw), session: voice }); }),
    setLiveScreen: (next, cb) => { reply(cb, { ok: true, enabled: !!next }); event.emit(encode({ type: "liveScreen", enabled: !!next })); },
    setWakeWord: (next, cb) => { settings.wake_word = next ? "on" : "off"; reply(cb, { ok: true, enabled: !!next, wakeEngine: "main", wakeModel: "" }); event.emit(encode({ type: "wakeWord", enabled: !!next })); },
    // ?wake=1 answers every burst as "Hey Studio"; otherwise nothing wakes.
    checkWakeWord: (id, data, rate, cb) => { reply(cb, { ok: true }); const wake = new URLSearchParams(location.search).get("wake") === "1"; setTimeout(() => event.emit(encode({ type: "wakeResult", id, wake, command: "", ready: true, engine: "main", ms: 120 })), 120); },
    setLiveVoiceMode: (next, cb) => {
      const state = new URLSearchParams(location.search).get("voice") || "listening";
      voice = next ? { active: true, sessionId: "mock-voice", generation: 1, revision: 1, state, captureReady: true, prepared: true, muted: false } : { active: false, state: "idle", sessionId: "mock-voice", generation: 1, revision: 99 };
      reply(cb, { ok: true, active: next, session: voice });
      // ?task=running (or paused, awaiting) shows a call whose PC task is at work.
      const working = new URLSearchParams(location.search).get("task");
      if (working) {
        studioTask = next ? { id: "mock-task", voice: true, state: working, doing: "Opening Spotify", step: 2, steps: 3 } : null;
        setTimeout(() => event.emit(encode({ type: "studioLive", task: studioTask, revision: ++studioRevision })), 50);
      }
    },
    researchAnswerNow: (cb) => cb?.(encode({ ok: true, value: { hurried: true } })),
    liveTaskControl: (action, cb) => {
      studioTask = action === "cancel" ? null : studioTask && { ...studioTask, state: action === "pause" ? "paused" : "running" };
      reply(cb, { ok: true });
      event.emit(encode({ type: "studioLive", task: studioTask, revision: ++studioRevision }));
    },
    liveVoiceControl: (sid, action, cb) => {
      voice = { ...voice, revision: (voice.revision || 1) + 1 };
      if (action === "exit") voice = { ...voice, active: false, state: "idle" };
      else if (action === "mute") voice = { ...voice, muted: true, state: "paused" };
      else if (action === "unmute") voice = { ...voice, muted: false, state: "listening" };
      else if (action === "interrupt") voice = { ...voice, state: "listening" };
      reply(cb, { ok: true, session: voice });
    },
    cancelVoiceInput: () => {},
    routeMessage: (text, files, cb) => reply(cb, { ok: true, route: "chat", offer: /\bfolder\b/i.test(text) }),
    pickAgentWorkspace: (cb) => reply(cb, { ok: true, selectedWorkspace: "D:\\Photos\\2026", requiresAuthorization: true }),
    authorizeAgentWorkspace: (path, cb) => reply(cb, { ok: true, workspace: path }),
    getAgentStatus: (cb) =>
      reply(cb, {
        ok: true,
        available: new URLSearchParams(location.search).has("agent"),
        reason:
          "Mock preview never invokes tools. Use isolated native Qt checks for bridge verification.",
      }),
    // Downloads: a queue that really moves, so the bars, speed and buttons can be checked in the preview.
    downloadRequest: (raw, cb) => {
      const a = JSON.parse(raw || "{}");
      const job = downloads.find((j) => j.id === a.id);
      if (a.op === "add") {
        const key = a.repo ? a.repo + "/" + a.file : a.id;
        if (!downloads.some((j) => j.key === key)) downloads.push({ id: "d" + ++sequence, key, name: a.repo ? a.file.replace(".gguf", "") : a.id, kind: /klein|image/i.test(key) ? "image" : /whisper/.test(key) ? "voice" : "chat",
          source: "huggingface.co", state: "queued", done: 0, total: 2.7e9, speed: 0, eta: null, error: "", note: "", checked: 0, files: [] });
      } else if (a.op === "pause" && job) Object.assign(job, { state: "paused", speed: 0 });
      else if (a.op === "resume" && job) Object.assign(job, { state: "queued", error: "" });
      else if (a.op === "cancel" && job) downloads.splice(downloads.indexOf(job), 1);
      else if (a.op === "clear") for (let i = downloads.length; i--; ) if (downloads[i].state === "done") downloads.splice(i, 1);
      if (!downloadTimer) downloadTimer = setInterval(() => {
        const j = downloads.find((x) => x.state === "downloading" || x.state === "verifying") || downloads.find((x) => x.state === "queued");
        if (!j) { clearInterval(downloadTimer); downloadTimer = null; return; }
        if (j.state === "verifying") { j.checked += 25; if (j.checked > 100) Object.assign(j, { state: "done", note: "Ready. Now used for chat." }); }
        else { j.state = "downloading"; j.speed = 41.3e6; j.done = Math.min(j.total, j.done + 2.1e7); j.eta = Math.round((j.total - j.done) / j.speed); if (j.done >= j.total) Object.assign(j, { state: "verifying", speed: 0, checked: 0 }); }
        event.emit(encode({ type: "downloads", jobs: downloads, active: downloads.length }));
      }, 500);
      reply(cb, { ok: true, value: a.op === "delete" ? { deleted: [a.path], bytes: 2.7e9 } : { jobs: downloads, active: downloads.length } });
    },
    workspaceRequest: (action, raw, cb) => {
      const id = "job-" + ++sequence;
      reply(cb, { ok: true, requestId: id });
      setTimeout(() => {
        let value;
        if (action === "modelLibrary" && JSON.parse(raw || "{}").operation === "hardware") {
          const GB = 1024 ** 3;
          const row = (id, kind, name, gb, caps, fit, extra = {}) => ({ id, kind, name, file: id + ".gguf", bytes: gb * GB, sha256: "0".repeat(64),
            blurb: "UI fixture: " + name, source: "huggingface.co", installed: false, path: "", fits: fit?.level !== "too-large", fit, caps,
            moe: false, extrasMissing: kind === "chat" ? ["vision"] : [], downloadBytes: (gb + (kind === "chat" ? 0.9 : 0)) * GB,
            recommended: false, enoughDisk: true, ...extra });
          const gpu = { level: "gpu", label: "Runs fully on your graphics card", speed: "Fast" };
          value = {
            hardware: { cpu: { name: "Synthetic 8-core CPU", cores: 8 }, ram: { total: 16 * GB, available: 7 * GB }, disk: { free: 120 * GB },
              gpus: [{ name: "Synthetic GPU", vendor: "NVIDIA", vramBytes: 8 * GB, integrated: false }] },
            tier: { label: "Mid-range graphics card", engine: "NVIDIA graphics card (CUDA)", chat: "qwen3.5-9b", voiceChat: "qwen3.5-9b", imageModel: "flux2-klein-4b", voice: "whisper-large-v3-turbo", image: { ok: true, reason: "Your NVIDIA graphics card can make images." } },
            models: [
              row("qwen3.5-4b", "chat", "Qwen3.5 4B", 2.6, ["chat", "vision", "reasoning"], gpu),
              row("qwen3.5-9b", "chat", "Qwen3.5 9B", 5.3, ["chat", "vision", "reasoning", "coding"], gpu, { installed: true, path: "fixture://0", extrasMissing: [], downloadBytes: 0, recommended: true }),
              row("gemma-4-e4b", "chat", "Gemma 4 E4B", 4.6, ["chat", "vision", "hearing"], gpu, { installed: true, path: "fixture://1", downloadBytes: 0.9 * GB }),
              row("gpt-oss-20b", "chat", "gpt-oss 20B", 11.3, ["chat", "reasoning", "coding"], { level: "hybrid", label: "Splits between graphics card and memory", speed: "Good speed" }, { moe: true, extrasMissing: [], downloadBytes: 11.3 * GB }),
              row("qwen3.5-35b-a3b", "chat", "Qwen3.5 35B A3B", 20.5, ["chat", "vision", "reasoning", "coding"], { level: "too-large", label: "Too large for this PC", speed: "" }, { moe: true }),
              row("whisper-large-v3-turbo", "voice", "Whisper large-v3 turbo", 0.53, ["voice"], null, { file: "ggml-large-v3-turbo-q5_0.bin", installed: true, recommended: true }),
              row("whisper-large-v3", "voice", "Whisper large-v3", 1, ["voice"], null, { file: "ggml-large-v3-q5_0.bin" }),
              row("flux2-klein-4b", "image", "FLUX.2 klein 4B", 2.6, ["image"], { level: "gpu", label: "Runs fully on your graphics card", speed: "About 10 s a picture" }, { recommended: true, extrasMissing: ["text encoder", "picture decoder"], downloadBytes: 5.3 * GB }),
              row("z-image-turbo", "image", "Z-Image Turbo", 5.1, ["image"], gpu, { extrasMissing: ["text encoder", "picture decoder"], downloadBytes: 8 * GB }),
            ],
            files: [
              { path: "fixture://0", file: "a.gguf", name: "Openai_Gpt Oss 20b", kind: "chat", bytes: 12e9, uses: ["chat"], parts: 1, usable: true },
              { path: "fixture://v", file: "ggml-large-v3-turbo-q5_0.bin", name: "Whisper large-v3 turbo", kind: "voice", bytes: 574e6, uses: ["voice"], parts: 1, usable: true },
              { path: "fixture://i", file: "flux-2-klein-9b-Q4_K_M.gguf", name: "FLUX.2 klein 9B", kind: "image", bytes: 11.2e9, uses: [], parts: 3, usable: true },
            ],
          };
        } else if (action === "modelLibrary" && JSON.parse(raw || "{}").operation === "hubSearch") {
          const a = JSON.parse(raw), GB = 1024 ** 3;
          const hit = (repo, params, downloads, level, label, caps = ["chat"], extra = {}) => ({ repo, name: repo.split("/")[1].replace("-GGUF", ""), publisher: repo.split("/")[0], kind: a.kind, params, context: 262144,
            downloads, likes: 10, updated: "2026-12-01", approxBytes: params * 0.6, fit: { level, label, speed: level === "gpu" ? "Fast" : "Good speed" }, caps, license: "apache-2.0", usable: true, gated: false, reason: "", ...extra });
          const rows = a.kind === "image" ? [hit("unsloth/FLUX.2-klein-4B-GGUF", 4e9, 84000, "gpu", "Runs fully on your graphics card", ["image"])]
            : [hit("unsloth/Synthetic-9B-GGUF", 9e9, 1250000, "gpu", "Runs fully on your graphics card", ["chat", "vision"]), hit("ggml-org/Synthetic-Coder-30B-A3B-GGUF", 3e10, 98000, "hybrid", "Splits between graphics card and memory", ["chat", "coding"]), hit("bartowski/Synthetic-4B-GGUF", 4e9, 5400, "gpu", "Runs fully on your graphics card")];
          value = { results: rows.filter((r) => r.repo.toLowerCase().includes(String(a.query || "").toLowerCase())), hidden: 7, query: a.query, kind: a.kind };
        } else if (action === "modelLibrary" && JSON.parse(raw || "{}").operation === "hubFiles") {
          const repo = JSON.parse(raw).repo, GB = 1024 ** 3;
          const v = (quant, gb, level, label, recommended = false) => ({ file: `Synthetic-${quant}.gguf`, bytes: gb * GB, quant, fit: { level, label, speed: "" }, recommended, installed: false });
          value = { repo, name: repo.split("/")[1].replace("-GGUF", ""), usable: true, vision: true, extraBytes: 0.9 * GB, extraNames: ["vision part"],
            versions: [v("Q3_K_M", 4.4, "gpu", "Runs fully on your graphics card"), v("Q4_K_M", 5.3, "gpu", "Runs fully on your graphics card", true), v("Q6_K", 7.1, "hybrid", "Splits between graphics card and memory"), v("Q8_0", 9.2, "hybrid", "Splits between graphics card and memory")] };
        } else if (action === "modelLibrary")
          value = {
            models: Array.from({ length: stress ? 80 : 4 }, (_, i) => ({
              id: "model-" + i,
              name: i ? "Qwen3-4B-Q4_K_M" : "Openai_Gpt Oss 20b",
              path: "fixture://" + i,
              architecture: "qwen3",
              quantizationLabel: "Q4_K_M",
              fileBytes: 2500000000,
              contextMetadata: 4096,
              fileState: "present",
              selectable: false,
              selectionWarning: "UI fixture only",
            })),
            status,
          };
        else if (action === "projectsList" && empty) value = { projects: [] };
        else if (action === "projectsList")
          value = {
            projects: [
              {
                id: "project-1",
                name: "Synthetic research",
                updated: Date.now() / 1000,
                chatCount: 3,
              },
            ],
          };
        else if (action === "intelligence") {
          const op = JSON.parse(raw || "{}").operation;
          value =
            op === "list"
              ? { documents: [], chunks: 0, embeddedChunks: 0, databaseBytes: 0 }
              : op === "search" ? { sources: [] } : op === "runs"
                ? { runs: researchRuns }
                : op === "memories"
                  ? { memories: [] }
                  : {};
        } else if (action === "remindersList") value = { reminders: [] };
        // Read-only shapes the real workspace returns, so settings and Knowledge render their normal states.
        else if (action === "memoryStatus" || action === "memoryEnable" || action === "memoryExclude")
          value = { enabled: true, indexedMessages: empty ? 0 : 1240, pendingChats: 0, excludedChats: [], chats: chats.slice(0, 6).map((c) => ({ id: c.id, title: c.title, excluded: false })) };
        else if (action === "memorySearch") value = { total: 0, sources: [], coverageComplete: true };
        else if (action === "memoryEpisodes") value = [];
        else if (action === "documents") value = { documents: [], collections: [] };
        else if (action === "projectDetails") value = { id: JSON.parse(raw || "{}").id, name: "Synthetic research", instructions: "", chats: [],
          notes: [{ id: "n1", title: "Deposit agreed: 73,500", body: "Deposit agreed: 73,500", state: "VERIFIED" }, { id: "n2", title: "Ask about parking", body: "Ask about parking", state: "REQUESTED" }],
          files: [{ path: "C:/mock/lease.pdf", name: "lease.pdf", searchable: true, missing: false }, { path: "C:/mock/plan.png", name: "plan.png", searchable: false, missing: false }], documents: ["C:/mock/offer.docx"], outputs: ["C:/mock/summary.docx"], images: [],
          research: [{ id: "r1", query: "Average rent for two rooms", created: Date.now() / 1000, sources: [{ title: "Rent index", url: "https://example.org/rent" }] }],
          brief: "Project: Synthetic research\nInstructions: Answer about the flat only.\nOpen work:\n- Ask about parking\nNotes and decisions:\n- Deposit agreed: 73,500\nFiles: lease.pdf, plan.png" };
        else if (action === "projectDelete") value = { deleted: true, chatsKept: 2 };
        else if (action === "projectRestore") value = { restored: true };
        else if (action === "projectAttach") value = { attached: true, searchable: true };
        else if (action === "projectDetach") value = { detached: true };
        else if (action === "diagnostics") value = { ok: true, checks: [] };
        else if (action === "libraryCheck") value = { images: 24, issues: 2, missing_files: 2, missing_thumbnails: 0, broken_parent_links: 0, images_with_missing_chat: 0, orphan_files: 0, orphan_versions: 0, orphan_messages: 0 };
        else if (action === "libraryRepair") value = { movedToTrash: 2, thumbnailsCleared: 0, linksCut: 0, before: { images: 24, issues: 2, missing_files: 2 }, after: { images: 22, issues: 0 } };
        else if (action === "documentLibrary")
          value = { documents: [], collections: [] };
        else {
          event.emit(
            encode({
              type: "workspaceResult",
              requestId: id,
              action,
              ok: false,
              error: "Unavailable in the read-only UI fixture: " + action,
            }),
          );
          return;
        }
        event.emit(
          encode({ type: "workspaceResult", requestId: id, action, ok: true, value }),
        );
      }, 20);
    },
    cancelWorkspace: () => {},
    getJobs: (done) => reply(done, {ok: true, running: [], finished: []}),
    // Read aloud: state events only (same shape as the native snapshot); never produces audio.
    getSpeechStatus: (cb) => reply(cb, speech),
    speakResponse: (id, text, cb) => {
      clearInterval(speechTimer);
      setSpeech({ state: "loading", messageId: String(id), position: 0, length: String(text || "").length, pauseAvailable: false });
      reply(cb, { ok: true });
      setTimeout(() => {
        if (speech.state !== "loading") return;
        setSpeech({ state: "speaking", pauseAvailable: true });
        speechTimer = setInterval(() => {
          if (speech.state !== "speaking") return;
          const position = Math.min(speech.length, speech.position + Math.max(1, Math.round(speech.length / 40)));
          setSpeech(position >= speech.length ? { state: "idle", position } : { position });
          if (position >= speech.length) clearInterval(speechTimer);
        }, 250);
      }, 600);
    },
    controlSpeech: (action) => {
      if (action === "pause" && speech.state === "speaking") setSpeech({ state: "paused" });
      else if (action === "resume" && speech.state === "paused") setSpeech({ state: "speaking" });
      else if (action === "replay") setSpeech({ state: "speaking", position: 0 });
      else if (action === "stop") { clearInterval(speechTimer); setSpeech({ state: "idle", position: 0 }); }
    },
    speechSettings: (raw, cb) => { const next = JSON.parse(raw || "{}"); setSpeech(next); reply(cb, { ok: true, value: speech }); },
  };
  let speechTimer = null;
  let speech = { state: "idle", messageId: "", position: 0, length: 0, progressAvailable: true, pauseAvailable: true, provider: "kokoro", engine: "Kokoro-82M · local CPU", voice: "af_heart", speed: 1, voiceOptions: [{ id: "af_heart", label: "Heart (US English)" }, { id: "bm_george", label: "George (UK English)" }] };
  function setSpeech(patch) { speech = { ...speech, ...patch }; event.emit(encode({ type: "speechPlayback", playback: speech })); }
  if (new URLSearchParams(location.search).has("suggest")) setTimeout(() => event.emit(encode({ type: "suggestion", kind: "memory", id: "1", text: "I live in Pune" })), 1500);
  if (new URLSearchParams(location.search).has("approval")) setTimeout(() => event.emit(encode({ type: "agentStatus", chatId: current, taskId: "fixture-task", state: "AWAITING_APPROVAL",
    traces: [{ tool: "read_workspace_file", arguments: { path: "notes.md" }, ok: true }],
    approval: { requestId: "fixture", digest: "0".repeat(64), tool: "write_workspace_file", canAlwaysAllow: true, expiresInSeconds: 90,
      preview: { target: "notes.md", effects: "Replace one paragraph; the old file is kept as a backup.", diff: "- old line\n+ new line" } } })), 1500);
  return bridge;
}
