# CHECKPOINT — main

## MISSION / CURRENT PHASE
User mission: Offline Studio works smartly and professionally like online AI apps, Codex/Claude Code agents and local
assistants: unlimited local use, Live Voice, PC control, premium minimal UI. Update the installed app in place (no
release candidates). Owner autonomy "Ask for risky only". Commits carry NO Claude attribution (no Co-Authored-By).
Phase (owner request 2026-11-17, iQOO chat md in OfflineGPT\): find and fix every remaining bug; PDF edits work every
time; chat must resolve follow-ups and give very detailed, accurate, cited answers after web research; test strongly
(unit + real app), install in place, final report. Older STATE history (15t..15aa): git log, DECISIONS.md,
Documentation/OfflineStudioAudit/FINAL_STATUS_REPORT_2026-11-15.md.

## STATE 2026-11-19 (Route-20261119c installed; Motion 20/20 PASS)
- Installed: Route-20261119c (candidate exe 19b7e559…, uiMismatches none, DB backup ok, 956 chats). Chain: Route-20261119b -> Route-20261119c. Rollback: install --name Route-20261119b.
- Commits this pass: 8e3417c E6 Motion 20/20 pass and appSmoke hook timeout fix; 5ff653c Release: seal source manifest for Route-20261119c.
- Motion: 20/20 PASS recorded in docs/parity/qa/Route-20261119b-motion-20of20/motion.md. All cases (menu_plus, menu_effort, menu_profile, menu_header_more, menu_close, popover_model, popover_status, dialog_settings_open, dialog_settings_close, tooltip_icon_button, toast_delete_undo, route_home_to_images, route_images_to_library, route_library_to_projects, route_chat_switch, tab_images_indicator, segmented_theme, message_action_reveal, composer_grow, send_stop_morph) pass within motion gate tolerances.
- Tests: vitest full suite 33/33 files, 176/176 tests pass. Python tests.test_contracts, tests.test_image_brief, tests.test_ui_user_name, tests.test_tool_workflow, tests.test_assistant_actions all pass. Frontend lint, design-lint, contrast (42/42) pass.
- Verified live over CDP on port 9333 against installed app: .workspace-view.images-page .image-card-thumb transition: none rule active and verified.

## STATE 2026-11-18 night (FUNCTIONAL F0-F6 + POLISH 2-4 done at unit/mock tier; z2 installed)
- Installed: Route-20261118z2 (chain x > z > z2; y build refused, folder left as evidence). Rollback: install --name
  Route-20261118z (or Route-20261118x for pre-pass). Next: prepare --prior Route-20261118z2 --name Route-20261119a.
- Commits this pass: 7a9babb F0.5 control map/smoke, a91e615 F1-F3, 8448471 UI fixes, 188dcdf F5 atomic writes + named
  model errors, 25a80b6 F6 perf, 898dfb2 reviewer test fixes, 8aa7376 F3 Repair library, packaging RUNTIME_PACKAGES
  (contracts/ approved), integrity default DB, screens.mjs Knowledge tab, 64f26c2 POLISH 3 design lint + sweep.
- Evidence: docs/parity/qa/Route-20261118y-mock (252 shots, 4 fail = stale tab name, re-shot -recheck 4/4),
  Route-20261118z-sweep (motion 16/20; rerun: dialog_settings_open 221/241 vs 180 and segmented_theme 158 vs 200 still
  miss), perf.md (all 4 mock budgets pass), FINAL_REPORT_20261118.md in docs/parity/review-20261118.
- Live DB (read-only): 369 library images, 15 missing files, nothing else. Repair NOT run: owner decides
  (Settings > Backup & recovery > Check library > Repair library moves them to Trash).
- Not run (needs real models / long runs): F1 VL tier, F4 real-app suite, F6 first token + FLUX timings + 45-min soak,
  renderer-kill/cancel, reviewer re-score >= 8/10, 2-minute tour video.

## STATE 2026-11-18 evening 2 (POLISH Step 0 done; F0.1-3 contracts committed, not yet installed; x installed)
- Commits: 902c7f9 QA harness (tools/qa: shoot.py/shoot.mjs/screens.mjs/qa_helpers.js/cdp_driver.mjs, motion.mjs +
  motion_diff.py; mock ?empty), a0ec5be model popover unclipped (refinement.css .topbar-left overflow visible) + plus/model/
  mode menus fade out (presence.js), 1756149 F0 contracts (contracts/, tools/gen_contracts.py, ARCHITECTURE.md tables,
  @checked on all 136 public slots, dataAccess.js call/event checks, 6 unused slots removed, tests/test_contracts.py).
- Evidence: docs/parity/qa/Route-20261118x/ (256 shots 0 failures, index.html, motion.md 12/20, review.md: 7/64 screens
  pass, P0 10 / P1 135 / P2 83). Mock dev-mode run: 0 contract errors (docs/parity/qa/contracts-probe).
- Review P0s (to triage in Step 2; some may be mock-only): lightbox title shows data: URL; model rows "NaN GiB"; image
  request shows no placeholder/progress; undo toast not visible after delete; projects_empty raw "Workspace bridge
  unavailable."; settings Memory shows fixture string; Email account stuck "Loading..."; plus menu clipped at 1280x800.
- Motion gaps (Step 2): no styled tooltip (native title); composer height jump; route_home_to_images 368 ms and
  route_chat_switch 266 ms (double animation); dialog open 282 ms; segmented 148 vs 200.
- Release note: contracts/ is a new package -> added to NEW_FILES and inplace.spec hiddenimports; verify the next build.
- 81/136 bridge methods have no behaviour test referencing them (list via the snippet in test_contracts idea).

## STATE 2026-11-18 afternoon (POLISH Step 1 P0 shipped on x; Step 0 harness next)

Briefs: docs/parity/review-20261118/{POLISH_PASS_PROMPT,FUNCTIONAL_INTEGRITY_PROMPT}.md. Order: Polish 0 harness, Polish 1

P0, FUNCTIONAL F0-F6, Polish 2-4, one combined report. Feature freeze.

Installed: Route-20261118x. Chain ...v>w>x. Rollback: install --name Route-20261118w.

Next build: prepare --prior Route-20261118x --name Route-20261118y.

Commits: c042c34 editor crash (strokes in ref, rAF paint, undo/redo, 200-stroke test); 2003628 1.4 recase_title +

recase_existing_titles (meta title_case_migration_v2, backup title_case_backup_v2; 246 of 951 titles changed on x,

backup has 246); 9665e59 1.3 getChats empty flag, sidebar hides unpinned empty chats, New chat on empty chat = focus

only, index idx_messages_chat; 3b7794d 1.5 Black/Paper/System + fadeTheme (view transition 200 ms); a5cb4da 1.2 route

fade 120 ms (App effect on activeView animates main children), Settings scrim 180 ms + panel scale .98.

VERIFIED-REAL on x (scratchpad p1probe.js, p1set.js; labels/durations only): 0 New chat rows in Recents; New chat

twice keeps row count, stays empty, input focused; route animations [180,120]; settings dialog opacity:180 scale:180,

overlay opacity:180; theme radios Black/Paper/System; startViewTransition available.

Editor on x: NOT yet verified real. Real CDP mouse strokes (new qa/cdp.mjs "mouse" command) threw no errors but landed

on .lightbox-image (a viewer opened by my probe covered the editor), then editor and viewer closed and the view went

to an empty chat without my input -> owner likely active; I stopped driving the app. DB check: 0 messages/30 min, one

empty draft row 1db550e7 (15:53, launch), nothing else. Re-run p1edit with the lightbox closed when the app is idle.

Finding P1: lightbox icon buttons have no aria-label/title (fix in the Step 2 tooltip sweep).

Line endings: Python write_text writes CRLF here; tests that match newlines must use 
?
.



## STATE 2026-11-18 late night (D2 skeletons + D3 sidebar rows shipped on w; D5 next)
Installed: Route-20261118w. Chain ...u>v>w. Rollback: install --name Route-20261118v.
Next build: prepare --prior Route-20261118w --name Route-20261118x.
Commits: 2b25804 chat-list skeleton (chatsLoaded) + library skeleton (loading||viewLoading), new row grows in
(.history-row.is-new, parity-row-in), deleted row collapses 160 ms before deleteChat (removingChatId); 36a262f new rows
detected against navigationChats (drafts hidden until first message). Vitest 100.
VERIFIED-REAL on w (scratchpad d3rows.js, d3rows4.js): real send from an empty chat -> active row is-new with
parity-row-in; delete -> is-removing + parity-row-out, row gone, toast Undo restores it. Skeleton not observed live
(list loads before CDP attaches) -> UNIT-TESTED.
INCIDENT (fixed): probe d3rows3 clicked the first sidebar row thinking it was New chat and sent one QA message into
the owner's most recent chat (ea295889…). With the app closed I backed up the DB to
UserData/offline_gpt.pre-qa-turn-cleanup-20261118.sqlite3, deleted exactly that user message (exact QA string) and its
reply (ids 3679, 3680), reset chats.updated to the previous message; history_entries had no rows for them, chat marked
dirty by trigger. Rule: a probe that sends must first assert .chat-workspace.is-empty, no .message-row and no active row.

## STATE 2026-11-18 night (D3 motion shipped on u; D5 next)
Installed: Route-20261118u. Chain ...q>r>s>t>u. Rollback: install --name Route-20261118t (s = D1 only).
Next build: prepare --prior Route-20261118u --name Route-20261118v.
Commits: e872cce D3 motion (chat cross-fade 120 ms via Element.animate on .conversation-inner keyed on chatId, per-chat
scroll Map chatScrollPositions + pendingScrollRestore, Send/Stop icon remount morph, menu spring --ease-spring 180 ms
from trigger origin, checkmark stroke draw 160 ms, toast action {label, run} + Undo after chat delete via
manageChats(ids, true)); 84dafb5 loadChat path restores scroll too. New test frontend-source/src/motion.vitest.jsx.
VERIFIED-REAL on u/t (CDP, scratchpad d3probe.js/d3scroll.js, positions and animation names only): plus menu
parity-menu-in 180 ms, effort menu scale spring transition, Send morph span present, toast Undo clickable and runs
once, cross-fade 120 ms, scroll 300 -> other chat -> back = 300. UNIT-TESTED: checkmark draw (effort on Auto shows no
check). Vitest 98, node 66. Still Partial: sidebar row slide-in/collapse (virtual list remounts rows on scroll),
list skeletons, tooltips (native title).

## STATE 2026-11-18 evening (PARITY_NEXT_PROMPT A, B, C done; D1 + D4 shipped, D2/D3 partial; D5 next)
Installed: Route-20261118s. Chain ...n>o>p>q>r>s (c failed: never reuse). Rollback: install --name Route-20261118r.
Next build: prepare --prior Route-20261118s --name Route-20261118t.
Commits since p: c37899f checkpoint, 3328e33 tools/ui_inventory (walk.ps1 UIA via PowerShell 5.1, inventory/summarize/
diff/motion.py, redaction of history names, typed values, "<verb> for <item>"), 1bcf4ff D1 metrics (parity.css block,
sidebar 260 default via PanelResizeHandle initial), 9a57bb2 D4 curly apostrophes/ellipsis, 035d7bf + d314047 D1
follow-ups (elevate.css `.composer-wrap > .composer-shell` !important won; plus-item grid row gap; D3 action-row fade).
VERIFIED-REAL on s (CDP computed, scratchpad d1audit.js/menuprobe.js): header 52, chip 14/600, rail 56 / icons 20
stroke 1.75 computed (attribute 1.8 overridden) / gap 4, sidebar 260, rows 34/r8/px10/14, group label 12/500 --text-3
bottom-aligned in 38 px virtual slot (~16 px above), composer 52 r26 8/8/8/16 + focus border-strong + 3px .06 ring,
profile menu items 32, plus 2-line items 36, plus menu min-width 220. Shots (titles masked): docs/parity/perf/
D1-home-{light,dark}.png. Quick chips/tooltips: native title tooltips (not styleable) -> Partial.
Docs (git-ignored): inventory/ (7 Offline Studio states), OFFLINE_STUDIO_INVENTORY.md, PARITY_DIFF.md (reference side
waits for Saket's CAPTURE_CHECKLIST.md run), inventory/MOTION.md (in-page getAnimations, reference column pending),
ARCHITECTURE.md (7 sections, 6 unused slots). Suite 2247 OK, node 66, vitest 92.
Partial D2/D3: chat cross-fade, menu origin spring + checkmark draw, send->stop morph, per-chat scroll restore,
sidebar row slide-in/collapse+undo toast, skeletons. D5 (phases 4 Images, 5 Surfaces, 6 Settings page, 7 Hardening)
not started; PARITY_DIFF is the acceptance list once the reference capture exists.

## STATE 2026-11-18 late (Phase 4 closed for this pass; PARITY_NEXT_PROMPT part A done incl. A3; B, C, D next)
Installed: Route-20261118p. Chain ...h>i>j>k>l>m>n>o>p (c failed: never reuse). Rollback: install --name Route-20261118o.
Next build: prepare --prior Route-20261118p --name Route-20261118q.
Commits: 51fb4e5 1e40bf4 7109fab (Phase 4b/4c editor, whole-image canvas, edit chat titles), 8721bf7 A1 warm load,
5bda5bf A2 shell polish + sentence-case titles (migration backup in intelligence_meta 'title_case_backup', 409 rows),
4a26355 rail 36x36, 378907e one sidebar toggle, f3004d2 live metrics into message.metrics, c3522f6 stage rows visible,
2fbae97 A1 rest (Unload after idle incl. Never, real load %, one waiting indicator, retrieval_decision in metrics),
90ed26f warm load forwards progress to a waiting turn + pushes modelHealth; prefill not labelled a file search.
VERIFIED-REAL on p (A3 cold-start recording, docs/parity/perf/A1.md table): "hello" at 11.4 s shows Loading Qwen3.5 9B
1%>27%>52%>77%>97%, chip Idle>Ready 14.7 s, only the memory question shows "Searching your files…", sidebar, chips,
temporary chat. Earlier on j-n: action row/menus, temporary dashed composer, Help me write chip, image strip, rail.
Docs (OfflineGPT/docs/parity, git-ignored): perf/A1.md + A1-launch-to-answer.webp, AUDIT "Part A status", PROGRESS.
QA chats trashed. Suite 2242 OK, node 66, vitest 92. Recorder: scratchpad record2.mjs + mkwebp.py (not durable).
Owner may use the app during sessions: check busy/draft over CDP before closing it for an install.
Remaining: part B tools/ui_inventory (observe only; installing uiautomation/pywinauto needs owner approval), C
docs/parity/ARCHITECTURE.md, D polish spec D1-D5, final report (Shipped/Partial/Blocked/Files/Manual test/Perf/Risks).

## STATE 2026-11-18 (parity brief docs/parity: Phases 0-3 closed, Phase 4a in progress)
Installed then: Route-20261118h (Never clamp + Images page).
Phase 3 closing commits: cb56ad4 c5dbd03 6c5b8ad de53ec2 59a27cc d6850d8 50a2c3a 49c8c82 (3a-3g, §13 menus, View>Theme,
Ctrl Shift T), 6b2b62d effort chip, ccdfe1d retry/self-correction regressions + katex NEW_FILES, df3d0cc Delete project
(two-click), e508560 projectDelete in app.py allowed set + guard test, b585257 thumbs + status bar persisted in DB
(web view loses localStorage between launches), b476750 Internet access = Never cannot be overridden by any caller
(intelligence_engine.prepare clamp; tests/test_no_network_never.py tripwire + positive control).
VERIFIED-REAL (g/h): project with two chats in sidebar, delete; + menu search; both chips; thumbs and status bar survive
restart; effort Qwen High 62 s deep / Off 5 s none, GPT-OSS High/Low; policy Never: weather/stock/web-chip answered
offline, metrics show no fetch, netwatch 0 non-loopback connections (2 runs, 150 s + 200 s); policy restored to
hybrid/always. Screens docs/parity/screens/phase-3b (titles masked).
Phase 4a 9951f3a: images.jsx (Images page Explore/Templates/My images, pinned composer, Upload a photo, composer
strip + style chip), src/data/image_templates/*.json (36 original). VERIFIED-REAL on h: rail Images selected, 16+1
Explore, 20 Templates, My images grouped; Watercolour 1:1 generate -> new chat, request "Create a square image of ...
in loose watercolour ..." 41 s, Library row FLUX.2 Klein 2160x2160; strip 16 cards, style chip, Esc hides, chip x
clears. Uncommitted at this point: chip order/upload tile CSS, "Subject…" placeholder, thumbnails
(tools/make_template_thumbs.py renders 36 WebP with sd-cli 4 steps; imageThumbs.js lazy chunk; NEW_FILES entry).
Phase 4 still open (brief §14): ImageRouter + GPU queue, editor (mask/inpaint/expand/compare/versions), personal
references, reference search pipeline, style RAG, provenance, Save as template, My images bulk actions.
After Phase 4: owner's Downloads/PARITY_NEXT_PROMPT.md, parts A (speed + one indicator) > B (UIA inventory, observe only)
> C (ARCHITECTURE.md) > D (polish spec + phases 5-7).
Risks: workspace.jsx calls projectAttach (no backend action); other localStorage-only UI state lost on restart;
GPT-OSS RAM/commit guards.

## STATE 2026-11-17 (previous request, complete)
Installed: Route-20261117f (exe e68c864a…, backup pre-Route-20261117f, 929 chats, db ok). Rollback: install --name
Route-20261117e. Next build: prepare --prior Route-20261117f --name Route-20261118a.
9548704 (17e): owner said the 17d home bar was "very big" and wanted "single lined, no cards": home is now greeting +
one 53 px single-line bar + privacy footnote; HomeStarters removed (Create image stays in the + menu). Workspaces
(Assistant, Projects, Knowledge, Documents, Library, Image Studio, Settings) restyled: 28-30 px titles, borderless
rows/templates/tiles. VERIFIED-REAL home (shot new_chat_Route-20261117e.png); workspaces VERIFIED-MOCK.
71018b8 (17f): from a Claude/ChatGPT desktop feature comparison: top-bar title menu (pin/rename inline/branch/
export/delete; VERIFIED-REAL items), long sent messages fold with Show more (VERIFIED-MOCK), Shift Esc focuses the
message box (VERIFIED-MOCK), Ctrl Shift C copies the last response (UNTESTED by hand). Not added: temporary chat
(needs storage change). c602c5d (in 17d): third UI pass
after the owner said the first two showed "no major improvement" and asked for a new chat with "no cards, just proper
bigger font": greeting 34-46px/600, two-row home composer (17px text, then tools), starters as plain text (no border),
memory read-out hidden on an empty chat, sidebar rows 14px/38px, reading type +1px (16px) with 44px between turns.
VERIFIED-REAL (CDP computed styles + screenshot Documentation/OfflineStudioAudit/new_chat_Route-20261117d.png);
light theme, 760 px width, collapsed sidebar VERIFIED-MOCK. Other workspaces unchanged in this pass. 8be9522 (in 17c): workspace UI pass
(field focus on border, sentence-case labels, Library segmented switch; VERIFIED-REAL via CDP computed styles). Suite 2163 OK (9 skipped);
frontend node tests 55 + vitest 62 pass.
Commits this request: e8e076a PDF replacement fits every time; 8e1f8a6 follow-ups keep subject / web carry-over / long
answers; 4b6c8b0 branding Offline GPT -> Offline Studio; f64f699 edit-request wording never becomes the new text;
f1d056b answer-quality fixes (generic follow-up words, detail guidance before the citation line, phone-sized figure
limits _fits_item, Storage plausibility, rupee prices under a lakh in full, [Previous Context] tag strip, overview plan,
outlook note never names a latest model); b9bac3b UI elevate.css (one-line shimmering reply status, breathing streaming
dot, composer focus rectangle removed, sidebar labels nowrap, hover user actions).
VERIFIED-REAL on 20261117b: PDF "replace Ann Lee with Zoe Quixley-Montgomery in this pdf" on the rotated synthetic
certificate: 5 s, exact name, no leftover wording, rendered output checked. Chat (scratch list heldout17c): web
overview 212 words 4 cited; "complete detailed info about it" 462 words 6 cited (carry-over web); Pixel 11 follow-up
"expected launch date and specs" kept the subject; "tell me about" overview 199 words; detailed local 474 words;
simple facts stay short. UI: elevate.css loaded, composer textarea outline none (CDP). Loading line and streaming dot
VERIFIED-MOCK only (visual).
OPEN (not fixed): local model facts can be wrong without web (Fairphone 5 year); product outlook still opens with
"No, ... not launched"; web comparison left Pixel 9a cells "not specified" when pages lacked figures; eslint
react-hooks rule missing in assistantCards.jsx (config, pre-existing); Projects and Knowledge layouts unchanged (reviewed, consistent).

## NEXT STEP (exact, executable)
1) F0.3 happy-path tests for the 81 untested bridge methods (batches; real temp Store where possible). 2) F0.4 DONE cb6990d (contracts/jobs.py JobBoard, getJobs slot, frontend jobs.js + useJob adopt-after-reload; workspace jobs only, chat/image/voice runs still use their own events). 3) F0.5 docs/parity/qa/CONTROL_MAP.md (one row per visible control, each with a test). 4) F1-F6.
5) POLISH Step 2: fix every review.md P0/P1 + motion gaps, re-shoot, re-review (separate reviewer). 6) Release y
(contracts package in build), real-app verify, Steps 3-4, combined report.

## TOOLS / HOW
PY=C:/Users/mesak/Documents/OfflineGPT/Recovery/Engineering/reports/production-repair-20261021/sdk-build-input-env/Scripts/python.exe
Run from Source (git root): PYTHONPATH=".;tests" "$PY" -X utf8 -B -m unittest tests.<module>; full suite
PYTHONPATH=. "$PY" -X utf8 -B -m unittest discover -s tests -p 'test_*.py' (~2 min, run in background).
$S = C:/Users/mesak/AppData/Local/Temp/claude/2fc3f0c17dbdeb8a/7f0a5482-4b07-4efb-a0e0-e8ed5bfd8ca9/scratchpad
Real app: bash $S/scen.sh <suffix> <list> ("+ " line continues the chat) -> scen_<suffix>/N.json; node $S/doc.mjs.
Release: tools/release_inplace.py prepare/build; PACKAGING_COMPATIBILITY.json "PASS"; close app by process name, wait
until none remain + 8-9 s; install; relaunch with QTWEBENGINE_REMOTE_DEBUGGING=127.0.0.1:9333; rollback --name <prior>.
Metrics: UserData/logs/turn_trace.jsonl; DB read-only file:UserData/offline_gpt.sqlite3?mode=ro (never print message
text or titles). chat_context stays 4096.

## FINDINGS LEDGER
- integrated_runtime prompt fit: drop old turns -> shorten tool output -> document excerpt -> evidence_shortened (80% per
  pass, figures kept) -> system_shortened (cuts the MIDDLE, keeps 72%): evidence must fit.
- Output budgets (memory_manager): math 450; factual/normal/summarization/tool_required 800; writing/document 1200;
  coding 1600; app.py maps deep-mode normal/factual/summarization to coding.
- intelligence_host.begin() skips when resuming or when requestDigest == sha256(text); prepared() resumes answer().
- release prepare --prior MUST be the installed build; prepare admits NO new root .py modules or frozen deps; vite build
  BEFORE prepare; never edit Source during a release build. Release tool trims chain authorities to 64.
- Shell heredocs turn \b into 0x08 in patch scripts: use the Write tool.
- agent_mcp.WorkspaceTools.call: grant consumed BEFORE clean_relative. GrantAuthority.used {id: expires}, cap 4096.
- app.py research thinking-downgrade must require research['sources'].
- Local SearXNG (owner approved 2026-11-15): WSL distro OfflineStudio-Search, 127.0.0.1:8888, started by
  research_network.local_search_available(); falls back to DuckDuckGo. DDG lite asks for a human check on every query.
- open-meteo robots-disallowed -> MET Norway; no tzdata -> research_network._FIXED_ZONES; Wikipedia 429 retried.
- Dev preview .claude/launch.json "studio-mock" (vite :5179, /?mock); qa/cdp.mjs drives the real app over CDP 9333.
- Never test "I live in X" in the real app (writes the profile city). Test internally only (vmic, muted output).
- Owner rules: improve generally, never patch for tested questions, use held-out sets; owner web rule DECISIONS line 60.

## PRE-EXISTING FAILURES
Flaky: test_helper_process_guard live-parent case under heavy load (passes alone), test_handoff_acceptance timing, test_agent_approved_execution output bound, test_model_runtime under RAM pressure.

## QUEUE / OPEN
1 Real-speaker barge-in UNTESTED (internal-only rule). 2 Screen-by-screen visual polish; voice/multimodal; performance
and accessibility audit. 3 Specialists (image/vision/voice/research/documents) still status-only in the registry.

## 2026-11-19 marathon checkpoint (Route-20261119b installed)
- Installed Route-20261119b (exe f6d38106…, uiMismatches none, DB backup ok, 956 chats). Prior builds kept: Route-20261119a, Route-20261118z2.
- Commits: 2ce9c1c E5 part 2 Settings, 048be87 E6+E7, 5cfe842 D4/D5/C4 thumbs 36/36, plus release fixes (imaging.residency sealed, no PIL.ImageStat, WebP previews sealed).
- IMPORTANT: run `node_modules/.bin/vite build` in frontend-source before prepare, or the release ships the old ui/.
- Ledger todo: A3/A5 partial, A7, C1-C7, D6, F1-F5, F7, G1-G5. Motion probe: re-run against the installed build (last 18/20 under FLUX load).
