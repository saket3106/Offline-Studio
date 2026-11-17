# CHECKPOINT — main

## MISSION / CURRENT PHASE
User mission: Offline Studio works smartly and professionally like online AI apps, Codex/Claude Code agents and local
assistants: unlimited local use, Live Voice, PC control, premium minimal UI. Update the installed app in place (no
release candidates). Owner autonomy "Ask for risky only". Commits carry NO Claude attribution (no Co-Authored-By).
Phase (owner request 2026-11-17, iQOO chat md in OfflineGPT\): find and fix every remaining bug; PDF edits work every
time; chat must resolve follow-ups and give very detailed, accurate, cited answers after web research; test strongly
(unit + real app), install in place, final report. Older STATE history (15t..15aa): git log, DECISIONS.md,
Documentation/OfflineStudioAudit/FINAL_STATUS_REPORT_2026-11-15.md.

## STATE 2026-11-17 (paused: usage limit)
Installed: Route-20261115aa (unchanged; does NOT contain e8e076a). Next build: prepare --prior Route-20261115aa
--name Route-20261117a.
Committed e8e076a: PDF replacement fits every time (own font re-embedded from its buffer, _pdf_font_key, font levels
own -> installed look-alike -> base-14, retry when text does not read back, subset embedded fonts). 23/23 PDF tests,
suite 2122 OK (9 skipped).
UNCOMMITTED in intelligence_engine.py (LF): _ASKING pre-clean in topic_query (use web to / for refrences / long ... info
/ not short / want), "more" in _FILLER, PRODUCT_NAME + named_product + _PRODUCT_CASE, UPCOMING, _PRODUCT_ASPECT,
_GENERIC_WORDS, subject_words, refers_back, message_subject, followup_subject, with_subject. Compiles; probe OK
(iQOO 16, Galaxy S25 Ultra, Redmi Note 14 Pro+, Nothing Phone (3), MacBook Air M4, RTX 4060 Ti, Pixel 9a; negatives
galaxy 3 billion / vivo 5g / iqoo 2025); 9 research modules 213 OK. NOT yet wired into prepare() or the host.
Root causes VERIFIED (iQOO chat + turn_trace): (1) every detailed ask was planned "factual" (1-3 sentences) in quick
mode; the model stopped at 43-520 output tokens (the cap was not the cause); (2) "then use web ... about it" searched
"use to" (filler stripping, no follow-up subject); (3) wrong iQOO 15 display: prepare() cache path (~line 990) reused
old review evidence before the web decision; (4) "iQOO 12 is latest": no honest-outlook guidance without web;
(5) "detailed long info" follow-up got no web carry-over.

## NEXT STEP (exact, executable)
B intelligence_engine.py (Edit tool):
 1 refers_back: a lone brand word ("latest iqoo phone and its specs") names its own subject (now judged a follow-up).
 2 compact_query: named-product path before the entity regex (not comparisons): product + <=2 intent/aspect words + place.
 3 fan_out product branch after the items branch: launched [base, product+' specifications', (product,['bingnews']),
   price in country, (product,['wikimedia'])]; UPCOMING [base, (product+' launch date',['bingnews']),
   product+' specifications', product+' expected specifications leaks']; dedup; keep the cap.
 4 deep_queries product branch (no "explained in detail"/"guide"): review (upcoming: leaks rumours), full specifications,
   (product,['wikimedia']) if launched, price in user_country() (no OTHER_PLACE) else launch price, (product+year,['bingnews']).
 5 research_depth: deep also when intelligence.detail_requested (lazy import; intelligence.py has no engine import).
 6 single product: foreign_model([product],row) filter when >=3 own pages; analyze(): page_facts(text,[product],own).
 7 product_fact_context(packet,query,product), skipped for UPCOMING: build_fact_table/render_fact_table/fact_lines,
   factEvidence + contextSourceIds, packet['productFacts'].
 8 citation_context(subject=''): subject note; deep non-comparison guidance (400-600 words, 2-3 sentence overview,
   "### " sections, every figure, "### Key takeaways", cite each fact); single-product rule (no sibling/rival figures);
   upcoming facts written as reported/expected with source. Keep the "search overview" lead (tests assert it).
 9 prepare(..., request=None, subject='', force_web=False): decide web BEFORE the cache path; cache only when no web and
   subject matches the previous packet's subject; requestDigest from request or query; grant digest still vs query.
C intelligence.py (CRLF: patch with a Python script, "\n"->"\r\n", assert counts): DETAIL_ASK/detail_requested; plans
  "detailed" and "specs" after follow_up and before explanation/factual; follow_up + detail appends a detail sentence;
  "product_outlook" when no research evidence + named product + upcoming/latest/launch words (never "does not exist" or
  "older model is latest"; say knowledge may be outdated; offer web). Guidance <60 words for test_response_planning texts.
D app.py (CRLF): set analysis['research_evidence'] before response_plan (~16601); budget_category 'detailed' (1000; add
  to memory_manager.calculate_dynamic_context_budget) with research, 'writing' (1200) without, for detail asks in
  normal/factual/summarization/tool_required (not multi_task, ~16430); plan guidance for tool_required detail asks (~16606).
E intelligence_host.py (LF): earlier user turns from backend.store.messages(backend.current) minus the current one;
  subject=followup_subject; research_text=with_subject; force_web when one of the last 1-2 assistant metrics has
  intelligence.counts.queries>0 and the ask is detail/more/specs, not format-only (table, bullets, shorter, summarize,
  translate, rewrite) and not NO_WEB; grant(query, force); worker calls prepare(research_text, request=text, subject,
  force_web); worker.text stays the original. Dialog: an earlier subject may be added; local documents never sent.
F DECISIONS.md 2026-11-17: web carry-over inside a web-research thread; single-product asks stay local unless the user
  asks (owner rule DECISIONS line 60; test_fresh_and_hybrid_routing unchanged); honest no-web upcoming answers; budgets.
G Export branding: document_tools.py ~2086 "Exported locally from Offline GPT." and the "## Offline GPT" role label ->
  Offline Studio; check app.py ~16065 and frontend main.jsx.
Then tests/test_followup_research.py (held-out products, follow-ups, carry-over, format-only no web, plans, budgets,
cache skip, single-product facts, guidance, queries); focused modules (web_provider, response_planning, smart_routing,
answer_accuracy, deep_research, research_knowledge, agent_artifacts, user_context, web_comparisons, comparison_facts,
research_answers, permission_prompt, clock_history_window, evidence_completion, history_*) + full suite; one commit per
task; build + install Route-20261117a; real-app battery (held-out non-iQOO products with web follow-ups "about it",
"more details", "its specs", "in a table"; a detailed explanation; synthetic rotated certificate PDF in $S/doctest;
regressions); report Documentation/OfflineStudioAudit/FINAL_STATUS_REPORT_2026-11-17.md.
CLEANUP (required): $S/pdfdiag (copy.pdf, out/, out2/, out3/, compare*.png, real2.py, fix*.py, dbg_own.py,
subset_probe.py, render2.py) and %TEMP%\claude_probe_cat.py. The copy holds a real person's certificate: never print
its names (mask with sed), never use them in tests, reports or commits.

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
