# Live voice engine — inventory and gap analysis (2026-11-28)

Written before changing anything, as the owner's voice spec asks. Nothing here needs Ollama, LM Studio or a cloud
service; everything runs on the bundled whisper.cpp, llama.cpp and Kokoro.

## What already exists (keep)

| Stage | Where | Notes |
|---|---|---|
| Orchestrator / state machine | `live_voice.py:522` `LiveVoiceSession` | starting, listening, speech_detected, transcribing, thinking, speaking, interrupting, paused, recovering, stopping, idle, error. Emits `liveVoiceSession` (`app.py:23963`); the page applies it in `main.jsx` `applyLiveSession`. Generation/revision guard (`voiceCapture.js` `acceptsSession`) drops stale snapshots. |
| Mic capture | `main.jsx` ~6022 | 16 kHz, echo cancellation, AudioWorklet `offline-pcm-capture` in 0.1 s blocks; level published as `offline-voice-level`. |
| Endpointing | `voiceCapture.js` `SpeechEndpoint` | Adaptive energy gate, 180 ms onset, 300 ms minimum speech, 700 ms end silence. |
| Speech to text | `app.py:4567`, `voice_transport.py` | whisper.cpp server kept warm, one request per finished turn. |
| Reply | `app.py:17302-17437` | The normal chat pipeline streams deltas into speech as they arrive; tools follow the normal permission rules. |
| Text to speech | `voice_runtime.py:1524/1613` | Kokoro, sentence/clause streaming (`push_stream_chunk`, `finish_stream`), page playback. |
| Barge-in | `bargeIn.js`, `live_voice.py:641`, `app.py:24253` | Echo-aware detector (floor .035, ratio 2.2, 250 ms sustain); pauses page playback, cancels the reply and the speech queue. Half duplex by design. |
| Latency | `live_voice.py:551`, `main.jsx` ~6122, `recordVoiceTiming` | Per-stage timings, including the moment the user stopped speaking. |
| Tests | `tests/test_live_voice_*.py`, `test_voice_snappy_20261126.py`, `bargeIn.test.js`, `VoiceSession.vitest.jsx` | |

## Gaps found

1. **Sensitivity setting does nothing.** `voice_vad_sensitivity` is saved but `SpeechEndpoint` never reads it.
2. **Wrong help text.** Settings say a turn ends after 1.5 seconds of silence; the code uses 700 ms.
3. **No way to choose the pause length.** People who pause mid-sentence get cut off; people who want speed cannot go lower.
4. **No push-to-talk.** The help text mentions letting go of a key, but no key is held.
5. **The voice view is a text bar.** There is no orb, and listening, thinking and speaking look almost the same.
6. **Barge-in stops the voice abruptly.** Playback pauses in one step instead of a short fade.
7. **No voice preview.** A Kokoro voice cannot be heard before choosing it.
8. **`voice_transcription_mode: "streaming"` is never read.** There are no partial transcripts while speaking.
9. **The VAD is energy based.** Silero VAD would reject noise better, but it needs a model file that is not bundled.

## Plan (in this order)

- 1–3: `SpeechEndpoint` takes the sensitivity (threshold scale) and a new `voice_end_silence` choice
  (Quick 500 ms, Balanced 700 ms, Patient 1100 ms); the help text states the real value.
- 4: hold-to-talk key (the space bar while the voice view is open and focus is not in a text field):
  the turn ends on release, not on silence.
- 5: monochrome liquid orb above the message box, driven by the mic level when listening and the playback
  level when speaking, with its own look for thinking; mute, stop and end stay in the box.
- 6: a 120 ms gain fade before the pause on barge-in.
- 7: "Play sample" next to the voice choice in Read aloud settings, played through the same page sink.
- 8 and 9 are **not done now**. Partial transcripts would run Whisper again and again while the user speaks, competing
  with the reply for the CPU; accuracy must not drop for speed. Silero needs a model download, which needs the
  owner's approval. Both are recorded as open items.

## How it is verified

Only internally, as the standing rule says: a virtual microphone and muted output, never the speakers. Unit tests
cover the endpoint, the key, the orb states and the fade; the installed build is checked over CDP.
