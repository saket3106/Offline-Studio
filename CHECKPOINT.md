# Offline Studio — checkpoint (2026-11-27, Claude session)

## Mission / current phase
Owner video review 2026-11-27 (voice like Alexa / Google talk mode). Owner decisions: music = wake word + duck; TTS = fix Kokoro Hindi now, research IndicF5-class voices later and ASK before any download; WhatsApp = confirm then send; Live Screen mode = its own phase after these fixes (on/off switch, visible indicator, local only, saves nothing). Owner added: reply in the language spoken (English / Hindi / Marathi / Hinglish), for recognition and speech.
Installed: `InPlace-AnyPC-20261128b` (bce71ed; rollback `tools/release_inplace.py rollback --name InPlace-AnyPC-20261128b`, backup tag `pre-InPlace-AnyPC-20261128b`). Live check: Ready, 0 console errors, main panel rgb(0,0,0), no large non-black area, welcome stayed closed (owner has chats).
Older history (review fixes 0315b9b and earlier) lives in git history of this file.

## Next step (exact)
Phases A-C committed (db056e6, suite 2806/0) and installed as 20261127d. Phase D done: svara-TTS measured, owner kept Kokoro (DECISIONS 2026-11-27). Phase E (Live Screen) committed (7161c54) and installed as 20261127e: header switch, top pill, tray icon, voice on/off, look_at_screen via local vision (frames in memory only, never of Offline Studio). Not yet verified for real: a spoken turn, a vision answer in the installed app, a WhatsApp send. Photo restyle (e97b35d): attach a photo + pick a template, or "make this anime style"; attached-photo edits are FLUX reference edits (no Qwen3-VL). Real FLUX trial on synthetic pictures: portraits strong, busy object scenes light. Not verified in the installed app with a real attachment. Vision (ced60a3): image questions / Live Screen load Qwen3.5-9B + its own projector (DECISIONS 2026-11-28); verified end-to-end in the runtime, not yet by a real in-app question. Owner roadmap order: 1 chat-model vision (done), 6 premium frontend, 3 voice, 4 images, 2 context, 5 knowledge packs. Frontend slice 1 (bce71ed, suite 2836/0): AMOLED black panel/sidebar/Settings (owner asked again 2026-11-28; parity.css + workbench.css had greyed them) and a first-run welcome (welcome.jsx, ui_welcome flag; Help > Welcome tour). Already present before: status chip with resident models, skeletons, streaming cursor, model-load %. Next frontend candidates: split main.jsx (7.8k lines), empty-state polish, typography pass. Next: owner picks.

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
