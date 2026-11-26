# Offline Studio — Front-end redesign (2026-11-26, Claude session)

## Mission / current phase
Owner request (2026-11-26, screen recording): dictation and Live Voice were slow, and Live Voice turned the read-aloud audio into made-up turns that cut answers off. Installed: `InPlace-Voice-20261126` (prior `InPlace-Compact-20261126`; rollback `tools/release_inplace.py rollback --name InPlace-Voice-20261126`, backup tag `pre-InPlace-Voice-20261126`).

## Next step (exact)
Owner to try Live Voice and dictation on the new build. Read `window.__offlineBargeInDebug` (confirmed/rejected counters), `__offlineSpeechOutput.holds` and the voice profiles (`phantomTranscript`, `LIVE_VOICED_MS`) over CDP 9333 after a real session. Open candidates: dead `.home-quick-*` CSS.

## Voice release
- What the recording showed: phantom turns ("Thank you.", "I'm sorry.", "I don't know how to do this.") with no user speech. Barge-in fired at reference 0 (the gap after a sentence) on the echo tail (peaks 0.15-0.53, threshold 0.012). Dictation ran on the CPU at 1.1 GB free VRAM (STT_INFERENCE 7018 ms). Voice answers spent 37-39 s thinking.
- Fixes:
  - `bargeIn.js`: the reference holds through the echo tail (250 ms half-life).
  - `BargeInConfirm`: a fire pauses page playback, and only speech that continues in the silence (200 ms within 1 s, after 300 ms settle) interrupts; otherwise playback resumes and the detector re-arms less sensitive.
  - The carry is trimmed to 1.2 s before the fire.
  - `speechOutput.js`: `hold`/`release`; the reference is shifted by output latency and covers the last sentence's tail.
  - `main.jsx`: `LIVE_VOICED_MS`; an unconfirmed (Qt-route) carry with less than 250 ms of the user's own voice is discarded.
  - `live_voice.phantom_transcript`, used in `voice_transcription_done`.
  - `app.WHISPER_CUDA_MIN_VRAM` = 1100 MB (measured peak +0.9 GB, 0.8 s on CUDA).
  - An automatic GPU start that dies retries on the CPU.
  - Live Voice uses quick effort on Auto.
- Evidence: UNIT-TESTED (vitest 187, node 83 including new barge-in/confirm/speech-output tests; Python 2484/0 including `tests/test_voice_snappy_20261126.py`); VERIFIED-REAL launch only (bundle contains the new code, chip Ready, zero console errors). Live voice was not exercised through speakers, by policy.
- Checks: lint, design-lint, contrast 72/72, contract-calls 117; packaging PASS; exe SHA-256 `83515b0194b8290ec2274a0803ef64b209fba3fb3d9bd5efae4a933a89659c5f`; 965 chats in backup, check ok.

## Compact release
- Installed InPlace-Compact-20261126 [VERIFIED-REAL: launch, add menu position, zero console errors].
- Fixed: temporary-chat note overlapping the composer; Assistant Controls panel running past a 640x400 window; Settings footer height in short windows; narrow Projects header [VERIFIED-MOCK].
- Checks: Python 2477/0, vitest 187, node 71, lint, design-lint, contrast 72/72, contract-calls 117; packaging PASS; exe SHA-256 `9409eea13b4d1e6b4cdbe948ebee62ed66a46101f0625eefa9aac97dd0e3b8d9`; 964 chats in backup, check ok.

## Details release
- Installed InPlace-Details-20261126 (prior InPlace-Polish-20261126; backup tag pre-InPlace-Details-20261126) [VERIFIED-REAL: launch, add menu position, zero console errors].
- Fixed: double arrow on the research line; Knowledge Add button white on white on hover; Image studio shape buttons spilling; Models status line spacing and names; Local tools dialog wording and Retry button; Agent desk command silent when unavailable [VERIFIED-MOCK or UNIT-TESTED per commit].
- Checks: Python 2477/0, vitest 186, node 71, lint, design-lint, contrast 72/72, contract-calls 117; packaging PASS; exe SHA-256 `a815cfedc95a0d9260c97f9db03db85880447514a44613888e88e6762bf0574d`; 964 chats in backup, check ok.
- Rollback: `tools/release_inplace.py rollback --name InPlace-Details-20261126`.

## Polish release
- Home is greeting + one-line composer only (replaces the Workbench cards and recents) [VERIFIED-REAL].
- Tests can no longer lock the PC: `tests/__init__.py` blocks lock, suspend, sign-out, shutdown and real key presses [UNIT-TESTED].
- Fixed: home add/effort menus opened off-screen (`home.css`: no transform or held animation around the composer) [VERIFIED-REAL for the add menu]; unreadable model-menu badge; Ctrl K ignored while a menu was closing; Assistant Controls panel under the composer; narrow Library and Projects layouts; Settings copy and focus ring [VERIFIED-MOCK].
- Checks: Python 2477/0 failed, vitest 186, node 71, lint, design-lint, contrast 72/72, contract-calls PASS; packaging PASS; exe SHA-256 `2eaf60d6db35eedbf8858790532f29b74e484c6dd00e2d63add90c58c66b2538`; live: 964 chats backed up (check ok), zero console errors.
- `Source/logs/app.log` "savePromptDraft.raw: not valid JSON" lines come from `tests/test_library_qol.py` on purpose; the live log has none.
- Windows (not the app): Winlogon 1002 shell restarts coincide with failed Store updates of TranslucentTB (0x80073D02), last seen 12:17:06 on 11/26. Owner action; unchanged.

## Workbench redesign [VERIFIED-MOCK]
Raised work panel in a black window (`--bg-panel`, neutral greys in theme.css); two-row composer; home with action cards and three latest chats (home.css replaces the E1 layout on the owner's new request); full-page Settings; shared page header and column (workbench.css, loaded last). vitest 189, node 71, Python 2475, lint, design-lint, contrast 72/72, contract-calls 117 pass.

## Previous release (Makeover)
## Live verification (VERIFIED-REAL, CDP 9333, read-only)
1420 px, Black: sidebar starts at x=0 with name only (no logo), 6 nav rows and profile footer, no rail while open, rail when collapsed; Images/Library/Projects/Knowledge/Assistant open without overflow or error card; Settings sections render without overflow; composer empty, chip "Ready", zero console errors. Paper theme and phone width checked in the mock only.

## Stage 3 checks [VERIFIED-MOCK]
vitest 186/186; Python 2475 pass; lint, design-lint, contrast 72/72, contract-calls 117 PASS; no horizontal overflow at 375/1024/1440; Black and Paper.

## Previous release (Redesign)
## Live verification (VERIFIED-REAL, CDP 9333, read-only)
1420 px viewport, Black theme, canvas rgb(0,0,0), sidebar wordmark present, redesign tokens applied; Images, Library, Projects, Knowledge, Assistant and Home open without horizontal overflow; rail selection pill rendered; zero console errors or exceptions. Composer empty, nothing sent.

## Redesign commits
- f724e28 Stage 1: design layer for shell, thread, pages, Assistant; muted text 4.5:1 [VERIFIED-MOCK].
- d5ec5d7 Stage 2: Settings nav/headings, command-palette selection, Assistant tiles on phones [VERIFIED-MOCK].
- Checks: vitest 184/184; lint, design-lint, contrast 72/72, contract-calls PASS; views at 1440/1024/375 without horizontal overflow, Black and Paper.

## Previous release (AssistantPolish)
## Live verification (VERIFIED-REAL, CDP 9333, read-only)
Assistant view at 1420 px viewport: workspace 1000 px (was 430), input placeholder fits, no horizontal overflow, status chip "Ready", history storage key initialised, zero console errors or exceptions. No commands sent; composer was empty.

## Done (git, Source)
- 1b4f933 Codex baseline [UNIT-TESTED].
- 2e60c1e Test fixes: utf-8 read, `weather_forecast` capability, `activeViewRef` harness dependency.
- 24a2c26 `pc_control.quick_command`: plain play / Hinglish / named sites / battery / latest download / Google search / "start X"; `open_app` falls back to known websites; `play_music` launches installed Steam/Epic games [UNIT-TESTED]. Intent sweep 113/114 (only "play despacito on spotify" is left to the model on purpose).
- 66768ef `assistant_agent._clarifying_choices`: ambiguous app matches become a question with one-tap choices [UNIT-TESTED].
- 730daab Assistant UI: workspace fills its max width (a column-flex parent had shrunk it to 430 px); topbar chip reads "Needs your OK" while a run awaits approval; Clear removes finished runs; header shows "Speaking"; mock adapter gains assistant handlers [VERIFIED-MOCK].
- 1f10c26 Finished Assistant runs persist in localStorage (`offline-studio-assistant-history`, last 40); Clear empties it [VERIFIED-MOCK].
- 52e60d6 main.jsx helpers stay runnable in Node contract tests; chip test updated.
- Checks: Python suite 2475 (the 2 regressions from this work fixed and rerun), vitest 184/184, lint/design-lint/contrast/contract-calls PASS, assistant tests OK.

## In progress
None. Offline Studio is running the new build with CDP on 127.0.0.1:9333.

## Findings ledger
- `frontend-source/src/assistantWorkspace.css:2` — `.assistant-workspace` needs `width:100%` because `main.main-panel` is `flex-direction: column` and `margin:0 auto` shrinks the item.
- `frontend-source/src/shell.jsx:84` — StatusChip `attention` prop; set from `assistantRuns` in `main.jsx` (topbar).
- `assistant_actions.py:203` — the "Which app did you mean: A or B?" text is parsed by `_clarifying_choices`; keep the formats in sync.

## Pre-existing notes
- Vite >500 kB chunk advisory (non-blocking).
- Mock-only: the Projects count in mock data doesn't match the list.
