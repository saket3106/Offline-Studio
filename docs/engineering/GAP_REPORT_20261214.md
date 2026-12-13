# Offline Studio — Gap Report (Phase 1, 2026-12-14)

Scope: the 12-pillar brief ("outperform Ollama, LM Studio and Open WebUI"). Each score (0-10) rests on code read at the
paths given and on numbers measured on the owner's PC (i7 HX, 16 cores / 24 threads, 15.7 GB RAM, RTX 4060 Laptop 8 GB).
**M** = measured, **C** = read from code, **P** = pending measurement (needs Offline Studio closed).
Benchmarks: `python benchmarks/run_benchmarks.py [idle] [db] [engine] [zombie]` (results in `benchmarks/results/`).

## Architecture in one paragraph
PySide6 window (`app.py`, 762 KB) hosts a React page (`frontend-source/src`, `main.jsx` 8,035 lines) in Qt WebEngine;
page and Python talk over QWebChannel (`contracts/bridge.py` -> `contracts.generated.js`). Chat runs in a loopback,
API-keyed `llama-server.exe` child (`integrated_runtime._LocalLlamaServer`, SSE streaming in `complete()` at
`integrated_runtime.py:2104`); Whisper and FLUX run as their own children (`HELPER_SERVER_NAMES`, `integrated_runtime.py:1050`).
Chats live in SQLite WAL (`app.py:800`), knowledge in SQLite FTS5 + ONNX MiniLM vectors (`knowledge_engine.py`).
There is no wrapper server between the app and llama.cpp: the app is the HTTP client of the engine.

## Scores

| # | Pillar | Score | Evidence | Main gaps |
|---|---|---|---|---|
| 1 | Zero-tax runtime and IPC | 8 (was 6) | C: direct SSE client, Stop checked per chunk and the socket closed (`integrated_runtime.py:2323`, `app.py:5841`). M (logs): model already loaded 12 ms median; first visible word median 2.0 s on real chats (routing + prompt read included) | M (2026-12-14, same request raw vs app): first word +50/-60 ms (noise), speed 0-0.7 %; Stop mid-answer 69 ms, engine idle 70-95 ms, model kept (fixed: Stop used to kill the engine, next message reloaded 2.5-10 s). Left: Stop while a long prompt is read ~1 s (engine-bound) |
| 2 | Hardware exploitation | 6 | C: Flash Attention on with fallback (`app.py:2294`), CUDA -> Vulkan -> CPU (`model_library.chosen_chat_engine`), prompt prefix cache (`--cache-ram`, prompt-head prefill, Live Voice fixed system prompt), DirectIO loads (2026-12-13). M: q8_0 KV saves only ~200 MB on Qwen3.5 (hybrid attention), no speed gain: not adopted | No speculative decoding (engine supports `--spec-type` n-gram, no draft model needed); threads `-t 4` with no P-core placement; KV quantization not offered for full-attention models or long contexts when VRAM is short |
| 3 | VRAM/RAM lifecycle | 8 (was 7) | C: engine-native pre-flight fit (`--fit on --fit-target`, `integrated_runtime.py:1774`), idle unload timer (`integrated_runtime.py:3709`), one residency policy (`imaging/residency.py`). M: load-time free RAM 1-2 GB -> 6 GB with DirectIO; idle GUI 173 MB working set + WebEngine 223 MB | Correction: llama-server and Whisper were already in a kill-on-close job object (`tie_child_to_app`, `integrated_runtime.py:1055`); M: the server does not outlive a killed host. FLUX and the voice process were not: fixed 2026-12-14. No KV-cache persistence across unloads. GUI above the 150 MB target |
| 4 | Context integrity | 5 | C: older turns condensed, not dropped (`conversation_memory.py`); `prompt_fit` recorded per turn (`app.py:3180`); Continue on length-stopped answers (`main.jsx:3770`) | No live context gauge; no visible notice when turns are condensed or an attachment is cut |
| 5 | Real-time multimodal | 6 | C: full-duplex Live Voice with barge-in and browser echo cancellation (`bargeIn.js:182`), per-stage latency metrics (`app.py:_voice_stage_metric`), residency arbitration. M (DECISIONS 2026-12-01/12): first spoken reply 5.75 s cold, warm prompt re-read 0.65 s | No end-to-end turn-latency benchmark; images are encoded at send time, not while typing |
| 6 | Small-model amplifiers | 6 | C: `response_schema` on completions (`integrated_runtime.py:2104`), JSON grammar for agent plans (`agent_runtime.py:725`), self-correction loop (`app.py:3215`), hybrid knowledge search FTS5 + embeddings with citations (`knowledge_engine.py:165,43`), approvals before PC/file actions | No local reranker; schema-constrained tool calls are not used for every tool; agent file edits have no diff preview / one-click rollback |
| 7 | Storage and crash resilience | 7 (was 6) | M (10,000 chats / 100,000 messages, synthetic): chat list 6 ms, store open ~5 ms on the launch path (the 453 ms was one-time title migrations on new data), Ctrl+K 0.4-114 ms (a miss scans every message, `app.py:10233`); owner's real 3,545 messages: 5 ms. A trigram index: 3.5x database size, slower on common words: rejected. C: answer drafts saved every 5 s for crash recovery (`app.py:929`), resumable downloads with Range + SHA-256 (`model_library.py:553`) | Ctrl+K passes 50 ms only past ~35x the owner's history; no import/link of existing Ollama or LM Studio GGUF files (LM Studio only as a server backend, `integrated_runtime.py:2495`) |
| 8 | Thermal and battery | 5 (was 4) | M (20 s idle, app untouched): **0.42% of the machine's CPU** (page 0.33%, GUI 0.08%); llama-server idle 0.008%. C: page polls model residency every 2-6 s while visible (`main.jsx:7164`), 60 s health poll (`main.jsx:6657`) | M (test profile, 30 s idle): page silent (no animations, no bridge calls, 9 ms script), main process 0.1 %, page process 0.17 % of the machine. Fixed 2026-12-14: 1 ms precise heartbeat -> coarse, nvidia-smi only while an engine runs, Whisper re-warm timer only when pending. Left: Chromium's own idle cost, no AC/battery awareness |
| 9 | Native-feeling UX | 6 | C: `content-visibility: auto` on messages (`product.css:33`), scroll lock while streaming (`keepAtBottom`, `main.jsx:5980`), versions ‹ n / m › (`main.jsx:3388`), global hotkey Ctrl+Alt+Space (`app.py:10720`) | No true list virtualization for very long chats; no split-screen code/artifact preview; `main.jsx` monolith slows every change |
| 10 | Onboarding and Pro mode | 7 | C: first-run welcome recommends models for the hardware; Settings ▸ This PC one-click tuning with Undo; advanced settings behind disclosures (`controls.jsx:172`); installer bundles everything (no Python/Docker/Git) | No Pro view for samplers, KV type, RoPE or the raw prompt |
| 11 | Drop-in local server | 0 | C: none (phone access removed 2026-12-13, owner: nothing listens on the network) | OpenAI `/v1/*` and Ollama `/api/*` endpoints absent. **Owner decision needed**: loopback-only and off by default would keep the 12-13 promise |
| 12 | Offline privacy | 9 | C: no CDN fonts or icons (grep of `src/` and `index.html`), every outbound call recorded (`netwatch/ledger.py`) and shown in Settings, web only when asked, update check off by default | No automated airplane-mode test of every feature |

## What I would not do as briefed
- **q8_0/q4_0 KV for everyone**: measured on the shipped Qwen3.5 9B, ~200 MB saved, no speed gain, small quality cost. Worth it only for full-attention models at long context when the fit runs out of VRAM: make it automatic there.
- **Promise <600 ms voice turns** on an 8 GB laptop with a 9B model: the measured floor is prompt read + first token + first audio. Set the target from the benchmark, then cut it.
- **Symlink other apps' model folders**: read their GGUF files in place instead (no links in their folders, nothing of theirs changed).

## Phase 2 order (highest speed/stability impact first)
Done 2026-12-14: 1 (FLUX and voice tied; the rest already were), 2 (measured: no change needed), 3 (timers), 4 (Stop keeps the model; overhead negligible). See DECISIONS 2026-12-14.
1. **Crash-safe helper servers**: put llama/whisper/sd children in a kill-on-close job object (after the `zombie` benchmark confirms the orphan).
2. **Storage**: Ctrl+K on FTS5 (target <50 ms at 10k chats, measured 114 ms now); store open under 100 ms.
3. **Idle discipline**: no polling while minimized or idle (event-driven residency), target <0.1% CPU; AC/battery-aware background work.
4. **Engine overhead and Stop** (`engine` benchmark first): fix whatever exceeds 2% / 100 ms.
5. **N-gram speculative decoding**: measure `--spec-type` on real answer shapes; enable only if faster.
6. **Context gauge** and a visible notice when history is condensed.
7. Owner decisions: loopback OpenAI/Ollama-compatible server; reading Ollama/LM Studio models in place; code/artifact canvas; Pro view.
