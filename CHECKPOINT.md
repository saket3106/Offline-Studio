# Offline Studio — checkpoint (2026-11-27, Claude session)

## Mission / current phase
Owner video review 2026-11-27 (voice like Alexa / Google talk mode). Owner decisions: music = wake word + duck; TTS = fix Kokoro Hindi now, research IndicF5-class voices later and ASK before any download; WhatsApp = confirm then send; Live Screen mode = its own phase after these fixes (on/off switch, visible indicator, local only, saves nothing). Owner added: reply in the language spoken (English / Hindi / Marathi / Hinglish), for recognition and speech.
Installed: `InPlace-AnyPC-20261128g` (6439f81; rollback `tools/release_inplace.py rollback --name InPlace-AnyPC-20261128g`, backup tag `pre-InPlace-AnyPC-20261128g`; config assistant_model = Gemma, backup in scratchpad). Live check: Ready, 0 console errors, panel rgb(0,0,0).
Older history (review fixes 0315b9b and earlier) lives in git history of this file.

## Next step (exact)
Owner 2026-11-29: Gemma for Assistant + all Live Voice (setting assistant_model; write it to UserData config at install, app closed), Qwen3.5-9B typed chat. Gemma 4 E4B hearing Live Voice turns (DECISIONS 2026-11-28 "the chat model can hear"): files in Models/Chat; owner selects it in Model Manager (Import file -> Select -> Load) and tests Live Voice. Next: rerun scratchpad asr_eval/run_app_path.py when RAM/GPU are free, release + install, then measure Gemma + Whisper together.
Live Voice accuracy 2026-11-28 (8d4d6cf, DECISIONS entry): final decode = beam 5 + previous-reply context (WER 2.95 -> 2.01%), speech-transcript note in the voice prompt, partial transcripts (live_voice.PartialTranscriptPolicy). Not verified: a real spoken turn (no virtual mic). Full-precision large-v3 and Silero VAD downloaded to Models/Whisper/download-20261128; measured, not adopted. Eval kit: scratchpad asr_eval (temporary).
Premium pass 2026-11-28 (fdff1e2, f520f18, 8eb3063, 3ffa84e, d11e8da, a62c65e; suite 2853/0, vitest 231/231; DECISIONS 2026-11-28 premium pass): compact Appearance with theme tiles, accent, fonts, code size; live voice orb (composer and Assistant call); pause length + sensitivity really applied, hold Space to talk, 60 ms stop fade; flat voice list; Settings > Data controls (storage, archive, export, delete all, empty Recently deleted). Not verified: a real spoken turn (needs a virtual mic). Deferred, owner to decide: partial transcripts, Silero VAD (download approval).
Phases A-C committed (db056e6, suite 2806/0) and installed as 20261127d. Phase D done: svara-TTS measured, owner kept Kokoro (DECISIONS 2026-11-27). Phase E (Live Screen) committed (7161c54) and installed as 20261127e: header switch, top pill, tray icon, voice on/off, look_at_screen via local vision (frames in memory only, never of Offline Studio). Not yet verified for real: a spoken turn, a vision answer in the installed app, a WhatsApp send. Photo restyle (e97b35d): attach a photo + pick a template, or "make this anime style"; attached-photo edits are FLUX reference edits (no Qwen3-VL). Real FLUX trial on synthetic pictures: portraits strong, busy object scenes light. Not verified in the installed app with a real attachment. Vision (ced60a3): image questions / Live Screen load Qwen3.5-9B + its own projector (DECISIONS 2026-11-28); verified end-to-end in the runtime, not yet by a real in-app question. Owner roadmap order: 1 chat-model vision (done), 6 premium frontend, 3 voice, 4 images, 2 context, 5 knowledge packs. Frontend slice 1 (bce71ed, suite 2836/0): AMOLED black panel/sidebar/Settings (owner asked again 2026-11-28; parity.css + workbench.css had greyed them) and a first-run welcome (welcome.jsx, ui_welcome flag; Help > Welcome tour). Already present before: status chip with resident models, skeletons, streaming cursor, model-load %. Frontend finished-product pass (ae819e5, suite 2836/0, vitest 219/219; DECISIONS 2026-11-28): in-app confirm/prompt dialogs replace window.confirm/prompt/alert, model picker rework, sectioned command palette with icons (+ About), grouped shortcuts, About redesign, Home highlighted only for a fresh chat, + menu clears the composer, Documents/Knowledge empty states with Add actions, folded web-search setup copy, legible disabled buttons, Settings nav scroll fade, studio references aligned. Mock dev server: editing main.jsx under HMR blanks the page (double createRoot); reload fixes it, not a product bug. Remaining optional: split main.jsx (7.8k lines). Next: owner picks.

## Done 2026-11-27 (db056e6)
- Phase A music-aware listening: pc_control MediaWatcher (Core Audio ctypes COM, ducks only sessions loud in the last 2.5 s, restores only its own value), app.py `_music_gate`/`_media_watcher`; while music plays, only "Hey Studio …" is heard. tests/test_music_aware_voice_20261127.py.
- Announce before playing: assistant_agent `_announce` gate, YouTube title parsing (videoRenderer + lockupViewModel), PlayerWindow reuses one --app window. Steam close = steam://exit.
- Phase B languages: whisper "auto" now really auto (verbose_json + live_voice.choose_language: English vs sum of Indic probs; Marathi was heard as Persian), Devanagari wake phrase, romanize_devanagari for command rules, voice_runtime.hinglish_for_speech, reply_language_instruction, localized_announcement. tests/test_voice_languages_20261127.py.
- Phase C WhatsApp: assistant_actions.press_whatsapp_send (Enter only if WhatsApp Desktop is foreground before and after 1.5 s settle), Hindi/Marathi/"open WhatsApp and send X to Y" detection, Devanagari yes/no (romanized first), voice send runs off the UI thread, Assistant surface now confirms WhatsApp cards. cfg `assistant_whatsapp_autosend` (default on). tests/test_whatsapp_send_20261127.py.
- Not verified: a real spoken turn (no virtual mic; never use speakers); real WhatsApp send (never send real messages in testing).

## Findings ledger
- `frontend-source/src/assistantWorkspace.css:2` — `.assistant-workspace` needs `width:100%` (column-flex parent).
- `assistant_actions.py:203` — "Which app did you mean: A or B?" text parsed by `assistant_agent._clarifying_choices`; keep formats in sync.
- Email detect falls back to the clock regex: a past "today at 5 pm" schedules tomorrow (visible on the card).
- Bash heredocs collapse `\\` (broke twice on 2026-11-27): write patch scripts with the Write tool.
- app.py has 3-blank-line padding in places (around the whisper worker): anchor patches on exact text.
- Many assistant templates (outside music + WhatsApp) still answer in English for Hindi/Marathi requests.
- Unknown WhatsApp names open WhatsApp's chat picker (no safe way to pick the chat); a number typed once is remembered.

## Pre-existing notes
- Vite >500 kB chunk advisory (non-blocking).
- Mock-only: the Projects count in mock data doesn't match the list.

## Concurrency notes
- Up to 3 implementers at once, file-disjoint.
