# Offline Studio — Implementation Roadmap (Stage 0, 2026-11-29)

Order is by **felt impact per unit of risk**, using the measurements in the Performance Baseline and the gaps in the
UI/UX Gap Analysis. Each phase is one or more single-purpose commits with tests, and a release only after the owner
approves. Rollback for every release is `release_inplace.py rollback --name <previous>`, plus restoring the config backup
when a phase changes the config. Fixed constraints: offline only, llama.cpp/Whisper/Kokoro kept, chat context 4,096,
no model downloads or model swaps without approval, no destructive DB migration, pure-black dark theme.

## Phase 1 — Voice feels like a conversation (in progress)

| Step | Change | Evidence it is needed | Done when | State |
|---|---|---|---|---|
| 1.1 | Warm Whisper skips the global lock | resource wait p95 1.8 s, p99 6.0 s | resource wait p95 < 50 ms on real turns | committed 7ec3056 |
| 1.2 | Peak-relative pause + 30 s turn cap | turn length p95 17.8 s, p99 71.6 s; "Waiting for the previous microphone turn" | p99 turn ≤ 30 s; no stuck-turn error | committed 7ec3056 |
| 1.3 | Orb start/end: bloom, connecting arc, ready ripple, rising and falling tones, "Voice ended", labelled End | owner: "no start and end indication" | verified in the mock UI | committed 7fbe155 |
| 1.4 | Skip the Hindi STT language retry when Gemma hears the audio itself | retry p95 1.2 s | not run when audio is attached | next |
| 1.5 | Timing marks: speech end → transcript → first token → first audio; interruption-to-silence | not instrumented today | per-turn profile has every stage | next |
| 1.6 | Measure Gemma-in-app latency and VRAM together with Whisper and Kokoro | not measured | numbers in the baseline | needs the owner's OK (GPU) |

## Phase 2 — First token and stalls (backend; biggest speed win)

| Step | Change | Evidence | Done when |
|---|---|---|---|
| 2.1 | Stable system-prompt prefix: move per-turn data (time, memory, project, research) after a fixed prefix so llama-server reuses the KV cache; consider `--cache-reuse` | `cache_n = 0` on all turns; prefill 0.4–1.9 s | `cache_n` > 0 on follow-up turns; first-token p50 down ≥ 30 % |
| 2.2 | Narrow `resource_lock`: hold it for model load/swap only, not for a whole reply; inference requests use the server's own queue | 30 s+ first-token tails with 2 s prefill; lock waits | no first-token > 10 s without a model load |
| 2.3 | Instrument pre-request time (lock wait, model ensure, prompt build) in `turn_trace` | 32 s unexplained per stalled turn | every stall has a named cause |
| 2.4 | Streaming payloads: send deltas, not the whole answer, for multi-part partials | O(n²) bytes per long answer | event size constant per frame |

## Phase 3 — Design system and the shell

Consolidate 24 CSS files and about 1,911 `!important` declarations into tokens plus one layered stylesheet, page by page, with
screenshots before and after in both themes. Then refine the sidebar (date groups, pin, rename, archive, delete with undo), header and
composer per the Gap Analysis. No visual change ships without a before/after screenshot set.

## Phase 4 — Chat experience

**Navigation while answering** (switch chats or start a new one during a reply; the stream stays bound to its chat), attachment-only send, a streaming store so only the live message re-renders, block-memoized markdown, long-chat windowing (load the last N messages, page older ones), code-block polish (language label, copy, highlight
after stream), message actions on hover, scroll anchoring, token-to-screen timing.

## Phase 5 — Desktop integration

Single-instance guard (QLocalServer) first, since it is a data-safety issue. Then window-geometry restore, a global
quick-chat hotkey (opt-in, conflict-checked), start at login (opt-in), and notification polish. Each is a setting and off where intrusive.

## Phase 6 — Intelligence

Model-driven tool selection: the regex router becomes a hint, and the model always sees a compact catalog. One
orchestration loop for chat, Assistant and voice. Project-scoped memory. Voice gets the same Knowledge and memory
research as typed chat, with permission prompts that work by voice.

## Phase 7 — Two-loop voice (from the GPT-Live spec)

Loop A (capture, VAD, partials, TTS, barge-in) runs on its own threads and is never blocked by Loop B (model, memory,
tools). This depends on 2.2 (the narrow lock) and 1.5 (timing marks). The design lives in
`docs/LIVE_VOICE_ARCHITECTURE_20261128.md` and is updated with measured numbers before any code.

## Phase 8 — Hardening

Full regression and the before/after benchmark tables, offline verification, data integrity check, accessibility
pass, packaging, rollback rehearsal.

## Not planned without a decision

- Silero VAD or WebRTC APM: needs a new runtime dependency (onnxruntime is already present for the optional encoder; to be checked).
- Larger context than 4,096: it is a fixed constraint.
- Any additional model download.

## Progress 2026-11-29 (second pass)

| Step | State | Evidence |
|---|---|---|
| 2.1 Shared cached prompt opening + warm-up prefill | committed d7cec52 | Plain and coding/writing prompts opened differently (cachedTokens 0 on every type switch and after every load). Unit tests pin one opening. Real reuse to be read from turn_trace after install. |
| 2.3 Name every slow start | committed d7cec52 | turn_trace now has model, leaseWaitMs, ensureMs, sinceWorkerMs. |
| 2.2 Narrow the lock | deferred, needs evidence | The chat worker leases the lock per model call, not per reply. One server slot (`-np 1`) serialises requests anyway. Decide from leaseWaitMs after install. |
| 2.4 Streaming deltas | declined for now | Only numbered multi-part answers stream cumulatively, and their merged view rewrites earlier sections, so a plain delta would be wrong. |
| 1.4 Skip the Hindi retry when Gemma hears audio | declined | The retry fixes the saved transcript and the PC-command text. Skipping it trades accuracy for speed. |
| 4 Attachment-only send | committed 065b6ff | checked in the mock UI |
| 4 Navigation while answering | needs its own design | The reply flow uses `self.current` in 71 places, and callbacks drop events for another chat. Switching mid-reply would lose the reply. |
| 5 Single instance | committed 2e70b37 | two-process test. A second launch used to kill the first copy's model servers through `stop_orphaned_helpers`. |
| 5 Window geometry | committed bb1f6fe | |
| Tier 2 stacked toasts | committed abf2a0a | |
| Tier 3 sidebar right-click, F2 | committed 95529d1 | checked in the mock UI |
| Tier 3 starter chips | not done | The owner chose a minimal home (23e0900; test "no shortcut cards or chips"). |
| Tray menu | owner decision | A permanent tray icon is new behaviour. |
