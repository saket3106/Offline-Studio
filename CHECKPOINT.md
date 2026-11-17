# CHECKPOINT — main

## MISSION / CURRENT PHASE
User mission: Offline Studio works smartly and professionally like online AI apps, Codex/Claude Code agents and local
assistants: unlimited local use, Live Voice, PC control, premium minimal UI. Update the installed app in place (no
release candidates). Owner autonomy "Ask for risky only". Commits carry NO Claude attribution (no Co-Authored-By).
Phase (owner request 2026-11-17, iQOO chat md in OfflineGPT\): find and fix every remaining bug; PDF edits work every
time; chat must resolve follow-ups and give very detailed, accurate, cited answers after web research; test strongly
(unit + real app), install in place, final report. Older STATE history (15t..15aa): git log, DECISIONS.md,
Documentation/OfflineStudioAudit/FINAL_STATUS_REPORT_2026-11-15.md.

## STATE 2026-11-18 (parity brief docs/parity, Phases 0-3 shipped)
Owner request: docs/parity/OFFLINE_STUDIO_CHATGPT_PARITY.md + reference frames + two recordings -> "majorly improve".
Installed: Route-20261118b (exe 262b8725…, backup pre-Route-20261118b, db ok). Rollback: install --name Route-20261118a
(or Route-20261117f for the pre-parity UI). Next build: prepare --prior Route-20261118b.
929cb5f parity pass 1: parity.css (Black/Paper tokens, motion), shell.jsx (Rail, ProfileMenu, StatusChip, QuickActions,
tool chips, searchable + menu, EffortMenu, ProjectsSection, feedback), temporary chat (Store.mark_temporary /
discard_temporary, tests/test_temporary_chat.py), attachPastedImage, setReasoningMode, Qt page background, index.html
inline theme. 9b07bc1: readTheme prefers offlinegpt-ui-themeMode (legacy key made start-up flip Paper->Black).
VERIFIED-REAL: rail/status chip/quick actions/effort/temporary toggle present; temporary chat answered, never listed,
temporary list empty after leaving; theme steady Black t+10..34 s; profile-menu theme switch; screens in
docs/parity/screens/phase-1..3 (titles masked). Suite 2166 OK; node 55; vitest 62.
Docs: docs/parity/AUDIT.md, PROGRESS.md. Later phases not started: 4 Images page, 5 Library folders + Scheduled tasks,
6 Customize + full-page Settings, 7 window menus / sentence-case titles.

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
None owed. If the owner continues the parity brief: Phase 4 (Images page) per docs/parity/PROGRESS.md; parity.css is
the last CSS layer; vite build BEFORE prepare --prior Route-20261118b.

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
Flaky: test_handoff_acceptance timing, test_agent_approved_execution output bound, test_model_runtime under RAM pressure.

## QUEUE / OPEN
1 Real-speaker barge-in UNTESTED (internal-only rule). 2 Screen-by-screen visual polish; voice/multimodal; performance
and accessibility audit. 3 Specialists (image/vision/voice/research/documents) still status-only in the registry.
