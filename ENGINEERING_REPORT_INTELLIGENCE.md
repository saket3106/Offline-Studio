# Offline Studio — Intelligence Overhaul Engineering Report

Date: 2026-11-15 · Installed release: Route-20261115x · Prior releases this round: 15n → 15x
Scope: owner brief "MASTER INTELLIGENCE ENGINEERING OVERHAUL" and the report that a new chat asking
"what are this offline studio app capabilities list all of them" was answered with ten quoted fragments of old chats.

## Root cause of the reported bug

`conversation_memory.memory_intent` treated any pronoun ("this", "it") as a follow-up to a history search whenever any
earlier user message in the chat contained "we", "our" or "tested". The capabilities question became a history search,
the model's recap failed validation, and the fallback printed raw quoted fragments. Now a pronoun continues a history
search only when the previous request was itself a history request, and questions about the app are answered from a
feature list built from the running configuration.

## Status by requirement

Labels: IMPLEMENTED AND VERIFIED (real app) · IMPLEMENTED BUT NOT FULLY VERIFIED (unit tests only) ·
PARTIALLY IMPLEMENTED · NOT IMPLEMENTED.

| Requirement | Status | Evidence |
|---|---|---|
| Intent: app questions vs history search (A vs F) | IMPLEMENTED AND VERIFIED | 15t: capabilities overview by area, no old-chat quotes; "Find the conversation…" lists 4 chats in 5 s |
| Capability registry derived from runtime state | IMPLEMENTED AND VERIFIED | `tool_registry.CAPABILITY_FEATURES` (22 features, 11 areas) + live state (model, web mode, memory, images, vision, voice, email); "Can this app send emails?" correctly says it needs Settings > Email |
| Unknown feature, honest answer (H) | IMPLEMENTED AND VERIFIED | Bluetooth printing / video editing answered "does not have", closest feature named |
| Retrieval invisible unless asked | IMPLEMENTED AND VERIFIED | Old chats searched only for explicit history requests; plain answers instead of fragment dumps |
| Decision recall (E) | IMPLEMENTED AND VERIFIED | "What did we decide about…" with no user decision on record → plain "no decision found" from records, no model call |
| Exact-message request (F) | IMPLEMENTED AND VERIFIED | "Show me the exact messages…" searches history (was "I don't have access to your chat history") |
| Continuity (B) | IMPLEMENTED AND VERIFIED | inventory app → "What database should I use for it…" resolves "it" |
| Long-term preference in a new chat (C) | IMPLEMENTED BUT NOT FULLY VERIFIED | `Memory.context_fast`: standing preferences always, other facts only on content-word overlap; unit-tested; not run in the real app to avoid writing fake memories into your data |
| Current state beats history (D) | PARTIALLY IMPLEMENTED | Feature list marked authoritative over earlier chats; no general claim-supersession for other topics |
| Adaptive depth / natural formatting (L) | IMPLEMENTED AND VERIFIED | Greetings plain ("Hello! How can I help you today?"), riddles direct, brief comparisons short, explanations structured |
| Deterministic validation, no second LLM call | IMPLEMENTED AND VERIFIED | Self-introduction strip, history direct answers, calculator are deterministic |
| Graceful retrieval failure (K) | IMPLEMENTED AND VERIFIED | "What did I say about my resume?" → "I couldn't find anything about resume…" (whole-word match) |
| Date, weekday and day-count questions | IMPLEMENTED AND VERIFIED | 15v: today's date, the time, "Christmas this year" (Friday), days until 26 Jan 2027 (72, Tuesday), 15 Aug 1947 (Friday) computed in 5 s; was a wrong model guess |
| Chats by date ("what did we talk about yesterday") | IMPLEMENTED AND VERIFIED | 15v: lists that day's chats grouped by topic from the records; a day with none says so; was "we haven't talked" with no search |
| Festival dates (owner decision: web search) | IMPLEMENTED AND VERIFIED | 15x: "Diwali this year" searched the web and answered Sunday, 8 November 2026 with a citation (was 1 November from memory) |
| Model switching (I) | NOT IMPLEMENTED (not tested) | Prompts are model-agnostic; no real-app switch test this round |
| Offline mode (J) | NOT IMPLEMENTED (not tested) | Not run in the real app this round |
| Structured memory schema with confidence/supersession | NOT IMPLEMENTED | Existing `memories` table kept; no destructive migration |
| Embeddings-based hybrid retrieval changes | NOT IMPLEMENTED | Lexical retrieval unchanged apart from whole-word topic matching |
| Quality benchmark suite | PARTIALLY IMPLEMENTED | Scenario batteries (scratchpad set_n…set_t) run on the real app; not packaged as a repeatable benchmark |

## Other defects found and fixed in testing

- "Find the conversation…" was caught by the PC file-search command ("No files matching…").
- "Briefly compare Python and JavaScript" produced a stray code block.
- "square root of 1764 plus 15% of 300" answered "15% of 300 = 45"; it now evaluates the whole expression (87).
- "250 US dollars in Indian rupees" used a stale built-in rate (83.5); it now fetches a live reference rate.
- "Difference between RAM and storage" triggered a web search; concept comparisons stay local.
- Capability answers echoed "[Start here]" and "capability registry" wording; both removed.
- Prose comparisons no longer list "Not found" figures; 3+ close unlabelled figures render as one range.

## Release gates

- Backend suite: 2065 tests, all pass (15x).
- Frontend: vitest 62 pass, npm test 55 pass, production build OK.
- Packaging compatibility: PASS for every release 15n–15x.
- Backups before each install with DB check "ok" (latest pre-Route-20261115x, 842 chats).

## Known remaining issues

- Logic riddles take 25–70 s because they get deep reasoning.
- A festival-date answer once echoed "according to the most supported source" (prompt wording); cosmetic.
- Budget buying advice is general knowledge (specs, example series) with a note that prices change and an offer to
  search the web; it is not live pricing in Automatic mode.
- Fixed since 15t: capabilities intro now says what the app is; "no decision" lists only chats about the whole topic;
  rupee prices drop ".00".
