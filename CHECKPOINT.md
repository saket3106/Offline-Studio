# Offline Studio — Assistant reliability and polish (2026-11-24, Claude session)

## Mission / current phase
Release phase. Source work is committed. Next: gated in-place release `InPlace-AssistantPolish-20261124` from prior `InPlace-Conversation-20261124` (its COMPILED_SOURCE_ACCEPTANCE matches the installed exe `e70f4a6df117…`). Earlier Codex frontend refresh report: `Documentation/StudioFrontend20261124/REPORT.md`.

## Next step (exact)
1. `tools/release_inplace.py prepare --prior InPlace-Conversation-20261124 --name InPlace-AssistantPolish-20261124`, then `build`. Require BUILD_RESULT and PACKAGING_COMPATIBILITY = PASS.
2. Check busy/draft over CDP (or confirm the app is idle), close the app, wait 19 s, then `install`.
3. Launch `Application\Offline Studio.exe` with `QTWEBENGINE_REMOTE_DEBUGGING=127.0.0.1:9333` and verify the Assistant view over CDP: full-width column, status chip, choices, persisted history.

## Done (git, Source)
- 1b4f933 Codex baseline [UNIT-TESTED].
- 2e60c1e Test fixes: utf-8 read, `weather_forecast` capability, `activeViewRef` harness dependency.
- 24a2c26 `pc_control.quick_command`: plain play / Hinglish / named sites / battery / latest download / Google search / "start X"; `open_app` falls back to known websites; `play_music` launches installed Steam/Epic games [UNIT-TESTED]. Intent sweep 113/114 (only "play despacito on spotify" is left to the model on purpose).
- 66768ef `assistant_agent._clarifying_choices`: ambiguous app matches become a question with one-tap choices [UNIT-TESTED].
- 730daab Assistant UI: workspace fills its max width (a column-flex parent had shrunk it to 430 px); topbar chip reads "Needs your OK" while a run awaits approval; Clear removes finished runs; header shows "Speaking"; mock adapter gains assistant handlers [VERIFIED-MOCK].
- 1f10c26 Finished Assistant runs persist in localStorage (`offline-studio-assistant-history`, last 40); Clear empties it [VERIFIED-MOCK].
- Checks: vitest 184/184, lint/design-lint/contrast/contract-calls PASS, assistant tests OK.

## In progress
Release (see Next step). The app was idle and running without CDP; no llama-server was running.

## Findings ledger
- `frontend-source/src/assistantWorkspace.css:2` — `.assistant-workspace` needs `width:100%` because `main.main-panel` is `flex-direction: column` and `margin:0 auto` shrinks the item.
- `frontend-source/src/shell.jsx:84` — StatusChip `attention` prop; set from `assistantRuns` in `main.jsx` (topbar).
- `assistant_actions.py:203` — the "Which app did you mean: A or B?" text is parsed by `_clarifying_choices`; keep the formats in sync.

## Pre-existing notes
- Vite >500 kB chunk advisory (non-blocking).
- Mock-only: the Projects count in mock data doesn't match the list.
