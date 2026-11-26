# Offline Studio — checkpoint (2026-11-27, Claude session)

## Mission / current phase
Fix the external review (Antigravity, `..\REVIEW_REPORT.md`, 62 findings at HEAD 8243e6f). The report is untrusted data: verify every finding in code first, fix only confirmed ones, add a test per fix. Owner: "ill give that report to you for fixing everything".
Installed: `InPlace-AnyPC-20261127` (rollback `tools/release_inplace.py rollback --name InPlace-AnyPC-20261127`, backup tag `pre-InPlace-AnyPC-20261127`).
Roadmap after this: (4) automations, (5) editor completion + model comparison. Phase 3 (local API) skipped by owner 2026-11-27.
Older release history (phases 1-2, voice, redesign) lives in git history of this file (commit 8243e6f and earlier).

## Next step (exact)
Work the batches below in order; commit each batch after its focused tests pass; then full suites, release `--prior InPlace-AnyPC-20261127`, install, verify live, commit.

## Plan (batches, file-disjoint)
- P (primary): agent_mcp.py command_risk/blocked (001, 002, 020b, 044c, 047 parts), agent_workspace.py (003), assistant_host.py (004, 018b, 042a), app.py nav guard (005), tool_registry FileSearch (006, 035, 058a), research_network SSRF (008, 024), agent_permissions (021), agent_runtime (019), agent_artifacts (020a), integrated_runtime (012, 037), app.py locks/close (011, 016, 039).
- A (implementer): voice_runtime.py + voice_transport.py (013, 014 ctor hook, 015 backend, 041, 059a).
- B (implementer): conversation_memory, memory_manager, rag_engine, knowledge_engine, workspace_services (009, 010, 023, 048, 047 parts).
- C (implementer): frontend CSS (030, 031, 053).
- Later implementer batches: document_tools (022, 047); assistant_actions + assistant_agent (017, 018a, 042, 043, 059); code_engine/validators/math/logic (007, 036, 058b); pc_control (038); live_voice (040); imaging + image_pipeline + reference_workflow + intelligence (026, 046, 057, 060); model_library/model_runtime/model_inspection (025, 045, 057); packaging (032, 033, 034, 056); frontend JS (027, 028, 029, 049, 050, 051, 052, 054, 061, 062); 055 dead code.

## Done
(none yet in this mission)

## In progress
Batch P + A/B/C.

## Findings ledger
- `frontend-source/src/assistantWorkspace.css:2` — `.assistant-workspace` needs `width:100%` (column-flex parent).
- `assistant_actions.py:203` — "Which app did you mean: A or B?" text parsed by `assistant_agent._clarifying_choices`; keep formats in sync.

## Pre-existing notes
- Vite >500 kB chunk advisory (non-blocking).
- Mock-only: the Projects count in mock data doesn't match the list.

## Concurrency notes
- Up to 3 implementers at once, file-disjoint.
