# CHECKPOINT — main

## MISSION / CURRENT PHASE
User mission: Offline Studio works smartly and professionally like online AI apps, Codex/Claude Code agents and local
assistants (Jarvis/Alexa): unlimited local use, Live Voice, PC control, premium minimal UI. In-place install authorized.
Phase: Intelligence overhaul (owner brief 2026-11-15 "MASTER INTELLIGENCE ENGINEERING OVERHAUL"; report in
ENGINEERING_REPORT_INTELLIGENCE.md). Route-20261115y installed (see STATE). Data in UserData.
Next build: --prior Route-20261115y. Launch exe is "Application\Offline Studio.exe" (not llama-server.exe).
15c = a33c11f extractor (tables/JSON-LD/PDF), c3211dc streaming, d7f93d6 + 5554c05 app-built comparison table
(intelligence_engine page_facts/build_fact_table/fact_table_context/place_fact_table, gap round GAP_SEARCH).
Real-app runs: battery_u_* = 15b (before), battery_v_* = 15c (after; heldout5 new comparisons, 1b, 4).
n_ctx_slot = 4096 confirmed in UserData\logs\llama-server.log on 15b (VERIFIED-REAL). Install: after the app exits, wait 8 s more or the exe copy hits WinError 32.
Owner autonomy rule: "Ask for risky only" (DECISIONS 2026-11-13). Commits carry no Claude attribution.

## STATE 2026-11-15 final (15aa, tool use + speed + Assistant dispatcher)
Installed: Route-20261115aa (exe e66b0bc4..., backup pre-Route-20261115aa, 887 chats, db ok). Next build: --prior Route-20261115aa.
Commits 735c5b3 (intelligence.numeric_word_problem/requested_tools; app.py calculator_first + RequiredTools ->
tool_choice=required with HTTP-400 fallback to auto in integrated_runtime; strip_instruction_echo; festival note wording;
assistant_agent _run/quick via CapabilityDispatcher + AssistantActionAdapter, Allow binds exact-argument approval),
88d1c70 (calculator_first also for 'standard' profile; explicit system tool_note on required rounds because bundled
llama-server does not enforce tool_choice=required). Suite 2099 OK.
VERIFIED-REAL scen_waa (word_aa.txt = 15 old + 4 regression + 5 new held-out): 24/24 correct; 20/20 word problems made
exactly one dispatcher calculator call (resultStatus success); 9-13 s each (15y baseline 31-75 s, 15z up to 95 s);
one self_correction_loop retry (#24 ratio, 38 s). No leak phrases seen. Minor: simple-interest quick-path answer added an
unasked compound-interest sentence. Open: specialists (image/vision/voice/research/documents) still status-only in the
registry; Agent still validates/executes on its own (envelope only); performance baseline not measured.

## STATE 2026-11-15 final (15y, orchestration)
Installed: Route-20261115y (exe 4018c2bd..., manifest 52e65974...; backup pre-Route-20261115y, 844 chats). Next build: --prior Route-20261115y.
Owner override 2026-11-15: update the installed app in place instead of a separate release candidate.
Commits f3644bc (tool_registry CapabilityRegistry/discover/envelope/PermissionBroker/CapabilityDispatcher + adapters;
app.py chat tool calls via dispatcher; metrics orchestration_trace, capability_excluded; _local_tool_schemas from registry),
d656c09 (agent_result_envelope in agent trace). Suite 2092 OK. Real-app 14 prompts all correct (scen_y, scen_y2).
Finding: zero native model tool calls in 14 live turns (fast paths answer) -> dispatcher path live but unobserved in real app.
Open: Assistant cards + specialists not on dispatcher; 'Some requested details may not be fully met.' leak; train word
problem 57 s. Report: Documentation/OfflineStudioAudit/FINAL_STATUS_REPORT_2026-11-15.md.

## STATE 2026-11-15 latest (15w, 15x)
Installed: Route-20261115x (backup pre-Route-20261115x, 842 chats). Next build: --prior Route-20261115x.
Owner decision (DECISIONS.md): Automatic mode web-searches movable festival / bank-holiday dates. Commits 113fe4d
(intelligence_engine.festival_date in needs_web), 273ed8d (festival_date_context: dates sources state for the asked
year, with ids, added to research context). Suite 2065 OK. VERIFIED-REAL (scen_x, scen_y): Diwali 2026 = Sunday
8 November (was 1 Nov from memory, then 14 Nov before 273ed8d); Holi 2027 answered from a cited source.
Small open item: the Holi answer echoed "according to the most supported source" (instruction wording leak).

## STATE 2026-11-15 late (15u, 15v)
Installed: Route-20261115v (prior 15u; backup pre-Route-20261115v, 832 chats). Next build: --prior Route-20261115v.
Commits: adddbd1 (intelligence.clock_answer: pure date/day/time asks answered from the clock in
resolve_deterministic_task; conversation_memory.history_window/history_window_answer + search(since,until):
"what did we talk about yesterday / N days ago / last week" lists that window's chats, app.py memory_window lets the
direct path run with zero sources; capability intro "private AI app…"; no-decision closest only whole-topic chats;
research answers drop ".00" on rupee prices), ad0cc6e (intelligence.calendar_answer: weekday / days-until for one
explicit date or fixed holiday; repeated chat titles grouped; "shopping" response plan for budget buying advice).
Rejected: auto web search for budget shopping (conflicts with owner rule 2026-11-09 in test_web_provider
test_fresh_and_hybrid_routing: "top 5 phones under 30000" stays local in Automatic). Full suite 2062 OK.
Real app VERIFIED-REAL (scratchpad scen_v, scen_w): date, time, Christmas = Friday, 26 Jan 2027 = 72 days Tuesday,
15 Aug 1947 = Friday, yesterday's chats grouped, "3 days ago" none, laptop advice hedged with web offer, all 5 s
except model answers. Open: Diwali 2026 date answered from model memory as 1 November (believed 8 November) — lunar
festival dates need web or a maintained calendar; riddle latency; items listed in the 15t STATE below.

## STATE 2026-11-15 (intelligence overhaul, 15t)
Installed: Route-20261115t (prior 15s; backup pre-Route-20261115t, 799 chats). Next build: --prior Route-20261115t.
Commits: 5f617a2 (capability registry tool_registry.CAPABILITY_FEATURES/capability_context/CAPABILITY_ANSWER,
is_app_capability_question; memory_intent pronoun follow-up only after a history request), 5a14445 (history_plain_answer,
Memory.context_fast standing preferences + content-word overlap, pc_control find_files skips chat searches, brief
comparison plan, greeting guidance), b0875a1 (exact-message / "what did I say" history intent, find-chat list, dedupe,
memory_plain_answer metric hides footer, app how-to regex, strip_self_introduction, concept comparisons local, fact_lines
drop missing, 3+ close figures -> range), 6e200a0 (spoken arithmetic in math_engine, history_direct_answer no-model path
in ChatWorker before resolve_deterministic_task), 96dd9de (currency "in Indian rupees", one-line "which is heavier" direct
plan, app_feature/app_overview plans), 6f314fb (whole-word topic match, "what did I say" not-found), ec7c809 (no
"registry" wording). Real-app batteries (scratchpad scen_o..scen_t, scen.sh + set_*.txt) VERIFIED-REAL on 15s/15t:
capabilities overview, single-feature yes/no, find-chat list, no-decision answer, greetings, continuity, 87 math, live
currency (ECB rate), RAM vs storage local. Full suite 2052 (1 RAM-pressure flake test_model_runtime, passes alone).
Open: riddle "which is heavier" takes ~25-70 s (deep reasoning); capability intro mentions "playing music"; no-decision
answer can list weakly related "closest" chats; web brief comparison wrote an EMI bullet and "₹89,900.00"; scenario C
(saved preference in a new chat) only unit-tested (avoids writing fake memories to real data); model switching (I) and
offline mode (J) not run in the real app.
15m = 62bd171: brief comparisons get BRIEF_COMPARISON (<~120 words, <=4 bullets, no headings); VERSION_RULE on every
comparison; render_fact_table shows unlabelled versioned figures spreading >10% as "low [id] to high [id] (varies by
version)" (_version_range). battery_m (15m, set_j) VERIFIED-REAL: brief = 84 words / 4 bullets; City mileage
"17.8 to 27.26 kmpl (varies by version)", prices as lakh ranges; detailed + table phone answers correct.
Correction to battery_k note: iPhone 16 Rs 89,900 is source-backed (apple.com structured data, Amazon M.R.P.; Amazon
selling price Rs 79,990 parsed as a column label). Small open items: brief answer still wrote a "Not found" bullet
instead of leaving it out; "1 table value not found" note shows on prose answers; Verna mileage lists 3 close figures.
15k = b3b1ddc (zero-source run keeps the model's table) + b6b83e1 (owner approved: product spec/price comparisons
auto-search, needs_web -> product_comparison). 15l = 8894501 monochrome interface (owner brief: no colours, dark warm
neutrals, no logo mark, Inter everywhere, answers at chat text size regular weight, single-line composer that grows for
long text / newline / attachments, Appearance = Display + Chat rows; Response font, Navigation on startup, Context
behavior removed). VERIFIED-REAL on 15l: composer 53px -> 127 (long) / 107 (newline) -> 53; answer and user text follow
Text size; Appearance rows; dark + light screenshots (scratchpad shots/real_l_*). Backend suite 2019 OK.
battery_k (15k, auto-search) fact-check: detailed + table iPhone 16 vs Pixel 9 correct; Honda/Verna engine + Verna
5-star correct. OPEN: "briefly compare" answers are not brief (9 aspects) and had errors (iPhone 16 Rs 89,900 - 128GB
launch was Rs 79,900; a 6.7-inch option = the Plus; Pixel 9 45W charging - it is 27W); City mileage cell mixes the
27.26 kmpl hybrid with ~17.8 petrol (variant mixing).
Remaining table issues seen in probes: laptop "Battery life" rarely found; some prices show two listings without labels.

## NEXT STEP (exact, executable)
Search engine: local SearXNG (owner approved 2026-11-15) in WSL distro OfflineStudio-Search (SearchEngine\wsl), on
127.0.0.1:8888, started by research_network.local_search_available() via /opt/searxng/run.sh. Setup/engine scripts in
..\SearchEngine (setup_searxng.sh, engines.sh, probe_engines.sh). Engines that answer this PC: bing, yahoo, yandex
(+startpage, mojeek); google/duckduckgo/qwant block it. Falls back to DuckDuckGo when the engine is missing. Brave optional.
Fact-loss trace (scratchpad trace.py, 46 known facts, run t): 20 in answer, 12 never found (item-matching bugs, fixed in
3d6453d), 2 cut from evidence, 12 in evidence but not in answer: the chat window was 3072 (RAM tier while the model is on
the RTX 4060), 800 answer tokens left ~2256 for ~3300 tokens of evidence, so the fitter cut its middle (131 times).
3d6453d: GPU-held model keeps 4096; overflow shrinks evidence blocks evenly. NEXT: finish real-app check of 15b
(battery_u_* held-out runs), rerun trace.py u, fact-check, confirm llama-server.log n_ctx_slot = 4096.
Owner rule (2026-11-14): improve accuracy generally, never patch for tested questions; test on unseen held-out sets.
Remaining errors VERIFIED-REAL on z5/z6: empty second-item columns when DDG is blocked (retrieval); DPDP answer repeats a
Wikipedia "minimum penalty ₹50 crore" (Act: maximum fines up to ₹250 crore); EPF "interest on 31 March balance" (it is
monthly running balance); GST answer gave old 5/12/18/28 slabs; answers are brief on multi-part questions.
Open items from the elevation brief, not yet done:
- Screen-by-screen visual polish (sidebar, Models, Library, Settings, Agent desk) beyond the pure-black tokens.
- Voice and multimodal improvements; measured performance and accessibility audit.
- A real-app run of a live web comparison to see spec corrections (packet specCorrections) on actual pages.
- Hindi translation wording is a model limit (Qwen3.5-9B), not an app defect.
Batteries (scratchpad, drive the real app over CDP 9333): docbat2.sh (19 document requests), daybat.sh (10 daily
tasks), retest.sh, pcrun.js (PC command chat reply; never print window titles). Eval: tools/conversation_eval.

## DONE (newest first; older history in git log + DECISIONS)
- General answer-accuracy guards (releases y..z7, held-out sets 1-4 fact-checked) · UNIT-TESTED + VERIFIED-REAL:
  comparison search budget 12, per-item aspect/spec/price queries, near-duplicate and older-model page handling,
  base-article matching, single-source outlier figures dropped, figure proximity check, row-unit sanitising,
  unsupported-percentage removal, unbacked comparisons removed when a table cell is unknown, unknown-in-words cells -> "—",
  empty recommendation sections explained, [Source n] labels become chips, limited-search notice, Wikipedia 429 retry.
- PC assistant actions audit log (assistant_audit.jsonl, private text logged as lengths) · UNIT-TESTED (9ab4aaf).
- Answer accuracy (releases 20261114i..x), every battery answer fact-checked against the web:
  - Finance computed by the app (intelligence.finance_facts): SIP ₹50,45,760, EMI ₹43,391, FD quarterly/yearly/simple,
    India new-regime tax (15 L -> ₹97,500, 87A + marginal relief) · UNIT-TESTED + VERIFIED-REAL.
  - Calculator no longer hijacks "FY 2025-26" or word-problem fragments; thinking stays on when research has no sources.
  - Live data searches the web (fx/fuel/gold/stocks/scores); 'fx' provider = Frankfurter ECB rate with the amount
    converted (USD 94.25 -> ₹23,562.50 VERIFIED-REAL); petrol/CNG read rate pages.
  - Home city learned from "I live in X" (user_profile.json); weather without a city asks; real dates, never [Date];
    bare weekdays get their date (Monday 16 November 2026).
  - Search subjects keep versions (24H2), drop filler; named subjects read their own Wikipedia article; other
    releases (26H2) are off topic; deep evidence budget 6400 (7600 overflowed -> system_shortened cut the middle).
  - Comparisons: per-item Wikipedia search, sources balanced per item, "No figures were read for X" note, "—" cell
    never means "same", wordy empty cells -> "—" · VERIFIED-REAL on x (iPhone 16 3561/6.1/170/$799; Pixel 9 4700/6.3/198).
  - Search budget: wikimedia before bingnews, one search per engine+query per run (DDG human check fell back to a
    duplicate news search; DPDP article never read), "[General Knowledge]" tags stripped · VERIFIED-REAL on w.
- Project Elevation round (67ad4c6..ea51909), releases 20261114f/g/h · VERIFIED-REAL on f/g/h:
  - Documents: rule-parsed page/file tools (convert, merge, split, extract, delete, reorder, rotate, blank pages,
    compress, page numbers, watermark, contact redaction) and planner ops insert_after/append/rewrite_section/
    delete/highlight/redact. Battery of 19: 13 correct on f; the 6 that failed or hid their file pass on g.
  - Daily tasks: writing, planning, summary and list answer shapes; sentence counts in words; app-computed weekdays,
    leave working days and return date; app-computed percentages (GST 20 s -> 5 s). Battery of 10: 6 good on f,
    summary/list/GST fixed on g, leave letter dates fixed on h (Hindi wording remains a model limit).
  - PC commands typed in chat answer and save in the conversation (0.5 s, list windows).
  - Comparisons: per-item spec extraction, facts in context, table cells corrected (UNIT-TESTED; not yet seen live).
  - Long chats: gist of dropped turns in the system message (UNIT-TESTED).
  - Dark theme pure black #000000 with raised surfaces (computed main-panel rgb(0,0,0) on f).
  - Conversation eval on g: 17/17 PASS. Tests: 1853 Python OK (9 skipped), 110 frontend OK.
- Conversation quality (2d4b3d8, a0d15cd): stable style block in every main system prompt; per-message response
  plan (13 kinds) attached to the in-flight user turn only; saved-knowledge notes are optional background (no
  report format, no "[General Knowledge]" tags); a calculation inside a multi-part question no longer replaces the
  answer; capabilities not advertised unprompted; corrections never open with false agreement; streaming closes open
  code fences and holds back unfinished tables; simple LaTeX shown as readable text · UNIT-TESTED (11 planning,
  3 markdown) + VERIFIED-REAL (eval before b / after d / final e on Qwen3.5-9B, same prompts; prompt cache reuse
  763/820 tokens measured in turn_trace).
- Web comparisons (6328160, 1697b98, a0d15cd): per-item searches, whole-word item matching, round-robin page
  reading, spec-table blocks, table instruction last, per-item source labels · VERIFIED-REAL on d (table produced,
  iPhone 16 3561 mAh from its spec page; Pixel 9 column still partly Pro figures).
- Models single toggle and Library load-once · VERIFIED-REAL on d (one "Unload model" button; 1 getLibraryImages
  call over 6 visits, 0 JS errors).
- Speech player: "Paused" label, role=status announcements, progress track visible (invalid rgba(var()) fixed),
  per-message event listeners skip non-speech events before JSON parse; silent mock read-aloud for dev preview ·
  VERIFIED-MOCK (full lifecycle in ?mock, no audio) + VERIFIED-REAL on zm (bundle + computed CSS; playback not
  triggered: Qt fallback has no mute hook and would reach speakers).
- Frontend sweep (all pages, 14 Settings sections, dark + light contrast, 760 px layout, QWebChannel timing via
  qa preload): Library 427 KB images/view load once (was 3x + at startup), residency poll paused while hidden, page
  titles in top bar, 4 detail chips fit (auto-fit grid), version badge overlays thumbnail, plain Agent desk task lists,
  memory/search labels, seed placeholder, shorter workspace hint, agent "What could not be done" summary, refusal
  answers no longer become chat titles · 4ef88a3 8688a9a bcbce01 · VERIFIED-REAL on zk/zl (0 JS errors, 0 failed or
  slow bridge calls, 0 low-contrast text); refusal titles + desk task lists UNIT-TESTED only.
- Agent desk footer follows the level ("full access" / "asks before risky steps"), one line · VERIFIED-REAL on zj.
- Opt-in "Full access" Agent level (Agent desk radio, saved as agent_autonomy, default stays risky_only): deletes,
  renames, risky commands run with no card; system commands still refused; backups kept · VERIFIED-REAL on zh
  (fullaccess_proj9: delete tmp.log, rename expenses.csv, pip --version: 0 cards, 2 backups) + UNIT-TESTED (5 py, 3 vitest).
- Full-access Agent battery (explain project, fix 2 bugs + tests, describe image, write CHANGELOG.md, delete tmp.log)
  on throwaway copies · 7fd959d 53be933 93c3dbb c270781 · VERIFIED-REAL 5/5 on z (e), za (f), zc (h: 0 false partials).
- Follow-up fixes from batteries f-h, all VERIFIED-REAL on zc-zg: repeated earlier test result is not a false partial
  (stored traces), self-corrected wrong-path read not partial, failed-step notes without model hints, Agent chats titled
  (28 hidden "New chat" chats repaired at startup), "Which files in this folder…" routes to Agent, __init__.py literal.
  Codex-style activity above the answer (Viewed folder/Read/Edited/Ran/Analysed image, terminal + diff on click).
- UI quiet pass: image card icon row + info details, icon code toolbar, Assistant pills, page crash recovery card,
  Projects list tolerant · d28c59b · VERIFIED-MOCK (dev preview screenshots; Projects crash reproduced then fixed)
- Agent stalls: grant checked before path normalising, expired grant ids pruned, `cd <workspace> &&` dropped, repeats
  skipped with guidance · 232bea7 · UNIT-TESTED (240 agent tests + 4 regressions); real re-run pending on 13h
- "compose a mail to X" keeps the mail card; write/draft → chat · 49c50b3 / cbc57a8 · UNIT-TESTED
- No execution log / ms timings; image toolbar icons; plain durations · d1e73b8 · UNIT-TESTED (vitest)
- Tasks tray top-right replaces in-chat cards · cbc57a8 · UNIT-TESTED (taskTray.vitest 4)
- Auto-thinking for unit/time/compare questions · 79aa109 · UNIT-TESTED (3)
- Citation cleanup never touches code; past-chat ids → numbers; VRAM in system info · 0e44daf, 594b2a7 · UNIT-TESTED
- Route-20261113g battery (VERIFIED-REAL): chat 14/18 correct, weather cited, 4K image 56 s, timer, "open notepad"
  auto-launched, npm question stays chat, memory follow-ups, deny flow wording. Agent agentproj2 FAILED (fixed above).
- Rambling-draft stop + token history window · 548b747 · VERIFIED-REAL 13c. Readable past-chat answers · 2b1fcda.
- Turn-2 cache reuse · 20408a0 · VERIFIED-REAL (~1000 → 294 ms). Image intent routing · 911f8f6 · VERIFIED-REAL.
- Live Voice: warm GPU Whisper (188-388 ms), barge-in with carry (vmic), Hindi/Marathi voices · VERIFIED-REAL (vmic).
- PC actions + Assistant tab (risk tiers, voice yes/no) · VERIFIED-REAL. Web AI-overview answers · VERIFIED-REAL.
- Distilled Klein 9B images (512 19 s, 4K ~60 s), detail levels, follow-up edits · VERIFIED-REAL.
- Palette #050505 / #0C0C0C (owner spec) · VERIFIED-REAL.

## IN PROGRESS
- none

## QUEUE
1. Real-speaker barge-in UNTESTED (rule: internal only).
2. Models single primary button. Image Studio refetches 427 KB library list per visit (acceptable; cache if slow).
3. Web synthesis for spec comparisons is weak ("cannot verify"); 9B arithmetic without thinking.
4. More tools: window switching, clipboard.

## CAPABILITY FINDINGS (hard-case testing 2026-11-13)
- Strong: everyday chat, writing, code explanations, cited web answers, weather, images (4K ~1 min), timers, opening apps,
  memory of past chats, voice round trip (sub-second STT).
- Weak: multi-step arithmetic/time zones without thinking (now auto-thinks), web spec comparisons, multi-file agent repair
  (fixed root causes; re-verify), 4096-token context limits long documents.
- Not achievable locally: cloud-model reasoning depth at 4–9B; long-context (100k) reading; real-time web without a network.

## FINDINGS LEDGER
- agent_runtime.request_text — checks use the user's own words; earlier-chat background never re-triggers old asks.
- integrated_runtime._json_request — /v1/chat/completions limit 900 s (vision cold load); everything else 30 s.
- agent_mcp.whitespace_tolerant_span — patch fallback only for unique ≥2-line matches.
- release prepare --prior MUST be the installed build or it leaves a partial folder.
- QA: $S/battery.sh <tag> <proj>; open a chat via `.history-item` buttons (sidebar rows), not text "New chat".
- agent_mcp.WorkspaceTools.call — grant must be consumed BEFORE clean_relative (digest binds raw args).
- agent_permissions.GrantAuthority.used is {id: expires}; pruned on consume; cap 4096 live ids.
- agent_mcp.strip_root_cd — only strips cd to ".", the workspace name or its absolute path.
- main.jsx ViewBoundary wraps the page ternary (key=activeView); no other error boundary exists.
- Dev preview: .claude/launch.json "studio-mock" (vite :5179, /?mock); image fixture in "Local research 2".
- in_place_packaging rejects new frozen deps; prepare admits NO new root .py modules; vite build BEFORE prepare;
  never edit Source during a release build (ui/ sealed).
- Shell heredocs turn \b into 0x08 in patch scripts; use Write tool or chr(92); grep $'\x08' after.
- USER RULE: test internally only (vmic, muted output). qa/cdp.mjs drives the real app (QTWEBENGINE_REMOTE_DEBUGGING 9333).
- api.open-meteo.com forecast robots-disallowed → MET Norway. No tzdata → research_network._FIXED_ZONES.
- Release tool trims chain authorities to 64 (never use Detail-20261109 as --prior).
- This PC has no High performance plan (gaming mode duplicates one on confirm).
- integrated_runtime "system_shortened" cuts the MIDDLE of an over-long system prompt (keeps 72%): evidence must fit.
- app.py research thinking-downgrade must require research['sources'] (saved-knowledge notes have none).
- on_topic anchors ("Convert 250") reject API rows: weather/fx rows bypass on_topic.
- Wikipedia returns 429 under load (retried 3s/6s); DDG lite asks for a human check on EVERY query since 2026-11-14
  (paused 15 min, falls back to bingnews + Wikipedia). Bing web RSS ignores most of the query: not a replacement.
- Held-out batteries: $S/heldout1..4.txt via battery.sh; answers in battery_<tag>/<n>.json key "text".
- Never test "I live in X" in the real app: it writes the user's profile city.
- Close the app by process name and wait until none remain before install (CloseMainWindow on title can miss one);
  then wait ~8 s more: z8 install first hit WinError 32 on the exe copy (nothing replaced; retry succeeded).

## PRE-EXISTING FAILURES
test_professional_edition (1 error). Flaky: test_handoff_acceptance timing, test_agent_approved_execution output bound.
Full run after 232bea7: 1,722 tests, only test_professional_edition errored.

## CONCURRENCY NOTES
- max 1 subagent used.
