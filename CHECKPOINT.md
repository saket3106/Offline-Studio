# Offline Studio — Front-end redesign (2026-11-26, Claude session)

## Mission / current phase
Phase 2 of the owner's roadmap ("do everything", 2026-11-26): any PC. Installed: `InPlace-AnyPC-20261127` (prior `InPlace-VoiceRepair-20261126`; rollback `tools/release_inplace.py rollback --name InPlace-AnyPC-20261127`, backup tag `pre-InPlace-AnyPC-20261127`).
Roadmap: (1) wake word + Assistant, done; (2) any PC, done; (3) local OpenAI-style API, SKIPPED by the owner 2026-11-27; (4) automations, (5) editor completion and model comparison (editor completion inside the app only, since there is no local API for outside editors).

## Next step (exact)
Phase 4 (automations) once the owner says to start: survey what exists (reminders, timers, assistant_actions, pc_control, scheduled work) and propose the plan before writing code. Phase 3 was skipped by the owner.

## Phase 2: any PC (2026-11-26/27)
- model_library.py: `detect_hardware` (DXGI GPUs of any vendor + VRAM, CPU name/cores, RAM, disk, CUDA/Vulkan drivers), `hardware_tier` (minimal / cpu-low / cpu / gpu-small / gpu-mid / gpu-high -> chat model, voice model, image support), `CATALOG` pinned by publisher size + SHA-256, `download_entry` (HTTPS, allow-listed redirects, .part resume, verify then move; never overwrites), `_install_engine` (llama-server.exe + top-level DLLs only), `chosen_chat_engine` / `server_flags` / `adapt_server_command` / `vulkan_device`.
- Operations: `hardware` (a model read), `download` (bridge shows a native dialog with name, source host and size, then sets `downloadApproved` = sha256), `useVoice`. Setting `chat_engine` auto/bundled/vulkan (Settings > Chat). Model Manager shows "This PC" and "Recommended for this PC".
- Owner approved and the app's own downloader fetched llama-b12780-bin-win-vulkan-x64.zip (github.com, 39.2 MB, SHA-256 113ab081...) into Models/Engines/llama-vulkan-b12780 (that first install also kept the other llama-*.exe tools; later installs keep only llama-server.exe).
- Vulkan on the owner's RTX 4060 via the app's start path, Qwen3-4B: 76.8 tok/s generation, 2861 prompt tok/s, correct answer. Two bugs found and fixed: it split layers onto Intel built-in graphics (--device now pins the main card) and loaded the bundled build's DLLs from APP_DIR (now runs from its own folder and PATH); before: ~4 tok/s.
- Reviewer findings fixed: API key starting with '-', dropped connection deleting the .part, incomplete engine folder, engine change not restarting the model, `hardware` blocked while chat is busy.
- Checks: Python 2542/0 (new 19); vitest 190, node tests, lint/design-lint/contrast/contract-calls ok, vite build ok; packaging PASS; exe SHA-256 `ecc39754667a87be86b7ba54ae5fc4e4de8dc1a13d7e4e97124f062147835b79`; 966 chats in backup, ok; relaunch Ready, 0 console errors; live panel shows i7-14650HX 16 cores, 15.7 GB, RTX 4060 7.8 GB + UHD (built-in), tier mid-range.
- Not verified on real AMD/Intel hardware (simulated tiers + Vulkan on NVIDIA only). Whisper/image on AMD/Intel stay on the processor.

## Model repair of misheard names (2026-11-26)
- `AssistantAgent.repair_name(kind, heard, candidates)` (local model, reasoning low, JSON schema) wired as `PCControl.name_repair`; used only when nothing matched: open_app with no installed match (answer must be one of the 40 closest installed names), close_app with no window match (must be an open app), play_music with no known artist (answer at most 4 words longer, then re-normalized).
- Eval on gpt-oss-20b (private llama-server, low reasoning): apps 5/5 + correct "none" for Photoshop ("and he gravity" -> Antigravity, "vela rant" -> Valorant, "visual code" -> Visual Studio Code, "lenovo advantage" -> Lenovo Vantage, "spot if I" -> Spotify), 1-3 s. Music: "Arjit Singh" -> Arijit Singh, "Badsha" -> Badshah; heavily garbled "Ebit is learns Brown Moonday" and "Karen Ogler" left unchanged. A sound-it-out prompt turned "Karen Ogler" into "Kanye West", so it was reverted to the conservative prompt.
- Checks: Python 2523/0 (repair tests 7); packaging PASS; exe SHA-256 `45855f80ebb76474e39ed8f61cafcece264cd993748eac52c9d626612499b8bb`; 966 chats, ok; relaunch Ready, 0 console errors.

## Owner live voice test (2026-11-26)
- 16 hard sentences read into the app (EC+NS on; AGC was on because the wake listener shares the device), 81 s, speech -25.4 dBFS, noise -55.1 dBFS. Audio kept in page memory, scored, deleted.
- With names: 14.2% WER, 7/16 exact (without names 16.4%, 6/16). Exact or command-equivalent: Karan Aujla (only with names), flights Hyderabad-Bengaluru, RAM/VRAM, IPL 2016, iPhone vs S24 Ultra, fast multi-command, recent downloads, Antigravity (as "anti-gravity"), WhatsApp/Priya, reminder 7:45 pm Rs 2,350. Misses: "Visual Studio Code" -> "visual code"; "mute" -> "view"; "Yaar, ek kaam karo" -> "Yarek Kamkwaro"; "AP Dhillon's Brown Munde" -> "Ebit is learns Brown Moonday"; quiet "What time is it?" -> "What type is it?".
- Bug found and fixed: on quiet gaps Whisper wrote out pieces of the names prompt ("R. Rahman, Shubh, Sonu Nigam, Lata Mangeshkar."); `echoes_prompt` now drops any 2+ pieces of the list, even cut mid-name. "some Arjit Singh songs" -> "Arijit Singh songs".
- Checks: Python 2516/0; packaging PASS; exe SHA-256 `04c4d66754e32d82bee4bdc520be25359144e553fbdb2543c29b17255eb7dcd4`; 966 chats, ok; relaunch Ready, 0 console errors.

## Automatic names, beam eval (2026-11-26)
- Owner: names must work without typing. Prompt now = optional own words + open apps (`app_names_from_windows`: an app's own name only, never document titles) + apps opened this session (`pc_control.RECENT_APP_NAMES`) + common apps/artists (`live_voice.common_names`), capped 640 chars.
- Eval: 75 synthetic accented clips (Kokoro hf/hm/am voices, 15-25 dB noise), large-v3-turbo CUDA. Greedy 5.9% WER, 59/75 exact, 125 ms; beam 5 5.9%, 153 ms -> greedy kept. With the app's prompt: 3.8%, 64/75, 134 ms. Remaining errors are artist spellings, corrected in `normalize_music_query` (sound-alike leading words; misheard surname after a short alias) and app names (sound-alike window match).
- Note: an eval run without the Application folder on PATH fell back to CPU (~9 s per clip); the app adds APP_DIR so it loads CUDA.
- Checks: Python 2516/0; vitest 187, node 90, linters ok; packaging PASS; exe SHA-256 `645c1299e4f91e3c8f7020097be54220f004a86ab0169ef9c6983a6102b318b5`; 966 chats, ok; relaunch Ready, 0 console errors.

## Mic test and names-and-words (2026-11-26)
- Owner read 4 sentences into the laptop mic (kept only in page memory and scratchpad, deleted after analysis). App path (EC+NS, no AGC): speech -23.5 dBFS, noise -53.2 dBFS, SNR 29.6 dB, no clipping. Raw: -19.1 / -38.3 dBFS, SNR 19.2 dB. The mic is clean; 3/4 sentences exact with large-v3-turbo.
- Failure was an unfamiliar name ("the Noisla's" / "Karanajla's"); with the name in Whisper's prompt: "Karan Aujla's". New setting `voice_vocabulary` (Settings > Voice Input > "Names and words") sent as `prompt` by WhisperTranscriptionWorker (dictation and Live Voice); capped 40 terms / 400 chars; a transcript that only repeats 2+ listed words is dropped (`echoes_prompt`).
- Commands from the owner's video: "Open <artist>'s most popular song" -> play_music (was open_app); "close the Chrome tab(s)" -> close Chrome (confirm); "anti-gravity ... opened in background" -> Antigravity window (hyphen/space-insensitive; taskkill fallback `antigravity.exe`); "close all the windows/tabs" no longer becomes close_app "the"/"all" (pre-existing).
- Checks: Python 2511/0 (new tests 10); vitest 187, node 90, lint/design-lint/contrast/contract-calls ok; packaging PASS; exe SHA-256 `745b67abb274e71c6dcd02895b5a322c8e628ffcc02ef336771001614407f59a`; 966 chats in backup, ok; relaunch Ready, wake listener running, 0 console errors.

## Wake word fix from the owner's voice (2026-11-26)
- Report: "Hey Studio" never woke. Live diagnostics: listener fine (134 bursts, engine small, ~0.38 s) but wakes 0.
- Six of the owner's bursts were kept in page memory only (temporary `btoa` wrap over CDP, removed after) and transcribed locally, then deleted. tiny.en without a prompt: "Peace to you.", "His studio, his studio.", "Yes, Goodio." (0/4). With prompt "Hey Studio.": 3/4 + "Yes Studio.". Cough -> tag, dog bark -> blank.
- Fix: prompt restored; weak forms "yes/his/is/this/in studio" (whole burst, repeatable); repeated phrase is not a command; `wake_veto`: a candidate is confirmed by a second listen without the prompt, which cancels it when it greets a name not shaped like studio (`st\w*d`), e.g. "Hey Siri", "Hey Stuart", "Hey, pseudo".
- Result through `App.wake_check` (small model, CPU 2 threads): synthetic 42/42 heard, 0/84 false, median 390 ms (non-wake, one listen), ~0.75 s for a wake (two listens); owner's bursts 4/4 woke, cough/bark 0/2.
- Checks: Python 2501/0 (wake tests 17); packaging PASS; exe SHA-256 `00e16158d149876a43cf6dea92203db41bf5688685f2770cc184fa8d106839f5`; 966 chats in backup, ok; relaunch Ready, listener running, 0 console errors.

## Wake word (Phase 1)
- Phrase "Hey Studio"; "stop" / "that's all" / "thank you" / "never mind" / "bye" end the session; 8 s with no speech after an answer ends it (end chime). A command in the same breath ("Hey Studio, what time is it") becomes the first turn.
- Flow: `frontend-source/src/wakeWord.js` listener (16 kHz worklet, echo cancel; runs only while Live Voice is off) -> `WakeSegmenter` bursts (250 ms voiced min, 7 s cap, 300 ms pre-roll, 400 ms end) -> `checkWakeWord` -> `App.wake_check` (Whisper, no prompt) -> `wakeResult` -> chime, Assistant view, `startWakeVoice` (`live.wake`); burst + audio since the burst are the first turn's carry (`takeBargeInCarry`).
- Backend: `live_voice.wake_match/strip_wake_phrase/wake_exit_command`, `LiveVoiceSession.wake` (reset on start and close); `app.wake_model_path/ensure_wake_whisper/stop_wake_whisper` (small CPU model next to the main one if present), else the main Whisper is pinned warm (`_WARM_WHISPER['pinned']`); tray icon while on (menu: open, stop listening); `clock_answer` fast lane for time/date on the Assistant surface.
- Setting: Voice input > Wake word (`wake_word` on/off via `setWakeWord`, allowed during Live Voice).
- Eval (scratchpad `wake_eval.py`, 126 Kokoro bursts, large-v3-turbo): no prompt recall 39/42, 0/84 false; prompt "Hey Studio." 41/42, 2/84 false ("Hey, Sudo." -> "Hey, Studio."). The prompt was dropped; the matcher now also accepts "High Studio", "HeyStudio ...", "iStudio" (the three misses). Latency was ~9 s/burst because the eval server ran on the CPU: with only the main model on the CPU the wake word is too slow, hence (a) above.
- Small wake model installed 2026-11-26 with owner approval: `Models/Whisper/ggml-tiny.en-q8_0.bin` (43,550,795 bytes, SHA-256 `5bc2b3860aa151a4c6e7bb095e1fcce7cf12c7b020ca08dcec0c6d018bb7dd94`, matches Hugging Face ggerganov/whisper.cpp). Eval with the app's settings (CPU, 2 threads, no prompt): recall 42/42, false 0/84, median 399 ms, p90 423 ms. `App.wake_check` end to end: engine "small", ~0.4 s (0.74 s first call incl. start), server stopped after.
- Evidence: UNIT-TESTED (Python 2498/0 incl. `tests/test_wake_word_20261126.py`; node 90 incl. `wakeWord.test.js`; vitest 187; lint, design-lint, contrast 72/72, contract-calls 119); VERIFIED-MOCK (setting renders); VERIFIED-REAL launch only (installed bundle contains the wake code, chip Ready, 0 console errors). Not exercised with a microphone, by policy.
- Checks: packaging PASS; exe SHA-256 `eb6fc06811ebf0b73a704e0a4e35f95ca6a4e29675280f008cb10e0e3c1b80e1`; 966 chats in backup, check ok.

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
