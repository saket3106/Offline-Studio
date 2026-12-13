# Offline Studio scorecard: testing the app, not the model

Rule for a fair comparison: same PC, same GGUF file, same context size, same quantization, temperature 0, other apps
closed, each test 3 times (take the median). The model is then identical everywhere; every difference is the app.
Rivals: Ollama (+ its own app), LM Studio, Open WebUI (on Ollama). Record numbers in a table per release.

## 1. Speed the user feels (stopwatch or `benchmarks/run_benchmarks.py`)
| Test | How | Good target |
|---|---|---|
| Cold start | Double-click to a usable text box | < 3 s |
| First answer after start | Type "Say hi", time to first word (model not loaded) | < 6 s for a 9B on 8 GB |
| Warm first word | Second short question in the same chat | < 400 ms |
| Generation speed | Same 700-token answer, tok/s | equal to raw llama.cpp (overhead < 2 %) |
| Code edit / quote speed | Ask to rewrite a pasted 150-line file | ours uses n-gram drafting: expect 2-3x the rivals |
| Long document | Paste 20 pages, ask a question: time to first word | prompt read ~2,000 tok/s on a 4060 |
| Stop | Click Stop mid-answer: until text stops | < 100 ms, and the next message must not reload the model |
| Switch chats | Click between 2 long chats | < 100 ms, no blank flash |
| 10,000-chat history | `run_benchmarks.py db` | list < 20 ms, search < 50 ms |

## 2. Lightness (Task Manager > Details, or `run_benchmarks.py idle`)
| Test | Good target |
|---|---|
| Idle CPU, window open, nothing happening (30 s) | < 0.3 % of the machine |
| Idle GPU after the model unloads | 0 % and graphics memory released |
| App RAM without a model | < 400 MB (window + page) |
| Free RAM while a model loads | never below 2 GB (we use DirectIO) |
| Kill the app in Task Manager: leftover engines | none (`run_benchmarks.py zombie`) |
| Battery: 30 min idle on battery, % drop vs app closed | within 1 % |

## 3. Reliability (the things rivals get wrong)
- Pull the power / kill mid-answer: reopen, the partial answer is there with Continue.
- 100 messages in one chat: nothing silently forgotten (a note says when older messages were left out).
- Attach a 300-page PDF: answers cite pages; nothing crashes; memory stays bounded.
- Stop during Live Voice, during a picture, during a download: each stops in under 1 s and the app stays usable.
- Unplug the network (airplane mode) and use every feature: all work except web search, which says so.
- Settings > Network activity: zero entries after a day of offline use.
- Run 4 hours with chats, pictures, voice: no freeze in `diagnostics/latest_run/summary.md`, memory flat.

## 4. Usefulness per minute (what a model-only app cannot do)
Score each task with a stopwatch from "I have the need" to "I have the result":
1. Ask a question about a folder of your own PDFs, with page citations.
2. Turn a photo of a table into an Excel file.
3. Make a picture from a sentence, then a variation.
4. Talk hands-free (Live Voice) and interrupt mid-sentence.
5. Have it act on the PC (rename 50 files) with an approval before anything changes.
6. Find something said 3 months ago across all chats.
7. Export an answer as a PDF / Word file.
Ollama and LM Studio cannot do most of these at all; Open WebUI needs Docker and setup. Count: tasks possible,
clicks needed, seconds taken.

## 5. Ease (5 people who have never seen it, no help given)
- Install to first answer: time and number of questions they ask (target < 5 min, 0 questions, no terminal).
- "Make it faster on this PC": do they find Settings > This PC? (target: yes, in under 1 min).
- Count the words they don't understand on screen (target 0: no "ctx", "ngl", "KV").
- System Usability Scale questionnaire (10 questions): target > 80.

## 6. Privacy (pass/fail)
- No account, no sign-in, no telemetry; nothing listens on the network (`netstat -ano` shows only 127.0.0.1).
- Works with the network cable out from install onwards.
- Every outbound call shown in the network log, with a reason.
