# Decisions (fix/ui-voice-overhaul)

- `chat_validation_retries` is ignored (max_retries=0): validation never regenerates a real answer; one bounded recovery only when there is no answer (empty/echo). Opt-in bulk merge stays for tests.
- "in N words" with N>25 and no "exactly" is a soft target (±25%, informational only); "exactly N" stays strict but is not retried.
- Length cutoff: keep the streamed draft, trim to the last complete sentence, offer Continue; voice keeps its existing continuation.
- Deep-mode selective review kept: its draft is hidden, so nothing visible is wiped.
- Qwen thinking switch left as-is: the installed Qwen3.5 template branch is detected and thinking is already off outside Deep.
- Research failure answers locally with a quiet notice instead of posting the pipeline error.
- Docs/ledger live in Source (the git repo); evidence stays in ../offline-studio-fix/evidence.
- Context size not raised (no VRAM measurement possible at ~2 GB free RAM).
- Microphone permission remembered only for the app's own file:// origin.
- Build/install: `tools/release_inplace.py prepare|build|install|rollback` (SDK Python at Recovery\Engineering\reports\production-repair-20261021\sdk-build-input-env). Same gated procedure as the 2026-11-04 and 2026-11-06 releases; prior authority = the release currently installed; each release root under Recovery\Current is one-build-only.
- Agent workspace picker: native OS dialog in the real app; the scripted Qt dialog remains only for offscreen (headless) test runs, which existing tests rely on.
- Bulk-select bar is icon-only in the narrow sidebar; every button keeps an accessible name and tooltip.
- Bridge methods call module helpers through globals() because tests exec bridge method bodies in an isolated scope.

## 2026-11-07 (engineering protocol session)
- Mission (user, verbatim intent): app works smartly and professionally like online AI apps, and like local personal assistants (Jarvis/Alexa): very interactive, with control of the PC. Scope = Live Voice smooth + interruptible, and local PC actions (apps/games, power/gaming mode, email compose/schedule/send) driven by the loaded model.
- Speech plays in the web engine (echo-cancelled) with Qt fallback; speech_output='qt' config restores Qt playback.
- PC actions: allowlisted typed tools only (no shell runner); every action previewed and confirmed by click or spoken yes; email via the user's own SMTP account with DPAPI-stored app password; the model only drafts email text.
- 2026-11-07: User approved retitling broken chat titles. 5 of 343 chats retitled from the user's own messages (refusal/self-introduction titles such as "I can't set a timer for"). Backup before change: Application\backups\offline_gpt-pre-retitle-20261107.sqlite3 (quick_check ok, 343 chats). Rollback: close the app and copy that file over Application\offline_gpt.sqlite3.
- 2026-11-07: UI typeface Inter Variable 5.2.6 (@fontsource-variable/inter, OFL-1.1), vendored as woff2 in frontend-source/src/fonts (license alongside) and bundled by Vite into ui/assets; no runtime network. npm install into the pnpm-managed node_modules failed safely, so the tarball was unpacked in scratch and only the font files were copied.
- 2026-11-07: Live Voice reserves 1400 MiB of GPU memory for Whisper (llama.cpp `--fit-target` 512+1400 while voice is on); a chat model loaded without that room is reloaded once when voice starts. Trade-off: slightly fewer chat layers on the GPU during voice, in exchange for ~0.3 s instead of ~12 s transcription.
- 2026-11-07: Helper servers (llama-server, whisper-server, sd-cli/sd-server) are placed in a kill-on-close Windows job owned by the app, so they end with it even after a crash or force-close. The app process itself is NOT in the job, so apps and games the assistant launches survive. At startup the app also stops helper servers from its own Application folder whose parent app is gone (PID-reuse safe: a parent younger than the child counts as gone). Never touches processes outside the app folder.
- 2026-11-07: Live Voice loads Whisper on the GPU FIRST, then the chat model (llama.cpp --fit sizes it around Whisper's memory). Measured: the 1400 MiB fit reservation still left only 0.75-1.25 GB free after load, so it is no longer used for voice (mechanism kept, reserve 0). If a loaded model leaves too little room, it is unloaded once at voice start and reloaded right after Whisper is warm. During voice a GPU Whisper survives chat/speech loads and has no idle timer (60 s after voice ends). Reusing a warm Whisper never unloads the chat model for low RAM.

## 2026-11-08
- Speech for Hindi/Marathi stays offline: Kokoro's own Hindi voices (hf_alpha, hm_omega for male picks) with espeak hi/mr phonemes. Cloud TTS (Amazon Polly/Alexa) was not added: it sends every spoken reply off the PC, against the offline-first product.
- Web search provider "web" (listed first and recommended in Settings; this install switched from "public"; the engine default stays "none" so an unconfigured install never touches the network): DuckDuckGo Lite organic results + Bing News RSS for time-sensitive questions + Wikipedia, keyless, through SafeWebClient with robots rules on. html.duckduckgo.com answers automated clients with an "anomaly" human check, so it is not used and a human check is reported and skipped, never worked around. SearXNG/Brave stay available. Search-result summaries are citable evidence when a page cannot be read, labelled "search result summary".
- Smart Hybrid sends a question to the web when its answer changes over time (latest, price, score, won, weather, years, who is the current X ...); explanations, writing and general knowledge stay offline.
- Web permission prompt: Allow once / Always allow / No. Always allow sets research_permission=always (still visible and reversible in Settings > Intelligence).
- Dark palette per the user's 2026-11-08 UI spec: canvas #050505, sidebar/panels #0C0C0C, cards #121212, borders #1F1F1F, text #FAFAFA, muted #8E8E93 (still deep AMOLED black, not graphite).
- Bottom status strip removed; its information moved to header pills (status while working, context %, tok/s, free RAM/VRAM) plus an Eject button that unloads the chat model and warm Whisper (refused while answering or in Live Voice).
- Chat titles: after the first answer of a normal chat the loaded model writes a 3-5 word title (never loads a model for it; not in Low RAM mode; a title the user renamed is never replaced). Voice chats keep the answer-based title.
- Web answers are written like a search overview (user asked for Google AI Mode style, 2026-11-08): up to 3 related searches per question (the question; "list of ..." on Wikipedia plus an overview search for broad topics; a news search for time-sensitive ones), up to 6 pages read 4 at a time, about 5,200 characters of evidence (fits the 4096-token chat context with history trimmed first), and an answer shape of direct answer, then points from all sources, then key takeaways, each fact cited. After a DuckDuckGo human check, DuckDuckGo is not queried for 15 minutes.
- Weather comes from MET Norway (api.met.no, robots allows it, needs a User-Agent); Open-Meteo forecast is robots-disallowed and wttr.in publishes no robots.txt, so neither is used.
- Settings save automatically (900 ms after the last change; Appearance 600 ms) with a small "Settings saved"/"Appearance saved" toast; Save/Apply buttons removed, only Done remains. A failed value is not retried until it changes; closing with unsaved changes saves first, and only offers discard if that save fails.
- One theme control: Dark / Light / System segmented radio group at the top of Appearance. The separate "Color theme" select and the "High contrast" option were removed (two controls could disagree).
- "Test & Benchmark Model": after the OK test, one fixed ~150-token prompt reports generation tok/s, prompt tok/s and time from llama.cpp timings (measured on this PC: 37.4 tok/s gen, 329 tok/s prompt, Qwen3.5 9B). "Force Unload All Models" reuses the header Eject path (chat model + warm Whisper; refused while answering or in Live Voice).
- Composer auto-read toggle (off by default, stored locally): when an answer finishes it is read aloud once with the offline voice; images, errors and Live Voice turns are skipped; turning it off stops playback. Dictation shows the measured mic level instead of a static dot.
- Code preview pane: code blocks get Preview (html, svg, svg-xml) or Open (other languages). The pane shares the right column with the workspace inspector (one at a time), has Preview / Code / Split views, is resizable (440-1100 px) and becomes a full-width overlay under 900 px. Previews run in an iframe sandbox=allow-scripts (opaque origin, no same-origin) with a CSP of default-src none, so preview code cannot reach the app, the bridge, files or the network.
- Settings polish, composer and code pane landed in one commit: their edits interleave in main.jsx and polish.css and could not be split without hand-built intermediate files.
- Image Studio seed lock and negative prompt ride with the prompt the Studio prefills (new bridge slot sendStudioPrompt -> one-shot flux_seed / flux_negative_prompt overrides, consumed and cleared by the next send). Verified: two real generations recorded seed 4242. The negative prompt reaches sd-cli (-n) only when CFG scale > 1 and never for reference edits, because FLUX ignores it at CFG 1; the Studio says so instead of pretending.
- Studio progress reads the live image message status ("Generating image · step 7 of 28") and shows Step X/28 with a progress bar; before/after compare appears only for images with a recorded parent (edit, enhance, upscale). Seeds are drawn with crypto.getRandomValues (the UI contract forbids Math.random).
- Assistant runs: finished steps show their time; steps that need an OK render as a confirmation card stating the risk and that nothing runs until the user chooses; finished runs get a collapsible plain-text execution log (plan route/time, each tool call with arguments, decision, status, time, result, total).

## 2026-11-09
- Live Voice ends on clear goodbyes, not just "end voice chat" (user report: "No nothing. Okay. Thank you. Nice talking to you. End this live voice" was answered with "say end voice chat"). Farewells ("enough for today, we'll talk tomorrow", "call it a day", "good night", "I have to go") and "end this mode / end live" end it at once; this replaces the earlier rule that casual goodbyes only asked for confirmation. Pleasantries before a command are ignored, and Whisper's "and" for "end" is accepted only when the rest is a complete end command. Vague lines ("Okay, I'm done.") still go to the model classifier and are never an exit by rule. The chat model is told never to ask the user to say a phrase; it may only ask "Do you want me to end Live Voice?", and a "yes" to that ends it.
- Image follow-ups ("make the apple green", "edit it", "remove the background") edit the latest generated image in that chat instead of creating a new one. They go straight to a FLUX reference edit (no vision model: it needs about 6.3 GB of free RAM, which this PC rarely has). The edit starts from the picture itself (img2img strength 0.72) with the source seed and size, so layout, background and unmentioned details stay. Verified on a 512x512 apple: only the colour changed.
- When settings pair a vision model with a projector from another family, a matching mmproj next to the model is used instead (header check must pass), and the choice is saved in the config.
- Email without a connected account opens Gmail's compose window in Chrome (or the default browser) with the draft filled in; the user presses Send there. "Send at" schedules the app to open that draft at the time (the app must be running). Connecting an SMTP account stays optional, for fully automatic sending. The app never presses Send in Gmail.
- WhatsApp messages ("whatsapp Mom that I'll be late", "message John on WhatsApp saying ...") make a card. Nothing opens until the user confirms. Confirming opens WhatsApp Desktop (whatsapp:// link; WhatsApp Web if not installed) with the message typed in, and the user presses Send. The app never presses Send, so a wrong contact match can never send a message. Phone numbers the user enters are remembered per name on this PC only (assistant_contacts.json). Scheduled messages open at the set time, and the app must be running.
- Reminders and alarms ("remind me in 10 minutes to check the oven", "remind me at 5 pm to call mom", "wake me up in 20 minutes", "set an alarm for 7:30 am") run as the existing local timers (up to 24 hours) with a "Reminder: ..." alert.
- Image model switched to the step-distilled FLUX.2 Klein 9B (unsloth/FLUX.2-klein-9B-GGUF, flux-2-klein-9b-Q4_K_M.gguf, 5,673,900,320 bytes, SHA-256 23cadc53…, FLUX Non-Commercial License like the base), downloaded with the owner's approval. A model file named Klein without "base" runs at 4 steps and CFG 1 whatever the preset (more steps or guidance only cost time); the base model keeps its preset steps and CFG and stays on disk. Measured on this PC: 512x512 2 m 20 s → 19 s, follow-up edit 2 m 39 s → 18 s, 4K wallpaper 243 s → 62 s (27 s generation + 30 s upscale). At normal viewing size the quality is comparable. At 100% zoom the base model keeps slightly finer, more natural detail, and the distilled model can garble small text such as number plates. Config backup: Application\offline_gpt_config.json.pre-distilled-20261109.bak.
- More steps do not add detail to the distilled Klein (owner asked, 2026-11-09). Fixed-seed sweep at 1024x576: 4 steps 27 s, 8 steps 40 s, 12 steps 57 s, with no visible detail gain, and the composition drifts. The lever is pixels. With the distilled model, 4K, 2K and 1080p requests now render natively at 1920x1088 (1088x1920 portrait, 1440x1440 square) and are finished with a centre-crop Lanczos resize plus light unsharp mask (0.3 s). ESRGAN runs only above 2.05x. On the 2K image ESRGAN added 108 s for no visible gain. 4K now takes 62-63 s, the same as 1024 + ESRGAN, with far more real detail at 100% zoom: headlight internals, reflections and background. The base model and plain requests keep their sizes.
- Image Detail levels (owner request 2026-11-09): a "Detail" chip in the composer and in Image Studio, saved in settings (flux_detail_level). Standard = today's size. Detailed = 1080p. Highly detailed = 4K, drawn at 1920x1088 and resized with sharpening, about 1 minute. Extremely detailed = the 4K picture redrawn in 6 overlapping 1408x1168 tiles (img2img, strength 0.4, same prompt and seed), cross-faded, about 4-5 minutes. A whole-picture second pass at 2560x1440 does not fit 8 GB of VRAM: it needs a 5.8 GB workspace for one block, and it failed with --max-vram 5.5, 6.4 and with offload. Strength 0.3 came out softer than plain 4K. Strength 0.5 added real fine detail but changed content (plate text, a stray hood stripe). The levels apply to new images only. A size typed in the prompt wins. "highly detailed" / "extremely detailed" in a prompt can raise the level (never lower it), and only with the fast model, because base-model 4K takes several minutes. If the tiled pass fails, the Highly detailed result is kept, with a notice.
- release_inplace prepare keeps the native-pin authority list within the gate's limit of 64. It grew by two receipts per release and reached 66 at Detail-20261109. It now drops only the oldest in-place chain receipts (NATIVE_PIN_REVIEW / BUILD_ENVIRONMENT under Recovery/Current). Independent originals are always kept. The dropped receipts stay hash-bound through the prior proof, which is still listed. The gate code is unchanged.
- Detail level moved out of the chat box into Settings → Image generation (owner, 2026-11-09: the composer must stay clean and minimal). Image Studio keeps its Detail row next to its other presets. After a successful Extremely detailed pass the intermediate sharpened 4K file is deleted (it was left in generated/, 14 MB per image).
- One smart chat box (owner, 2026-11-09: "same like agentic ai, just a multi ability chatbox smartly routing everything"). The composer keeps only attach, mic, Live Voice and send; the Offline/Web/Smart Hybrid chip, the Knowledge button and the Agent toggle are gone (Knowledge stays in the sidebar, the Agent desk in the command palette). Web: the default intelligence mode is now hybrid, so a message that needs current facts or asks for it ("search the web about…", "google it", "check the websites") researches with sources and citations; "don't search the web", "without the web", "from what you know" or "offline only" in a message skips it. The first search still asks, with "Always allow". Settings → Internet & privacy holds the owner override (Automatic / Always search / Never use the internet) and the ask-or-always choice; the Settings Save button no longer resends a stale copy of those two keys. Agent: router.agent_route sends clear multi-step file / project / code jobs (verb + object, e.g. "organize the files in my project folder", "fix the bug in app.py", "run the tests") to the local Agent; image, WhatsApp, email, reminder and web requests never go there; unclear "how do I…" questions are decided by the loaded chat model with a two-value JSON schema (no model loaded → chat). Agent mode chosen this way lasts for that one job; risky Agent steps keep their confirmation cards; missing Agent dependencies mean chat. The latest answer gets one tap to redo it without the web (when it used research) or to search the web for it.
- Web only on request (owner, 2026-11-09: "keep online web search only when i tell it to"). Automatic (hybrid) no longer researches time-sensitive-looking questions; it researches only when the message asks for the web ("search the web about…", "take a reference from the web…", "search for all info about X on the web", "google it", "look it up online"), when a link is pasted, or for live weather. Emails, essays, code and image prompts stay local and fast. Always search still researches every question; Never use the internet never does. Three older tests that encoded the time-sensitive rule were updated on purpose.
- Automatic Agent mode no longer survives into the next request: it is reset before quick actions (email / WhatsApp / reminders) are checked, and on New chat. Found live: after an Agent job, an email request skipped its card and went to chat with a web search.
- Sidebar header shows only the words "Offline Studio" (owner, 2026-11-09: no logo). When the sidebar is collapsed a plain expand icon replaces it.

## 2026-11-09 Email account: connect = tested sign-in
Saving the email account now signs in to the mail server first (nothing is sent) and refuses to save on failure with a plain reason (Gmail: use an App Password). App-password spaces are stripped. Settings has an "Email account" page (connected state, Disconnect, scheduled list); the email card opens the connect form when a time is set. Drafts never keep "[Your Name]": the saved name fills it, otherwise the line is removed. Without a connected account, scheduled emails can only open a Gmail draft at the time, since Gmail has no way to schedule a draft from a URL.

## 2026-11-09 Mail server found from the domain's MX records
College/company addresses (e.g. a Google Workspace college domain) failed with "Enter your mail server". `find_smtp` now checks known domains, then the domain's MX records via Windows nslookup (Google → smtp.gmail.com, Microsoft 365 → smtp.office365.com, Zoho, Yahoo). The manual server field stays as the fallback.

## 2026-11-09 The address picks the mail server; typed server is a fallback
Owner hit "Could not reach the mail server" with a plain Gmail address: a value typed in the optional server box ("gmail"/"gmail.com") overrode detection and pointed at a non-SMTP host. Now the address (known domain, then MX) decides; the typed server is used only when that fails, and loose names (gmail, google, microsoft, host:port, https://…) are normalised. Connect errors name the server tried. Route-20261109h was built but superseded before install.

## 2026-11-09 Gmail hanging up at sign-in = password problem
Owner saw "Could not reach smtp.gmail.com:587" while TCP/TLS to Gmail works from this PC (Windows Defender only). Gmail drops the connection at AUTH for a normal password; SMTPServerDisconnected (an OSError) was misreported as a network fault. Now: connect errors and login errors are classified separately, a hang-up during login reads as "needs an App Password", the other port (587<->465) is tried when one is unreachable, the working port is saved, and errors carry the technical reason.

## 2026-11-09 Email with a time + connected account schedules itself
Owner asked for autonomous scheduling: when a request names a send time, the recipients are valid and an email account is connected, the drafted email is queued at once (no Schedule click). It stays cancellable in Settings > Email account until sent. Config `assistant_auto_schedule_email` (default true) turns this off.

## 2026-11-10 Clean layout and one public download
Owner asked for one compact folder: `Application\` (the installed app plus its data), `Models\` beside it, and `Source\` (the git repo).
Old backups, logs and superseded build folders (~46 GB) were deleted, keeping every file the release receipts still reference.
Lesson: Python `rglob`/`is_file` follow Windows directory junctions, and a junction in Recovery led into Application, so the
deletion emptied the whisper and stable-diffusion engines. They were reinstalled from the official upstream releases and verified.
Any future cleanup must walk with `os.walk` (which does not follow junctions) and check `is_junction()`.
The public package is a single zip made by `tools/make_release_zip.py`. It excludes every personal file (chats, config,
DPAPI email secret, outbox, generated images, logs, the voice cache) and whisper's older duplicate CUDA libraries. The app
puts the Application root on PATH for the voice server; tested on GPU. Result: 1.8 GB, under GitHub's 2 GiB asset limit.
Models are not bundled (size and licences); the README lists the exact file names and folders.
Two tests read private fixtures outside the repo (an acceptance receipt in Documentation/, a Mustang photo in the old logs
junction). They now skip when those files are absent, so a fresh GitHub clone runs the suite cleanly; the image-lookup
test uses a temporary PNG instead.

## 2026-11-11 Application holds only the program
Owner wants Application small, transferable and program-only, with everything else kept but outside it. The installed app
now uses OfflineGPT/UserData for chats, settings, images, logs and caches when that folder exists (`default_data_dir`,
frozen builds only, so source runs and tests never touch real data). Data was moved by same-drive rename and 938 stored
file paths were rewritten, after a verified database copy (343 chats before and after, integrity ok). In-place updates
back up to Backups/Updates and keep the newest two sets. Older backups and leftovers are kept in Backups/. Unused
whisper extras moved to Backups/Legacy (voice server verified on GPU). Folder name stays OfflineGPT: renaming it would
break the updater's recorded paths, and the updater rejects junctions on purpose.
Lesson: Source/VCRUNTIME140.dll, VCRUNTIME140_1.dll and MSVCP140.dll are build inputs (the packaging gate requires the
exact installed bytes). Deleting them made Route-20261111a fail; they were restored with hashes matching the 20261109m
record. Never delete loose DLLs in Source.

## 2026-11-11 — Commits carry only the owner's name
The owner wants to be the only contributor on GitHub. Removed the `Co-Authored-By: Claude` trailers from the four
published commits (trees, authors and dates unchanged), re-tagged v1.0.0/v1.1.0 and force-pushed; the v1.1.0 release
and its zip are untouched. From now on no commit carries a co-author or "Generated with" line.

## 2026-11-12 — Image turns are decided by what the message asks, not by an image being present
Owner report: after an image was generated (or left attached by "Create variation"), later prompts were edited into it,
and long new prompts containing "scale", "crop" or "enhance" answered "Resizing requires an image". Causes: send()
probed `select_image_operation(text, has_image=True)` and a loose "the/this + noun" regex to reuse the last image; the
selector picked crop/resize/upscale from any such word even with no image; an attached image always went to vision.
Now `router.image_turn_intent` returns generate/edit/resize/crop/upscale/describe/chat from the wording (µs, no model);
crop/resize/upscale need the command itself and an image; a new-picture request always generates (attachment ignored).
Only genuinely ambiguous turns ask the already-resident chat model in a background thread (3 s budget, never loads a
model); without one, `image_turn_fallback` decides. The "Which image should I edit?" stop is gone: the most recent
image is the target (a named file wins). Also fixed: router.py defined `_QUESTION` twice, so the Agent regex silently
replaced the image-question regex.

## 2026-11-12 — Edits of large results; images stay in UserData
Found while verifying the routing fix in the real app: (1) "make the apple green" on a 3840x2160 result (25 MB PNG)
failed with "exceeds the 20 MB reference limit". The edit canvas is <=1024 px, so `reference_workflow.working_reference`
now hands FLUX a cached 2048 px copy when the source is over the limits (474 ms once, 18 ms cached); the limits
themselves are unchanged. (2) The default image folder setting "generated" is relative and resolve_path() resolved it
against Application, so 9 images (179 MB) landed in Application\generated after the UserData move. A relative image
folder now resolves inside DATA_DIR; the 9 files and their DB paths were moved to UserData\generated.

## 2026-11-11 — History window moves in steps so the prompt cache is reused
turn_trace showed 18 of 128 chat turns reusing llama-server's prompt cache (first token median 1.4 s, prefill
~1150 tokens). One cause: the history was "the last 10 messages", whose first message changes every turn, so
everything after the system prompt was re-read. `memory_manager.stable_history_window` keeps all messages until
13, then starts the window on a multiple of 6 (8-13 newest messages kept), so its start stays put for 3 turns.
Replaying 506 real turns: prefix reusable 52% -> 66% (ceiling 72%: the rest change the system prompt).
Not done yet, by design: moving per-turn context (route profile, memory, evidence, length line) out of the system
prompt. The user turn is stored without that block, so the next turn would diverge at the previous user message and
the turns that already hit the cache would get slower; multi-task continuation also reads its task list from the
system message. Needs a design that keeps the per-chat system prompt identical (e.g. per-chat anchored context).

## 2026-11-13 — Turn 2 no longer re-reads the conversation
Real app: the second message of every chat reused 0 cached tokens (~1 s first token). Two causes, both fixed:
(1) the identity lines said "Model state: selected and pending load" while the first reply's prompt was built and
"loaded" afterwards, and a loaded runtime could report its own name/path instead of the selected file's. The state
line is gone (the model only reads it while loaded) and the same file always renders the same identity.
(2) the chat-title request (and intent classifiers, chat switches) use the same server slot. llama-server saves the
previous conversation to its host prompt cache, but the app capped that at 128 MB and a Qwen3.5 state is ~150-230 MB
("prompt state size 229 MiB exceeds cache size limit", so it was skipped). The cap now follows free RAM: 256 MB below
3.5 GB, 512 MB below 6 GB, else 1 GB (2 GB on Performance with 8 GB free; Eco max 256 MB). It is a ceiling, filled
only as states are saved. Probe after a title request: turn 2 prefill 933 ms -> 161 ms.

## 2026-11-13 — Answers from past chats are written as prose, not an evidence ledger
Owner video: "Summarize our chat" showed claim codes (M438.C15), ISO timestamps, code fragments and "Diagnostic:
tools-…". Two changes. "our chat"/"the conversation" without a past-time word (previous, last week, all…) now means
the current chat, so the model summarizes the chat itself instead of searching every chat. When an answer must be
built from retrieved records, it is now a short list: who said it, a readable date, the person's own words, a plain
note on what the record does and does not show ("asked for; not confirmed as done", "as reported; not independently
verified", "recorded by the app"), and a numbered source chip that opens the message. Code lines and one-word
fragments are left out (with a count). The honesty rules are unchanged; the diagnostic reference stays in metrics.

## 2026-11-13 — Stop a self-arguing draft; trim history by size, rarely
Real app 13b: "Which is further north?" produced 800 tokens of "Wait, let me re-verify… No, that is…" in the visible
reply (Qwen3.5 thinks only when Deep mode enables thinking). A draft with 3+ self-correction phrases (code ignored,
writing/creative/voice excluded) is now stopped through a per-call cancel flag that never sets the user's Stop, and the
same request is asked once more with hidden thinking (effort high, ≥2400 tokens); the clean answer replaces the draft.
Over 837 stored replies only the real case matches. Separately, the history window now keeps everything until it
exceeds half the context, then drops the oldest messages down to 40% of that budget. The start is replayed from the
first message, so it is identical every turn until the next trim. 24 real chats: re-reads 52 → 9, re-read tokens -82%.
Accepted cost: a stopped draft costs one extra, slower (thinking) answer; prompts carry more history (cached, so free).

## 2026-11-13 — Opt-in "Full access" Agent level (owner: "Yes, add it")
The Agent panel has two permission levels: "Ask for risky steps" (default, unchanged) and "Full access", saved as
`agent_autonomy` in settings. Full access runs every step without an approval card, like Codex / Claude Code full
access: edits, deletes, renames, documents and risky commands (installs, git history, redirects, paths outside the
folder). Kept on purpose: system-level/obfuscated commands and commands naming Offline Studio's own program or data
folders are still refused; file tools stay bound to the authorized folder; deletes and writes keep their recovery
backup; with no folder authorized nothing is auto-approved; every auto-run step shows in the activity. The level cannot
change while a task runs. Unknown saved values fall back to the default.

## 2026-11-13 — "Ask for risky only" autonomy (owner decision)
Inside the authorized folder, reading, editing, testing and building run without a click. Deleting, installing, network
use and anything outside the folder still ask first; system commands are refused. Long tasks report one rollup at the
end. A declined step is recorded as skipped, not as a failure, and the task carries on.

## 2026-11-13 — Tasks live in a top-right tray, not in the chat
Owner screenshot: the email card sat large in the middle of the chat. Reminders, timers, emails and agent runs now sit in
a "Tasks" tray in the top bar (badge, pulse when something needs you). Each task can be opened, edited, sent,
cancelled, stopped or cleared there, and a new task that needs the user opens the tray by itself. The Assistant page still shows cards inline because
it is the dedicated place for them.

## 2026-11-13 — Writing an email is a chat answer; sending or composing one is a task
"Write/draft an email to my landlord…" opened a send card. Without a recipient address, a time, or send / schedule /
compose / "email X", the request is now answered as text in chat. "compose a mail to HR" still opens the editable
mail card (existing contract).

## 2026-11-13 — Reasoning questions think automatically
Unit problems, time zone maths, train and rate questions and "which is more" comparisons were wrong without thinking
(9B: Tokyo/Paris time off by hours). In Auto mode these now use the deep profile (hidden thinking, ≥2400 tokens).
Code, writing, translation and summaries are excluded. Accepted cost: these answers take longer.

## 2026-11-13 — No execution log or millisecond timings in the product UI (owner override of 975ccf9)
Owner: "why it shows execution log … make it premium polished". Run cards show the steps and the result only; image
results drop the per-stage performance table, route and method rows. Answers show one plain duration ("55s",
"1m 5s") from 2 s up. Full timings stay in metrics and the Response details drawer.

## 2026-11-13 — Agent repair stalls fixed at the source, not by raising limits
Real-app agentproj2 (5 failing tests) ended "repeated-action budget exhausted" with no change. Causes: the server
normalised "agentproj2/shop/cart.py" to "shop/cart.py" before checking the approval grant, so every approved patch was
refused; `cd agentproj2 && …` failed because commands already run in that folder. Now the grant is checked against the exact
approved arguments first, grant ids are forgotten once expired (one-use and 60 s expiry unchanged), a leading
`cd <workspace> &&` is dropped, and a repeated step is skipped with guidance (stopping only after 4 nudges). Any write
resets repeat identity, so re-reading or re-testing after an edit is allowed.

## 2026-11-13 — Quiet visual language (owner video reference)
Owner: "too much options big big things lines … clean premium minimal". Under images there is one row of small icons,
with size and time as faint text; the prompt opens from an info icon. Code blocks show the language plus icon tools; only
Copy keeps a word. The Assistant page shows its actions as pills. Every option is kept. A page that fails to render now
shows a recovery card instead of a black window.

## 2026-11-13 — Agent full-access honesty and tolerance (battery on throwaway projects)
Real-app runs with every approval auto-allowed exposed answers that described work that never happened. Decisions:
- Checks read the user's own words (`request_text`), not the earlier-chat background, so an old request is never redone.
  "go ahead / continue" carries on the latest Agent request from up to 2 earlier exchanges.
- A requested text file (create/write/save … .md/.py/…) must be written before the answer may say so; after two nudges
  the answer becomes "X was not created." A claimed edit with no committed write becomes "No file was changed".
- Code quoted in a change summary must appear in what was read, written or run (misquote nudge, bounded).
- Patch matching tolerates blank-line counts, trailing spaces and CRLF, only when the match is unique and spans ≥2 lines.
- A missing source hash (SOURCE_IDENTITY_REQUIRED) is repaired with the real hash, up to 3 times; every other format error
  keeps exactly one repair (gate test unchanged).
- Local vision requests may take up to 900 s (other prompt requests stay at 30 s); the first image answer loads the model.
- Agent activity shows above the answer as plain steps (Viewed folder, Read, Edited, Ran, Analysed image) with terminal
  output and diffs on click; the failed count counts tool errors, not test runs that exit 1.
- An earlier turn's passing tests count only from stored runtime traces of that chat, never from reply text.
- A "not found" read is settled only when the same file name is then read from its real path or run by a command that
  did not itself fail to find it; permission/outside errors never settle.
- Chats keep the first-request title rule for Agent turns too; at startup, chats still titled "New chat" that hold
  messages get their first request as title (renamed chats untouched). Owner data stays; only the placeholder changes.
- Python dunder names (__init__.py, __main__) render as inline code; `__word__` emphasis is given up for this.

## 2026-11-13 — Frontend sweep: load once, plain words
- Pages load their own data only when shown; Library no longer loads at startup, and its images list is fetched once
  per visit (images kept in a ref so callbacks do not re-trigger loads). Background polls pause while the window is hidden.
- Agent partial-task text says "What could not be done:" with plain reasons; the failing tool id stays in each line
  because recovery tests and traces rely on it (provenance unchanged).
- A chat whose first answer is a refusal keeps the user's own request as its title; model titles that only name a
  limitation ("No File System Access") are rejected.
- Probe false positives recorded: Base UI selects keep aria-hidden 1 px inputs; closed <details> content keeps layout
  boxes; screen-reader-only headings report 1 px widths. Not defects.

## 2026-11-13 — Read-aloud QA stays silent
Read-aloud is reviewed through the dev mock only: the page route could be muted in-page, but the backend falls back to
Qt playback (speakers) when the page does not start a chunk, and that path has no mute hook. The mock emits the native
snapshot shape and never produces audio.

## 2026-11-14 — Web comparisons read each item's own pages
- A comparison ("A vs B", "compare A and B", "should I buy A or B") searches once for the pair and once per item.
- A result counts as on topic if it names one compared item in whole words: "Pixel 9" never matches a Pixel 10 page
  (measured on 20261114b, where substring matching let a Pixel 10 page be the only cited source).
- Read pages are taken round-robin across those searches, so each item has its own spec page, not only head-to-head
  articles.
- Short spec-table lines ("Battery · 3561 mAh") are joined into rankable blocks instead of dropped.
- The table instruction goes last, after the sources and beside the citation example; in the lead it was ignored.

## 2026-11-14 — Conversation quality: one stable style block plus a per-message plan
- The style rules (answer first, length fits the request, formatting only when it helps, finish everything, use the
  conversation, honest corrections, no stock openers, at most one useful next step) are one constant block in every
  main system prompt. It never changes between turns, so the server keeps its cached prompt prefix.
- Each message gets a plan before inference: one of casual, ambiguous, factual, explanation, multi_part, comparison,
  troubleshooting, code, table, creative, correction, follow_up or general. It costs no model call.
- The plan's one- or two-sentence note is attached only to the in-flight user turn, marked as not written by the user.
  - Stored history keeps the user's own words.
  - Tool routing reads the raw text.
  - Exact-format, calculation, tool, document, memory and voice turns keep their own contracts and get no note.
- Rendering: while streaming, an open code fence is closed and a table is held back until its separator row arrives,
  so blocks do not jump. Simple LaTeX (\( \), $$ $$, \frac, \times, ^2) is shown as readable text outside code.
  KaTeX was not added: it would be a new download and a larger bundle.

## 2026-11-14 — Professional document tools run without the model
- Page and file commands are parsed by fixed rules and run on a separate copy, and the saved result is verified. They
  cover convert (PDF/DOCX/MD/HTML/TXT), merge, split, extract, delete, reorder, rotate, remove blank pages, compress,
  page numbers, watermark, and redacting emails and phone numbers. Only content edits go to the model planner.
- New planner operations: insert_after, append, rewrite_section, delete, highlight and redact. Each is checked against
  the document text before it runs, and the output is verified.
  - A PDF insert that has no free space below its anchor is refused, honestly, instead of overlapping text.
  - Redaction removes the text itself, not only the look of it (PyMuPDF redaction annotations, applied).
- Converted PDFs are written with PyMuPDF Story using Windows fonts, not ligature fonts, so the extracted text matches.
  Conversion is checked on Latin words and digits: Indic conjuncts extract as glyph codes.

## 2026-11-14 — Daily tasks: writing and planning shapes, computed weekdays
- "Write/draft … email/letter/post/application" gets the writing plan: the finished text, ready to send, with no
  added guides. "Plan my day/week/trip …" gets the planning plan: a time-ordered schedule and no code.
- Naming a language as something to study ("study Python for an hour") no longer routes to coding.
- Dates named in the message get their weekdays computed by the app and attached to the turn. Measured: the model
  called 20 November 2026 a Monday; it is a Friday.

## 2026-11-14 — PC commands typed in chat are answered in the conversation
- The run still appears in the Tasks tray. The chat also shows the outcome as the assistant's reply, the exchange is
  saved like any other turn, and found files are listed by name. While a step waits for approval, the chat says so.

## 2026-11-14 — Comparison figures are read by the app
- Battery, display, refresh rate, main camera, weight, charging, RAM, engine, torque and mileage are extracted with
  fixed patterns. Only pages whose title or address names exactly one compared item count, and never a
  Pro/Plus/Ultra variant page.
- The figures go to the model as facts with their source IDs. Disagreeing sources are listed, not resolved.
- In the finished table, a cell whose figure contradicts an undisputed extracted figure is corrected, and a
  "not in sources" cell is filled. Each correction is recorded in the packet (specCorrections).

## 2026-11-14 — Long chats keep the gist of dropped turns
- When the context window drops old turns, the system message gets one line per dropped turn: the opening two, then
  the newest that fit (at most 800 characters). It costs no model call. The prompt prefix changes only when trimming
  already changed it.

## 2026-11-14 — Dark theme is pure black
- The Project Elevation brief asks for #000000. Canvas #000000, sidebar #0A0A0A, cards #111111, raised #171717,
  borders #1E1E1E. This replaces the 2026-11-08 #050505 spec. The light theme stays off-white.

- 2026-11-15 (owner): Automatic mode searches the web for dates of movable festivals and public/bank holidays (Diwali, Holi, Eid, Easter…; intelligence_engine.festival_date). Fixed-date days (Christmas, Republic Day) are computed locally. Offline mode never searches.

## 2026-11-17 — Follow-ups keep their subject; web research continues inside a web thread
- A message that only refers back ("tell me all its specs", "more details", "then use web ... about it") is researched
  with the subject an earlier user message named (intelligence_engine.research_request). The answer model still gets
  the user's own words. The permission prompt shows the exact text searched.
- Web carry-over: when one of the last two answers came from web research and the next message asks for more about
  the same subject (detail, specs, price, "more"), the app searches again without the user repeating "use the web".
  It never applies to a new subject, a format change (table, shorter, translate), "without the web", or Offline mode.
- Owner rule kept (2026-11-09): a single-product question in a thread with no web research stays local unless the user
  asks for the web. Without web evidence the answer plan tells the model not to deny a product exists or call an older
  model the latest, to say its knowledge may be outdated, and to offer a web search.
- Detail requests ("detailed", "long info", "not so short", "everything about", "tell me more") get a long sectioned
  answer plan and a larger answer budget: 1000 tokens with web evidence, 1200 without. Deep research is used.
- One named product is searched by its name: specification pages, news and its encyclopedia article; sibling models'
  pages are dropped when three or more own pages exist. Labelled figures are passed to the model as that model's own.
- Earlier evidence of a chat is reused only when no new search runs and it is about the same subject.

## 2026-11-26 — Phase 2: any PC (hardware detection, recommended models, approved downloads, Vulkan)
- Hardware is read with Windows' own interfaces only (DXGI for every graphics card and its video memory, the registry
  for the processor name, GetLogicalProcessorInformation for cores, GlobalMemoryStatusEx, disk free). No new packages.
- Tiers: minimal (<7 GB RAM), processor only, small (<5.5 GB), mid (<11.5 GB) and strong graphics card. Chat model:
  Qwen3 1.7B / Qwen3 4B Instruct / Qwen3 8B / gpt-oss-20b (gpt-oss needs 15 GB RAM with a graphics card, 23 GB without).
  Voice: large-v3 turbo with NVIDIA (the bundled whisper-server is the CUDA build), otherwise small.en (6+ cores) or base.en.
  Image generation is only offered on NVIDIA with ~6 GB. `chat_context` is never changed.
- Downloads are the one exception to "never goes online", and only on request: each file is approved by the owner in a
  native dialog showing its name, source host and size; the catalog pins publisher size + SHA-256 (Hugging Face LFS,
  GitHub release digest, read 2026-11-26); HTTPS only, redirects only to huggingface.co / *.hf.co / github.com /
  *.githubusercontent.com; a .part file resumes after Cancel; mismatches are deleted; existing files are never overwritten.
  The app works fully offline without any of them.
- AMD/Intel graphics: the official llama.cpp Vulkan build b12780 (approved by the owner, 39.2 MB) unpacks only
  llama-server.exe and top-level DLLs into Models/Engines. `chat_engine` auto uses it only when the main graphics card is
  AMD or Intel; `vulkan` forces it. Options the build does not know are dropped; `--device` pins the main card because
  llama.cpp otherwise also splits layers onto built-in graphics; the engine runs from its own folder and PATH so it never
  loads the bundled CUDA build's ggml DLLs. Before those two fixes: 3.9-4.3 tokens/s. After, through the app's own start
  path on the owner's RTX 4060 (with the app open): Qwen3-4B 76.8 tokens/s generation, 2861 prompt (llama-bench: 85 / 4372).

## 2026-11-27 — External review (Antigravity, 62 findings) fixes
- Every finding was checked in code before a change; each fix has a test (tests/test_review_*_20261127.py).
- "Always allow" in Agent Mode covers one authorized folder only; it does not carry to another folder.
- Temporary Chats and memory-off chats never save the home city; temporary chats have no count cap.
- Kept on purpose: self-preface quarantine in streaming, busy-until-exit for image/vision/document jobs,
  the evidence-only prompt for history questions (now with the date line), 2 s model-residency polling,
  the MCP job CPU cap (needs a measured long task), window.confirm prompts (need a shared dialog).

## 2026-11-27 — Voice recognition accuracy (owner: "accuracy and precision is our major goal")
- Measured on 140 synthetic accented clips (Kokoro Hindi/US voices, 48 kHz capture), near (20 dB SNR) and far (room echo RT60 0.4-0.8 s, -28 dBFS, 6-10 dB pink noise). Sentences fully right, near / far:
  turbo + old path 58/70 / 28/70 (one "R. R. R." loop); turbo + new path 59 / 29-30; **large-v3 q5_0 + new path 60-61 / 38-39** (median 0.24 s on the RTX 4060).
- New path: windowed-sinc low-pass before 16 kHz resampling (linear interpolation aliased mic hiss into speech), DC + 80 Hz high-pass, levelling of quiet speech to about -6 dBFS (max +30 dB, nothing below peak 200), temperature fallback on CUDA (`temperature_inc` 0.2, no `--no-fallback`).
- Rejected (measured, no gain): beam search 5, spectral noise reduction. Wake-word path keeps its tuned unlevelled input.
- large-v3 needs +1.67 GB VRAM (turbo +0.90). `choose_whisper` runs large-v3 on the GPU when 1.9 GB is free, else the turbo file beside it on the GPU, else turbo on the processor.
- Limits stated to the owner: no system is 100%; Alexa/Google use multi-mic arrays with beamforming and cloud models. Non-Whisper engines (Parakeet/Canary) need a new runtime, not added.

## 2026-11-27 — Voice talk mode and Hindi/Marathi voice (owner video review)
- Owner choices: music = wake word + duck; WhatsApp = confirm, then send; Live Screen = own phase (switch, indicator, local, saves nothing).
- Whisper "auto" detects English/Hindi/Marathi by summing Indic language probabilities (a Marathi clip was heard as Persian 0.24); replies follow the spoken language.
- WhatsApp Enter is pressed only when WhatsApp Desktop is the foreground window before and after a 1.5 s settle; otherwise the user presses Send.
- svara-TTS v1 (Q5_K_M GGUF on llama-server + SNAC ONNX) measured against Kokoro on 6 EN/HI/MR/Hinglish sentences, scored by large-v3 CER: svara 0.227, Kokoro 0.211; svara ~80 tok/s (real time needs ~84) and 7.5/8 GB VRAM with the chat model loaded. Owner listened and chose **keep Kokoro**; svara files moved to the Recycle Bin. IndicF5 / Indic Parler not tried (gated, need PyTorch).

## 2026-11-27 — Restyle your own photo with a template (owner request)
- Attach one photo + pick a style template (composer, or Explore's "Upload a photo") -> FLUX.2 Klein reference edit of that photo (`-r` and `-i` at the template's `reference_strength`, same canvas as the photo). Words like "make this anime style" on an attached photo do the same without a template.
- Attached-photo edits no longer load Qwen3-VL first: it needs ~6 GB free RAM beside the chat + Whisper models, so these edits failed. They are FLUX reference edits, as follow-up edits already were. Questions about a photo still use vision.
- Measured on synthetic pictures (no personal photos), 4 steps, ~20 s each on the RTX 4060: portraits restyle strongly and keep the face (claymation, pencil sketch, 3D avatar, studio headshot). Objects in a busy street photo restyle lightly (pixel art, watercolour); claymation turned the car body to clay but added a small clay driver. img2img strength 0.75-0.98 and reference-only changed little: the reference input dominates. Template head counts ("one person") are dropped for photos.

## 2026-11-28 — The chat model sees for itself (Qwen3.5-9B + its own projector)
- Image questions, OCR and Live Screen load the selected chat model with the projector made for it (Models/Vision/mmproj-F16.gguf declares Qwen3.5-9B) instead of Qwen3-VL-8B. A projector is used only with the model its general.name declares; GPT-OSS passed the family check but llama-server rejected the pair (n_embd 2880 vs 4096). Qwen3-VL stays the fallback; `vision_use_chat_model: false` opts out.
- Measured on the RTX 4060 / 16 GB (app closed, synthetic images): projector adds 0.83 GB VRAM (6.57 -> 7.40 GB), no extra host RAM, load 8.6 s vs 5.7 s, answers 1.3-5.6 s, correct on a code-error screen, a car and a portrait. RAM gate for this pair is projector + 512 MB (Qwen3-VL needs model + projector + 512 MB = ~6.6 GB, which blocked it on this PC).
- Not kept loaded with chat: it would leave ~0.8 GB VRAM and push Whisper (needs 1.1 GB) to the CPU. Loaded per vision job and released after, as before.

## 2026-11-28 — AMOLED black work panel; first-run welcome
- Owner: dark must be AMOLED black, not grey or graphite. The 2026-11-26 Workbench frame had put the chat and Settings panels on #111111; `--bg-panel` is now #000000 in Black (panel keeps its hairline border), and parity.css no longer greys the sidebar and Settings frame (#0B0B0B -> #000000). Composer, menus, popovers and cards stay slightly raised so they read as layers. Contrast check 72/72.
- First-run welcome (welcome.jsx): three steps — on-this-computer promise + optional name, Black or Paper (live), what is ready (chat model, free memory, Chat / Images / Voice / Assistant). Opens by itself only when `ui_welcome` is "pending" (saved with the appearance preferences) and no chat has a message, so existing installs never see it unasked; Help > Welcome tour and the command palette reopen it. Skip, Esc and Start all mark it done; Reset appearance never brings it back.

## 2026-11-28 — Finished-product pass over the frontend
- Browser `window.confirm/prompt/alert` replaced everywhere with in-app dialogs (appDialogs.jsx): titled, themed, danger actions in red, Esc/Cancel resolve false/null. Falls back to the browser dialogs only when no host is mounted (unit tests).
- Model picker: "Follow Settings" row (shows the current default), Default badge, check on the selected model, no inline styles. Status popover hides Speed / Conversation length rows until there is data instead of showing "—".
- Command palette has "Go to" and "Chats" sections with icons and plain chat titles; About is reachable from it. Keyboard shortcuts are grouped (Chats, Writing, Navigation, Window) in two columns; a test keeps every shortcut in exactly one group. About has a mark, a short summary and a quiet licence list.
- Home in the rail is highlighted only for a fresh chat, not while an existing conversation is open. The + menu opens 8 px above the composer box (it measured from the + button and overlapped the composer edge).
- Empty states act: Documents has an Add files button, Knowledge Sources has Add files / Add folder. Web search setup shows a two-line lead with the provider details folded. Disabled toolbar buttons stay legible (muted text, no 45% fade). Settings section list fades at its scroll edges. Image studio's Web references row aligns with the studio. Developer-only ids hidden from knowledge results.

## 2026-11-28 — Premium pass: Appearance, live voice orb and turn-taking, Data controls
- Appearance: compact controls (32x18 switch, 28 px segments, 4 px slider track filled to the value, 32 px menus/inputs), Theme preview tiles, Accent colour (neutral default; drives switches, sliders, focus, links, send), Interface font / Chat font from installed fonts (`listSystemFonts`, names validated in ui_preferences.font_name) and Code text size 11–18. Every Settings page flattened to hairline rows; Load model at startup and Wake word became switches.
- Live voice: a monochrome liquid orb (canvas, 72 px) above the message box follows the measured mic level while listening and the spoken level while speaking, breathes while thinking, dims when muted; stops drawing when hidden, holds still with reduced motion. Mute / stop / end stay in the bar.
- Turn-taking: audit in docs/VOICE_ENGINE_AUDIT_20261128.md. `voice_vad_sensitivity` was never read and the help text promised 1.5 s while the code used 700 ms; both are now real (Pause before reply: quick 500 / balanced 700 / patient 1100 ms; sensitivity scales the speech threshold). Hold Space to talk (outside text fields): silence never ends a held turn, release ends it at once, an empty hold sends nothing; pressing while the reply speaks interrupts. Stop/interrupt fades the voice over 60 ms; a replacing sentence never fades so voices never overlap. Deferred: partial transcripts (CPU contention with the model on this machine) and Silero VAD (needs a download approval).
- Read aloud voice list: flat rows, Voice heading, selected state, Preview plays the local sample.
- Data controls (new Settings page): real sizes per kind of data (Conversations, Images, Image previews, Attachments, Voice cache, Edit cache, Logs, Backups, Models — models not in the total) with free space; Voice cache can be cleared (reuses prune_voice_cache, keeps previews and audio playing now); folders open only for known keys. Archive chat (chat menus, Undo toast) keeps every message and hides it from Recents; archived chats can be opened and restored from Data controls. Export all; Delete all moves to Recently deleted (restorable); Empty Recently deleted is the only permanent erase and says so. Archive is stored like pins (intelligence_meta 'archived_chats'), so no schema change.

## 2026-11-28 — Live Voice accuracy: beam 5 + reply context, speech note, partial transcripts
- Measured offline (162 Kokoro clips, close / noisy / far, never played aloud; large-v3 q5_0 on the RTX 4060):
  English WER greedy 2.95%, beam 5 2.88%, previous-reply context 2.61%, beam 5 + context 2.01% (median 529 -> 589 ms).
  Hindi CER 7.78% -> 7.41% with beam 5. Adopted: the final decode on GPU uses beam 5 and the end (300 chars) of the
  assistant's last reply before the vocabulary prompt; a transcript that only repeats that reply is dropped.
- Full-precision large-v3 (downloaded with the owner's approval, sha256 64d182b4...d1e2): English 2.07%, Hindi 7.04%,
  +30 ms, but 3.1 GB of VRAM instead of 1.1 GB with the chat model loaded. Not adopted; file kept in Models/Whisper/download-20261128.
- Silero VAD in whisper.cpp: English 2.14% (worse), p90 945 ms. Not adopted.
- The chat model is told its Live Voice input is a speech transcript that may contain misheard words (live_voice.SPEECH_TRANSCRIPT_NOTE).
- Partial transcripts (Live Voice only; setting "Full transcript"): greedy pass on the warm GPU server, median 294 ms.
  They start only while the tail of the audio is voiced and only when the expected time fits the pause that sends
  the turn (budget = pause - 210 ms), so the final never queues behind one. Any overlap stops them for the session.
- Remaining gap to cloud voice assistants: they hear audio directly in one large model; ours is speech -> text -> model.

## 2026-11-28 — Live Voice: the chat model can hear the turn (Gemma 4 E4B, owner: "install it in app ill test there")
- Gemma 4 E4B Q4_K_M + mmproj-gemma-4-e4b-it-F16 (Models/Chat) is selectable as a chat model (family gemma4 -> GEMMA).
  When it is the chat model, its speech projector is loaded with it (`audio_projector_for`, `start(audio_projector_path=)`);
  projector_path stays the vision-job marker. `voice_engine: whisper_chat` turns this off.
- Whisper still writes the transcript, history, routing and commands. The turn's 16 kHz WAV is staged with the transcript
  (`stage_voice_audio`) and attached only to the last user message that contains it, fresh (< 180 s); 30 tokens/s are
  reserved in the prompt fit. A refused audio request is resent as text (`voice_audio_fallback` in diagnostics).
- Gemma 4's template thinks unless `enable_thinking` is false (first app-path run: 157 hidden tokens, no answer):
  `ModelBehavior.thinking_switch` keeps thinking off except Deep/high.
- Verified through the app's own runtime code (synthetic clip): load 8.8 s, audio attached (+~200 prompt tokens).
  Not yet verified: a full answer after the thinking fix in the app path (stopped: game running, 3.6 GB RAM free), a real
  spoken turn, Gemma + warm Whisper together on the GPU, reasoning quality versus the 9B/20B models. Vision with Gemma as
  the chat model still uses Qwen3-VL (its projector names itself "Source", so the own-vision pairing does not match).

## 2026-11-29 — Gemma 4 E4B for the Assistant and Live Voice, Qwen3.5-9B for typed chat
- Owner: "gemma e4b model for assistant only and qwen 9b for chat"; then asked for the option closest to an
  audio-native voice mode. Chosen: every voice conversation (Assistant page, Assistant call, Live Voice in a chat)
  uses the setting `assistant_model` (Gemma, which hears the audio); typed chat keeps the chat model (Qwen3.5-9B).
- `EngineManager.voice_chat_model` / `_voice_model_for`: while `voice_session_active`, a request for the default chat
  model goes to the voice model; explicit other models are untouched. The Live Voice preload now swaps to it.
  Assistant planner and email drafts name it (`assistant_actions.assistant_model_kw`); small helper calls (name repair,
  intent classify) use whatever is loaded (`loaded_model_kw`) so they never swap.
- Cost: one swap of ~9 s when Live Voice starts (overlaps Whisper warm-up) and when typed chat resumes.
- Next: Hindi on-screen transcript corrected by Gemma after its reply (no added latency).


## 2026-11-29 — Snappier Live Voice turns, a clear start and end, and Stage 0 audit
- Measured (stt-profiles, last 200): Whisper waited on the global model lock p95 1.8 s / p99 6.0 s although a warm
  CUDA whisper-server needs no memory; turns ran p95 17.8 s / p99 71.6 s because steady room sound kept the energy
  endpoint "voiced", which left the next turn on "Waiting for the previous microphone turn".
- Decision: a warm Whisper server transcribes without the lock (prewarm still takes it); inside a turn, sound below
  20 % of the speaker's own peak is a pause; hands-free turns stop at 30 s (push-to-talk while held is never cut).
- Owner: the orb felt raw with no start or end. Decision: the orb grows in with a connecting arc, ripples once and plays a
  quiet rising two-note tone when the microphone is really listening, and on end plays a falling tone and shrinks away
  while the bar says "Voice ended" (380 ms). The tones are synthesized locally (no audio files), short and quiet so the
  endpoint never takes them for speech. A labelled End button replaces the bare X.
- Stage 0 of the ChatGPT-class brief: five measured documents in docs/stage0/. Ranked next work: stable cached prompt
  prefix (cache_n is 0 on every turn), narrow the global resource_lock (30 s+ pre-request stalls), navigation while
  answering, attachment-only send.

## 2026-11-29 — Faster first word, one copy at a time, desktop polish (owner: "continue non stop")
- The cache finding in Stage 0 was wrong: reuse happened on about a third of turns. The real misses were a prompt
  that opened differently for plain and coding/writing questions, and the first reply after a model load. Both now
  open with `shared_prompt_head()`, and a warm load pre-reads it (d7cec52). turn_trace names the model, the lock
  wait and the load time for every request.
- Not done, by choice:
  - Narrowing the lock waits for leaseWaitMs evidence.
  - Streaming deltas would be wrong for merged multi-part answers.
  - Skipping the Hindi retry would trade transcript accuracy for speed.
  - Starter chips: the owner kept a minimal home.
  - A tray menu is a new always-on behaviour for the owner to decide.
- One Offline Studio per data folder (2e70b37). A second launch used to run `stop_orphaned_helpers` and kill the
  first copy's model servers.
- Navigation while answering needs its own design: the reply flow is bound to `self.current` (71 uses), and
  callbacks drop other-chat events.

## 2026-11-29 — Live words, a faster first word and talking over the answer (owner video)
- Owner asked for words on screen while speaking (like dictation), replies as quick as a live voice call, and a
  working voice interrupt. Measured on the owner's turns: ~0.7 s pause, ~0.65 s Whisper large-v3, ~1.0 s
  `ensureMs` before Gemma started, ~0.3 s prefill.
- `ensureMs`: `audio_projector_for` read the whole GGUF metadata of the model and projector before every request
  (1.04-1.2 s for Gemma 4, also on typed chat). It is now cached by file size and mtime (0.2 ms).
- Partial transcripts may now delay the final by up to 350 ms (`PartialTranscriptPolicy.OVERLAP_MS`), start at
  0.6 s of audio, and stop only after 3 overlaps while slower than the budget. With large-v3 the old
  "never delay the final" rule showed no words at all. The Assistant screen's voice bar shows them too.
- Speculative final: after 0.35 s of quiet the final decode starts on the audio so far (warm GPU server only).
  It is used only when nothing was said after it, so the text is the same decode; otherwise it is dropped,
  never cancelled (cancel stops the warm server).
- Barge-in: the leakage coupling could rise while the person spoke over the answer (owner session: 0.4 -> 2.0),
  raising the bar against their own voice. It now rises at most 15 %/s. A soft trigger (1.15x the leakage
  the playback explains, 300 ms) pauses the answer and BargeInConfirm stops it only if speech continues
  (settle 220 ms, 150 ms voiced). A false soft trigger is a pause of about 1.2 s.
- Not changed, owner's setting: Whisper large-v3 (turbo is ~0.25 s vs ~0.65 s; Hindi accuracy to be compared
  first).

## 2026-11-29 — Owner's two call recordings: unspoken answers, a doubled reply, a slow wake word (20261129k)
- Assistant call: Gemma's plan took 6-8 s, but `_voice_assistant_follow` waited only 4 s, so the call went back to
  listening, the answer was never spoken, and the 8 s wake follow-up window closed the call. It now waits up to
  60 s while planning (15 s while running; music 9 s and screen 150 s are unchanged).
- A recording left open from before the reply blocked the next turn behind the 15 s "Starting microphone" retry,
  and the first words were lost. `startLiveVoiceInput` now drops a stale recording when no transcription worker
  is running and the session is not listening.
- Capabilities answer: it hit the length limit, then Gemma restarted the answer in the continuation, and
  `merge_continuation` joined both copies. Now a continuation that starts like the draft keeps only the text after
  the draft's last words. If it never reaches them, it is dropped. In voice mode, CAPABILITY_SPOKEN asks for 3-4
  sentences with no Markdown. Inline "###" is no longer read aloud (C# and F# are kept).
- "Speak out loud what I asked you" was planned as read_clipboard. Clipboard steps are now dropped unless the
  request names the clipboard or copy/paste. "Say that again" or "I didn't hear you" repeats the last voice reply
  (15 min).
- "Hey Studio" took four tries. Noise ran into the phrase, the 7 s burst was cut with the phrase in the middle,
  and the single pending slot kept only the newest burst. Now three bursts are queued, cut-off bursts are dropped
  first, and queued bursts after the phrase go into the command. For bursts of 6.5 s or more, "hey/ok studio" is
  also accepted mid-burst, but only if the unprompted second listen hears the phrase too.
- Not verified with the owner's real voice: everything was checked by unit tests and the live bundle, not by a
  real call. Speaker output stays off (internal testing only).

## 2026-11-29 — Seamless voice and dictation (owner video, second pass)
- Dictation after New chat or the Assistant stayed on "Loading…" and then produced no text. The backend still
  named the previous chat, so the page dropped its own dictation events. Now the page's dictation owns its voice
  events until completed, error or idle. Capture also starts immediately instead of waiting for the backend echo,
  which had lost the first words.
- Live Voice turns sat on "Searching…" for 3-4 s even for a greeting, because local research ran first. In voice
  mode, research now runs only when the turn needs the web or mentions documents, files or notes.
- The per-message "Preparing voice…" player showed during Live Voice. It is hidden there now: the call speaks the
  reply itself. Between turns the call reads "Listening" once the models are prepared.
- Rejected `--swa-full` for Gemma. After the first request, prefix reuse already works without it, and it costs
  about 120 MB of VRAM.
- Engine messages now say Offline Studio, not Offline GPT.

## 2026-11-29 — Live Voice speaks word by word, survives a bad turn, and the app is snappier
- "Good morning." answered with "Good morning." was stripped as a prompt echo, left nothing to show, and ended
  the call ("The local response did not finish"). A short social reply (4 words or fewer, not a question) that
  repeats the user is a greeting back now. A repeated request is still treated as an echo.
- One failed turn no longer ends Live Voice. The turn is dropped and the microphone reopens. Only three failures
  in a row surface the error.
- The reply text in Live Voice is revealed whole word by whole word, in step with the spoken position. Speech
  reports the streaming id, and a finished reply keeps that id as requestId, so both ids are matched.
- Kokoro (int8, CPU) runs at about RTF 0.85 here, and more threads did not help. The speech worker now keeps two
  sessions and synthesizes two chunks at once; playback stays in index order. Measured: 18.1 s of audio in 8.6 s
  (serial would be about 15 s), which removes the silences between sentences.
- GPU batch/ubatch is 512 for both models. Measured on the RTX 4060: Qwen prefill goes from about 930 to about
  1,630 tokens/s, and Gemma first token from about 500 to about 250 ms, for about 80 MB more VRAM.
- After Live Voice ends, the typed-chat model (Qwen) reloads in the background. Before this, the first typed
  answer after a call waited about 11 s for the swap.
- Live tests in the app then found and fixed: while speech was still loading it reported length 0, which showed
  the whole reply and then snapped back to the first word. The reveal also used a fraction of a speech length
  that keeps growing, which made the text flicker. Both are fixed: the reveal now uses absolute spoken
  characters, and nothing is shown until the voice starts (6 s fallback).
- While another app plays sound, the music gate drops turns that do not start with "Hey Studio". This is by
  design, but the bar gave no sign of it. It now says: Sound is playing · start with "Hey Studio".
- Measured live on 20261129r (synthetic microphone, muted output): the voice starts 0.5-0.9 s after the user
  stops speaking, with no gap over 150 ms between chunks in a 31 s answer.
- Open: the first Live Voice turn still waits for Gemma to load after Whisper (about 5-8 s under memory
  pressure). The two models are loaded one after the other on purpose, so that Gemma's VRAM fit sees the memory
  Whisper uses.

## 2026-11-30 — Models load memory-mapped and give back host RAM after loading (20261129s)
Owner chose "Model swaps and RAM" from the improvement list. Measured on the 16 GB PC with the RTX 4060:
- Before: during a Live Voice call only about 1.0 GB of RAM stayed available (5.0 GB idle). Gemma 4 E4B puts all
  43 layers on the GPU, but it keeps its 2.7 GB per-layer embedding table in host memory. The old rule loaded
  models unmapped (`--load-mode none`) on PCs with 18 GB or less, so that table was private memory, which
  Windows can only push out to the page file.
- Now: with any GPU offload the model is memory-mapped. 1.5 s after it is healthy, the app calls
  EmptyWorkingSet on llama-server (`trim_process_working_set`). Those file-backed pages move to the standby
  list (they count as available, and are re-read from cache without disk writes). Only the rows a prompt
  touches come back.
- Standalone, same flags: Gemma's RAM cost went from 2.9 GB to about 0, and Qwen3.5-9B's from 1.0-1.2 GB to
  0.2-0.75 GB. Generation speed was the same (Gemma 49-59 tok/s, Qwen 41 tok/s), and Gemma loads in 4.2 s
  instead of 6.7 s. Without the trim, a mapped Qwen keeps a 5.1 GB working set, so mapping alone is worse.
- Live on 20261129s (synthetic microphone, muted output): during the call 4.1 GB stays available (was 1.0 GB).
  After the call Qwen is back, with 5.0 GB available. Qwen holds 0.49 GB after two typed answers. The typed
  first word comes 0.71 s after send, and a voice reply 0.66 s after the user stops. Each load briefly dips to
  about 0.5-0.6 GB available while the file is read, and recovers within about 5 s.
- CPU-only loads keep the profile's mode: there, every layer is read on every token, and trimming would only
  cause page faults.
- Open: the first Live Voice turn waits for Qwen to stop (about 0.5 s), then Whisper (about 2.5 s), then Gemma
  (5.5-8.2 s in the app), one after the other. Gemma's own log: weights done at 4.7-5.0 s, then the audio
  projector and warm-up at 8.1-8.2 s. Standalone the same load takes 3.7-5.1 s, with no consistent difference
  from --no-warmup (first audio turn 0.73-0.91 s either way), and pre-reading both files into the cache did not
  change the in-app time. The extra cost comes from running at the same time as a call. Only loading Whisper
  and Gemma together would shorten it, and that changes the "Whisper first" VRAM rule above.

## 2026-11-30 — Live Voice loads Whisper and Gemma together; spoken-reply cancel; sweep fixes (20261129t, 20261129u)
Owner asked: is Qwen slowing the app down, should Whisper or the voice model change, could Live Voice be
speech-to-speech and full duplex, and test the app rigorously.
- Overlapped load (20261129t): when Live Voice starts, the chat model loads while Whisper is still loading.
  `_overlap_chat_load` caps Gemma's `--fit` at (free VRAM settled before Whisper) minus (Whisper's measured size,
  in `whisper_vram.json`) minus the normal fit margin, passed as `--fit-device-limit`. Gemma gets the same budget
  as when it loaded after Whisper. It does not overlap when no Whisper size has been measured yet (the first
  start runs in the old order and records the size), when a chat model is already loaded, or when the cap
  would be under 1 GB. Live, synthetic microphone with muted output: Gemma starts about 0.7 s after Whisper, and
  the first reply arrives 5.75 s after the user stops (was 7.5 s in the old order, 8.2 s originally). It decodes
  at 52-66 tok/s, so every layer is still on the GPU. The second turn takes 0.84 s.
- After the voice model loads, if no turn is running yet, the shared ~1000-token prompt opening is read once
  (`prefill_prompt_head`), so the first reply reuses it instead of reading it (about 1 s on Gemma).
- Qwen stays for typed chat. On our 37-question eval Qwen3.5-9B scored 37/37 and Gemma 4 E4B 35/37, including one
  made-up fact. Qwen is no longer resident during a call (see the memory-mapping entry), so it does not slow
  voice. Typed first word: 0.71 s.
- Whisper large-v3 stays. large-v3-turbo was faster but misheard more speech recorded far from the mic. Accuracy
  is not traded for speed.
- Speech-to-speech/full duplex (Moshi-style, PersonaPlex, Nemotron VoiceChat, Haru) is not adopted. The ones
  that exist are English-first. They need 16-24 GB of VRAM or more, or lack tool calls, or both, and the owner
  needs Hindi plus Assistant tools on an 8 GB GPU. Live Voice keeps its streaming pipeline: Whisper, then the
  chat model, then Kokoro sentence by sentence, with barge-in.
- Spoken-reply cancel (voice_runtime): when a turn is interrupted, the controller sends `{"action":"cancel"}`
  to the Kokoro worker. The worker sets `RunOptions.terminate` on the running ONNX synthesis and drops queued
  requests for that id. Before this, the answer to an interruption waited for the stale sentence to finish
  synthesizing (bench: next answer 11.6 s → 1.6 s).
- Spoken math: "2 + 2 = 4" is read as "2 plus 2 equals 4" (only between digits, so dashes in words and "x" stay).
  A leading "Calculation:" label is not read aloud.
- Real-app sweep fixes: a floating action menu whose anchor scrolled out of view stayed on screen over other
  content. It now hides on Base UI's `data-anchor-hidden`. After a half-screen snap the sidebar stayed collapsed
  at full width; now a sidebar that a narrow window closed reopens when the window is wide again, while a
  collapse the user chose is kept. New chat did nothing while an answer was being written; it now explains why
  in a toast.
- Checked and left as is: barge-in stops speech about 0.75 s after real speech starts (pause-and-confirm, so
  coughs do not cut replies). A wrong count over a 4,000-character input is the model's limit, not an app bug.

## 2026-12-01 — Kokoro runs float convolutions; tool rounds keep the cached prompt; word-problem follow-ups (20261129v, 20261129w)
Continues the owner's "fastest possible live voice" request.
- Kokoro speed: the int8 `model_quantized.onnx` ran at about real time (RTF ~1.0) on the i7-14650HX. ONNX Runtime
  has no fast ConvInteger kernel and ConvInteger was 83% of the run time; more threads did not help. At load
  time the worker now rewrites each DynamicQuantizeLinear → ConvInteger → Cast → Mul chain (87 of them) as one
  float Conv with the dequantized weights and bias (`float_conv_model`, a wire-level protobuf rewrite, since
  `onnx` is not a frozen dependency). The result is cached in `UserData/cache/speech` as
  `kokoro-floatconv-v{n}-{size}-{mtime}.onnx` (written to `.partial`, then renamed; older versions removed).
  If conversion or loading fails, the worker falls back to the int8 model. Worker bench: "Four." 870 → 280 ms,
  "Two plus two is four." 1254 → 377 ms, same audio length. The two outputs are close (spectral distance
  0.13-0.17, against 0.56-0.91 for a different voice) and Whisper transcribes them identically. Costs: 244 MB on
  disk and about 300 MB more worker RAM. Warmup is 6.2 s on first use (conversion), then 1.8 s (int8 was 2.1 s).
- Tool rounds: the one-round RequiredTools note was appended to the system message in round 1 and gone in round
  2. That change sat about 1,700 tokens into a 3,000-token prompt, outside Gemma's sliding window (and Qwen's
  recurrent state), so llama-server re-read the whole prompt on both rounds (cache_n 0, ~1.1 s each). It now goes
  on the newest user message (`with_tool_note`), so round 2 reuses the shared system prompt.
- Measured and not adopted: `--swa-full` (a full-size KV cache for Gemma's sliding-window layers) let a far-back
  system change reuse 1,744 tokens instead of 1,252, and a history cut needed 420 prompt tokens instead of 912
  (144 vs 371 ms). It costs VRAM we need on the 8 GB GPU, and moving the tool note fixes the common case.
- Known and kept: when the user speaks before Gemma has loaded, the first voice turn does not get the prompt-head
  prefill (it would delay the answer); turn 2 onward reuses ~1,050 of ~1,200 tokens.
- Word-problem follow-ups (20261129w): live on 20261129v, the spoken follow-up "And if I also buy one more pen,
  how much change then?" was answered ₹298; the right answer is ₹305. It has no digits, so `numeric_word_problem` did not
  route it to the calculator and the model did the arithmetic itself. `numeric_follow_up` now treats a quantity
  question with a follow-up marker ("and if", "what if", "instead", "more", "also", ...) as a calculator turn
  when one of the last three user messages was a numeric word problem.
- Live on 20261129v: Kokoro used the float-conv model (cache file created on first warmup). After a barge-in, "2 plus 2
  equals 4" synthesized in 492 ms and its first audio was ready in 541 ms. A typed word problem on Qwen took 3.0 s;
  round 2 reused 1,478 cached tokens and read 121 (144 ms). In a voice word problem on Gemma, round 1 reused the
  583-token prefill and round 2 reused 1,775 tokens (100 ms). Both answers were right (₹323).

## 2026-12-01 — The wake listener no longer moves the Windows mic level, and it reopens the mic by itself (20261129x)
Owner: "Hey Studio" is not working, and the laptop's Microphone Array keeps dropping on its own to 51% or 30%.
- Cause of the level drops: the always-on wake listener opened the mic with `autoGainControl: true`. On Windows,
  Chromium's WebRTC AGC adjusts the Windows endpoint level itself. Measured read-only on 20261129w with only Offline
  Studio capturing: the level was 100% before the page reload, 90% six seconds after, and 84% a minute later. Live Voice
  and barge-in already opened the mic without AGC; the wake listener now does too. Lowering the Windows level was also
  the way the wake word went deaf: the tiny.en check still heard all 42 synthetic "Hey Studio" clips at 5% gain, but the
  segmenter gate (RMS ≥ 0.012) no longer cut bursts from quiet speech.
- The listener used to stay dead after a failed start or a disconnected mic (sleep/resume, a driver reset, another
  app taking the device). It also stayed dead when a heard phrase stopped it and the call then failed to open. It now
  retries with backoff (2, 4, 8, 16, then 30 s; `wakeRetryDelay`). A 5 s watchdog reopens the mic when audio stops
  arriving or the track is muted or ended (`alive()`).
- Not changed: the app does not force the Windows level to 100%. Other apps that use WebRTC with AGC (Chrome tabs,
  WhatsApp or Discord calls) can still lower it while they use the mic; the owner sets it back in Sound settings.
- Test-harness note: the synthetic-mic harness replaces getUserMedia until the page reloads. After a harness run the
  wake listener only hears the synthetic stream, so always reload the page after live voice tests.

## 2026-12-01 — One model for chat, Live Voice and the Assistant: Qwen3.5-9B with Whisper large-v3-turbo; voice turns always offer the calculator (20261129y, 20261129z)
Owner: Live Voice is for normal chats too, not only the Assistant, and Whisper + Gemma E4B + Qwen 9B do not fit
together. Owner's decision: keep Whisper turbo, drop Gemma, and make chat and Live Voice as fast as possible, accepting
some Hindi errors.
- Measured on the RTX 4060 Laptop (8188 MiB): Qwen3.5-9B alone uses 6167 MiB. With turbo beside it, 7061 MiB and
  101-181 ms per transcription. With large-v3, 7653 MiB and 341-682 ms. Qwen decoded at 39 tok/s in all three cases.
- Language check, synthetic Kokoro clips, language forced (character error rate): turbo hi 0.117, mr 0.174, median 273 ms;
  large-v3 hi 0.175, mr 0.111, median 617 ms. With auto-detect both sometimes wrote Marathi in Persian/Urdu script.
  Earlier far-field test: turbo 29-30/70 against large-v3 38-39/70 (near-field 59 against 60-61).
- Set in the owner's UserData config, not as an install default: `assistant_model` is empty (the Assistant and Live
  Voice use the chat model, so nothing swaps and nothing reloads after a call), and `voice_model_path` is the turbo
  file. Backup of the earlier config: scratchpad `config-before-qwen-voice-20261201.json`.
- First Qwen + turbo Live Voice run (20261129x, Temporary chat, synthetic mic, muted output): Listening 2.3 s after
  start; replies right (greeting, Paris, ₹323, ₹305). Time from the end of speech to the reply's first audio: 1.5 s for
  "capital of France", 4.7 s for the notebooks word problem, 3.4 s for its follow-up. The word problem lost 1.0 s
  because llama-server re-read all 1,744 prompt tokens (cache_n 0).
- Cause: Qwen3.5's chat template writes the tool list at the very top of the prompt, before the system prompt. A
  voice turn that added the calculator therefore shared no prefix with the plain turn before it, and the next plain
  turn re-read everything again. Live Voice turns now always offer the calculator first (`VOICE_TOOLS`,
  `voice_tool_list`), and the prompt opening is read with that same tool list when a call starts with the chat model
  already loaded (`prefill_voice_head`, from `preload_voice_chat`; 20261129y hooked it where it never ran, z fixed
  that) or after it loads for the call.
- Live on 20261129z, same run (plain, plain, word problem, plain, follow-up), end of speech to first reply audio:
  1.67 s, 1.49 s, 2.91 s, 1.04 s, 3.35 s (before: 1.7, 1.5, 4.7, -, 3.4). Every request after the first reused
  1,598-1,720 cached tokens, including the plain turn right after a tool turn. The first turn reused 628 and read 974
  (632 ms; the rest of the voice system prompt is built per turn). Answers right: Paris, ₹323, ₹305.
- Left as is: the tool call itself is about 43 tokens (1.1 s at 37 tok/s) before the calculator runs. Typed chat
  still offers tools per message (the same re-read happens when a typed chat switches between tool and plain turns).

## 2026-12-01 — Run diagnostics: every run writes a report that can be pasted to an assistant (20261129za)
Owner: "everytime i run the app it logs all things in diagnostics so i can copy and give it to you", to find and fix
problems from real use instead of guesses.
- Engine `RunDiagnostics` (`DIAG`) in `thread_diagnostics.py`. It lives there because the release only ships
  existing root modules. On by default; Settings > Run diagnostics turns it off (config `diagnostics_enabled`).
- Output: `UserData/diagnostics/runs/<YYYYMMDD-HHMMSS>_<session>/` with `summary.md`, `events.jsonl` (one JSON per
  line, linked by `trace_id`) and `run.json`, mirrored to `diagnostics/latest_run/`. Last 10 runs kept. summary.md is
  rewritten every minute, when the window goes inactive (at most every 30 s), on an uncaught error, on Copy and at
  exit, so a crash or kill still leaves a recent one. The next run reports an unclean previous exit; `native_crash.txt`
  holds faulthandler output for a native fault.
- Collected: every bridge call (`contracts.validate.OBSERVER`), Store methods (db), EngineManager loads and
  completions, worker `run()` (also the running task), startup steps. On the UI thread over 100 ms is a block and over
  16.7 ms a frame overrun. Off the UI thread, per-kind limits (1 s generic, longer for model, LLM and image work). A
  100 ms Qt heartbeat counts late beats; a watchdog thread catches gaps over 300 ms as freezes, with the UI thread's
  stack. RAM, CPU and helper processes are sampled every 5 s and nvidia-smi every 30 s; spikes are recorded with the
  screen and tasks. Errors from sys.excepthook (via fatal_handler), thread and unraisable hooks, WARNING+ logging, Qt
  warnings, bridge answers `{"ok": false}`, and page errors, rejections, render failures and console lines. Errors
  are grouped by type, place and message shape, with a count, first and last time, and up to 5 trace_ids. The last
  50 breadcrumbs (screens, control classes, state changes) are kept.
- Page side `frontend-source/src/diagnostics.js`: long tasks, bridge round trips and call bursts (15 per second;
  audio streaming excluded), JS heap, screens. Sent in batches every 3 s and on pagehide.
- Privacy: no message text, prompts, chat titles or call arguments. Log records keep their template, not their
  arguments (except the bridge contract checker). Clicks are named by tag, role and CSS classes, because button
  labels can contain chat titles (`Actions for <title>`). Exception messages are kept as Python or the page wrote them
  (cut to 400 characters), so they can name a file path. Local files only.
- Cost: a perf_counter pair and a dict update per timed call; one writer thread (1 s queue drain, 25 MB cap per run)
  and one watchdog thread (100 ms wake).
- CLAUDE.md (Documents) gained a "Diagnostic-Driven Debugging Workflow": read `latest_run/summary.md` first, then grep
  `events.jsonl` by trace_id.

## 2026-12-01 — UI-thread stalls from the first diagnostics report: image discovery, model headers, GPU reads (20261129zb-zd)
The first run report showed startup backend init at 8.5 s, mostly `Store.auto_discover_historical_images` (8.1 s),
then two UI freezes of 650-850 ms in `getAgentStatus` and `getModelStatus`, both inside `model_inspection.inspect_gguf`.
- Image discovery compared every generated file with every Library row, resolving both paths each time (167 files x
  382 rows, ~63 ms per pass). It now builds the set of Library keys once and adds each new key to it: linear work.
- GGUF header inspection (tens of MB of vocabulary, ~0.6 s for a multi-GB model) was redone on each status call after
  every launch or reload, for the chat model and again for the vision pair. `inspect_gguf` now remembers results per
  file identity (device, file id, size, write time, creation time) in memory and in
  `UserData/cache/gguf_inspection.json` (32 entries). Only files of 64 MiB or more: rewriting one at the same size within
  one write-time tick is not a real case, while small files (test fixtures) are always re-read. A changed identity
  re-reads; a set cancel event still raises; callers get copies. A thread at launch reads the selected chat model,
  vision model and projector, so even the first status call after a model change finds them.
- Model status ran nvidia-smi twice (~120 ms) on the UI thread for display numbers. `gpu_status_snapshot()` returns the
  last reading and refreshes it in a background thread when older than 10 s. Load, residency and Whisper placement
  decisions still call `available_cuda_memory()` directly.
- Measured outside the app with a warm cache: chat_status 1063 ms -> 5-30 ms, vision status 3 ms.
- Live on 20261129zb, second launch: startup.backend 8478 -> 468 ms, image discovery 8072 -> 146 ms, UI freezes 2 -> 0,
  getModelStatus no longer over 100 ms, getAgentStatus 921 -> 175 ms. The rest of that was the first import of
  agent_mcp (asyncio and the intelligence engine, ~150 ms), so the launch warm-up thread now also imports agent_mcp
  and intelligence_host after the headers (20261129zc). Neither creates Qt objects or threads at import.
- On 20261129zc getAgentStatus still took 237 ms at launch. Its intelligence state also runs `sd-cli --help` once per
  EngineManager to read image flags. Those flags are now kept per process (`sd_cli_capabilities`, keyed by path, size
  and write time) and read by the warm-up too, which reports itself as the `startup.status_warmup` span so the next
  report shows whether it finished before the first status call (20261129zd).

## 2026-12-01 — Diagnostics round 2: Library discovery off the UI thread, log warnings that were not faults (20261129ze)
Owner: "fix everything in the application with the help of diagnostics autonomously … keep improving".
- The only flag left on 20261129zd was `Store.auto_discover_historical_images` (150-230 ms on the UI thread at
  launch). The app's Store now runs it on a `library-discovery` daemon thread (`Store(background_discovery=True)`;
  tests and other callers keep the synchronous call). The Store lock is held only to read message and Library rows
  and to write the new rows in one batch; file checks, thumbnails and path keys run outside it, so UI-thread Store
  calls (chat list at launch) never wait for them. Existing Library paths are skipped before any work (path is
  UNIQUE, the insert was ignored anyway), but their thumbnails are still restored when deleted.
- app.log: "Vision projector mmproj-F16.gguf does not match Qwen3VL-8B…" 99 times, once per launch, because the
  matching projector was only kept in memory. The correction is now saved, only when the saved setting is that very
  mismatched file (a test's temporary engine or a setting changed meanwhile is never overwritten).
- app.log: 11 "Local GPT-OSS stream ended … [WinError 10053]". 10053 is our own socket close: Stop or a voice
  interrupt closes the connection after setting the cancel flag, and the reader's "done" can arrive before the loop
  checks the flag. That case is now an info line ("stopped by the user"); routing it to the cancel path would force-
  stop llama-server and reload the model. Real stream errors still warn.
- The first `getSpeechStatus` (82 ms, building the speech controller) now finds voice_runtime already imported by
  the launch warm-up.
- Checked, no change: the 337 ms freeze on 20261129zd had no Python frame (Qt native work while idle, 8 s before the
  window went inactive); turn_trace shows answers since 2026-11-29 at ensure 15 ms and first token ~200 ms.

## 2026-12-01 — Diagnostics round 3: workspace task collisions, Library list file checks, health check off the UI thread (20261129zf)
Owner: "fix everything in the application with the help of diagnostics autonomously … keep improving". From the
20261129ze run (382 min, tour + idle):
- 4 × "A workspace task is already running" on view changes. The sidebar reloaded its project list (a workspace
  job) on every activeView change, and workspaceRequest refuses any job while another is unfinished, so it and the
  page's own job refused each other. projectsList, projectDetails and remindersList (short reads under the assistant
  store lock) now never wait and never block (`WORKSPACE_QUICK_READS`, `workspace_task_running(bridge)` used by every
  "task running" gate). The sidebar loads projects once and on `studio:projects-changed`, which the Projects page now
  sends after every save, assign and delete (it used to send it only after delete).
- Opening the Library: `Store.get_library_images` 117-123 ms on the UI thread. Profile on a copy of the real
  database (164 images, 274 rows): ~10 stats and 3.5 path resolutions per row. Now one stat per image, one per
  thumbnail, and `resolved_path_key` (lru_cache) for alias grouping and duration matching; background discovery warms
  it after launch. Measured on the copy: warm 71 -> 28 ms.
- getModelStatus 393 calls, avg 27 ms on the UI thread: `chat_status` asked llama-server /health over HTTP (timeout
  1.5 s) on every poll. `_LocalLlamaServer.health_snapshot()` answers from the last result (max age 2 s), refreshes on
  a daemon thread, reports a dead process at once and never judges a new process by the old answer. Dev profile
  without a server: 2.2 ms per call. Other `_is_healthy` callers (load/answer paths, off the UI thread) unchanged.
- Live on 20261129zf: workspace refusals 4 -> 0, UI calls over 100 ms 5 -> 0, no bottleneck flagged. Two launches of
  zf showed `startup.backend` 2.6-3.1 s (ze 0.4 s), always about equal to `startup.status_warmup`, with the PC at
  0.4-0.7 GB free RAM while llama-server loaded and `Store.temporary_ids` waiting 201 ms at launch. Not yet explained,
  so zg measures instead of guessing: each App.__init__ phase is a span `startup.backend.<step>` (`startup_step`),
  and launch Library discovery starts 8 s after the Store (`LIBRARY_DISCOVERY_DELAY_S`) so it no longer competes with
  startup for the Store lock and disk. The model-load health timeout ("Private model health transport", expected
  while llama-server reads the model) is now an info line.

## 2026-12-01 — Any-PC plan started: code clean-up, processors without AVX2 (20261129zh)
Owner: "it should run on any pc laptop ... standalone ... configuring itself". Plan: docs/UNIVERSAL_PC_PLAN_20261201.md
(docs/ is git-ignored; the plan lives there with the stage-0 documents).
- U1, no behaviour change: padding blank lines removed from app.py (26,706 -> 10,400 lines), integrated_runtime.py
  (12,080 -> 3,799) and voice_runtime.py; each file was written only when ast.dump was identical (blank lines inside
  strings such as SQL were kept). The 43 `except Exception:pass` blocks in app.py now call swallowed(): the error is
  counted once per place in run diagnostics (source "swallowed") instead of vanishing.
- U2: the bundled chat engine (custom llama.cpp 0.5.0-dev a25c986) ships ONE ggml-cpu.dll compiled with AVX2/FMA/F16C
  (read from its ggml_cpu_has_* exports). Processors without AVX2 (many Celeron/Pentium/Atom laptops) would crash.
  model_library.cpu_has_avx2() (IsProcessorFeaturePresent 40) now routes every chat load, including image and audio
  models, to the official engine (llama-vulkan-b12780, 15 CPU builds) when it is installed; without it the load stops
  with a message naming the download, and Settings > Models recommends it ("needsCpuEngine").
- Measured for U4: the install is 2,831 MB, of which 1,804 MB is NVIDIA-only (cublasLt 643, Whisper ggml-cuda 543,
  image ggml-cuda 323, chat ggml-cuda 136, cublas 108, nvrtc 47). Core without them: 1,027 MB.
- U6 (same day): the first-run welcome has a "This PC" step between Look and Ready (only when the bridge can read
  hardware). It shows the processor, memory and what chat runs on, then the starter set for this tier in the order it is
  needed: the chat engine (when the PC needs it), the typed-chat model, the Live Voice model (hears speech) and speech
  recognition. Each row is Download / Use / In use from the saved settings. Downloads still ask natively per file; on a
  PC with nothing chosen yet, a finished download is put straight to its use (chat selection still asks). New model
  library op useAssistant sets assistant_model, only for an installed model that hears speech (with its vision part).
- U4 + U8 (same day): tools/make_release_zip.py writes two files: OfflineStudio-<v>-win64.zip for every PC and
  OfflineStudio-<v>-nvidia-pack.zip (model_library.NVIDIA_PACK, 8 files, 1.89 GB) to unzip into the same folder. Every
  engine (chat, Whisper, image) loads ggml-cuda.dll as a separate backend, so without the pack they run on the processor.
  nvidia_pack_installed() (false only for an installed folder missing a pack file) feeds hardware_tier: an NVIDIA PC
  without the pack is recommended for the processor, and Models and the welcome say what to add. U8 leaves out Qt parts
  the app never loads: *.debug.pak/.bin, Chromium locales except en-US.pak, Qt .qm translations, qml/ (161 MB). Loose
  top-level .md notes in Application are never packed (assistant_system_prompt.md is). Measured dry run: core 0.92 GB raw
  (was 2.83 GB). --stage DIR copies the exact core set for a launch test.
- Same day, owner saw a "cudart64_12.dll" box from sd-cli.exe while the core package was tested: app.quiet_child_errors()
  sets SEM_FAILCRITICALERRORS|SEM_NOOPENFILEERRORBOX at start, so no engine the app starts can show a Windows error box
  (it exits at once instead; the probe had waited out 10 s, a UI freeze). sd_cli_capabilities runs once per process
  under a lock and not at all without the NVIDIA pack; making an image without the pack says so before chat is unloaded.
  Follow-up: the owner then saw a "cublas64_12.dll" box during a suite run (test processes probe the real sd-cli and
  only app.py set the mode). quiet_child_errors() now lives in integrated_runtime and runs when it loads (app, tools,
  tests); tests/run_suite.py sets it for every test process. Checked: sd-cli without the CUDA folders on PATH exits in
  0.1 s with 0xC0000135 and no box.
- Same day, owner: "it should itself configure in what system it is installed" (like LM Studio / Ollama). A chat
  model whose engine dies while loading (missing or broken GPU driver, unsupported card) is retried automatically:
  bundled engine on the graphics card -> Vulkan engine (when installed, text-only models) -> processor. The route that
  worked is kept per model for the session, so the next load goes straight to it; other models still try the card
  first. Only "engine stopped while loading" retries; missing files, cancel and memory errors do not.
- Same day, owner: "no why optional nvidia ... our offline studio application should be capable in running on all the
  windows systems". U4's separate pack is gone: tools/make_release_zip.py writes ONE OfflineStudio-<v>-win64.zip with
  the NVIDIA libraries, the Vulkan chat engine (Models/Engines/llama-vulkan-b12780, only what llama-server loads: its 15
  CPU builds, ggml-vulkan, mtmd, 25 files, 0.09 GB) and msvcp140_codecvt_ids.dll for the image engine; it stops if any
  of them is missing. Measured: 1,617 files, 2.90 GB raw, 1.76 GB zip (GitHub limit 2 GiB). The packed engine started
  from the zip contents alone with only System32 on PATH (--list-devices: RTX 4060 and Intel graphics over Vulkan).
  So a PC gets the CUDA engine on NVIDIA, Vulkan on AMD/Intel graphics or a CPU without AVX2, and the processor
  otherwise, with no extra download; nvidia_pack_installed() now only catches a damaged install (message: reinstall).

## 2026-12-01 — Phase 6: installer, runtime bundle, CI and draft-release workflows
- Owner asked for an Inno Setup installer and GitHub Actions (CI on push/PR; release from v* tags or by hand, as a
  DRAFT only, with SHA256SUMS.txt), built and tested locally, nothing pushed, tagged or published.
- build/installer.iss + tools/build_installer.py: OfflineStudio-<v>-Setup-x64.exe, per-user (PrivilegesRequired=lowest,
  %LOCALAPPDATA%\Programs\OfflineStudio), lzma2/max solid (2.3 min, 1.32 GB for 2.9 GB raw). Setup never writes
  UserData and never uninstalls it or downloaded models; the uninstall asks (default No, silent never deletes).
  UserData is created so the app keeps data there; an old portable folder with data inside Application is left as is.
  Start Menu shortcut, optional desktop shortcut, Add/Remove Programs entry. Staging uses hard links and a short folder
  (ISCC cannot read paths of 260+ characters; the first build failed on that).
- Upgrade test found a running copy ignored the Restart Manager, so setup aborted (safely). The app now closes on
  WM_ENDSESSION through the close-button path without the "stop the task?" question (SessionEndFilter), and
  CloseApplications=force ends what has no window (QtWebEngine helpers).
- The engines, NVIDIA/Vulkan libraries and voice data are prebuilt (no recorded source), so the release workflow builds
  the app with PyInstaller and adds tools/runtime_bundle.py's archive, pinned by size and SHA-256 in
  build/runtime.lock.json; install refuses a different archive, paths outside the folder and overwriting built files.
  requirements-build-windows-py312.txt pins the build environment's exact versions. tests/run_suite.py now exits 1 on
  any failure so CI fails.
- Measured (same day): installer 1.32 GB (lzma2/max, 2.1-2.3 min). Tests on scratch folders, never the owner's
  Programs folder: fresh install (UserData created, Start Menu, Add/Remove Programs 1.1.0); upgrade 1.1.0 -> 1.1.1 over
  a running pre-fix copy (force-closed, as expected) and 1.1.1 -> 1.1.2 over a running fixed copy (it closed itself,
  "normal exit" 1 s after setup asked); every planted chat/image/model/engine file byte-identical, 0 files lost, stale
  page files removed; silent uninstall kept UserData and downloaded models, removed program, shortcut and entry;
  reinstall onto that data reopened it. Release rehearsal: the plain "Offline GPT.spec" PyInstaller build (2.6 min)
  makes no file outside the release set; the other 127 files (2.26 GB: engines, CUDA, Kokoro data, Vulkan engine, UCRT
  forwarders) are runtime bundle runtime-6715446f2a71 (1.47 GB zip, Releases/, not uploaded). Build + bundle = the
  same 1,617 files; its installer installed, all four engines started, the app opened in 540 ms with no errors.

## 2026-12-01 — Public CI, first-run fixes and the 1.2.0 release (20261129zm)
- Owner approved: runtime bundle uploaded as pre-release runtime-6715446f2a71 (never Latest), main pushed, CI watched,
  release-windows.yml dispatched. CI on GitHub needed: Python 3.12.10 (newest 3.12 with a Windows build), a long-form
  TEMP in run_suite (runners use the 8.3 name C:\Users\RUNNER~1, resolve() expands it), command_risk accepting a
  folder named through its short name (product fix), node from PATH in two tests, an empty/partial agent test result
  read as no result. Failing files' full output now goes to unit-suite-summary-failures.txt for CI.
- A first run in a clean demo profile (diagnostics) found: the default GPT-OSS 20B was warm-started at launch (free RAM
  383 MB) and the switch to the welcome's recommended model then took 49 s; the sd-cli probe froze the window 900 ms;
  assistantPlan reported every ordinary chat message as ok:false (a bridge error in diagnostics). Fixed: the launch warm
  start waits while the welcome is pending (ui_welcome not done and no chat message, the page's own rule) and runs when
  the welcome is finished; the probe runs on its own thread first; no card is ok:true. Re-checked on zm with a fresh
  profile: no model loaded, 0 freezes, no errors. Real profile on zm: backend 444 ms, 0 freezes, no errors.
- The first release run stopped adding the runtime bundle: the runner's Python ships UCRT forwarders the build PC's
  does not. runtime_bundle keeps the build's own copy of Microsoft C runtime files only (api-ms-win-*, ucrtbase,
  vcomp/vcruntime/msvcp/concrt 140) directly in Application/; any other existing file still stops the install.
  That run's disk at the peak: C 28.1 GB free, D 144.5 GB free (the 14 GB worry did not apply).
- README rewritten for 1.2 with six screenshots from the demo profile (docs/ is ignored; the reviewed files were added
  explicitly). Release notes written from the DECISIONS entries since v1.1.0.

## 2026-12-01 — Closing the gap with online assistants (1.3 work)
- Owner asked for ten gaps against online assistants, one by one. A code survey first found several already exist:
  Think/effort, Canvas (side panel), automatic web search (Internet access: Automatic is the default), per-project
  memory with automatic memory, starters, export with PDF and the global summon hotkey. Those are verified, not rebuilt.
- In-app update check (opt-in network feature, off by default): Settings ▸ Desktop & startup ▸ Updates shows the
  version, Check now and Check automatically (daily at most, a minute after start-up). One GET to the public GitHub
  releases API with a generic User-Agent; it only reports and links this project's release page, the person installs.
  Internet access = Never blocks both checks with no connection. APP_VERSION in integrated_runtime.py is the version;
  the release workflow refuses a tag that differs from it. Optional code signing in the release workflow runs only when
  the repository has WINDOWS_SIGNING_PFX_BASE64/PASSWORD secrets (app exe before packaging, Setup.exe before checksums).
- Long chats: the history window (token_stable_history_window) trimmed old turns with no trace, so a long chat forgot
  its opening; only turns cut by the final budget step got the one-line digest. Every trimmed turn now feeds the
  digest (at most 800 characters, counted in the budget; it changes only when the window jumps, so the cached prefix
  holds between jumps). chat_context stays 4096. The page mounts the latest 80 messages of a chat and adds 80 more per
  "Show earlier messages", keeping the reading position; a search jump to an older message shows the whole chat.
- Spreadsheet analysis ("code interpreter"): a CSV/XLSX question used to see only a text excerpt (3,800 characters of
  RAG), so totals over a real sheet were guessed. read_table loads the sheet (cells placed by their column reference,
  numbers parsed from 1,234.50 / $12 / (40) / 12%, up to 200k rows); the chat calculator gets bounded native table
  helpers (total, average, count_by, sum_by, top, where=...) and the sheet's schema; count/total/ranking questions must
  call it first. Still no exec, imports, files or network, and no new dependency (no pandas). 200k rows group in ~25 ms.
- Automatic web search on fresh installs: Internet access defaults to Automatic, but research_provider defaulted to
  none, so a new install could only read pasted links while the setting promised searching when needed. The default
  provider is now the built-in web search (local engine when present, else DuckDuckGo Lite, news and Wikipedia);
  Before searching stays Ask each time, and the start-up engine warm-up never runs when Internet access is Never.
  Existing configs keep their own provider. Verified already present, not rebuilt: Think effort per chat, MoE models
  with CPU expert offload, side-panel previews, voice endpointing, automatic memory (AUTO_MEMORY on by default).
- Phone access on home Wi-Fi (opt-in, off by default): Settings ▸ Desktop & startup ▸ Phone serves a small chat page on
  this PC's private address only (RFC 1918; documentation/CGNAT ranges refused). A phone pairs with a 6-digit code
  (5 wrong tries lock for a minute); HttpOnly SameSite=Strict cookie plus an X-Studio header (CSRF); Host header must be
  the served address (DNS rebinding); strict CSP; bodies, messages and lengths bounded; a new code signs every phone
  out. Replies run on the PC's loaded model through the engine lease (they queue behind a PC answer). It is LAN-only,
  so Internet access = Never does not switch it off. Phone chats stay in the phone tab (not saved on the PC) and request
  content is never logged. New package companion/ (not a root module), added to the spec and release_inplace lists.
- Phone server fix: a 401/403 sent before the request body was read made Windows reset the connection (the phone saw a dropped connection, about 1 run in 5 of the test). The body is now read first, up to the 64 KB limit.
- Message queued during an answer: Enter while an answer is being written used to do nothing. A plain-text message now waits above the box ("Sends when this answer finishes") and goes when the answer ends; Edit takes it back, and switching chats drops it. One at a time. Attachments, uploads and composer tools still wait for the normal send.
- Tray icon always there (on by default; Settings ▸ Desktop & startup ▸ Tray turns it off): Open, New chat, Voice conversation, Quit. It is the same icon long-reply notifications use. The wake-word and Live Screen icons stay separate privacy indicators.
- Recordings, transcribed on this PC (first distinctive 1.3 feature): attach a voice memo, lecture, meeting or video (MP3, M4A/AAC, WAV, FLAC, WMA, Ogg, MP4, MOV, MKV, WebM, AVI, WMV; also "Transcribe a recording" in the + menu). The bundled Qt Multimedia FFmpeg plugin decodes it (no new dependency). The local Whisper server transcribes it in ~2-minute pieces cut at the quietest moment near each boundary, with progress and Stop, and per-request no_timestamps=false (the shared server keeps --no-timestamps for voice latency). A timestamped transcript is saved under generated/transcripts, the normal document path answers the question (or summarizes: points, decisions, action items, open questions), and the answer carries the transcript file. Up to 4 hours. A file the decoder cannot read fails after 20 s of no audio (Qt gave neither an error nor "finished" for a corrupt MP3). Measured here: 33 s of speech in 57 s and 123 s in 144 s, both including a cold Whisper load while the chat model held the GPU; words were exact on synthetic speech. New package recordings/.
- Network activity ledger (second distinctive 1.3 feature): Settings ▸ Internet & privacy shows, in one line, whether anything left this PC in the last 7 days ("Nothing has left this PC…" or "N trips … to M places"), with details: host, reason (Web search, Update check, Model download, YouTube search), process, count, time; Refresh and Clear. Two observers so it does not rely on each module reporting: a Python audit hook (socket.getaddrinfo/connect, the connect right after a lookup on the same thread folds into the named entry) and a 5 s psutil sweep of every child process (web engine, model servers, helpers). Loopback, home-network, link-local and multicast addresses are never recorded; only host/IP, port, times, purpose and process name are stored (no URLs, queries or content), 30 days, at most 5000 entries, in network_ledger.jsonl. It proves, it does not block (Internet access does that). The contract test also caught trayCommand missing from the event contract (added). New package netwatch/.
- Diagnostics round after installing zo (run 7adfb873): Unload (status menu, Free up memory) froze the window 3.7 s because `_LocalLlamaServer.stop` waited for taskkill on the UI thread; it now forgets the engine at once and ends the process on a helper thread (`stop(wait=False)`), and `start()` and the image/vision handoff wait for that thread, so two engines never hold the GPU. Starting the wake word / Live Voice froze it 3.2 s in `QProcess.start` for the speech worker (186 MB RAM free at the time; Windows creates processes slowly under memory pressure); the worker is now created by `voice_runtime.background_process_class()`, a QProcess-shaped object whose process creation, pipe reads and writes run on helper threads and whose signals arrive on the UI thread. Real Kokoro warm-up through it: 2.9 s, 0 ms on the UI thread.
- Phone chats are kept on the PC (third distinctive 1.3 feature, like a signed-in assistant's history across devices, without an account or a cloud): each finished phone exchange is saved into the PC chat history, one PC chat per phone conversation, titled "Phone: <first question>", and the sidebar refreshes (open chat updates live). On by default while phone access is on, with Settings ▸ Desktop & startup ▸ Phone ▸ Keep phone chats on this PC to turn it off (config phone_save_chats). The phone page now remembers its chat across reloads (its own browser storage) and sends a random conversation id (1-64 letters/digits/-/_ checked on the PC); cancelled or failed answers are not saved; saving never breaks the phone's answer. PhoneAccess with port 0 now keeps the port it got.
- Chat window per model, up to 16k (owner 2026-12-02: "proceed with the second step" lifted the fixed 4096). The window is the largest of 16384/12288/8192/6144/4096 whose attention cache fits 640 MiB, read from the GGUF layout (model_runtime.chat_context_for): Qwen3.5-9B keeps attention memory on 8 of 32 layers (32 KiB/token, 16k = 512 MiB), gpt-oss 24 KiB, Gemma 4 E4B 28 KiB (the inspector now keeps the sliding-window pattern; cache key 'v2|'), dense Qwen3-4B 144 KiB so it stays 4096. Free memory still lowers it: balanced needs 2 GiB free graphics memory (else 4096) or, processor-only, 8 GiB free RAM; short commit headroom falls back to 4096 instead of failing. chat_context is now a ceiling (default 16384; a saved 4096, the old fixed value, becomes 16384 once, marked chat_context_v2). Prompt planning, document reasoning and web evidence use the loaded window (EngineManager.expected_chat_context). Measured with the bundled engine on the RTX 4060: 4k 6478 MiB / 16k 6861 MiB (+383), answer 39.5 vs 37.7 tokens/s, 12,765-token prompt read in 7.2 s at ~2000 tokens/s, a fact from its first line recalled. Installed zq: loaded with -c 16384, 7.1/8.2 GB with Whisper, no errors.
- Web search audit (owner 2026-12-02: does it gather all the information like ChatGPT, Claude, Gemini?). Eight generic questions through the real pipeline (temporary workspace): every one found and read relevant pages in 2-11 s (6 pages standard, 10-12 deep, 3-12 searches), but the model saw only ~3.5k characters of page text (5.2k budget incl. a ~1.7k instruction preamble, at most 1,100 characters a page, cut mid-sentence). Evidence is now sized to the window (16k: 16.2k standard / 21.6k deep characters, pages give twice the text: 10 paragraphs, 4,800 characters), excerpts end at a sentence, and pages up to 6 MB are read (2 MB refused Tom's Guide and Google Store). Same eight questions after: 11-25k characters, 5-16 sources in context, key facts present 40/45 vs 30/45 before (web results vary run to run). Unchanged on purpose: Automatic still searches only when asked, for live data, product comparisons and festival dates (owner rule 2026-11-09 "keep online web search only when i tell it to"); 7 of the 8 questions would not search in Automatic. Online assistants decide to search for anything time-sensitive; changing that is the owner's call.
- Smarter model (gap 3): nothing to download for this PC. The catalog's larger models need 24-32 GB RAM (Qwen3.5-35B-A3B Q4_K_M 22 GB; its published MMLU-Pro 85.3 / GPQA 84.2 vs the 9B's 82.5 / 81.7), a Q3 build (~15-16 GB) would not fit beside Windows in 15.7 GB, and gpt-oss-20b (the reasoning option) is already in Models/Chat.
- Automatic searches by itself for anything current (owner 2026-12-02, replacing the 2026-11-09 rule above: "the automatic search the web mode should be automatically on, as our model is not smart enough to provide me all the information that is currently available ... Let the Qwen 3.59 be the brain, and it should search the info and tell me in summarized way, like online AI apps"). Two layers. Rules first (intelligence_engine.fresh_knowledge): time words, years from 2025, current office holders, results, releases, prices, specs, rankings, markets, schedules and status; never for writing, code, maths, translation, reminders, PC actions, the user's own files or this chat, pasted code, or "don't search" / "from what you know". Questions the rules leave open (web_judge_candidate) go to the loaded Qwen3.5-9B on the preparation worker, never the UI thread: WEB_JUDGE_SYSTEM, {"search": bool} schema, no thinking, 3 s limit, an already loaded bundled model only, only with Always allow (it cannot ask), and it can only add a search. Measured with the bundled engine on the RTX 4060: tuning set 5/30 current questions searched by rules alone, 27/30 with the model; holdout written after the prompt was frozen: 28/30 searched (rules alone 7/30), 30/30 timeless questions kept local, 0.38 s median per decision. Misses: "is claude better than gemini", "which ai model is the smartest". Live Voice keeps the rules only (latency). "what is inflation" / "what is GDP" are concepts now; the figure for a place is searched. Old tests expecting no search for "what is the latest iphone" and "latest price" were updated on purpose; a same-subject follow-up about a product with a model number now searches afresh instead of reusing the earlier pages. Answers keep the search-overview format (direct answer, sections, inline citations, Sources panel).
- Answer rendering stack (owner 2026-12-02: "simple block diagram flowcharts like chatgpt produces ... implement all these", with the library list unified/remark/remark-gfm/rehype-sanitize/Mermaid/KaTeX/Shiki/DOMPurify). One Markdown pipeline: react-markdown 9 (it is unified + remark-parse + remark-rehype) with remark-gfm and rehype-sanitize (GitHub schema + offlinegpt: links; markdownSafety.js); raw HTML never passes. Code: Shiki 4.6 (JS regex engine, no WASM; github-dark/light-default as CSS variables so a theme switch needs no re-highlight; highlighter and each grammar load on first use; only finished blocks are highlighted, cached by text) replaces highlight.js/rehype-highlight. Diagrams: the built-in engine first; a pipeline, fan-out or layered architecture flowchart renders as HTML blocks (title + description, icons, tinted layers, card grids, parallel steps), while decisions, labelled links, loops and skipped rows keep the box-and-arrow SVG so nothing the arrows say is lost. Kinds it cannot draw (state, class, ER, gantt, timeline, pie, journey ...) go to bundled Mermaid 12.3 (lazy chunk, securityLevel strict, htmlLabels off, classic look, pure-black dark theme, natural size, zoom/pan, redrawn on theme switch), its SVG cleaned by DOMPurify 3.4; if Mermaid fails too the source shows with a note. Never drawn while the block is still streaming. Math stays on the existing $-aware markMath + vendored KaTeX 0.16.47 (lazy); remark-math/rehype-katex were not added because they treat "$5 and $10" prices as math and would add a second KaTeX; Mermaid is aliased to the same vendored KaTeX (vite.config.js) so one copy ships. Start-up bundle 868 -> 888 KB (Shiki core 97 KB, its engine 59 KB, Mermaid 639 KB load only when used). Not done: icon checklist panels and image/logo cards seen in the owner's recording.
- Answer checks (2026-12-03, owner "Yes, start" + master mandate: "calculations by computation, code by sandboxed execution, a second model agreeing is not proof"). Replaces the rule that chat never runs Python. What can be computed or run is computed or run before the answer is shown: counting, number theory, probability, optimisation and closed puzzles by a short program (calculator), pasted tables as rows, Python functions in a finished answer run on checks written from the request alone (the answer is already on screen; a second, separately written solution replaces the code only when it passes checks the first one fails, and the answer says so), "what does this print" by running the program. Chosen by text rules only, in Auto effort, typed chat, one task per message; ordinary questions pay nothing. A failed or unavailable check is never reported as a pass. Programs run in a separate process of the app: suspended start, low-integrity token without privileges, job object (1 process, 256 MB, CPU limit, no desktop), module allow-list, reduced builtins and an audit hook that denies files, network, processes, registry and ctypes; about 0.15 s per start, 6 s limit. Residual risk: CPython's audit hook is not a full security boundary (docs/engineering/RISK_REGISTER.md R1); text from web pages or documents cannot start a program, only the user's own message decides that a check runs.
- Ready-made puzzle helpers and failed programs (2026-12-04): the calculator's programs can use `cheapest(start, moves, done)` (lowest total cost) and `hint_holds(code, guess, right_place, wrong_place)`; only fitting questions hear about them (`intelligence.compute_note`), and a helper the model writes again is left out so the tested one runs. Own puzzles, programs right at the first try: locks 2 of 6 -> 9 of 12, jugs 2 of 4 -> 7 of 8 (one more unclear), bridge crossings 0 of 6 -> 1 of 12 (still weak; no special solver for one riddle). A program that crashed must be corrected, not worked out by hand; a second attempt that runs out of time shows the first draft instead of "Couldn't finish".
- Reminders (2026-12-04): "remind me in ..." is kept in `assistant_reminders.json`, so it survives closing the app; a due timer or reminder is a toast, a Windows notification and (when nothing else talks and spoken replies are on) speech. Missed ones are named at the next start, not spoken.
- One question after a long message (2026-12-04): a message over 40 words that ends in one factual question gets its own answer plan (`intelligence.response_plan`, kind "question") instead of the explanation plan with its example and "why it matters" line. Over 200 words it is treated as a document: name the lines that bear on the question, later corrections included, then combine them; "not stated" only when no combination answers it. A wording that asked for a list section by section was tried and dropped (practice documents 13 of 20 right, the kept one 24 of 30; own documents 13 of 18 against 21 of 24). Held-out questions, run once on this code before the last three small fixes: 36 -> 51 of 63.
- Opening apps from a sentence (2026-12-04): a verb such as open, run or start inside a sentence launches something only when it is asked for ("can you open", "and run"), never when it describes ("left with its door open for an hour").

## Online research upgrade (2026-12-04, owner brief "Major Online Research and Grounded Answering Upgrade")
- Citations are visible again. This replaces the 2026-11-15 decision (numbers hidden as clutter): the owner now asks for citations beside the claims. Compromise: small marks, one group where the source changes, one per table row; Settings can hide them. Every mark was compared with the page (`research_evidence.place_marks`): a citation no page supports is removed and listed, never shown.
- Larger requests are planned part by part, and the app searches again for what is missing until nothing is missing or a limit is reached (rounds 2, retries 1, pages kept 60 minutes; all adjustable). The page copy is in memory only, so nothing about the user's searches is written to disk for it.
- Page text is data: sentences addressed to AI assistants are dropped before the model sees them, and with web pages in the turn the model gets only the tools the user's words call for.
- Named documentation ("what do the Node.js docs say") is opened instead of remembered; a link the user gives gets most of the evidence room.
- A request for the web that could not be served says so in the answer and above it. The old silent fallback notice is gone.
- No new dependency. Network behaviour that is new: one retry, more pages per request within the same permission; Internet access stays the user's setting.
- Dates of events are compared with today before the model reads them ("[over]", "[going on now]", "[still to come]"; removed from the answer): the November climate conference was given in December as the next one, from pages written before it.
- Comparison pages: the columns of an "A vs B" page without a header row follow its title; a "best phones" or price-list page is no product's own page; a figure several pages agree on outweighs a single different one.
- Formulas stay inside their list item. A context manager the model writes without `yield` gets it back before the code check; nothing else in the answer is touched.
- "The last five ..." is counted back from today and never from years the model remembers. The first searches name no person from memory; a follow-up search looks for the person the pages name.
- The documentation a request names is searched, opened first, gets more room and its fitting sentences are quoted beside the request. Where an issue or a blog differs, the documentation counts.
- A page that is longer than its room is cut by fit, not from the front.
- The bundled chat model is loaded before the searches (the answer needs it anyway), so the first question after a start is also planned by the model.
- Routing: a table, list or summary is text even when it names a city or a car; `subprocess.run` and "what happens when you open ..." are no launch commands; "who joined last" and "30, 31 or 32" are looked up.
- The list of installed apps is refreshed on its own thread; the old list is served meanwhile.
- Benchmark rule: each question set is run once on code finished before it was written. Reruns after a set was read are development results and are reported as such. Answers are judged by reading them; the automatic check passed wrong answers and failed right ones.

## "The last N ..." and tournament pages (2026-12-05)
- The app counts the N editions back from today on the list page it read and hands the model those rows; the model no longer counts years from memory. Running, future, cancelled and vacant rows are not counted; lists of deputies, women's, junior or under-N events count only when asked.
- "The last N <something in the world>" is always looked up, also as "make a table of ..."; the user's own rows, files, messages and orders are not.
- A bracket is read round by round only when its first cell names a round; tall and wide cells end with their table section. Random tables are part of the tests because one bracket made the reader loop forever.
- The message box shows one round button: voice while empty, send with text, stop while answering.

## Answers checked against the counted list (2026-12-12)
- After the model writes a "last N" table, the app compares each row with the list it counted on: a name that is none of that edition's values becomes the list's value (cited to the list), rows of years that were not asked go, missing years are added. Numbers, scores, dates and venues are not rewritten.
- A sentence that gives one winner for all N editions goes when the list names others.
- Conditions in the request ("magnitude 8.5 or more", "total", "since 2000") are applied to the list in code, so the model sees only matching rows.
- When Wikipedia pauses the app, the list is also searched with the general engine, and the Wikipedia list page is read again once if the pause ends within 40 seconds.

## Optimize for this PC, the launch self-check and the run advisor (2026-12-13)
Owner idea (2026-12-13): the app should tune itself to the PC it runs on, check what it needs and learn from its diagnostics. It can change its settings, check itself and apply safe repairs; it cannot rewrite its own code. `system_optimizer.py`, Settings ▸ This PC.
- **Optimize** measures for under 30 seconds: the hardware through `model_library.detect_hardware` and nvidia-smi (card, video memory, driver), SHA-256 over 1 MB blocks on 1, cores/2, cores and all threads (the fewest threads within 5% of the best), a 128 MB write with fsync and a 512 MB read of the largest model file. It sets only existing keys: chat_gpu/chat_gpu_layers, chat_context, hardware_profile, voice_backend/voice_threads, flux_backend/threads/memory/preset/steps/size, model_warm_start, model_keepalive_seconds and model_lifecycle_mode (low RAM PCs only). A profile saved as custom and "never unload" are kept. Before/after rows are shown in plain words, with Undo; Undo leaves a setting alone that was changed by hand since.
- On this PC (RTX 4060 Laptop 8 GB, 16 cores, 15.7 GB) it keeps GPU chat, the 16k window and the memory-safe image profile, and moves Assistant resources to Performance and speech/image threads to 12/16. Performance only where the cache sits on the graphics card (15 GB+) or with 24 GB+ on the processor, because it skips the free-RAM window tiers.
- **Re-run** happens by itself at start when the card, its driver, the memory size or the app's NVIDIA files change, only after the person optimized once, and only for settings still as the optimizer left them.
- **Self-check** runs 20 s after start, off the UI thread. It checks the models (present, readable, GGUF magic), the engines in the app folder and whether chat failed to start, the NVIDIA driver (551.61+ for the bundled CUDA 12.4 libraries), free space on the data and models drives, `PRAGMA quick_check` on a read-only connection, the Visual C++ runtime and NVIDIA pack, the log size and damaged previews. Repairs run only where they are safe: trim logs (rotate to .1) and rebuild previews (remove empty or non-JPEG thumbnails, then regenerate them). Anything outside the app gets a link to the official page (nvidia.com drivers, Microsoft's VC++ page). It never downloads or runs an installer (a test checks the module has no network or process-start code); missing NVIDIA files say "download Offline Studio again".
- **Advisor** reads the last finished run in UserData/diagnostics and recognises: a crash, free memory under 1.2 GB 5+ times, Images pausing ≥1 s, 4+ chat model loads, freezes on a screen and an error repeated 5+ times. Only safe fixes run by themselves: trim large logs, and lower the window when memory ran low while chat runs on the processor, once per run with Undo. The rest are "This made the app slower: … fix it?" cards; freezes and errors point to Copy diagnostics, because only a code change fixes them. Cards quote kinds, places, screens and numbers, never message text. Nothing leaves the PC.
- The page sends only an op and an id. Fixes come from the stored report, settings fixes are limited to the optimizer's keys, and settings change only when no turn, call or workspace job is running (same guard as Save). A new "This PC" settings section (12 sections now); the launch toast appears only when something needs a look.

## Memory and speed: chat stays unloaded while you make pictures; advice about old builds is dropped (2026-12-13)
Owner: "Memory and speed first". Measured on the owner's PC (turn_trace, diagnostics run c8c48179, intelligence.log; numbers only):
- On 2026-12-12 one image session reloaded the 5.7 GB chat model 16 times (4.1–6.9 s each, every 1.5 s after a picture). The A5 "stay warm on Images" rule never ran: `_after_heavy_job` never passed the screen in, and its RAM condition (FLUX 10.8 GB + 6 GiB free) is never true on a 15.7 GB PC. FLUX's files and the chat model do not fit the file cache together, so each reload evicted the next picture's files and pushed free RAM toward zero (run c8c48179: lowest 5 MB; helpers peaked at 4.9 GB during loads).
- Now: after a picture made on Images, Image studio or Library (`imaging.residency.IMAGE_SCREENS`, the page's diagnostics screen names), chat is not reloaded while the person stays there: the check repeats every 10 s after the 120 s warm window and restores chat as soon as they leave. A newer picture supersedes the older wait. Pictures made from chat, and vision jobs, still restore chat 1.5 s later. Waiting holds no memory, so no RAM condition. With diagnostics off the screen is unknown and the old restore runs.
- The launch advisor drops cards that only a code change fixes (Images pausing, freezes, repeated errors) when the last run was an older build (run.json `app_version` differs from this run's). Memory and crash cards still show. Reason: the first run of 20261213c offered "This made the app slower: opening Images" from the run before the fix.
- Not changed, measured instead: model loading is not what makes answers slow now (chat_pipeline model_load median 12 ms); the old 50–60 s first words were silent thinking at a 4096 context (mid-November), and the 55–61 s cases of 12-12 were a test copy competing for the GPU. llama-server's 6.8 GB "private bytes" are graphics memory charged as commit under WDDM (working set 5 MB), not RAM. Cut-off answers already offer Continue.
- Engine options, measured with the owner's app closed (synthetic prompt, test llama-server, same command as the app; 2.3k and 9k-token prompts, 256 tokens out):

  | Qwen3.5 9B | load | free RAM during load (from ~7.6 GB) | peak working set | VRAM | prompt / generation |
  |---|---|---|---|---|---|
  | mmap, f16 cache (before) | 2.9 s warm, 4.5 s cold | 1.0–2.3 GB | 5.3 GB | 6.57 GB | ~2,000 t/s / 41 t/s |
  | DirectIO, f16 cache (now) | 2.5 s | 6.1–6.7 GB | 1.0 GB | 6.58 GB | same |
  | mmap, q8_0 cache | 2.8 s | 2.3 GB | 5.3 GB | 6.37 GB | same |

  GPU loads now use `--load-mode dio` ("use DirectIO if available": the engine falls back by itself). Exceptions: vision loads (mmproj), other llama.cpp builds (Vulkan may not know "dio"), CPU-only loads (unchanged), and Gemma 4/3n (`HOST_TABLE_ARCHITECTURES`): its per-layer embedding tables stay on the CPU, and DirectIO made them +2.7 GB of private memory with a slower load (3.9 vs 3.3 s), so the 2026-11-30 mmap rule stays for it. Qwen3 4B: free RAM 4.9 -> 6.9 GB lowest, 1.6 vs 2.0 s. The 1.5 s working-set trim now runs after DirectIO loads too. After trim and a first request both modes settle at ~600 MB with the same speed, so the gain is the load itself: no more 5 GB RAM squeeze each time chat loads (warm start, after a picture or vision job). Verified through `_LocalLlamaServer.start` with the real model: dio, lowest free RAM 5.5 GB (from 6.7), answer correct, 41 t/s.
  The q8_0 cache is not adopted: Qwen3.5 is hybrid (few full-attention layers), so it saves only ~200 MB VRAM, with no speed gain and a small quality cost.

## Phase 2 of the 12-pillar audit: Stop keeps the model, helpers die with the app, quieter when idle (2026-12-14)
- Owner asked for a scored audit plus benchmarks first (`docs/engineering/GAP_REPORT_20261214.md`, `benchmarks/run_benchmarks.py`), then upgrades in order of speed/stability impact, each measured.
- **Stop keeps the model loaded.** A cancelled request used to stop llama-server outright (`self.stop(graceful=False)`), so the next message, or the next Live Voice turn after a barge-in, reloaded the model (2.5-10 s). Now the socket is closed and `_free_after_cancel` asks `/slots` whether the engine let the task go; only an engine still busy after 1.5 s, or one that cannot answer, is stopped as before. The stream loop notices Stop within 50 ms (was 250 ms). Measured (Qwen3.5 9B, RTX 4060): Stop mid-answer returns in 69 ms and the engine is idle by 70-95 ms; Stop while a 9k-token prompt is read ~1 s (llama-server lets go between prompt batches); next request after Stop: first word in 330 ms, model still loaded.
- **App overhead on the engine is negligible.** Same request body replayed raw vs through `complete()`: first word +50 ms / -60 ms (noise), throughput 0-0.7 %. No change needed.
- **Helpers die with the app.** llama-server and Whisper were already in the kill-on-close job object (`tie_child_to_app`; the crash benchmark confirms the server does not outlive a killed host). The FLUX picture engine and the voice process were not: both are tied now.
- **Quieter when idle.** The 100 ms diagnostics heartbeat used a PreciseTimer (Windows 1 ms timer precision for as long as the app is open): now a CoarseTimer (±5 ms, under the 50 ms jank threshold). `nvidia-smi` ran every 30 s even with no engine of the app running (it only kept a laptop GPU awake): now only while one runs, plus one sample at start. The 500 ms Whisper re-warm check ran forever: now only while a re-warm is pending. Measured before: the page itself is silent while idle (no animations, no bridge calls, 9 ms of script in 30 s); the main process 0.1 % and the page process 0.17 % of the machine.
- **Not changed, with numbers.** Ctrl+K: a miss scans every message (114 ms at a synthetic 100,000 messages), but on the owner's 3,545 messages 5 ms; a trigram index would make the database 3.5x larger (56 -> 193 MB) and was slower on common words (85 ms); `LIKE` instead of `instr(lower())` gave nothing on real data. Store open at 10,000 chats: 453 ms was two one-time title migrations on new data; the launch path opens in ~5 ms (picture discovery runs in the background).
- **N-gram speculative decoding on** (`--spec-type ngram-mod`, `_LocalLlamaServer._speculative_args`): the engine drafts tokens from text already in the conversation and checks them in one pass; no draft model, no extra memory, identical sampling. Measured at temperature 0 on the RTX 4060 (tok/s, plain -> ngram-mod): code edit Qwen3.5 9B 41 -> 98, Gemma 4 E4B 62 -> 190, Qwen3 4B 75 -> 236; summary quoting the notes 42 -> 49 / 63 -> 76 / 75 -> 200; free writing unchanged (42.7 -> 43.0, 64.4 -> 64.5, 80.4 -> 81.0). ngram-simple and ngram-map-k were as fast on code but up to 5 % slower on free writing. `draft-mtp` is not usable: the shipped GGUFs carry no MTP heads. Off for vision/audio loads and other engine builds. Through the app path Stop and streaming are unchanged (Stop mid-answer 66-86 ms, model kept).
- **Turns shortened to fit now say so** (`contextFitNote`, `uiLogic.js`): dropped older messages, document excerpts and shortened background material, from the engine's own fit record, in one plain line under the answer. The context share was already in the status popover and header meter.

## Number-only sums use the calculator; a looping reply is stopped (2026-12-14)
- Found by the installed-app check: "What is 17 + 25? Reply with the number only." ran 450 tokens of "42 … Let me correct this … I need to stop … 42" (12 s). The 12-13 source does the same today, so it is a model habit the prompt change exposed, not a new regression.
- "Reply/answer with the number only", "just the number", "only the result" is a form the calculator can follow: the answer is the bare value, without the model. Any other form ("Finish with 'Answer: <number>'", "then end with DONE") still goes to the model, as before. Measured: 42 shown with no generation (check 16.4 s → 4.2 s).
- The second-guessing guard (validators `self_correction_loop`, which stops the draft and asks again with hidden thinking) also knows "let me correct this", "I need to stop", "stop overthinking", "I've been repeating myself / going in circles": the measured loop is caught after 484 characters.
- New safety net in the stream itself (integrated_runtime `repeating_tail_cut`): a reply whose end repeats a 40+ character passage (8+ words) three times, or a 150+ character passage twice, is ended there and cut to one copy; the socket is closed so the model stays loaded; finish reason `repetition`, which the app treats like the guard above. Code blocks, tables and repeated short lines are left alone; a check costs under 0.5 ms and runs every 48 characters.

## Phase 2 polish: attention cache, Strict Offline everywhere, models in place, live context, local API (2026-12-14)
Owner 2026-12-14: close the 8/10 and 9/10 gaps, "Zero-Dup Model Scanner", the frontend items ("Do Not Skip"), and an opt-in 127.0.0.1 API, keeping every test green.
- Attention cache (integrated_runtime `_kv_cache_args`): before a load, weights + f16 cache for the context + fit target + 300 MB compute reserve is compared with free GPU memory; when it does not fit, keys and values use symmetric q8_0 (`-ctk q8_0 -ctv q8_0`), so `--fit` no longer moves layers to the processor. Measured on 8 GB (6.8 GB free): Qwen3 8B 16.6 → 31.4 tok/s at 32k and 41.8 → 49.0 at 16k; Qwen3.5 9B fits and keeps f16 (41.6 both). Processor-only, a vision projector run with unknown size or no reading keeps f16. `OFFLINE_STUDIO_KV_CACHE=f16|q8_0` forces it. GPU layers were already tuned before load (`--fit on --fit-target`); "Unload after idle" already exists (Settings, `model_keepalive_seconds`), so neither was rebuilt.
- Strict Offline is app-wide, not per feature (netwatch `set_strict_offline`): with the mode on, a process audit hook refuses every DNS lookup, connect and UDP send to anything but this PC (loopback, its own names), each refusal is counted and Runtime status says so. The page itself never reaches the web in any mode (it is a local file with `LocalContentCanAccessRemoteUrls` off; checked on the installed app: a fetch to a web address is refused in Smart Hybrid and Offline alike), and a request filter (`OfflineRequestFilter`) refuses web addresses as a second layer while Strict Offline is on. It follows the saved setting at start and on every save. The home network is not "this PC". Test: tests/test_phase2_polish_20261214 tries every route (sockets, urllib, update check, model download, YouTube, page) with the mode on. Found while testing: saving settings made Strict Offline follow the saved mode, so a test that patched the mode turned it off for later tests and one download really went out (a GET for a made-up file); the test now keeps that write out and checks the mode before each call.
- Ollama and LM Studio models in place (external_models.py; Models ▸ From Ollama & LM Studio): reads Ollama manifests (model layer → blobs/sha256-<hex>, a GGUF without the extension; projector layer) under `OLLAMA_MODELS` or ~/.ollama/models, and .gguf files under LM Studio's folders (~/.lmstudio/models, ~/.cache/lm-studio/models, or the downloads folder in its settings). Nothing in their folders is written; "Use in place" stores a reference (weights never copied), marked with the app it came from. Picture models (flux, sd…) are listed but not offered for chat. An Ollama blob is accepted wherever a .gguf is (`model_inspection.looks_like_gguf`). Scan on this PC: 4 LM Studio models in 3 ms.
- Live context meter beside the send button (uiLogic `contextEstimate`): the latest measured turn (prompt + reply tokens, so instructions and tools are in) plus later messages, the text being typed and text attachments, at about 3.6 characters a token, against the model's window; "169 / 16k", fuller text when 85% or more, outlined when over (the oldest messages will be left out). Already in place and kept: scroll lock while reading up (`followsEnd`), ‹ n / m › message versions (tests/test_message_tree), and the sandboxed offline code / HTML preview pane (ArtifactPane, no-network CSP).
- Local API (local_api.py; Settings ▸ Desktop & startup ▸ Local API for coding tools): off by default; binds 127.0.0.1 only, port 11434 (11435 when taken), held exclusively (Python's HTTPServer sets SO_REUSEADDR, which on Windows lets a second program share a port in use; found by the tests). Refuses a Host that is not loopback (DNS rebinding) and any request with an Origin header (web pages), and never sends CORS headers. Routes: /v1/models, /v1/chat/completions (streaming too), /api/tags, /api/chat, /api/generate, /api/show, /api/version, /api/ps. Answers through `EngineManager.chat_completion` with no tools, so they wait behind the app's own answers on the same GPU lease; tools, pictures and tool messages get a clear 400; more than 3 waiting get 503; a tool that hangs up stops its generation; a refused request's unread body is read and dropped (found on the installed app: left on a kept-alive connection it was read as the tool's next request, which came back 501); turning it off also ends connections a tool keeps open (found the same way: a kept-alive connection was still answered after Off). The UI avoids vendor names: "chat-completions base URL" and "Ollama address".

## Super-app pass: slides, spreadsheets, PDF forms and local API tool calls, built by engines, not by the model (2026-12-14)
Owner pasted an 11-suite "super-app" brief and said "implement only important features ... deep testing ... dont ask question im giving you yes for everything" (build and install included; push and the v1.4.0 release still need the owner). Rule for every suite: the small model writes plain Markdown or JSON; code does the layout, maths and checks. No new packages (python-pptx, XlsxWriter, PyMuPDF were already bundled).
- Slides (slide_deck.py): .pptx requests go to `create_deck`; the layout of each slide is chosen from its content (title, summary, two columns, KPI cards, native chart, timeline, bullets), one of 5 themes from the request words, text sized by measured width (0.48 em per glyph) with PowerPoint autofit off (PowerPoint shrank already fitted text again, and a hand-added autofit element made decks "corrupt"), even pagination. The old writer stays as fallback. Checked by PowerPoint export of dark, light and midnight decks.
- Spreadsheets (spreadsheet_engine.py): "make an Excel ..." creates .xlsx: each `##` heading is a sheet, numbers parsed (percent as a fraction, leading zeros kept as text), a SUM total row replaces the model's own, only safe formulas (cell refs, + - * /, SUM/AVERAGE/MIN/MAX/ROUND/ABS) are kept and given cached values, anything else stays text; id/code/year columns are labels; a native line, pie or column chart beside the table. `verify_workbook` re-reads the file and checks the totals. Excel recalculation matched the engine on every test workbook.
- PDF forms (pdf_forms.py): "fill this form: Name: ..., tick ..." fills the PDF's own fields on a new `_filled_` copy (the original is never touched), matching values to field names, tooltips and printed labels; ambiguous or unknown keys are named back instead of guessed; the copy is read back and deleted if any value did not stick. Scanned forms without fields are out of scope (no OCR bundled).
- Local API tool calls: `tools`/`tool_choice` on /v1/chat/completions and /api/chat. The tools are described to the model; its reply (plain, fenced or `<tool_call>`-tagged JSON) is checked against each tool's parameter schema, with gentle fixes ("3" for an integer), and gets one repair pass listing the problems; a forced or required choice is also constrained to the call's JSON shape when the model allows it (not Harmony models: those answer unconstrained). The checked call goes back as `tool_calls` for the client to run: nothing is ever run in the app, and the app's own tools stay off for API answers. Tool results in the history become plain user turns ("Result of NAME:"). If no valid call comes after the repair, the model's text is returned as the answer.

## 2026-12-14 — Documents from everyday words, checked arithmetic (owner: "continue further improvement and deep testing")
Found by a 24-prompt battery on the installed app (real model, test profile) and by fuzzing; each fix has a unit test.
- Routing: decks and sheets asked for in everyday words ("Create a 10 slide pitch deck", "I need slides about...", "put these numbers in a spreadsheet") make the file; questions about the tools (pivot tables, VLOOKUP, shortcuts, presentation tips) stay in chat.
- Exports point back: "export this table to Excel" / "save it as a PDF" saves the previous answer as written, with no model call (it was writing new, invented data); a deck from "it" gets the previous answer as its source. A bare table is named after the question that asked for it.
- Arithmetic is not left to the model: a loan request with amount, yearly rate and tenure gets a Loan Summary and a schedule built from formulas (PMT; the last payment clears the loan); a model-written loan summary gets PMT formulas too (the model wrote ₹43,155 for an EMI of ₹43,725.74). Settings sheets (Parameter/Value, rates and tenures) get no total and no chart; balance columns are never summed; marks get an Average row; Indian grouping and Rs/INR are numbers.
- Slides: tables of words are native PowerPoint tables (continued when long); code is drawn as code; headings with nothing under them become two-column or section slides (never "(This slide has no details yet.)"); a "Startup Name: X" title slide is named X.
- Forms: "tick the terms box" finds "I agree to the terms"; "email ravi@example.org" fills without "as" or ":".

## 2026-12-14 — Second battery and document fuzzing (owner: "continue further improvement and deep testing")
A second 22-prompt battery on the installed app (Word, PDF, decks, sheets, forms, chat that must stay chat) and a fuzzer that sends random Markdown (tables, code, Hindi, Japanese, emoji, entities) through the deck, workbook, Word and PDF makers. Each fix has a unit test (tests/test_battery2_findings_20261214.py).
- Pictures only when a picture is asked: a request for a file or a piece of writing (table, Excel, report, letter, resume, invoice, loan, slides...) is text even when it names a car; "Create a 2 lakh car loan EMI table ... in Excel" had drawn a 4K picture. Picture words (image, poster, logo...) and draw/paint keep the image model.
- A request of any length that starts as one and ends with the file type ("... as a Word document", "... in Excel", "... in PowerPoint", "... as a PDF") makes that file; "how do I ... in Word?" and "in one word" stay answers.
- Forms: with a fillable PDF attached, "fill in date of birth 12/03/1990, country India and postcode 560001" and "untick the terms" fill it, reading values after the form's own field names; a request that does not match the fields (e.g. "tick the right answers") is answered normally instead of getting a form reply.
- Sheets: when the model answers an Excel request in prose it is asked once more for the table; blank table rows are dropped; a total in a column that also holds words is still checked as a number.
- Slides: "12 lakh", "₹3.5 crore", "$1.2 million" columns chart with the unit in the series name; a long timeline continues on more slides instead of sending the deck to the plain layout; an empty code block is ignored; the file title is capped at the format's 255 characters.
- PDF: text in scripts Arial lacks (Hindi, Tamil, Japanese, emoji) is drawn with PyMuPDF's built-in Noto fonts (offline, nothing new bundled) instead of being dropped and the file refused; file names keep vowel signs ("योग", not "य_ग"); a bare table saved as Word or PDF gets its heading; a written "&amp;" stays as written.
- Word and PDF: **bold**, *italic* and `code` inside a line are formatting, not characters (the installed cover letter printed its stars): Word gets bold and italic runs, PDF the plain words. "__x__" is left alone (__init__ is code), and exact-text exports keep every character.
- Sheets: a table the model fences as ```markdown (or a bare ```) is read as the table; whether to ask again is decided by the workbook parser itself, so a fenced table or a header with no rows is no longer taken for a table.

## 2026-12-14 — Intelligence overhaul: reading what a request asks for (owner pasted 4-phase brief; "a smart local ai app having routing understanding of prompt like online ai apps")
A 200-case eval (tests/eval_intelligence: 8 categories, the app's own routing with scripted model replies, every file reopened and inspected) scored 108/200 before this work and 200/200 after it; 109 held-out prompts written after the fixes and run before any further change scored 94% (round 1) and 98% (round 2) unseen, then 100%. Both run with the unit tests (FLOOR 200, held-out 109).
- New intent_router.py (no model, about 1 ms): typos (exel, powerpiont, wrod), Hinglish ("PPT bana do", "Excel mein") and Hindi ("प्रेजेंटेशन बनाओ") are read as English first; then the grammar of the sentence decides: a verb or deliverable with a file type ("Resignation letter, Word format", "a study timetable, in Excel please") is a file, a question or a how-to about a program ("How do I lock cells in Excel?", "Sum a column in Excel", "Write an Excel formula ...") is an answer, a word in quotes is never a format. Several types in one request ("a PDF and a Word version") make each file.
- Before any model call: forged papers (fake doctor's note, degree, Aadhaar/PAN with "my name") get a short refusal; "make excel", "pdf plz", "I need slides" ask what it should be about; "export your last answer" with no earlier answer says so; metaphors ("paint a picture of our budget", "draw parallels") stay text; a picture asked for in Hindi/Hinglish is a picture.
- A new file type from an attached document uses that document's text ("make slides from this PDF"); a values-only message with a form attached fills it when two or more values name its fields; an edit whose text is not in the document goes to the model instead of a find-and-replace that matches nothing; the agent is not used for "a project report for class 10" or "a Gantt chart for a 3-month project".
- Sheets: a column the model computed (growth %, MoM, GST at 18%, total = qty × price, a − b, a/b) becomes the formula that gives those numbers on every row, with its percent or currency format; percents keep their decimals ("12.5%" had shown 13%); "1.5L" and "6l" are lakh.
- Slides: code longer than 18 lines continues on "(cont.)" slides; no line is dropped (a 31-line example had lost 13).
- Word and PDF: Markdown tables are real tables (Word "Table Grid"; PDF ruled rows that fill each page and repeat the header); code is monospaced; <br>, links, "> " quotes, ####, ***x***, __x__ (but not __init__) and task boxes (☐/☑) are written as text, not marks.

## 2026-12-14 — PDF editor: scanned-page edits, pictures in boxes, flat forms, click-to-edit pane (owner pasted the PDF-editor brief: "does our offline studio has these … if not implement it smartly and intelligently")
- Scanned pages are read with the PP-OCR detection and recognition ONNX models from rapidocr-onnxruntime 1.4.4 (Apache-2.0), kept in Models\OCR (det sha256 d2a7720d…f49da9, rec 48fc40f2…83683b). They run through our own runner on onnxruntime, numpy and PIL (pdf_ocr.py), so OpenCV, pyclipper and shapely are not bundled. Nothing is downloaded at run time. Windows OCR was rejected: only en-GB and en-US were installed. The recognizer reads English letters, digits and punctuation; it does not read Devanagari, so on a scan a Hindi word can be written but not found by its Hindi text.
- A scanned replacement takes its size, weight, baseline and ink colour from the ink of the matched characters, and its patch colour from the paper around them (cream stays cream). Longer text shrinks to 72% before it is refused; nothing is placed over neighbouring words.
- Shaped scripts (Devanagari and others) are drawn as glyph outlines with the exact Unicode text invisibly on top: MuPDF's shaped glyphs had no Unicode for conjuncts such as प्र, so copy and search gave garbage.
- Pictures: named places use a 36 pt margin; "in the photo/signature box" picks the empty ruled rectangle that fits the kind (portrait for a photo, wide for a signature), labelled nearby when it can, found in vector drawings or in the pixels of a scan. Signatures and stamps on white paper are cut out (white becomes transparent). The aspect ratio is never stretched.
- Flat and scanned forms: values go on the rule, in the box or in the blank space after a printed label ("Full Name:", "DOB", "[ ] I agree"), matched by words and common abbreviations; ticks are drawn as strokes in the square. A values-only message is not read as a fill when it is an instruction ("redact the email and phone numbers").
- The PDF editor pane (side panel; "Edit" on a PDF card or in Files) works on its own session copy: every change is a new version file, with undo, redo and the history list. The original file is never written; "Save copy" writes a new PDF in generated\documents. Pictures and merged PDFs are accepted only after the app's own file chooser returns them.

## 2026-12-14 — Frontend: override layers merged where provably safe, 44% fewer !important, heavy parts lazy-loaded, This PC long tasks (task from the main session: "Frontend: merge CSS override layers, lazy-load heavy parts")
- Lazy-load (7876f64): Intelligence, This PC, the PDF editor, Welcome and the workspaces load through lazyParts.jsx after the desktop bridge is ready; the small constants the entry needs live in *Core modules. index.js 872.9 -> 698.1 KiB, startup JS 1270 -> 1096 KiB. Startup at 4x CPU, 20 interleaved rounds (medians): page.dom_ready 325 -> 310 ms, page.bridge_ready 794 -> 785 ms, first render 604 -> 587 ms. That is 2-5 %, inside run-to-run noise (bridge 689-1173 ms): the startup cost is parsing the CSS and React's first render, not the JS download.
- Settings > This PC long tasks of 108/158 ms (a114026): the closed command palette filtered every action and built a row per chat on each app update; it now works only while open (5,000-chat profile: 272-328 ms -> 0-2 ms per 6 model-health updates; production React 52-74 -> 36-39 ms). The optimizer's timing threads run at THREAD_PRIORITY_LOWEST; that half is reasoned, not reproduced.
- The six override layers were not folded into the base files wholesale: most of their rules exist to beat a rule in between, and moving them would change the page. visual-tests/merge-overrides.mjs moves a declaration into the nearest earlier rule with the same selector and @media/@supports context only when no rule in between sets the same property family (shorthands and longhands count together; nested blocks and styles.css's Tailwind @import count as setting everything). Result: 475 declarations moved down to their base rule, 28 rules left empty and removed, 37 overridden duplicates dropped. Before that, visual-tests/dead-selectors.mjs removed selectors whose classes appear nowhere in the source (145 old classes such as assistant-*, brand-*, voice-session-*, runtime-statusbar; 1,223 lines).
- !important: the audit (important-audit.spec.js) now opens every Settings section with closed disclosures expanded, at 3 sizes and both themes, so a flag is removed only when no computed style changes anywhere it applies. The restore-scan's put-back of every flag whose rule touches Settings (263 here) was therefore not needed. styles.css (12 flags) cannot be audited: Tailwind's @import adds rules the source lacks. Kept on purpose: the AMOLED guard flags on the black tokens (--bg-canvas/--bg-sidebar in theme.css, --bg-sidebar/--sidebar/--panel in parity.css), pinned by test_welcome_amoled.
- Counts: !important in src 1,267 -> 714. The six layers: redesign 297 -> 178, parity 178 -> 113, elevate 190 -> 107, theme 80 -> 67, workbench 114 -> 49, polish-final 186 -> 82 (1,045 -> 596). Source CSS 568 -> 504 KB. Built index.css 652.6 -> 597.3 KB (637.3 -> 583.3 KiB; gzip 218.8 -> 211.0 KB), about 4,556 -> 4,099 rules, built flags 1,263 -> 710.
- Tests: two visual tests clicked on fixed delays and flaked once the CSS got faster. The Settings dialog still scales in for about 300 ms under reduced motion, and a click during it made Playwright scroll the section list by 85 px; the menus were not always open after 250 ms. They now wait for the animation and for aria-expanded. Source-text tests that demanded a literal !important now accept the style without it. The PDF editor's version list was a native <select>, which failed `npm run lint` on main since 3750938; it is now the themed SelectField at 28 px on the canvas.
- Checked: test:visual (screens + states) 38/38 at 0 diff, vitest 330/330, node 122/122, lint PASS, Python suite 3786 (the one failure, the AMOLED flag above, fixed and rerun). Nothing built into Application, installed or pushed.

## 2026-12-15 — Release 1.4.0: the OCR models ship with the app; the README describes 1.4 (owner: "push and upload the v1.4 with all the readme what changed improved and got better drastically in detailed way to github")
- Found before tagging: installers and the portable zip carried Application and Models\Engines only. Models\OCR (PP-OCRv4 det/rec, 2026-12-14) existed on the owner's PC alone, so on any other PC the PDF editor answered "Reading a scanned page needs the offline OCR models" (pdf_ocr.MISSING) and only text PDFs could be edited.
- Fix (263ef20): tools/ocr_models.py puts them in the build root from the rapidocr-onnxruntime 1.4.4 wheel on PyPI (wheel sha256 971d7d5f...782cbf); both files inside are byte-identical to Models\OCR (det d2a7720d...f49da9, rec 48fc40f2...83683b). The release workflow runs it after the runtime bundle and checks it; make_release_zip refuses to package without them; installer.iss copies Models\OCR. Only the build downloads; the installed app never fetches anything. Not put in the runtime bundle: that would mean re-packing and uploading the 1.47 GB bundle under a new tag for 15 MB.
- APP_VERSION 1.4.0 (the workflow refuses a tag that differs). windows_version_info.txt stays 2026.11.4.0, as in 1.2 and 1.3.
- README: the owner's 1.4 draft bullets kept word for word, grouped, and extended with the 2026-12-13/14 work (Office files, PDF editor, request reader, speed, Offline mode, Ollama/LM Studio models, Local API). Every number is from these DECISIONS entries and is labelled "before and after the 1.4 work" on the development PC, not "1.3 vs 1.4". No vendor names for the API ("chat-completions", "Ollama-style").
- Built on this PC, not by the workflow: the pinned runtime bundle's release (runtime-6715446f2a71) no longer exists on GitHub (only its tag; deleted outside any recorded session), so a v1.4.0 tag build would stop at "Fetch and check the pinned runtime bundle". Re-uploading 1.47 GB as a new public pre-release was not asked for. Instead the workflow's steps were run here: vite build, PyInstaller from e9c6ff2 into the scratchpad, then the rows runtime_bundle.runtime_rows(dist, make_release_zip.files()) copied read-only from the installed OfflineGPT/ (where the bundle was packed from), then build_installer.py 1.4.0 --zip lzma2/max. The installed Application was not touched. Checks: the engine and runtime files of the installed app are byte-identical to v1.3.0's zip (801 files by CRC from its central directory, read with HTTP ranges; only pip RECORD files and msvcp140_codecvt_ids.dll, which make_release_zip adds, differ); the new root holds all 1,719 files a release of the installed app would hold, plus the 9 new lazy page chunks. Installer 1.34 GB (sha256 ff1f0316...c3f79f), zip 1.77 GB (b558fa6a...c3f6f6), both under 2 GiB. Smoke test: the extracted zip on its own empty UserData (app closed) reached page.bridge_ready in 1.6 s, showed the first-run welcome, no errors, 295 MB, "normal exit", no helper left. The draft release was created before the tag, so the tag push from publishing is skipped by the workflow's check job.
- Follow-up: future tag builds need the runtime bundle back (runtime_bundle.py pack, upload as a pre-release, new lock), or this local path again.
- Not verified: a second physical PC.

## 2026-12-15 In-app updates download only the changed files
- Owner: "just the update files are downloaded and installed". Each release adds OfflineStudio-<v>-files.json (tools/release_manifest.py: SHA-256 + zip offset per file) and OfflineStudio-<v>-Updater.exe (build/updater.iss, ~2 MB), both in SHA256SUMS.txt.
- app_update.py compares the list with this copy (hash cache in UserData/updates/hashes.json), fetches only differing files from the portable zip with HTTP range requests, checks each SHA-256, stages them in UserData/updates/<v>/files. Measured: 1.3.0->1.4.0 = 103 files / 41 MB; the build PC install->1.4.0 = 43 files / 25 MB (live GitHub ranges).
- Install and restart: the updater waits for the app (/WAITPID), moves old files to .update-backup-<v>, moves new ones in, rolls everything back if any file is locked, writes ok/failed, reopens the app. Fallback when ranges fail: full installer (installed copies only) with /WAITPID /RELAUNCH. Uninstall now removes Application unless legacy data lives there.
- Opt-in only, never while Internet access is Never; GitHub hosts only. 1.4.0 users install the next version by hand once.
- Not verified: a real end-to-end update of an installed copy (needs a published release with the new assets); the in-app browser UI check was skipped (vitest covers the Updates states).

## 2026-12-15 Second laptop report: downloads, library, first start, installer, canned answers, standalone app
Owner installed 1.4 on a 16 GB / RTX 4050 6 GB laptop and listed what was wrong; later the same day: "we dont want any other app integration in our app".
- Standalone: the "From Ollama & LM Studio" section and external_models.py are removed (reverses 2026-12-14 "models in place"). The old LM Studio chat backend in integrated_runtime.py stays as unreachable code (load_config forces `bundled`); removing it is separate work. The Local API stays: off by default, and it serves other programs instead of using them.
- Downloads (download_manager.py): one queue with progress, speed, time left, pause, resume, cancel and delete; saved in UserData/downloads.json, unfinished jobs come back paused. Clicking Download is the approval (replaces the native question).
- Library: more chat and image models plus Hugging Face search (hub_library.py) limited to known GGUF publishers, with a fit label for this PC. The new models are listed from published sizes and hashes; they were NOT run here.
- Setup flicker: the welcome was a blurred dialog remounted at each step. It is now one opaque full-screen page without blur or animation, and it recommends models per feature.
- No canned answers: a fixed refusal replaced the model's reply, without asking the model, for questions naming an institution or person with a date. That refusal, its wording validators, the OUTPUT MODE block and the RAM, probability and sequence templates are gone. Left on purpose: computed results (calculator, clock, schedules, exact document search) and status messages ("No document is attached").
- Installer opening, measured here with 1.4.0: 15.7 s and 16.2 s (fresh copy) until Setup runs, 0.4 s once Windows has scanned the file. The size is the cause. New build/installer-online.iss (2 MB) opened in 0.45 s, then downloaded, checked and ran the full installer (tested from a local server; uninstall left no shortcut or registry entry). Code signing would also help but costs money.
- First app start: startup_splash.py shows a small window about 20 ms after Python starts, before Qt loads. The agent SDK is still loaded early (0.7 s): loading it from a thread stalled over 35 s before (agent_mcp.prime_agent_sdk).
- Speech models ship: tiny.en wake word (44 MB) and Whisper large-v3 turbo (574 MB) in the installer; the zip carries only the wake word (2 GiB limit). They stay out of the in-app update list because 1.4 refuses a list naming Models/Whisper.

## 2026-12-15 One chat model for everything; speech models per PC; Settings polish
Owner: Gemma as a second voice model is too heavy for most laptops; a new user should download a chat model and use Live Voice, Assistant and dictation. Kokoro bundled too.
- `hardware_tier.voiceChat` is the chat model. `finish_download` no longer sets `assistant_model`; Gemma 4 stays in the catalog and can still be chosen. "Use the chat model for voice" (On this PC) clears it again. A card under 7.5 GB is recommended the 4B, not the 9B (the 9B alone needs 6.2 GB).
- Measured with 120 Kokoro-made clips, English and Hindi, near and far (never played aloud). Turbo on the GPU: 0.32 s a sentence, English 1.1% / 1.6% words wrong, Hindi 14% / 46% of letters wrong. Turbo on the processor: 17-22 s, unusable. Small (q5_1, multilingual) on the processor: about 2 s, English 1.1% / 4.3%, Hindi 16% / 38%. Base: fails Hindi. Synthetic voices: real microphones will be somewhat worse.
- So turbo stays on NVIDIA and `choose_whisper` uses `ggml-small-q5_1.bin` whenever a large model would run on the processor (no NVIDIA card, or its memory is full). Small gets a shorter audio window (`whisper_audio_ctx`, 768 to 1500); turbo must never get one, it repeats itself endlessly.
- Better engines exist for English (Qwen3-ASR, Parakeet) and for Hindi (IndicConformer), but each needs a new engine; Parakeet has no Hindi. Not now.
- Shipping: installer = wake word + turbo + small (Kokoro was already in Application). Test build: 2,069,784,250 bytes (78 MB under GitHub's 2 GiB), now that setup compresses them. The zip has wake word + small (1,995,757,999 bytes); turbo does not fit there.
- Settings: Memory and Backup rebuilt on PrefRow; results in words, not JSON; the Done button is gone (Back to app and Esc remain); no doubled headings on This PC; text fields no longer look disabled in the light theme. Image studio shapes show their outline and whole size. Ctrl+K uses the sidebar's names and has Live Voice. Project count chips removed (the tabs show them).

## 2026-12-15 Projects saves by itself; plain words; whole-app check
Owner: no "Save project" button, no codes in the model menu, a neutral diagnostics name; then check every page, setting, pop-up and tab and polish it.
- Projects: name and instructions save 0.7 s after typing stops, and at once on leaving the field, switching project or closing the page. An empty name is never saved. `projectSave`, `projectNote` and `projectAssign` may run beside an answer or another task (`WORKSPACE_QUICK_WRITES`), refused only during a restore; otherwise autosave would fail while a model writes.
- Words: "Default model", "About 12,500 words" instead of 16384 tokens, quality in words instead of Q4_K_M. Conversation memory now goes to 16384 (the old list stopped at 4096, below the default). Search settings moved from Knowledge to Settings > Internet & privacy; each change saves alone.
- Start: the answer to "which chat was open last" could replace a chat the person had opened in the meantime. It is now ignored once anything else was opened.
- Back / Forward (Alt + arrows): opening a chat by going back erased the way forward, nothing happened while an answer was being written, and keys pressed right after closing a dialog were lost (a fading dialog counted as open: `OPEN_LAYER` in presence.js).
- Redraws: each memory reading (every minute) and each read-aloud step redrew the whole app, the second for a value nothing used. `mergeModelHealth` keeps the old object unless free memory moved 256 MB, the low-memory line was crossed or anything else changed. Eight test updates: eight long tasks before, one after.
- Drop-down lists: the "more below" arrow sat on the first item's first letter. + menu rows overlapped in short windows.
- ESLint did not report undefined names; it does now (`no-undef`), which found a dead button in Research that would have crashed. The Python files were checked the same way: none.
- browser-tests still tested pages that were removed (10 of 24 failed). Repaired, plus navigation.spec.js (Back / Forward, slow start, every Settings section). Not part of CI.
- Settings > Models & chat: the "Chat engine" drop-down had one entry and is gone.

## 2026-12-16 Typed chat has one fixed system prompt; main.jsx split into modules
Owner: clean the code up and make the app faster without losing accuracy. Then (2.0 brief): audit and plan first, no major work before approval.
- Finding: half of 1,500 logged answers reused nothing from llama-server's cache, because the system prompt changed with the kind of question. Qwen3.5 (hybrid) can only go back to a checkpoint, so any change at the start re-reads the whole chat.
- `intelligence.fixed_chat_prompt` is now the whole system prompt of typed chat with the shipped policy: it changes only with the date, the model and the digest of earlier turns. What differs per message goes to `analysis['turn_rules']` (app instructions) and `turn_notes` (untrusted data) and is attached to the newest message by `app.typed_turn_text`. Only the person's own words are stored. A system prompt the owner wrote, documents, multi-task and voice keep their own paths. This is the design asked for on 2026-11-11.
- Greetings keep the history and the same prompt. `_fit_messages` shortens evidence in the newest message before it touches the system prompt.
- Measured with benchmarks/bench_conversation.py (15 turns in two chats, then 33 questions; Qwen3.5-9B, RTX 4060 Laptop): first word median 732 -> 282 ms, slowest tenth 1,643 -> 453 ms, read per follow-up 1,257 -> 278 tokens, reused 36% -> 85%, writing speed unchanged (45.7 / 46.0 tokens/s), right answers 31 -> 33 of 33. One run each: two questions can be chance; it shows no loss, not a gain.
- A later "before" run (benchmarks/results/chat-before.json) is NOT valid for times: the graphics card was busy (12 tokens/s). Its token counts match.
- main.jsx 7,982 -> about 2,600 lines: appCore, modelSelector, imageViews, imageLibrary, messageView, composer, settingsDialog. Code moved, not rewritten. Tests that read the page's source use `pageSource.testutil.js` and `tests/page_source.py`, so the next split does not break them.
- The page asks for the model state every 20 s when nothing changes (was 6 s), 2 s after a change or while answering.
- Not done on purpose: removing 1,679 CSS declarations that never take effect (52 KB of 532 KB). Needs a computed-style comparison of every screen first; it is in the 2.0 roadmap.

## 2026-12-16 Follow-up questions keep their document; easy questions are answered at once (2.0 plan, phase 1)
Owner: "Phase 0, then 1". Measured with the new benchmarks/quality.py (188 graded questions in 11 kinds, half of them held back and run once at the end; Qwen3.5-9B, RTX 4060 Laptop).
- A question after an attached document went to plain chat, which no longer had the document: 4 of 8 (held back: 2 of 8) right. `document_followup.about_document` now decides off the window's thread whether the message goes on about it; `DocumentWorker` answers with the earlier turns. 8 of 8 (held back: 7 of 8). Cost: the right passages are read again, so such an answer takes about 3.8 s instead of 1.7-1.9 s.
- `quick_facts.py` names the questions that need no hidden thinking (conversions, percentages, capitals, one-step sums) when effort is Auto: median 21-23 s -> 2 s, 18 of 18 right before and after, also on the held-back ones. Choosing an effort turns this off. `short_question_cap` limits hidden thinking on short questions.
- All held-back questions: 78 -> 84 of 94 right, better 6, worse 0 (chance of that by luck 3 %). Slowest tenth 31 -> 9 s, first word 528 -> 298 ms. Everyday answers with a "##" heading: 4 of 43 -> 0.
- Still weak and not touched: recalling facts across chats, 3 of 10 before and after.
- R14 (one fixed tool list for every question) NOT done: only 2 tool turns read again, about 0.9 s each, on rare switches. Too little for the risk.

## 2026-12-16 Studio Live phase 1: listening while a task runs, earlier commands
- Speech and task are separate: "stop talking" never stops the task; "cancel" stops it and the talk about it. Setting `studio_live` off = the old voice path; the fixes to task runs stay on either way.
- A whole, harmless command starts after 0.2 s of silence plus one quick decode (about 0.2 s), while the turn still ends after 0.7 s. Never early: anything confirmed, closing, sending, timers, picking a song, half names.
- Measured with made-up speech, last word to action: median 651 -> 230 ms, slowest tenth 742 -> 668 ms, 59/60 commands right before and after, 20/20 ordinary sentences start nothing. The decode, not the pause, was the bottleneck: language detection reads the audio twice (339 ms against 215 ms).
- The paused-sentence check in benchmarks/studio_live.py was changed: an asked-for first part may start early. Compare old and new "joined" numbers with that in mind.

## 2026-12-16 Studio Live phases 2 and 3: the app in front
- Two switches, both off at first (Settings > Voice > Studio Live): `live_desktop` (see the app in front) and `live_control` (click, type, scroll). A list of private apps comes on top; password managers, bank pages and private windows are always left out.
- The window is read only when a request needs it (Windows UI Automation, own thread, 2.5 s limit). No hook, no screenshot, nothing stored. Finding the front window takes 0.5 ms, reading one 10 to 40 ms.
- No second runner: the new tools go through the same dispatcher, yes/no question, pause, cancel and log. The log keeps lengths, not words.
- Risk follows the effect and is decided in code: delete, send, pay, install, allow and "OK" under such a question need a yes for exactly that button in that app; the yes is void when the window changed. The model never sees the "after a yes" tools.
- Several steps in one app (`use_app`): the local model picks one action per look, from a numbered list; names on the screen are data. 12 actions, 90 s, stops when nothing changes. Using the mouse or keyboard pauses the task.
- The planner never chose `use_app` by itself (0 of 16 goals), so rules decide that: "here", "in this app", a name that stands on a button. With that 18 of 19 goals in made-up windows, first action 0.7 s (p50), nothing sensitive pressed. Known miss: two entries in one sentence ("add A and B") end up in one form, and it still says "Done."
- Classic buttons get their click as a message: UI Automation's own call waits until the dialog it opened is closed.
- Tests use a made-up window and, on a hidden Windows desktop, two real programs, so nothing appears on the user's screen.

## 2026-12-16 Studio Live phase 4: changing a running task
- A sentence that changes the last request is read by rules, not by a model: "no, Firefox instead" stops the task and does the new thing, "and also ..." waits its turn, "use the work folder" corrects a goal inside an app (the next look at the window follows it, what was chosen but not done is dropped).
- A command counts for 30 s after it was done, because most are done at once; a chat answer in between ends that. A bare "no, ..." changes something only when the rest is a command, an app or a site. 37 sentences in the tests, 0 old actions after a change.
- A plain "no" at a question ends the goal in the app; "no, the other one" lets it go on.

## 2026-12-16 Studio Live phase 5: natural pauses, Hindi and Marathi commands
- Hindi and Marathi commands are turned into the English sentence the rules already know (`voice_commands_hi.py`), word by word: a sentence counts only when every word is understood or sits where a name belongs. 67 of 69 test commands instead of 15; 0 of 24,187 English strings from the test files is touched.
- Thinking pauses: the early transcript (after 0.35 s of quiet) decides whether the sentence can be finished. "Set a timer for" gets 1.7 s instead of 0.7 s, once; whole sentences wait exactly as long as before. No speech detector model was needed (Silero stays out).
- "One moment" is said when nothing has been spoken 1.7 s after the question. It is pushed into the answer's own speech stream, so nothing can talk over the answer.
- After an interruption the prompt holds only the part of the answer that was spoken (`voice_turns.heard_rows`); the chat keeps the whole text, and a typed question sees the whole text.
- Switches: `voice_thinking_pause` (also in Settings), `voice_one_moment`, `voice_heard_only`.

## 2026-12-16 Studio Live phase 6: reading windows that draw their own text
- Order: the window's own text, then text recognition (the OCR models the PDF editor already ships), then the vision model. Words are answered by the loaded chat model: about 1 s. The vision model needs 4 to 16 s because it has to be loaded, so it only gets questions about looks and windows without words.
- 30 of 30 made-up screens read correctly, p50 265 ms, p90 616 ms (`benchmarks/studio_screens.py`).
- "Where is the Save button?" is answered from positions, without a model.
- One picture, of that one window (PrintWindow, so nothing lying over it), in memory only; password fields are painted grey before anything reads it; private apps give none. Nothing is captured in the background, and the voice bar says "Looking at your screen".
- Switch `live_vision` (Settings > Voice > Studio Live); works only with "See the app in front" on.

## 2026-12-16 One memory service; personal memory in tasks
- `memory_service.py` is the only reader and writer. It reads `memories` and `studio_memories` in place; everything new is in the side table `memory_meta`. Users: typed chat, voice, saved-knowledge and research answers, Agent tasks, the PC assistant.
- Choosing: words plus a table of concepts in English, Hindi and Marathi. 120 questions over a made-up person: right fact in 80 of 80, something unrelated in 1 of 40, no leak between projects, 0.7 ms. The table was tuned on these questions; a second person it was not written for: at least 10 of 11. The installed MiniLM model was not used: English only, and the words were enough.
- Real Qwen3.5-9B, 16 questions: 16 right with the service, 13 with the old word match (it knew no Hindi or Marathi and only four items); first word 239 ms against 253 ms, because less is sent.
- Stated facts are saved at once; a newer one about the same subject replaces the older (kept, unused); dates such as "until Friday" end it; passwords, cards and keys are refused. "Forget my ..." removes a memory only when exactly one fits.
- PC assistant (Studio Live phase 7): facts go into the planning prompt, no extra model call. "Open the usual" counts the assistant's own successful actions of the last 30 days near this hour, needs three, and asks when two are close. Saving happens when the run starts, never while planning, which may see half a sentence.
- Switches: `memory_service`, `live_memory`.

## 2026-12-16 Answer styles, what shaped an answer, suggestions that ask first
- Answer styles (`communication_profile.py`): ten built-in styles and own ones, chosen for all chats (Settings > Models & chat) or for one chat. A style is a set of fixed choices (length, level, warmth, language, ...) that the app turns into a few lines of prompt. The order is: safety, the current message, the style, the default.
- The lines stand in the fixed head of the prompt, so the cache keeps working. Short length and a fixed language are said once more next to the question; without that "short" was as long as standard and 2 of 8 Hindi answers came in English. The length reminder is left out when the message names its own form ("in exactly one sentence", "a table"). A wording that asked the model to decide this itself was measured and failed (three sentences instead of one).
- Real Qwen3.5-9B, 8 questions: facts 8/8 in every style; median words standard 89, short 48, long 150; Hindi 8/8 in Hindi; first word 234-303 ms.
- "What shaped this answer" (message menu): the style, the memories that were sent, the project, the files and pages. Memories are kept as ids and fingerprints, not as text; each can be left out of this chat, corrected or forgotten.
- Suggestions (`learning.py`, `idle_work.py`): while the PC is idle, the model already loaded reads rested chats and offers at most a few lasting facts, and a style when the user keeps asking for the same thing. Nothing is used before a yes. Never read: Temporary chats, excluded chats. Never offered: facts about other people's health, permissions ("may delete without asking"). It never loads a model and stops on a new message.
- Switches: `communication_profiles`, `memory_suggestions`.

## 2026-12-16 Documents: whole sections, split questions, checked figures
- `evidence_engine.py` chooses what a long document gives to an answer: a question is split into its parts, words are compared by stem, a passage brings its section heading and, when the fact stands pages later, the passages of the same section. Plain text is cut at headings. No model call; 0.7 ms median.
- Search alone, 12 made-up documents and 100 questions: all needed sentences found in 98 of 100 (49 before) at the size an 8k window gives. Caveat: the questions, the documents and the rules come from the same session.
- Real Qwen3.5-9B with PDFs, same 25 questions: 22 right, 15 with the old search; 4.1 s against 4.3 s. A second sample of 30 that was not looked at before: 25 right. In four of those five misses the text was sent and the model overlooked it (three or four things asked at once): a limit of the model, not of the search.
- `document_check.py` (after the answer, no model): figures and names of the answer that no file contains are named in one line under the answer. Sums and shares the answer works out are recognised. Titles, page numbers and "not mentioned" are left alone. Nothing is rewritten.
- A wrong result written as a comment in code ("print(sq(3))  # 8") is corrected by running the block; values that change from run to run and prose are left alone.
- Switches: `evidence_engine`, `document_check`, `check_comments`. The search for meaning and the reranker (R10b 5-6) need downloads and wait for the owner.

## 2026-12-16 Projects that know their files
- "Add file" on the Projects page never worked: the page called an action that did not exist, and the error was hidden. Now `project_space.py` links files to a project. One file can be in several projects and is indexed once; removing it or deleting the project never touches the file itself.
- Isolation: a chat in a project reads that project's files, every other chat only files that belong to no project. The `document_search` tool used to search every indexed document, whatever the project; it follows the same rule now.
- Passages of the project's files that fit the question go along with it (same search as for attached files, at most 6,000 characters, 3,500 in a window up to 8k), so no tool call and no second model round is needed. A question gets nothing unless most of its words stand in one passage or it points at the files. Chats outside projects only when the user names their saved files.
- Every chat in a project is told its instructions, open work, notes, files and what its other chats were about, in at most 400 tokens; the page shows that text ("What chats know").
- Delete asks no second question: the toast has Undo, and for 30 days everything can be put back (`project_trash`). After that only database rows are removed.
- Switches: `project_brief`, `project_files`.

## 2026-12-16 Research: what was found for each part, answer now, save to project
- For a request with several parts the panel under the answer lists each part: where it was found, with the sentence, or that it was not found. Rule: two thirds of the part's words in one source (`coverage_rows`). It is a word check, not a proof.
- "Answer now" while the search runs: no new round, page or wait is started and the answer comes from the pages read so far (`hurry` in `prepare`). It is not a cancel.
- Deep research stops after two follow-up rounds in a row without a new page, not after the first; other research still after one.
- Requests to Wikipedia start at least 0.3 s apart, 1 s for five minutes after it refused one. Refusals were the main reason for missing lists.
- "Save to project" keeps the pages read in a project the user picks, for 365 days; only that project's chats read them.
- The check of every row of a counted table ("the last five ...") existed already (`check_counted`); nothing was added.
- Not run against the live web in this round; tested with recorded and made-up providers.

## 2026-12-16 Hand-over from chat to the Agent, one record for a job
- Chat and Agent stay two loops. What they share is one small record, `task_run.py`: goal, steps, calls that were made, what is open, state. No model is asked; parts come from the user's words, "done" from calls that really completed.
- A request that needs the user's files while no folder is chosen gets a card in the chat: "Choose folder", "Answer here", or close and keep the message. Before, chat answered around it without saying why. Choosing is not permission: the exact path is shown and "Allow and start" gives it. With a folder the hand-over to the Agent happens by itself, as before.
- The Agent gets a request with three or more parts as a list. At the end a part nobody touched is asked for once more. Only a part that names a file no completed call ever used is reported as "Not done": the word check is good enough to ask again, not to tell the user something is missing.
- "Continue" after a partial job starts with the parts the record left open.
- A chat tool call that was refused before running gets one corrected try with the reason named; before, tools ended for that answer. A call that failed tells the model what to do next, by kind of failure: change the arguments, use another tool, or say what is missing.
- Switches: `folder_offer`, `task_parts`, `tool_recovery`.
- Tested with scripted models, not with the real one; the 60-task set from the report was not built.

## 2026-12-17 Old LM Studio runtime and other unused code removed; messages no longer cover the text box
- Removed: the old LM Studio runtime (`_LMStudioRuntime` and every `backend=="lmstudio"` branch in `integrated_runtime.py`, about 560 lines), `RouterWorker` with `ROUTER_SYSTEM`, the unused `ContextManager`/`ContextBudget`, and four `Memory` methods nothing called. The owner wants no other app inside this one (2026-12-15). An old setting `chat_backend: lmstudio` is still read and reset to the bundled engine.
- Not done: moving `Store` and the workers out of `app.py`. It is large and risky and changes nothing the user can see.
- Toasts now sit above the message box (or the voice bar) when that is at the bottom of the window. "Remember ...?" stays 9 seconds and covered what was being typed. A question no longer carries a tick.
- Full suite found 8 tests still describing the old behaviour (LM Studio count, new project actions, Wikipedia pacing shared between tests, prompt length 2213 of 2200); the tests were corrected, no app code was at fault. New: `tests/test_kept_replies_20261217.py` for the replies that are made ahead of time.

## 2026-12-17 A confirmed voice task no longer asks twice or repeats its result on a busy PC
- Found by running the voice tests twenty at a time: 34 of 80 runs failed. After "Yes" a job still counts as waiting for a moment while its step has gone on; `_voice_assistant_follow` took that for a new question and asked "Should I do that? Say yes or no.". The result could also be said twice, by the turn and by `live_tasks.watch`.
- Now the turn waits while no step is waiting, and stays silent when the result has been said. Same load: 80 of 80 runs pass.

## 2026-12-17 Sentences with a pause in the middle; final measurements
- "Search YouTube for ... guitar lessons": Whisper wrote "Search YouTube for. Guitar Lessons." and the command went to chat. `voice_turns.mend` joins such a sentence when its first part cannot be a whole one (the same rule as the longer pause, same switch `voice_thinking_pause`); "Close, Notepad." is one command too.
- "Set the volume to thirty percent" with the number written out is now read (`pc_control._spelled_level`).
- "Open Chrome ... and search for flights": Chrome opened early, chat answered the rest, and a late "Done." about Chrome cut off the next thing the user said. It is no longer spoken; a failure still is.
- Real speech through Whisper, 10 sentences with a pause in the middle: 8 right before, 30 of 30 after (3 runs). All 60 commands: 59 right, last word to action p50 251 ms, p90 678 ms; 20 of 20 normal questions left alone; 100 of 100 cancels with nothing started afterwards. The one miss: "Spotify" heard as "spartify".
- Chat speed, code of 36d3161 against now, three runs each in turn: first word 288 and 289 ms on average. Questions about the screen: 9 of 9 right, 0.1-4.6 s, 16.8 s when the vision model has to load.
- Final checks: 4,083 Python tests, 361 page tests, 125 script tests and lint pass; voice tests pass with `studio_live` on and off (61 files each); 33 of 33 accuracy questions right, median 1.9 s.

## 2026-12-17 Three faults found in the running app
Found by running the development build as the real app (own data folder, virtual microphone):
- "When is my dentist appointment?" was searched on the web: the chat model decides open questions in automatic mode and said yes. `intelligence_engine.own_matter`: a question about the user's own life is answered from the chat and memory and is never searched on its own; "search the web for ..." still is. Public names ("my NEET exam", "my flight AI 302") keep the old rules.
- A task card said "498793 h ago": the app stamps it in seconds, the page read milliseconds (`cardTime`).
- "Click seven" arrives as "Click 7" and Calculator's button is "Seven": numbers up to ten match both ways (`desktop_awareness.find_controls`). 7 + 7 = by voice worked in the real app afterwards.

## 2026-12-17 The real mouse: point, click, search and open results
Owner: the assistant should use the real mouse pointer and keyboard, not a drawn pointer. Switch "Use the real mouse" (`live_mouse`, on by default; matters only when app control is on).
- The pointer moves to the button in 0.1-0.4 s and clicks; the control is checked again just before the click, a covered one is pressed without the mouse. If the pointer is somewhere the app did not put it, the user took over: the job pauses ("Paused, because you moved the mouse.") and "continue" repeats that step.
- New tools `search_in_app` and `open_result` (`live_web.py`: which field is the search field, which links are results). The words are typed only while the cursor is in that box, read back, and the search must show in the title or address before a result is opened. A failed search stops the job.
- A model-chosen goal ends when it chooses a link, tab or menu it already used, or a button in a window that looks as it did then.
- Enter in AI chat apps and pages (Claude, ChatGPT, Gemini, Copilot, Perplexity) now asks first, like WhatsApp: it sends a message.
- "Click X and then Y" is a goal of several steps, not one button with a long name.
- Checked for real: YouTube, Amazon, Flipkart, Wikipedia, GitHub, Google, DuckDuckGo (search 1-4 s, open 0.4-2 s); by voice 7 of 7 sentences, then "open Wikipedia and search for the Taj Mahal", "click view history", and search + filter + open on YouTube; Calculator 7 + 8 in 1.2 s. Made-up windows with the real model: 18 of 19 goals, 0 unsafe presses (unchanged).
- Weak: long goals on unfamiliar pages. The same three-part sentence failed in the first 3 of 5 runs (twice it went in circles, once it ran in the wrong window, next line) and went right in the 2 runs after the fixes; that is too few to call it reliable.
- Test mistake: in one run the test browser was not in front and the goal was carried out in the owner's Claude window (a search typed, arrow keys, Enter, a few clicks). Since then voice tests run with a fence that lets desktop control see only the test browser (scratch `fenced.py`). Never run one without it.
- `tools/release_inplace.py` NEW_FILES lacked 20 root modules (memory, projects, Studio Live); added.

## 2026-12-17 Looks before it acts; dictation with live words; version 1.5.0
Owner test of Studio Live: error 10054, only fixed commands, no look at the screen; dictation must work as in Claude Code.
- Speech server: when it goes away during a recognition it is started once more and the sound is sent again (app.py).
- live_screen.py: a request that points at the screen is answered from a fresh picture plus the list of controls before every step. With a picture up to 160 controls are offered (60 without): on Wikipedia's main page 4 of 9 unscripted requests were right with 60, 12 of 14 with all and with the model naming the thing before its number. Weak: things below the visible part ("on this day"), "longest/most viewed".
- dictation_live.py: the sentence being spoken is read again every 0.35 s; corrections by hand stay (part numbers); text under 12 s is re-read as a whole; language asked once per stretch; DICTATION_HINT improves names. The sound of the owner's recording stays partly misheard live; the final pass is better.
- The grey layer over the text box copied the CSS "font" shorthand, which reads back empty: 14 px words over 16 px text, hidden lines, caret in the wrong place. Each property is copied now; 487 looks during speech, 0 differences (97 before).
- Constant live video is not used: 8 GB of graphics memory; one look takes 1 to 4 s.

## 2026-12-17 Torn window, photos in chats, Live Voice accuracy
- Cause of the torn, black window (owner video 2026-12-17): the window was drawn by the NVIDIA card that the models fill (7891 of 8188 MiB at the peak), and after sleep the driver reset and the app crashed in d3d11.dll. The window now uses the PC's other graphics chip when there is one (`window_graphics.py`, set before Qt starts). With one chip only, the models leave 384 MB more. When the chip is lost anyway the app starts itself again; a second loss within 5 minutes starts it without a graphics chip. `--software-window` forces that by hand.
- Photos in chats are shown from copies of at most 1280 px (`chat_pictures.py`, `chatPicture.jsx`); a picture that is gone says so. Its CSS rules had been lost since 1.0; a test now fails when a class on screen has no rule.
- `.message-content` was `overflow: hidden`, which still scrolls: "jump to message" cut the top off bubbles, and the buttons under every earlier message were never drawn (paint containment). The gap now belongs to the message and outer boxes use `overflow: clip`.
- One attached photo shows the styles above the message box in every chat; one tap and Send applies it.
- Live Voice against dictation: same Whisper model, no Gemma involved. Two differences cost the accuracy: a 0.7 s pause cut sentences into pieces (the owner's 14 s sentence became 4 turns; now 1), and Live Voice gave Whisper no hint ("my offhand sword application" instead of "my Offline Studio application"). Long speech (over 2.5 s) now waits 1.2 s; `LIVE_HINT` names the wake phrase; a short unclear sentence stays in the language of the conversation.

## 2026-12-17 Live Voice stopped after a sound without words
- Owner's diagnostic report 22:22: two `TRANSCRIPTION_FAILED` after the 20261217c install. 22:05 was a 1.1 s dictation tap with 0.4 s of sound. 21:57 was a Live Voice turn with 1.6 s of voice and no text; the text is not stored, so which cause hit it is not proven.
- Fault from 20261217c: `echoes_prompt` compared the words with the prompt including `LIVE_HINT`, so "Hey, Studio" (with Whisper's comma) counted as an echo and was dropped. The hints are now taken out first; a full echo of a hint is still caught by `echoes_context`.
- Older fault: "nothing heard" called `live.fail`, which ends the call. It now listens again (`live.retry`) and is journalled as `cancelled / NO_SPEECH`; a failing speech engine goes through `turn_failed` (three in a row need the user).
- `chat_pictures.request` no longer opens a photo on the UI thread (first one took 135 ms); known pictures are answered from memory after a file check.

## 2026-12-18 Reliability and hardware resource management
Owner brief "Reliability and hardware resource management" (2026-12-18), then "full permission, work autonomously". Stages 1-4 done; reused the existing engine manager, bridge, diagnostics and benchmarks; no new server, IPC or framework.
- One memory manager: resource_manager.py (RULES per kind of load, verdict ok/tight/short, time-limited reservations, PressureWatch NORMAL/ELEVATED/HIGH/CRITICAL with hysteresis). Every heavy load asks it first; a model that is answering is never unloaded (release_chat).
- Losses: model process (goes on once from the last words, then marks the answer incomplete; 4 losses in 10 min = a clear message), page process (reload up to 3 times in 5 min), graphics chip (replacement started inside the Qt message handler, before Qt can crash), sleep and wake (WM_POWERBROADCAST + a gap in the memory watch; a hung engine is replaced).
- A loss while loading no longer moves a model that already ran on CUDA to Vulkan for the rest of the session: same engine once more, and any fallback is retried after 10 min. Measured before: 3.3 tokens/s and 70 MB free RAM; after: normal speed.
- getAgentStatus work (vision headers, sd-cli --help) is done once in the background at start (warm_status); sdk_ready is cached once true. First-chat stall 0.5-0.7 s -> 0.18 s.
- Live Voice compares a sentence with the window in front on a thread (voice-look), not the window thread.
- Diagnostics: a sleep no longer ends as a nine-hour "freeze".
- Backups: on by default, daily, 5 kept, only after 20 s without typing (at most 1 h late). The owner's newest copy was a month old.
- benchmarks/release_check.py is the fixed release check (startup, chat, PC requests, voice in, voice out, document, switch, picture, the four losses, sleep messages, data kept, shutdown, never two engines). One hour: 46 rounds, 832/832, 506 answers kept, lowest free RAM 2.48 GB.
- Not shown: real driver reset, real sleep during an answer, real microphone, 8 hours, other PCs.

## Phase 1 reliability (2.0 mission, first assignment)
- Typing into another app: a read that times out after the keys were sent is a busy app, not a failure; the answer says it typed but could not check (test fails on the old code).
- The status after each answer (getAgentStatus) is asked on a worker thread; the window was held 10-180 ms per answer.
- Stop during a long prompt: the socket is closed at once (app free in 32-33 ms, was ~1 s). The engine notices a dropped client only if nobody asks it anything for about a second, so the next use waits that quiet second (settle_after_cancel) and stops the engine only if it is still busy 1.5 s later. 0.5 s was too short in measurements.
- First picture: the window thread never reads a model header (chat_status reads it behind and shows the file name meanwhile); numpy, Pillow, the agent and voice modules are imported on a thread at launch. 834 ms -> 69 ms (5 s after start), 402-407 ms if a picture is asked within 2 s of the window showing (numpy import race, by the PySide import hook).
- The candidate is built but not installed: the 2.0 brief forbids replacing the installed app without an explicit yes.

## Place in a chat after a lost page, invisible answer menu, installed check
- The place in a chat is remembered as "this message, this many pixels from the top", per chat, in the page's session storage (`chatScroll.js`); a pixel number alone is wrong because older messages get their real height only when drawn. It is read again 250 ms after the scrolling rests (the test was 183 px off without that).
- After a lost page the same chat, the same words and, once, the same view come back. A second loss within 60 s shows the chat instead, so a view that crashes the page cannot loop. A jump to a search result wins over the remembered place.
- Found by the browser tests: since 20261217 the "..." menu of every answer except the newest opened invisibly. `overflow-x: clip` on the message box made the menu library think the button had scrolled away. Older rows clip at their own edge, so the rule now holds for the newest answer only.
- `benchmarks/installed_check.mjs` drives the installed exe on a temporary profile (chat, stop, edit, document, voice, PC, agent, web, picture, page crash, close and reopen; on request also a killed app and a killed model). It reads stored chats from the file: `loadChat` from outside changes the chat behind the page.

## Memory of earlier chats, and no answers shaped for tests
- Owner rule (2026-12-18): no canned or trained answers, and nothing in the app shaped to pass particular questions. A synonym list and a "when does the ..." rule written while looking at test questions were taken out again; the questions they were for are counted as misses.
- A question about the person's own affairs gets at most three of their own sentences from earlier chats (`chat_recall.py`), found by the question's words in the existing history index. The model writes the answer. Nothing matching = nothing added, and the model says it does not know.
- Never used: the assistant's words, questions, orders, secrets (any sentence with "password"), long pastes, other projects, deleted, excluded or temporary chats. What has ended ("this week") answers only a question about the past.
- The model added a year the person never wrote ("27 January 2026" for next January). The rule given with the sentences now forbids it, and the grader checks every year.
- Facts told in earlier chats, four made-up sets: 7 of 38 before, 34 of 38 now (8/10, 9/9, 10/10, 7/9); questions that must get nothing personal: all right. Saved facts (quality.py memory, 20 questions): 6 before the memory service (16 Dec), 19 now.
- Known misses: a question that uses other words than the person did ("Which herb do I hate?" for "I can't stand coriander"). The general cure is meaning-based search, not word lists.

## Evidence-grounded research (2026-12-19)
- Computed answers (sums, dates, clock, unit conversion, exact document search) stay deterministic; the model may explain them. Owner's decision.
- The eight-hour run on candidate d was stopped after about 2 h 50 min: it repeated five or six kinds of question. Eight hours are run only before an important release.
- Long chats: the page checks one message per event, not all of them.
- Documents are ranked by words; meaning weighs as much as the question's words are unknown to the document. Plain fusion of both was worse on questions that use the document's own words (88 of 100 against 98).
- Web passages are ranked by words. Ranking them by meaning too was built, measured and taken out: 3 s more per question for NDCG@10 0.803 to 0.808 (benchmarks/passage_ranker.py keeps it for comparison with a cross-encoder, which needs a download and the owner's yes).
- evidence_state.py decides without the model whether each part has a passage. It may force another round, never save one: on 74 known questions it called 11 complete that were not.
- A figure no page states is listed, not deleted: it may be right, but the pages do not vouch for it.
- A part of a question is judged by the names, codes and figures in it: pages say things in other words, but not the names. A later part that leans on the one before ("what was it called before") starts no search by itself. Needless extra rounds fell from about 14 to 6 in 41 questions; agreement with known answers 57 of 74 (55 before).
- Calculations written in an answer are worked out again (evidence_state.checked_sums) and a wrong result is put right, also where it is repeated. Left alone: code, equations with letters, brackets, mixed signs, remainders, sums the user wrote, lines that call a sum wrong. Over 1,441 saved answers with "=" it changes six, all really wrong.
- Found by the varied test, general causes fixed: the app's own schedule table answered when only durations were given; words inside a quoted text decided the answer's plan; corrected and changed Python code was not run like new code; a total from a document was stated before its parts.
- Left as honest misses: Hindi "ढाई" (2.5) read as 1.5, five words with given first letters, the order in a race now and then. No rule was added for them.

## Documents: scope, state and long files in other languages
Owner directive 12-19 (documents: keep the question's scope, never swap the file for the web silently).
- Cause: a follow-up without a word of the file went to plain chat, which invented the answer (31 of 53 right). Now words decide first; when they do not settle it the loaded chat model says what a right answer needs: common knowledge, the person, or one particular thing not named (file). It does not see the file: shown its beginning it only judged whether that part mentions the matter (98 of 144). Without a decision the file is kept right after an answer from it. A pronoun after other talk belongs to that talk.
- Each answer from a file carries metrics.document_scope: found / partly / not_found / unrelated, read from the answer itself by a short model call (about 0.5 s). It is NOT a check that the answer is true; document_check is. The line under the answer offers "Search the web", which only fills the message box.
- Files too long to read whole: the model writes the question and up to 4 searches in the file's language (en/hi/mr recognised by code, others by the model). Passage found, unseen half: 24 of 120 by words, 37 with the encoder, 93 with the searches; costs about 2.7 s, only for long files.
- The figure check reads digits of every script; a figure of 3+ digits that one page alone has names the page.
Measured: benchmarks/document_scope.py 31 -> 53 of 53; document_subject.py unseen 47 of 48; a real 60-page PDF asked in four languages 7 of 8 with the right page, the 8th says it is not there (wrong, but not invented).
Left: Marathi files asked in Hindi or Marathi 4 of 8; the encoder knows mostly English (a multilingual one would be a download, needs the owner's yes).

## Voice: stopping, ending and timers in three languages (2026-12-19)
- "Stop", "wait", "never mind" said within 12 s of talking over an answer is about the voice only: it no longer pauses music or cancels a running task. Ending the call and "be quiet" work in Hindi and Marathi.
- Whisper gets its hint in the language being spoken (`live_voice.NATIVE_HINTS`, `vocabulary_in`). Cause: the English hint and name list made it write Hindi in Latin letters or loop. Only the person's own words go along for Hindi/Marathi; the window names are left out there.
- An unclear short word stays in the language of the call unless English itself is likely (0.7).
- Letters that sound nearly alike (ढ/ध/ड, ष/श, ण/न) are accepted for longer command words whose sound has one meaning. No entry was made for a particular mishearing.
- A timer that is not understood is never a song.
- Measured (real Whisper on the GPU, synthetic voice, stand-in actions, `benchmarks/live_interruptions.py`): English 14/14; Hindi and Marathi 15 -> 21 of 36. The rest are very short words the synthetic voice says badly; a real voice has not been tested. English commands 60/60, talk 20/20, two commands in one breath 8/10 (unchanged).

## Memory by meaning, and ratings that count (2026-12-19)
- Audit: suggestions after an answer, secrets refused, replace, expire, forget and hide already worked. Four gaps: thumbs changed nothing; "remember" inside a project was saved for every chat; an older conflicting fact was sent beside the newer one; facts were found only by shared words.
- Facts are now also found by meaning with the encoder that is already loaded for documents (no new model). Near facts go along marked as a rough search, at most three. For a task rather than a question the fact must be nearer. Hindi and Marathi: the newest facts, up to 320 tokens, because the encoder reads English only.
- A rating counts for the next answers in that chat and for Regenerate. After a thumbs down one optional click gives the reason. Length and simplicity reasons feed the existing StyleLearner, which still asks before it becomes a default. No model is trained.
- "Where did I put my files?" no longer counts as a missing attachment.
- Measured with the real model on a made-up person, questions deliberately worded unlike the saved facts: 2 of 24 to 23 of 24 right; not saved, so admitted 6 of 6; unrelated tasks without private facts 8 of 8; length follows the rating 4 of 4 (the note's wording was strengthened after a first run of 2 of 4, so these four are not unseen). Finding alone: 23 of 60 to 58 of 60, leaks between projects 0 of 10.
- Known limits: the "elsewhere" threshold and wording were tuned on these eight messages; some answers still name a nearby fact when the asked one is not saved; one lens question is misread as a camera lens.

## Smaller PCs: honest memory estimate (2026-12-19)
- benchmarks/smaller_pcs.py (stand-in, same PC): 9B 41 words/s on 8 GB, 19 on 6 GB, 8 on 4 GB; 4B 74, 74, 33, and 12 on the processor only. All answered 5 of 5; Stop 50-320 ms.
- A model loaded directly and shared with the card takes private memory: no discount, and a quarter more while loading. Before, 9B on 4 GB was allowed with 3.8 GB free and left 20 MB.
- A refused model now names an installed one that fits, with a button for this chat. NOT yet checked from click to answer with a real model.
- Open: benchmarks/hostile_content.py is written but has never been run; pictures and low RAM not measured again.

## Release 1.6.0: the build takes the engines from the 1.5.0 zip
- Owner: "Yes, publish 1.6.0". The first v1.6.0 tag build stopped at the runtime bundle: its release is gone from GitHub (known since 1.4.0).
- build/runtime.lock.json now pins OfflineStudio-1.5.0-win64.zip (already on GitHub) and the 86 runtime files to take from it; all are byte-identical to the installed app's. runtime_bundle.install reads "prefix" and "only". No large upload from the owner's PC. The v1.5.0 release must stay on GitHub, or a new bundle must be packed.
- The unpublished tag v1.6.0 was moved to this commit.
- CI on 5c5b5c5: 4,319 tests, 2 failed, both in test_desktop_real_window_20261216 (the same file also stopped CI for 1.5.0); cause not investigated.
