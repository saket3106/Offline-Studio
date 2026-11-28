# Live Voice — audio-native architecture proposal (2026-11-28)

Status: **proposal, awaiting owner approval.** Nothing below is implemented yet except where marked "exists".
All numbers were measured on this laptop (RTX 4060 Laptop 8 GB, i7-14650HX, 15.7 GB RAM) with 162 synthetic
clips (16 English and 3 Hindi sentences × voices × close / noisy / far), never played aloud.

## 1. Current architecture map (exists)

```
mic (Chromium getUserMedia, AEC + noise suppression on, AGC off)
  -> voiceCapture.js energy endpoint (pause 0.5 / 0.7 / 1.1 s) + pre-roll
  -> pushLiveVoiceAudio -> App.voice_audio   (partial transcripts: greedy Whisper while speaking, 20261128f)
  -> stop -> WhisperTranscriptionWorker (warm whisper-server, large-v3 q5_0, CUDA, beam 5 + reply context)
  -> language choice (en / hi / mr) -> transcript text
  -> chat turn: Store + memory + RAG + router -> llama-server (chat model, gpt-oss-20b / Qwen3.5-9B)
     with [LIVE VOICE MODE] policy + speech-transcript note
  -> streamed tokens -> _voice_speech_gate -> Kokoro TTS (sentence chunks, streamed) -> page audio
  -> barge-in monitor (reference-aware level detector, bargeIn.js) -> cancel playback + generation
Assistant commands (timers, apps, WhatsApp, volume...) go through assistant_agent with confirmations.
LiveVoiceSession carries sessionId / turnId / responseId so stale output is dropped (exists).
```

## 2. Findings in the existing voice pipeline

- Already present: streaming sentence TTS, barge-in with playback cancellation, session/turn/response IDs,
  partial transcripts, beam + context Whisper, transcript note, tool confirmations.
- The model never hears the audio. Every Whisper error becomes the model's input (the core gap vs ChatGPT).
- Turn end is energy-only: a thinking pause cuts the turn; a noisy room delays it.
- Hindi transcription is the weakest link: Whisper CER 7.41% even after today's fixes.
- Two GPU models in series per turn (Whisper then the chat model) add latency before the first word.

## 3. Bottleneck analysis (measured)

| Stage | Today |
|---|---|
| Whisper final (beam 5 + context) | median 589 ms, p90 730 ms |
| Chat model first token after the transcript | not re-measured today; earlier profiles 300-900 ms |
| Kokoro first audio | sentence-chunked, starts after the first sentence |
| English WER / Hindi CER | 2.01% / 7.41% |

## 4. Hardware feasibility

- Only one large model fits in VRAM at a time. Measured: Gemma 4 E4B Q4_K_M + its audio/vision projector =
  about 4.5 GB on the GPU; whisper large-v3 q5_0 = 1.1 GB. Together with Windows (~1.2 GB) that is ~6.8 GB:
  feasible, but **not yet measured running together under load**.
- Qwen3-Omni-30B-A3B (~17-18 GB at 4 bits) does not fit 8 GB VRAM + 15.7 GB RAM with the app running.
- The current text chat model cannot stay resident beside an audio model.

## 5. Audio-native model comparison

| Model | Hears audio | Speaks | Hindi | Windows + our llama.cpp | Fits 8 GB | Verdict |
|---|---|---|---|---|---|---|
| **Gemma 4 E4B** (Q4_K_M, 5.3 GB file) | yes | no (Kokoro speaks) | **yes, measured** | **yes, bundled build loads it** | **yes, 4.5 GB** | **benchmarked: adopt for Live Voice** |
| LFM3-Audio-2B | yes | yes | no (18 languages, no Hindi) | needs newer llama.cpp | yes | rejected: no Hindi |
| Moshi (Kyutai) | yes, full duplex | yes | no | Windows unsupported; PyTorch bf16 | no (≈16-24 GB) | rejected |
| NVIDIA PersonaPlex 7B | yes, full duplex | yes | English only | Moshi-based PyTorch | no | rejected |
| Qwen3-Omni-30B-A3B | yes | yes | not confirmed | llama.cpp support since 2026-04 | no | rejected: memory |
| Gemma 4 12B (audio) | yes | no | yes | likely | no (≈7 GB + KV) | later, on a bigger GPU |

Gemma 4 E4B measured here (bundled llama.cpp a25c986, audio sent as WAV via `input_audio`):

| Test | Gemma 4 E4B from audio | Whisper + chat model today |
|---|---|---|
| Hindi transcription CER | **0.00%** | 7.41% |
| English transcription WER | 9.44% (names: "Postgres" -> "posters") | **2.01%** |
| Spoken answer, first token | **median 147 ms** (p90 total 870 ms for a 1-3 sentence answer) | ≈590 ms Whisper + model first token |
| Tool call from speech | 4/4 correct (timer 25 min, Spotify + "Arijit Singh", volume 30%, no tool for a knowledge question) | via transcript |
| Hindi spoken answers | natural, correct language | depends on transcript |
| Known fault | without tools it says "I've set a timer"; must always run with tools + the no-fake-action rule | — |

Not yet measured: reasoning quality versus the 9B/20B text models, long conversations, Hinglish code-switching,
real microphone audio, simultaneous Whisper + Gemma on the GPU.

## 6. Proposed architecture: "hear directly, think centrally"

```
mic ─┬─> audio ring buffer (session, turn, generation ids) ─────────────┐
     ├─> streaming Whisper (partials + final text for the chat history)  │
     └─> turn detector: energy + Silero-free semantic check (Gemma)      │
                                                                         v
            Voice brain = Gemma 4 E4B on llama-server, receives the AUDIO itself,
            plus the same system context as text chat: memory, RAG snippets, project, tools (MCP, OS, PDFs, images)
                 │ tool call -> existing assistant_agent / MCP with the same permissions and confirmations
                 │ "deep" requests -> escalate to the big text model (swap) with a spoken "let me think"
                 v
            streamed tokens -> sentence gate -> Kokoro (exists) -> playback -> barge-in (exists) cancels all
```

- **One central intelligence, two engines.** The same prompt builder, memory, RAG, tools and permissions feed
  both. Typed chat keeps the big text model; Live Voice loads Gemma 4 E4B (swap on entering/leaving voice, ~5 s).
- **Owner's question — one all-in-one model?** Possible: Gemma 4 E4B handles text, images, audio and tools, so
  using it everywhere removes all model swaps. Cost: weaker deep reasoning than the 9B/20B models (to be measured
  in phase 5). Recommended default: Gemma for voice, big model for typed chat, and a setting to use Gemma for
  everything ("one model, no swaps").
- Whisper stays: it writes the visible transcript and the stored user message, and is the fallback when the
  audio model is unavailable (CPU-only PCs, low VRAM).
- Semantic turn end: when the energy endpoint fires, a very short Gemma check "is the user finished?" over the
  audio can wait for an unfinished sentence instead of cutting it (to be measured: must stay < 150 ms).

## 7. Phased implementation plan

1. **Engine adapter**: `AudioNativeEngine` (llama-server with `--mmproj`, warm, owned by EngineManager, one GPU
   model at a time, CPU fallback = today's pipeline). Model files in Models/Voice; nothing downloads by itself.
2. **Voice turn on audio**: send the turn's WAV + conversation + memory/RAG context; stream text into the
   existing speech gate; Whisper transcript stored alongside (audio evidence kept until the turn ends).
3. **Tools**: pass the existing assistant tool schema; route calls through assistant_agent / MCP with the same
   confirmations; never speak an action that did not run.
4. **Turn-taking**: semantic end-of-turn check; backchannel-free by default.
5. **Escalation + one-model setting**; reasoning benchmark Gemma vs current chat model on the same questions.
6. **Full duplex hardening**: AEC reference test with simultaneous playback via a virtual cable (needs a virtual
   audio device; ask before installing one).
7. Tests, benchmarks, release with rollback.

## 8. Test and benchmark specification

Repeatable kit (scratchpad/asr_eval -> to move into tools/voice_bench): Kokoro-synthesized clips with noise and
room echo; add Hinglish, rapid speech, corrections ("no, I meant..."), follow-ups needing context, long sessions.
Record per run: WER/CER, semantic accuracy (expected tool + arguments, or answer judged against a key),
first-token and first-audio latency p50/p90, GPU memory, RAM, failure rate, interruption-to-silence time.
No real speakers, no real WhatsApp messages, no real reminders: tools run against mocks.

## 9. Risks and migration

- Gemma's English names are weaker than Whisper's -> keep Whisper's transcript as a hint in the prompt for names.
- Model swap delay when entering Live Voice -> preload on the Live Voice button hover / start.
- Claims of actions without tools -> always provide tools in voice turns; keep the "never claim" rule.
- VRAM spikes (Gemma + Whisper + Kokoro) -> measure first; Whisper can drop to CPU turbo during Gemma turns.
- Migration: feature flag `voice_engine = whisper_chat | audio_native`; default stays whisper_chat until the
  benchmarks above pass; rollback is the flag plus the normal release rollback.
