# Offline Studio — UI/UX Gap Analysis (Stage 0, 2026-11-29)

What separates Offline Studio from a ChatGPT-desktop-class experience, ranked by how much the owner **feels** it.
Evidence is `file:line` (`main.jsx` unless stated) or a measurement from the Performance Baseline. Proposed fixes are
independent implementations, never copies.

## Tier 1 — felt in every session

| # | Gap | Evidence | Fix | Phase |
|---|---|---|---|---|
| 1 | **Voice turns got stuck or slow** ("Waiting for the previous microphone turn") | turn length p99 71.6 s; lock wait p99 6.0 s | peak-relative pause + 30 s cap; warm Whisper skips the lock | 1 (committed, not installed) |
| 2 | **Voice had no clear start or end** | owner feedback 2026-11-29 | bloom + connecting arc → ready ripple + rising tone → "Voice ended" + falling tone + shrink; labelled End | 1 (committed, not installed) |
| 3 | **The app freezes navigation while answering**: you cannot switch chats or start a new one | `disabled={busy}` :7040, :7052; `newChat` :7221 and `loadChat` :6535 bail on busy | bind the stream to its chat id (events are already chat-scoped, :6671); a "generating" dot on the row | 4 |
| 4 | **First token about 1.3–1.7 s even for short follow-ups** | prefill dominates; cache reused on only part of the turns (930 tokens when it works; 0 after a model load or when a chat switched between plain and coding/writing questions; corrected 2026-11-29, fixed d7cec52) | stable cached system prefix | 2 |
| 5 | **Occasional 30 s+ stalls before an answer starts** | p99 first token 29–37 s with about 2 s prefill | narrow the global lock; name every stall in the trace | 2 |
| 6 | **Cannot send a file or photo without typing** | Send disabled without text (:4690, :4480) | an attachment alone enables Send | 4 |

## Tier 2 — felt in longer use

| # | Gap | Evidence | Fix |
|---|---|---|---|
| 7 | The whole app re-renders every streaming frame | `flushStream` :6619 → App body; `composerProps` :7593; palette actions :7769 | streaming message in its own store (`useSyncExternalStore`); memoize the sidebar, composer and palette |
| 8 | Markdown cost grows quadratically while streaming | full re-parse + 4 regex passes per frame (`uiLogic.js:166-300`, :3646) | memoize completed blocks; re-parse only the open tail |
| 9 | `sidePanelItems` re-scans the whole chat every frame | :7592, `uiLogic.js:349` | compute from finished messages only |
| 10 | Long chats load and mount everything | no message virtualization (:7738); full history query (app.py:1600) | load the last N messages + "earlier" paging; variable-height windowing |
| 11 | Switching chats gives no feedback and remounts the composer | :6535-6575, `key={chatId}` :7759 | keep the old pane until the new chat arrives; one composer |
| 12 | Undo is fragile | single-slot toast (`product.jsx:795`) | stacked toasts, each with its own undo |
| 13 | ~~Ctrl+Q quits mid-answer without asking~~ (wrong: the close handler already asks; drafts persist) | app.py `closeEvent` | none needed |

## Tier 3 — polish and consistency

| # | Gap | Evidence | Fix |
|---|---|---|---|
| 14 | Style system is 24 layered files with ~1,911 `!important` declarations (727 rules in the built bundle) | per-file counts: `redesign.css` 450, `elevate.css` 305, `parity.css` 232 | `@layer` tokens → components, consolidated page by page with before/after screenshots in both themes |
| 15 | 16 ad-hoc breakpoints | 14 files | one scale: 560 / 820 / 1100 / 1500 |
| 16 | Sidebar: no arrow-key navigation, no right-click, no F2 | `upgrade.jsx:271-281`; no `onContextMenu` on rows | roving tabindex; right-click opens the existing `ActionMenu`; F2 rename |
| 17 | Empty home has no starter prompts | :7752-7757 | 4 quiet starter chips wired to `composerPrefill` |
| 18 | Code highlighting flashes in when the stream ends | :3333 | highlight completed fenced blocks during the stream |
| 19 | Search results give no snippet | `searchConversations` returns ids (:5734) | return a short match snippet |
| 20 | Jump-to-latest dead zone and instant jumps | 120 vs 200 px thresholds | one threshold; smooth follow that respects reduced motion |

## Desktop gaps (Phase 5)

Single instance (data safety, so first), window-geometry restore, opt-in global quick-chat hotkey, tray menu (new
chat, live voice, quit), opt-in start at login.

## What is already at reference quality (keep)

Code blocks (copy, download, wrap, preview, syntax check), tables (copy as Markdown or CSV), KaTeX math offline,
citations and sources, regenerate variants, branches, per-chat drafts, IME-safe composer, 30+ shortcuts with a
sheet, command palette, Undo on delete and archive, virtualized sidebar and image library, reduced motion,
pure-black theme.
