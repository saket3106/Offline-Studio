# ChatGPT-Class Experience — Feature Matrix (Stage 0, 2026-11-29)

The reference is the observable behaviour of a polished AI desktop app (ChatGPT desktop is the benchmark). This is
a product and interaction study only: no proprietary code, APIs or assets. Each row maps the reference behaviour to
the real Offline Studio code path, read at commit 7fbe155. Status means the whole interaction was traced, not just
that a button exists:
**✅ complete** · **🟡 partial** · **❌ absent** · **🔴 broken** · **⛔ blocked** (by hardware or a constraint).
Line numbers are `main.jsx` unless another file is named.

## 1. Application shell

| Reference behaviour | Offline Studio | Status | Gap |
|---|---|---|---|
| Collapsible sidebar, remembered | `useUIState("sidebarOpen")` :5761, Ctrl+B | 🟡 | A narrow-window auto-collapse overwrites the saved preference (:5762-5766) |
| Resizable sidebar | `PanelResizeHandle` :7603 (220–360 px) | ✅ | — |
| Responsive layout | 16 different max-width breakpoints across 14 CSS files; overlay sidebar under 820 px | 🟡 | No single breakpoint scale |
| Header: title, model, overflow | :7630-7660, inline title rename | ✅ | — |
| Settings | full-screen modal, 15 sections, search :5103 | ✅ | — |
| Modals: focus trap, Esc, focus return | Base UI Dialog and Menu | 🟡 | Attach "+" menu is hand-rolled with no focus trap (:4663) |
| Themes | pure black / paper / auto / contrast | ✅ | One-click toggle covers only dark and light |
| Empty state | greeting + composer :7752 | 🟡 | No starter prompts or recent items |
| Loading / skeletons | sidebar and library skeletons | 🟡 | No feedback when switching chats (:6535) |
| Reduced motion | preference + media queries | ✅ | — |
| Window geometry restore | — | ❌ | No saveGeometry / restoreGeometry in app.py |

## 2. Conversation

| Reference behaviour | Offline Studio | Status | Gap |
|---|---|---|---|
| Smooth streaming | per-token signal → rAF batching (`flushStream` :6612-6679) | 🟡 | Whole App re-renders each frame; markdown is re-parsed for the whole message (O(n²)) |
| Only the live message re-renders | `Message` React.memo with stable props | ✅ | Fragile; the parent still maps all N rows |
| Markdown, tables, math | ReactMarkdown, `TableBlock` :3074, KaTeX lazy :3062 | ✅ | Math has no render cache |
| Code blocks: label, copy, highlight | `CodeBlock` :3103-3220 | ✅ | Highlighting appears only after the stream ends (repaint flash) |
| Streaming cursor | CSS pseudo-element | ✅ | Defined twice in CSS |
| Citations and sources | `linkCitations`, `ResearchPanel`, `SourceChip` | ✅ | — |
| Images and attachments in messages | `ImageResultCard`, `MessageAttachment`, lightbox | ✅ | — |
| Tool steps visible | `AgentExecutionTraceView`, `AgentLiveSteps` | ✅ | JSON-parses every bridge event (`agent.jsx:417`) |
| Error and retry | `ErrorCard` :3630 | 🟡 | Retry only on the last message |
| Stick to bottom; jump to latest | 120 px threshold, ResizeObserver, button at 200 px | 🟡 | 120–200 px dead zone; no smooth follow |
| Long chats stay fast | `content-visibility:auto` only | 🟡 | **No message virtualization (:7738); full history loaded (app.py:1600)** |
| Use the app while it answers | — | 🔴 | **Chats cannot be switched or started during generation (:7040, :7221, :6535)** |

## 3. Message actions

| Reference | Offline Studio | Status | Gap |
|---|---|---|---|
| Copy | :3554, :3567, Ctrl+Shift+C | ✅ | Not available mid-stream |
| Edit and resend | :7557 (branches), ↑ in an empty composer | 🟡 | Blocked while busy and on the newest message (:7738) |
| Regenerate (with variants) | `RegenerateMenu` :3335 | ✅ | — |
| Version arrows | `BranchNav` :3306; response versions | 🟡 | Response-version choice is lost on remount |
| Read aloud | `readAloud` :3450 (Kokoro) | ✅ | One bridge subscription per message |
| Feedback | `rate` :3422, local only | 🟡 | Intentionally local; nothing learns from it |
| Hover reveal | absolute action row | ✅ | — |

## 4. Composer

| Reference | Offline Studio | Status | Gap |
|---|---|---|---|
| Auto-growing multiline | `measureInput` :4219 | ✅ | Forces a layout reflow on every keystroke |
| Enter / Shift+Enter / IME | :4136-4137 | ✅ | — |
| Send ↔ Stop | :4690, Esc | ✅ | No queued message while busy |
| Attach, drag-drop, paste images | :4663, Qt `filesDropped`, `handlePaste` :4525 | ✅ | 4-file cap not enforced on every path |
| Send an attachment alone | — | 🔴 | **Send is disabled without text (:4690, :4480)** |
| Previews and progress | `FilePill` :750 | ✅ | Progress partly simulated |
| Model and mode selection | header `ModelSelector`, effort chip | ✅ | Disabled while busy or in voice mode |
| Voice: dictate + live voice | :4679, :4682, Ctrl+Shift+D, hold Space | ✅ | — |
| Per-chat draft restore | backend draft per chat :4188-4214 | ✅ | Composer remounts per chat (:7759) |

## 5. Voice

| Reference | Offline Studio | Status | Gap |
|---|---|---|---|
| Clear start and end | orb bloom, connecting arc, ready ripple, rising and falling tones, "Voice ended" | ✅ | committed 7fbe155, not installed |
| Natural turn end | energy VAD + adaptive pause + peak-relative pause + 30 s cap | 🟡 | committed 7ec3056; not Silero-class |
| Fast reply | warm Whisper (lock skip in 7ec3056) → Gemma hears the audio → Kokoro sentence streaming | 🟡 | Gemma in-app latency not measured yet |
| Live partial transcript | `voicePartial` | 🟡 | The turn still commits only after silence |
| Barge-in | "talk to interrupt" | 🟡 | Interruption-to-silence not measured |
| Same memory, projects and tools as typing | same `answer()` path | 🟡 | Voice skips Knowledge and memory research offline (`intelligence_host.py:164`) |
| Native speech-to-speech | — | ⛔ | The pipeline is Whisper/Gemma-audio → LLM → Kokoro; no local speech-to-speech model fits 8 GiB alongside the rest |

## 6. Intelligence

| Reference | Offline Studio | Status | Gap |
|---|---|---|---|
| Model decides when to use tools | regex subset (`router.py:607-715`), then model function calls | 🟡 | Keyword gating hides tools from the model |
| Tool → result → keep reasoning | loop: 4 rounds, 16 calls, 180 s (`app.py:8033-8118`) | ✅ | Separate loops for agent and Assistant (unverified) |
| Permissions | `PermissionBroker` (`tool_registry.py:1178`) | ✅ | Modal prompts interrupt voice |
| Memory | explicit "remember"; keyword retrieval (`app.py:3952`) | 🟡 | Global, not per project; no embeddings |
| Files and knowledge | BM25 + FTS5, optional vectors | 🟡 | No encoder ships by default |
| Project isolation | chat-history search filtered (`conversation_memory.py:847`) | 🟡 | Memories leak across projects |

## 7. Desktop

| Reference | Offline Studio | Status | Gap |
|---|---|---|---|
| Global shortcut → quick chat | — | ❌ | No RegisterHotKey or mini window |
| System tray | Live Screen and completion icons (app.py:24200, :25271) | 🟡 | No tray menu for new chat, voice or quit |
| Notifications | tray balloon when a reply took ≥ 30 s (opt-in) | 🟡 | — |
| Start at login / minimized | — | ❌ | — |
| Single instance | — | ❌ | A second launch shares the DB and ports (data risk) |
| Command palette | Ctrl+K, chats by title (`product.jsx:435`) | ✅ | Rebuilt every render; titles only |
| Keyboard shortcuts | 30+ with a sheet (Ctrl+/) | ✅ | Ctrl+Q mid-answer asks first (Qt close prompt, app.py `closeEvent`); drafts are saved per chat (corrected 2026-11-29) |
| Deep links / file "Open with" | — | ❌ | — |
| Toasts with undo | single-slot `ToastHost` (`product.jsx:795`) | 🟡 | A second toast drops the first one's Undo |
