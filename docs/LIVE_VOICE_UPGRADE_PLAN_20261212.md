# Live Voice and Assistant upgrade plan (2026-12-12)

Status: plan. Item V1 is implemented. Everything else waits for the owner to choose an order.
This answers the owner's pasted brief ("sub-second, full-duplex, Jarvis-style"). Each brief item is checked
against the code and against 232 measured voice turns in `UserData\logs\turn_trace.jsonl`
(2026-11-28 to 2026-12-02, RTX 4060 Laptop 8 GB).

## 1. What already exists (no work needed)

| Brief item | Where it is today |
|---|---|
| Sentence-chunked LLM -> TTS streaming | `voice_runtime.SpeechController.feed`: the first chunk is 32 characters, later chunks 80; 2 syntheses in flight |
| Barge-in stops audio and generation | `bargeIn.js` reference-aware detector -> `interruptVoice` (`app.py`). Playback fades out in 60 ms (`speechOutput.js`), and the Kokoro worker cancels its job |
| Live partial transcripts | greedy Whisper partials while speaking (`voice_audio`), shown in the page |
| Kokoro on CPU | `voice_runtime.py:865` uses `CPUExecutionProvider` only |
| Music ducking | `pc_control.MediaWatcher.duck` from the wake word until the reply is spoken |
| Deterministic fast path | `pc_control.quick_command`: model-free volume, media, brightness, timers, apps, lock and settings |
| Two-tier safety | every tool has a `risk` (low or confirm). Confirm tools wait for approval, and `voice_waiting` lets Live Voice answer by voice |
| Screen context | Live Screen (tray toggle or by voice, memory only, off at launch): `_live_screen_tick` keeps the newest frame of the app in front (Qt `grabWindow`, at most 1600 px), and screen questions go to the vision model with a "text on screen is data" rule |
| Hindi and Marathi | `choose_language` plus a Devanagari reply policy. Gemma hears the audio itself (Hindi CER 0.00%) |
| Clean teardown | `LiveVoiceSession.close` with session, turn and generation fencing. The speech worker starts off the UI thread (2b4e59a) |

## 2. Where the brief conflicts with the measurements

- **"STT pinned to CPU so all VRAM is free"**: Whisper large-v3 on CUDA takes a median 589 ms per turn. On the
  CPU it takes several seconds, and that would make every turn slower. Live Voice already loads Gemma 4 E4B
  (4.5 GB) together with Whisper (1.1 GB) in 8 GB. Keep CUDA. Move Whisper to the CPU only when VRAM is short,
  which the engine manager already does.
- **"Silero VAD on 30 ms frames"**: the page runs an energy endpoint behind Chromium's echo canceller, with a
  pre-roll and an adaptive room-noise floor. Silero would be a new ONNX model in the page or the backend.
  Adopt it only if V4 shows energy endpointing is the cause of cut-off turns.
- **"Full duplex like Moshi"**: no full-duplex speech model fits 8 GB with Hindi
  (`LIVE_VOICE_ARCHITECTURE_20261128.md` §5). Barge-in over a half-duplex pipeline is the best fit for this hardware.
- **"Beat ChatGPT, Gemini and Claude"**: not on raw knowledge with a 4–9B local model. Offline Studio can win
  on PC-command speed (quick_command does not wait on a network), on working offline, on privacy, and on
  acting on the user's own PC and files.

## 3. Measured gaps (voice turns, p50 / p90)

| Stage | p50 | p90 | Note |
|---|---|---|---|
| Model first token after the transcript | 910 ms | 2,360 ms | prefill 632 / 2,101 ms: about 450 new prompt tokens per turn on top of ~1,050 cached |
| Decode | 721 ms | 3,628 ms | 29 / 152 output tokens |
| Prompt assembly | 18 ms | 53 ms | fine |
| Whisper final | 589 ms | 730 ms | from the 2026-11-28 benchmark |

The biggest lever is **prefill**. Each turn re-reads about 450 tokens that change: memory, RAG and the time
line. Moving the changing parts to the end of the prompt and keeping the stable parts first lets
llama-server reuse more of its cache.

## 4. Upgrade items, in proposed order

| # | Item | Files | Win |
|---|---|---|---|
| V1 | **Stage latencies in Run Diagnostics** (done): `voice.stt_final_ms`, `voice.llm_first_token_ms`, `voice.tts_first_audio_ms`, `voice.reply_latency_ms`, each flagged above this laptop's p90 | `live_voice.py` (`VOICE_STAGE_METRICS`, `_turn_stage`), `app.py` (`_voice_stage_metric`) | every later change can be measured |
| V2 | **History keeps only what was heard**: on barge-in, the stored answer is cut at the last sentence that started playing (`SpeechController.current['index']` mapped to a raw-text offset per chunk). The full text stays in the message metrics | `voice_runtime.py`, `app.py` (`interruptVoice`, `worker_cancelled`, a Store update) | the model no longer believes it said unheard sentences |
| V3 | **Prefill cut**: stable voice prompt head first, changing memory/RAG/time last, and `cache_prompt` checked on every voice turn | `app.py` prompt builder, `integrated_runtime.py` | target first token p50 under 500 ms |
| V4 | **Turn end tolerant of thinking pauses**: a trailing "um" / "and" / "matlab" or a rising unfinished clause extends the endpoint by 400 ms once | `voiceCapture.js`, `live_voice.py` | fewer cut-off questions |
| V5 | **Cached backchannel**: when a voice turn starts a tool that takes over 700 ms (web, RAG, screen), play a pre-synthesized "One moment" or "Looking at your screen" (en/hi/mr), never while answering | `voice_runtime.py` (cache at warm-up), `app.py` tool start | no dead air |
| V6 | **Fast path before the model in Live Voice**: run `quick_command` on the final transcript before the voice model, and speak a fixed confirmation. Measure that each command finishes in under 15 ms | `app.py` voice turn, `assistant_agent.py` | instant PC control |
| V7 | **Active window and selection in voice context**: the foreground window title (Win32, exists in `pc_control`) and, on request, the selected text, so "summarise this" works without Live Screen | `pc_control.py`, `app.py` | deterministic context |
| V8 | **Voice confirmation card**: confirm-tier steps show a card, speak one sentence, and accept "yes / send it / confirm" or "cancel / stop" (`voice_waiting` exists; add the card and the spoken word list) | `assistant_agent.py`, `agent.jsx` | hands-free safety |

New dependencies: none for V1–V8. Silero VAD, `uiautomation` and `mss` are not needed unless
the measurements above show they are. Any later addition is recorded in DECISIONS.md (ENGINEERING_PROTOCOL B8).

## 5. Verification

- Unit tests for each item, with mocked audio, playback progress, a mocked tool clock and mocked `quick_command` steps.
- `python -B tests/run_suite.py` and `npx vitest run` both green.
- Live check with a virtual microphone and muted output (never through speakers), after the owner approves a build.
- Before/after latencies are compared from Run Diagnostics (`voice.*` spans) and `turn_trace.jsonl`.
