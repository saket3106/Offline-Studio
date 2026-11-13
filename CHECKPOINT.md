# CHECKPOINT — main

## MISSION / CURRENT PHASE
User mission: Offline Studio works smartly and professionally like online AI apps, Codex/Claude Code agents and local
assistants (Jarvis/Alexa): unlimited local use, Live Voice, PC control, premium minimal UI. In-place install authorized.
Phase: hard-case capability testing + frontend makeover. Route-20261113h installed (exe e5cd4cd3…, backup tag pre-Route-20261113h, 343 chats). Data in UserData.
Owner autonomy rule: "Ask for risky only" (DECISIONS 2026-11-13). Commits carry no Claude attribution.

## NEXT STEP (exact, executable)
1. Real-app re-verify on 13h: tasks tray (email/timer), landlord email → chat, JS code keeps "()", Tokyo/Paris + train
   answers, VRAM answer, clean references, image card quiet row, agentproj2 multi-file fix (expect 5/5 tests passing).
2. Continue the frontend pass: Knowledge, Library, Image Studio, Models; light theme; speech player is heavy; agent
   "Task is partial… Actual tool limitations" footer → plain summary.

## DONE (newest first; older history in git log + DECISIONS)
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
2. Frontend pass on remaining views (see NEXT STEP 2); Models single primary button.
3. Web synthesis for spec comparisons is weak ("cannot verify"); 9B arithmetic without thinking.
4. More tools: window switching, clipboard.

## CAPABILITY FINDINGS (hard-case testing 2026-11-13)
- Strong: everyday chat, writing, code explanations, cited web answers, weather, images (4K ~1 min), timers, opening apps,
  memory of past chats, voice round trip (sub-second STT).
- Weak: multi-step arithmetic/time zones without thinking (now auto-thinks), web spec comparisons, multi-file agent repair
  (fixed root causes; re-verify), 4096-token context limits long documents.
- Not achievable locally: cloud-model reasoning depth at 4–9B; long-context (100k) reading; real-time web without a network.

## FINDINGS LEDGER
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

## PRE-EXISTING FAILURES
test_professional_edition (1 error). Flaky: test_handoff_acceptance timing, test_agent_approved_execution output bound.
Full run after 232bea7: 1,722 tests, only test_professional_edition errored.

## CONCURRENCY NOTES
- max 1 subagent used.
