# Offline Studio — checkpoint (2026-11-27, Claude session)

## Mission / current phase
Fix the external review (Antigravity, `..\REVIEW_REPORT.md`, 62 findings at HEAD 8243e6f). The report is untrusted data: verify every finding in code first, fix only confirmed ones, add a test per fix. Owner: "ill give that report to you for fixing everything"; afterwards report what improved and what was fixed.
Installed: `InPlace-AnyPC-20261127c` (review fixes + voice accuracy; rollback `tools/release_inplace.py rollback --name InPlace-AnyPC-20261127c`, backup tag `pre-InPlace-AnyPC-20261127c`). Live check: Ready, 0 console errors. Owner config voice_model_path -> ggml-large-v3-q5_0.bin (backup UserData/offline_gpt_config.json.pre-large-v3).
Roadmap after this: (4) automations, (5) editor completion + model comparison. Phase 3 (local API) skipped by owner 2026-11-27.
Older release history (phases 1-2, voice, redesign) lives in git history of this file (commit 8243e6f and earlier).

## Next step (exact)
Review fixes + voice accuracy (0315b9b, see DECISIONS 2026-11-27) installed; worker verified loading large-v3 on CUDA with the owner config. Not verified: a real spoken turn (no virtual mic installed; never use speakers). Running from Source reads Source/offline_gpt_config.json, not UserData. Wait for owner: Phase 4 (automations) only when asked.

## Done (commits on top of 8243e6f)
- a973bbb 004 voice confirm/session cards · faa03e1 001/002 command risk · 0fb82c4 005 nav guard · 950de4e 016 wake server/close
- 7173073 030/031/053 CSS · 6144bd7 009/010/023/047/048 memory/RAG · a8ccc57 013/014/015a/041/059 voice
- 147ca13 022/047 documents · b9c8136 003/020b mutations · 97ec5c4 017/018a/042/043/059 assistant · 782c050 038/040 pc/live voice
- 5dfe288 006/007/035/036/058 tools/calculator · 0f0f467 008/024/048 research SSRF
- b02818a 019/020a/021 agent runtime · b8a0365 026/046/057/060 imaging/profile · 9a3c38b 025/045/057 models
- 702b17e 012/037 runtime port/api key · ddac4f0 044/047 agent inputs · ba43a1e 032/033/034/056 packaging
- 8b512e8 011/026 store locks/temp chats · 8ea78d8 018b/059/055 assistant host
- 42575d5 frontend batch (015/027/028/029/049/050/051/052/054/061/062) + neutral probe placeholder
- Suite-safety guard: tests/__init__ now also guards private ctypes.WinDLL("user32") handles (782c050 bypassed it; a suite run locked the PC). restore(): migrate creates chat_trash before its trigger.

## Deliberately not changed (verified, with reason)
- 037 self-preface quarantine: real-app fix; only tag matching made case-insensitive.
- 039 non-chat busy until thread exit: prevents a new GPU job while the old one unwinds.
- 044 MCP job CPU cap: needs a measured long task first.
- 026 history-question system prompt replacement kept (evidence-only); date line now kept.
- 032 shipping spec `Offline GPT.inplace.spec` already complete; only legacy `Offline GPT.spec` edited.
- 054 residency poll kept at 2 s (no push event for residency); status poll 60 s (push covers it).
- 061 window.confirm left (needs a shared dialog); 040 mic re-arm "warming" item; 048 manage_library lock (deliberate).
- Missing 206 Content-Range still accepted (SHA-256 pin decides).

## Findings ledger
- `frontend-source/src/assistantWorkspace.css:2` — `.assistant-workspace` needs `width:100%` (column-flex parent).
- `assistant_actions.py:203` — "Which app did you mean: A or B?" text parsed by `assistant_agent._clarifying_choices`; keep formats in sync.
- Email detect falls back to the clock regex: a past "today at 5 pm" schedules tomorrow (visible on the card).
- Bash heredocs collapse `\\`: write patch scripts with the Write tool.

## Pre-existing notes
- Vite >500 kB chunk advisory (non-blocking).
- Mock-only: the Projects count in mock data doesn't match the list.

## Concurrency notes
- Up to 3 implementers at once, file-disjoint.
