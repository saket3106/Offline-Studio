# CHECKPOINT — main

## MISSION / CURRENT PHASE
User mission: Offline Studio works smartly and professionally like online AI apps, Codex/Claude Code agents and local
assistants (Jarvis/Alexa): unlimited local use, Live Voice, PC control, premium minimal UI. In-place install authorized.
Phase: Agent full-access testing + frontend makeover. Route-20261113zm installed (u = partial prepare folder, y = gate fail; never reuse). Data in UserData.
Owner autonomy rule: "Ask for risky only" (DECISIONS 2026-11-13). Commits carry no Claude attribution.

## NEXT STEP (exact, executable)
1. QUEUE 2 (Models single primary button).

## DONE (newest first; older history in git log + DECISIONS)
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

## PRE-EXISTING FAILURES
test_professional_edition (1 error). Flaky: test_handoff_acceptance timing, test_agent_approved_execution output bound.
Full run after 232bea7: 1,722 tests, only test_professional_edition errored.

## CONCURRENCY NOTES
- max 1 subagent used.
