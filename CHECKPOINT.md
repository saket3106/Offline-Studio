# Offline Studio — Assistant reliability and polish (2026-11-24, Claude session)

## Mission / current phase
Complete. `InPlace-AssistantPolish-20261124` installed 2026-11-24 from prior `InPlace-Conversation-20261124`. Installed exe SHA-256 `51293cbc9e073360143edc2afae7da8f741d22bc8cad5b050ae67ec3356ad1ad`; ui assets match Source/ui. Backup: `Backups/Updates/pre-InPlace-AssistantPolish-20261124` (dbBackupCheck ok). Rollback: `tools/release_inplace.py rollback --name InPlace-AssistantPolish-20261124`.

## Next step (exact)
None required. Optional: live-check clarifying choices and history persistence with a real Assistant command once the owner is present (sending commands acts on the PC).

## Live verification (VERIFIED-REAL, CDP 9333, read-only)
Assistant view at 1420 px viewport: workspace 1000 px (was 430), input placeholder fits, no horizontal overflow, status chip "Ready", history storage key initialised, zero console errors or exceptions. No commands sent; composer was empty.

## Done (git, Source)
- 1b4f933 Codex baseline [UNIT-TESTED].
- 2e60c1e Test fixes: utf-8 read, `weather_forecast` capability, `activeViewRef` harness dependency.
- 24a2c26 `pc_control.quick_command`: plain play / Hinglish / named sites / battery / latest download / Google search / "start X"; `open_app` falls back to known websites; `play_music` launches installed Steam/Epic games [UNIT-TESTED]. Intent sweep 113/114 (only "play despacito on spotify" is left to the model on purpose).
- 66768ef `assistant_agent._clarifying_choices`: ambiguous app matches become a question with one-tap choices [UNIT-TESTED].
- 730daab Assistant UI: workspace fills its max width (a column-flex parent had shrunk it to 430 px); topbar chip reads "Needs your OK" while a run awaits approval; Clear removes finished runs; header shows "Speaking"; mock adapter gains assistant handlers [VERIFIED-MOCK].
- 1f10c26 Finished Assistant runs persist in localStorage (`offline-studio-assistant-history`, last 40); Clear empties it [VERIFIED-MOCK].
- 52e60d6 main.jsx helpers stay runnable in Node contract tests; chip test updated.
- Checks: Python suite 2475 (the 2 regressions from this work fixed and rerun), vitest 184/184, lint/design-lint/contrast/contract-calls PASS, assistant tests OK.

## In progress
None. Offline Studio is running the new build with CDP on 127.0.0.1:9333.

## Findings ledger
- `frontend-source/src/assistantWorkspace.css:2` — `.assistant-workspace` needs `width:100%` because `main.main-panel` is `flex-direction: column` and `margin:0 auto` shrinks the item.
- `frontend-source/src/shell.jsx:84` — StatusChip `attention` prop; set from `assistantRuns` in `main.jsx` (topbar).
- `assistant_actions.py:203` — the "Which app did you mean: A or B?" text is parsed by `_clarifying_choices`; keep the formats in sync.

## Pre-existing notes
- Vite >500 kB chunk advisory (non-blocking).
- Mock-only: the Projects count in mock data doesn't match the list.
