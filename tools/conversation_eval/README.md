# Conversation eval (real app)

Drives the installed Offline Studio over Chrome DevTools and scores each answer.

1. Start the app with remote debugging: `$env:QTWEBENGINE_REMOTE_DEBUGGING='127.0.0.1:9333'`, then launch `Application\Offline Studio.exe`.
2. Run `node tools/conversation_eval/run.mjs <label> [scenario ids...]`. Results go to `results_<label>.json`.

Each scenario opens a new chat and sends its turns. The last answer is checked for:
- required facts;
- word range;
- no stock opener;
- no headings where they are not wanted;
- a real table where one was asked for;
- a finished ending;
- for corrections, no false "You are correct".

Subjective quality (naturalness, organization) is reviewed by reading the saved answers.

Saved runs in this folder:
- `results_before_20261114b.json`: before the conversation work.
- `results_final_20261114e.json`: after it. Same model (Qwen3.5-9B) and same prompts.
