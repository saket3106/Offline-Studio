# Offline Studio — Performance Baseline (Stage 0, 2026-11-29)

Every number here was measured; nothing is estimated. Where something was **not measured**, it says so and why.
Sources: the app's own per-turn trace (`UserData/logs/turn_trace.jsonl`, 991 turns over 21.7 days), the speech-to-text
stage profiles (`UserData/logs/stt-profiles/*.json`, last 200), and a read-only Chrome DevTools Protocol (CDP) probe of the running installed app
(release 20261128g, PID 49976, idle 42 min after load). Only numeric fields were read; no message text, titles or ids.
Hardware: RTX 4060 Laptop GPU (8 GiB). Scripts: `scratchpad/perf_baseline.py`, `scratchpad/uiperf.mjs`.

## 1. Chat turns (llama-server, Qwen3.5-9B Q4_K_M unless noted)

| Turn type (last 30 days) | n | First token p50 | p95 | p99 | Total p50 | p95 | Decode tok/s p50 |
|---|---|---|---|---|---|---|---|
| Typed answer | 776 | **1.66 s** | 4.86 s | 29.4 s | 5.98 s | 24.1 s | 37.6 |
| Voice answer | 138 | **1.27 s** | 3.14 s | 37.4 s | 2.30 s | 7.49 s | 37.6 |

- Prompt size: typed p50 1,382 tokens (p95 2,989); voice p50 1,273 tokens. Context limit is 4,096 (a fixed constraint).
- **Prefill dominates first token.** 2026-11-28 voice turns: prefill 427–1,881 ms against first token 497–1,941 ms.
  **Correction 2026-11-29:** `cacheReused` (llama-server `cache_n`) is not 0 on every turn; it is cache reused on only part of the turns (930 tokens when it works; 0 after a model load or when a chat switched between plain and coding/writing questions; corrected 2026-11-29, fixed d7cec52). The original line read: `cacheReused` is 0 on every logged turn, even though `cache_prompt: true` is sent
  (`integrated_runtime.py:5037`). Each turn re-processes the whole prompt. The likely cause (to verify in Stage 4) is
  a system prefix that changes per turn. Reusing a stable prefix is the cheapest first-token win available.
- **Tail stalls (p99 29–37 s)** are not inference. Four turns on 2026-11-26 had 37–39 s first-token times with only
  1.8–2.0 s prefill and 1.3–4.0 s decode: about 32 s was spent **before** the request reached the model. This is
  consistent with the global `resource_lock` wait or a model reload (`integrated_runtime.py:8010`); it is not instrumented today.
- Context pressure: several slow turns show `fitTransforms` of `system_shortened` ×8 and `older_turns_dropped`, with
  only 2 messages sent out of 6–12 built. At 4,096 tokens, long system prompts push conversation history out.

## 2. Live Voice speech-to-text (Whisper large-v3 q5_0, warm CUDA server)

| Stage (last 200 profiles) | n | p50 | p95 | p99 |
|---|---|---|---|---|
| Mic capture started (after button) | 199 | 18 ms | 109 ms | 226 ms |
| Turn length, mic open → released | 152 | 3.96 s | **17.8 s** | **71.6 s** |
| Whisper inference | 150 | 327 ms | 1,022 ms | 6,762 ms |
| **Resource wait (lock)** | 150 | 0 | **1,792 ms** | **5,995 ms** |
| Worker total | 150 | 431 ms | 4,296 ms | 7,650 ms |
| Hindi language retry (when it runs) | 8 | 234 ms | 1,192 ms | 1,356 ms |
| Post-speech total (only 3 samples logged) | 3 | 7,624 ms | — | — |

- The p95/p99 turn lengths (17.8 s, 71.6 s) are the "endless turn" bug. Steady background sound kept the endpoint
  "voiced", so the next turn hit *Waiting for the previous microphone turn*. **Fixed in 7ec3056, not yet installed.**
- Resource wait p95 1.8 s and p99 6.0 s are the lock wait behind a model load or reply. **The warm-Whisper skip is
  in 7ec3056, not yet installed.**
- **Gemma 4 E4B in the installed app: not measured yet.** No voice turn has run since release 20261128g. Offline
  benchmark (synthetic clips, earlier this week): first token 147 ms, Hindi CER 0 %, English WER 9.4 %.

## 3. Frontend (installed app, CDP, idle)

| Metric | Value |
|---|---|
| DOMContentLoaded / load | 471 ms / 472 ms |
| First paint / first contentful paint | 448 ms / **1,104 ms** |
| JS heap used / total | 12.9 MB / 24.9 MB |
| DOM nodes / JS event listeners | 1,170 / 466 |
| Idle frame time median / p95 (60 frames) | 16.7 / 16.7 ms (steady 60 fps) |
| Stylesheets in page / CSS rules / rules with `!important` | 2 bundles / **3,860** / **727** |

Earlier synthetic data (`docs/ui-performance.json`, headless Edge, 5,000 chats): sidebar scroll p95 frame 7.1 ms,
Library p95 18.6 ms.

## 4. Processes and memory (idle, voice not active)

| Process | Working set |
|---|---|
| Offline Studio.exe | 80 MB |
| QtWebEngineProcess ×3 | 146 + 17 + 15 MB |
| whisper-server.exe (warm) | 117 MB |
| llama-server.exe | 7 MB (resident; weights are on the GPU) |
| GPU memory in use (whole system) | 6,461 / 8,188 MiB, 5 % utilisation |

## 5. Not measured yet (and why)

| Metric | Why not yet | How (planned) |
|---|---|---|
| Cold / warm start to first usable window | Needs a restart of the app you are using; no startup timer exists | Add start markers (process start → window shown → UI ready → model ready); measure at the next approved restart |
| Token-to-screen delay | No timestamp on the UI side | Stamp `messageUpdate` events; diff against the rAF paint in `flushStream` |
| Stop / cancel responsiveness | Not instrumented | Time from Stop click to the last token painted and to the HTTP close |
| Voice interruption-to-silence, partial-transcript latency | Partials not instrumented; barge-in not timed | Add marks to the live-voice session (`live.mark`) and log them in the profile |
| Long-session memory growth | Needs a multi-hour run | CDP heap samples every 10 min during normal use |
| Simultaneous Gemma + Whisper + Kokoro VRAM | GPU-heavy; avoided while games may run | One measured run with the owner's OK |
| Scroll frame stability in a long real chat | Would scroll your private chat | Use the mock UI with a 2,000-message fixture |
