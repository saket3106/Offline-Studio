# Offline Studio — Existing Architecture Audit (Stage 0, 2026-11-29)

Execution paths were traced in code, not taken from names or docs. Every `file:line` below was read at commit 7fbe155.
Status key: **complete** (works end to end), **partial**, **broken**, **absent**. "Unverified" marks anything not traced
to the line.

## 1. Shape of the system

```
Offline Studio.exe (PyInstaller, PySide6)
 ├─ app.py (26,333 lines): App + DesktopWindow + DesktopBridge(QObject)  ← one process, Qt UI thread
 │   ├─ QWebEngine page  ←→ QWebChannel: 170 @Slot methods, JSON events via event.emit(json.dumps)  (app.py:21170, :15575)
 │   ├─ QThread workers: ChatWorker, VisionWorker, ModelHealthWorker, WhisperTranscriptionWorker, …  (app.py:17328, :19463, :20522)
 │   └─ SQLite (WAL) chats/messages/memories/…  (app.py:1377-1431)
 ├─ integrated_runtime.py (11,928 lines): EngineManager → bundled llama-server (HTTP, streaming)  (:8010 resource_lock)
 ├─ whisper-server.exe (warm CUDA)   ├─ Kokoro TTS   ├─ image pipeline (FLUX etc.)
 └─ frontend-source/src → built into ui/ (React 18 + Vite; main.jsx 7,843 lines, 24 CSS files)
```

## 2. Subsystems

| # | Subsystem | Entry point | Real path (short) | Status | Main weaknesses |
|---|---|---|---|---|---|
| 1 | **Startup** | `app.py:26266` | excepthook → QApplication → `stop_orphaned_helpers` (:26313) → `App()` (DB init at :1377) → `DesktopWindow.show()` | complete | No startup timing at all. **No single-instance guard**: no QLocalServer, QLockFile or mutex, so a second launch starts a second app on the same DB and ports. |
| 2 | **IPC** | `DesktopBridge` `app.py:21170` | JS calls slots on the bridge; backend pushes JSON strings through one `event` signal (`emit_frontend`) | complete | 170 slots in one class. Payloads are JSON strings, re-serialised per event. No request ids or timeouts on the JS side (unverified per slot). |
| 3 | **Streaming** | `ChatWorker` token/partial signals (`app.py:5288`) | llama-server SSE → per-token `token.emit` (single answer) or a **50 ms-throttled cumulative `partial`** (multi-part answers, `app.py:7300-7330`) → `on_chat_partial` (`app.py:17452`) → `messageUpdate` event → frontend rAF batching (`main.jsx` `flushStream`) | complete | Cumulative partials resend the whole answer every 50 ms (O(n²) bytes on long answers). No token-to-screen timestamp. Stop: `cancel_current` (`app.py:15607`) → HTTP close (`integrated_runtime.py:5471`, `:5699`); the link between them is unverified. |
| 4 | **Conversation store** | `app.py:1377` | SQLite WAL; tables chats, messages, chat_trash, memories, library_images, chat_effort, message_feedback, message_forks, message_branches (+ agent and knowledge tables in their modules) | complete | One index (`idx_messages_chat`, :1407). Migrations are `CREATE TABLE IF NOT EXISTS` with no schema version. **A chat loads its whole history at once** (`app.py:1600`, `ORDER BY id`). |
| 5 | **Settings** | `integrated_runtime.py:684` | JSON config written with mkstemp + fsync (atomic replace, read to :708) | complete | — |
| 6 | **Inference runtime** | `EngineManager` (`integrated_runtime.py`) | one llama-server; `ensure_chat` loads or swaps the model under `resource_lock` | complete | **One global RLock serialises every engine user**: chat, model loads, vision, agents, intelligence host (`:8010`, `:8511`, `:9361`, `:10784`, `:10832`, `:11212`, `:11588`; `app.py:4536`, `:20865`; `intelligence_host.py:44`; `agent_runtime.py:665`). A whole reply holds it, which caused the voice lock waits. Prompt cache is never reused (see the Performance Baseline). |
| 7 | **Model routing** | `EngineManager._voice_model_for` | typed chat: Qwen3.5-9B. Assistant and all Live Voice: Gemma 4 E4B (+ audio projector) | complete (new) | Switching surfaces swaps models (cost not yet measured in the app). |
| 8 | **Voice** | `startLiveVoiceInput` (`app.py:24079`) | Web Audio capture → `SpeechEndpoint` (energy VAD, `voiceCapture.js`) → PCM → `WhisperTranscriptionWorker` (warm CUDA whisper-server) → transcript + WAV staged → `send()` → same `answer()` as chat → Kokoro speaks sentence chunks (`_sync_voice_stream`, `app.py:17448`) | partial | Half-duplex in practice. VAD is energy-based (no Silero). Partials exist (`voicePartial`), but the turn only commits after silence. Barge-in exists ("talk to interrupt"), but interruption-to-silence is not measured. Fixes for the endless turn and the lock wait are committed (7ec3056) but not installed. |
| 9 | **Typed-chat context** | `App.answer` (`app.py:16669`) | system prompt (`intelligence.py:883`) + memory 220 tok (:16747) + project JSON 220 tok (:17030) + research (:17023) + history window = half the context (:17170) + dynamic output budget (:17206) | complete | Fixed 4,096 context. Project context is capped at 220 tokens. The system prefix varies per turn, so the KV cache is never reused. |
| 10 | **Voice context** | `_send_voice_turn` (`app.py:19026`) → `send()` → `answer()` | same path as typed chat, plus a voice prompt (:16990) and forced low effort (:16941). PC-command rules run first (`_voice_assistant`, :18846) | partial | **Diverges at `intelligence_host.py:164`: offline mode skips Knowledge and memory research for voice.** A web-permission modal can appear during voice (`intelligence_host.py:106`). |
| 11 | **Memory** | `remember …` regex (`app.py:15882`) → memories table (:1427) | explicit save only; retrieval by keyword overlap (`app.py:3952`); automatic extraction only when the router model proposes candidates (:16617) | partial | No embeddings; memories are global (not per project). |
| 12 | **RAG / documents** | `rag_engine.py:105`, `knowledge_engine.py:225` | per-document BM25 over 400-word chunks; workspace FTS5 plus optional ONNX vectors | partial | No embedding encoder ships by default, so "hybrid" is FTS-only. Knowledge search is not wired into default chat (unverified). |
| 13 | **Projects** | `conversation_memory.py:847` | chat-history search is filtered by project | partial | Memories and facts are global, which can leak across projects. |
| 14 | **Tool selection** | `router.py:607-715` (`_route_relevant_tools`), `AGENT_REQUEST` (:300) | about 15 regexes pick a tool subset; the model then calls from that filtered catalog | partial | **Keyword gating**: a request the regexes miss never sees the tool. |
| 15 | **Tool loop** | `app.py:8033-8118`, limits in `tool_workflow.py:68` | model → tool → result back to model; up to 4 rounds, 16 calls, 180 s | complete (chat) | Agent and Assistant paths use separate loops (unverified), so there are several orchestration layers. |
| 16 | **Permissions** | `PermissionBroker` (`tool_registry.py:1178`) | central check at execution time | complete (chat) | Modal prompts interrupt voice. |
| 17 | **MCP** | `agent_mcp.py` (per `docs/AGENT_MODE.md:40`) | stdio only; the host owns the catalog | unverified | — |
| 18 | **Desktop integration** | tray `app.py:24200`, `:25271`; drag-drop `app.py:25803` | tray icon for Live Screen and completion balloons (`showMessage`, :24266, :25283) | partial | **Absent:** global hotkey, quick-chat window, window-geometry restore, start at login, deep links or file associations, single instance. |
| 19 | **Build and release** | `tools/release_inplace.py` (PyInstaller :121) | `prepare` → `build` → `install`; `rollback --name` restores the saved exe and ui (:165) | complete | 6-minute build; Source must not change during a build. |
| 20 | **Tests** | `tests/run_suite.py:15` | 256 `test_*.py` files, each in a subprocess with a 240 s timeout; latest run 2,883 ran, 0 failed; frontend 101 node + 236 vitest | complete | Few latency or regression benchmarks (`image_speed_benchmark.py`, `test_resolution_and_warm_latency.py`). |

## 3. Top architectural risks (ranked)

1. **Global `resource_lock`** (`integrated_runtime.py:8010`): every model user queues behind every other. This is the root cause of the voice lock waits and of the 30 s+ tail stalls. A narrower lock is the foundation for the planned two loops.
2. **The prompt prefix was often not cached**: cache reused on only part of the turns (930 tokens when it works; 0 after a model load or when a chat switched between plain and coding/writing questions; corrected 2026-11-29, fixed d7cec52): about 0.4–1.9 s of first-token time is spent each turn re-reading an unchanged prefix.
3. **Keyword tool gating** (`router.py:607`): intelligence is capped by regex coverage, not by the model.
4. **Voice and typed context diverge** (`intelligence_host.py:164`): voice answers know less than typed ones.
5. **Global memory without embeddings** (`app.py:3952`): project leakage and weak recall.
6. **No single-instance guard** (`app.py:26315`): a double launch shares the DB, model ports and microphone.
7. **Whole-history chat load** plus no message-list virtualization (`main.jsx:7738`; sidebar and library lists are virtualized): long-chat cost grows linearly.
8. **Monoliths**: `app.py` at 26k lines and `main.jsx` at 7.8k lines; CSS is 24 files with about 1,911 `!important` declarations (727 rules in the built bundle). Every change is riskier and slower to make.
