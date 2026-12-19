# Offline Studio architecture

Offline Studio is a desktop app: a Python backend (`app.py` and its sibling modules) hosts a Qt WebEngine window
that renders the React frontend (`frontend-source/`, built into `ui/`). Everything runs on this PC; models run in a
local `llama-server` and local image/voice runtimes.

## Layers

| Layer | Where | Notes |
|---|---|---|
| Window and bridge | `app.py` (`App`, `DesktopBridge`) | QWebChannel object `offline`; every frontend call is a slot on `DesktopBridge`. |
| Chat backend | `app.py` (`Backend`, `Store`) | SQLite history (`history.db`), streaming workers, titles, branches. |
| Intelligence | `intelligence_*.py`, `knowledge_engine.py`, `rag_engine.py` | Knowledge, research, citations. |
| Images | `image_*.py` | Generation, editing, library. |
| Voice | `voice_runtime.py`, `live_voice.py` | Dictation, Read aloud, live voice. |
| Studio Live | `live_controller.py`, `live_tasks.py`, `desktop_awareness.py`, `desktop_control.py`, `desktop_vision.py` | One PC task at a time: start, pause, change, cancel by voice. Pressing inside other apps goes through the same approvals. |
| Assistant and agent | `assistant_*.py`, `agent_*.py`, `task_run.py` | Local actions with approvals; a job with several parts is checked part by part. |
| Memory and styles | `memory_service.py`, `communication_profile.py`, `learning.py` | One service for every answer path; suggestions are saved only after a yes. |
| Evidence | `evidence_engine.py`, `document_check.py`, `research_evidence.py`, `project_space.py` | Which passages an answer may use, what was found for each part of a question, what a project's chats know. |
| Frontend | `frontend-source/src` | React 19 + Base UI; `dataAccess.js` is the only native boundary. |

Detailed notes per area live in `docs/` (MAIN_APPLICATION.md, MODEL_RUNTIME.md, INTELLIGENCE_ENGINE.md, ...).

## Bridge contract

`contracts/bridge.py` is the single source of truth for every bridge method and event.

- **Backend:** each public `DesktopBridge` slot carries `@checked` (`contracts/validate.py`). A call that breaks the
  contract never reaches the slot. A development run raises; the shipped app logs it and returns
  `{"ok": false, "contractError": true, ...}`.
- **Frontend:** `dataAccess.js` checks each outgoing call and each incoming event against
  `contracts.generated.js`. A development build throws; the shipped app logs through `logFrontendError` and shows
  an error toast.
- **Generated files:** `python tools/gen_contracts.py` writes `contracts.generated.js`, `contracts.generated.d.ts`
  and the tables below. `tests/test_contracts.py` fails when they are stale, when `DesktopBridge` and the contract
  disagree, or when a method or event is missing here.

<!-- BEGIN GENERATED BRIDGE CONTRACT -->
### Methods (173)

| Method | Arguments | Returns | Notes |
|---|---|---|---|
| `addMemory` | text: str, category: str | json |  |
| `answerStyles` | raw: str (JSON) | json | {op: list/choose/default/save/delete/accept/refuse, chat, id, name, spec, memory}: answer styles, the default, the choice of one chat and the offer to keep a repeated wish. |
| `approveAgent` | task: str, rid: str, digest: str, allow: bool | json |  |
| `approveAgentAlways` | task: str, rid: str, digest: str | json |  |
| `archiveChats` | raw_ids: str (JSON), archived: bool | json | Archive or restore chats; archived chats leave Recents and keep every message. |
| `askInBackground` | request_id: str, method: str, args: str (JSON) | json | assistantPlan or routeMessage off the window's thread; the answer follows as a backgroundReply event |
| `assistantCancel` | card_id: str | json |  |
| `assistantCommand` | text: str | json |  |
| `assistantDecide` | run_id: str, index: int, allow: bool | json |  |
| `assistantExecute` | card_id: str, overrides: str (JSON) | json |  |
| `assistantOpenFile` | path: str | json |  |
| `assistantPlan` | text: str | json |  |
| `assistantQuick` | tool: str, args: str (JSON) | json |  |
| `assistantSettings` | - | json |  |
| `assistantStop` | run_id: str | json |  |
| `attachPastedImage` | data_url: str | json | Ctrl V of a picture in the message box: saved under the app's data folder and attached like a picked file. |
| `attachPastedText` | text: str | json | A paste over 2,000 characters is attached as a "Pasted text" file the model reads like any .txt. |
| `authorizeAgentAttachment` | path: str | json |  |
| `authorizeAgentWorkspace` | path: str | json |  |
| `bookmarkMessage` | message_id: str, enabled: bool | json |  |
| `branchChat` | cid: str, message_id: str | json |  |
| `branchFromMessage` | source_id: str, text: str | json | Edit any of your messages: the old path from it is kept as a sibling version (‹ n / m ›) and the visible |
| `cancelAgent` | - | none |  |
| `cancelVoiceInput` | - | none |  |
| `cancelWorkspace` | request_id: str | none |  |
| `chatPicture` | path: str | json | A right-sized copy of a picture in a message: {state: ready/making/missing, src, width, height}; a chatPicture event follows when it was making. |
| `checkForUpdates` | - | json | Ask GitHub for the latest release now; the answer arrives as an updateCheck event. |
| `checkWakeWord` | request_id: str, data: str, rate: int | json | One speech burst (base64 16-bit mono PCM, at most 8 s) to check for the wake phrase; answered by a wakeResult event. |
| `choosePath` | kind: str | json |  |
| `clearAllMemories` | - | json |  |
| `clearNetworkActivity` | - | json | Empty the network activity ledger. |
| `clearSpeechCache` | - | json | Deletes cached spoken audio; previews and audio playing now are kept. |
| `closeApp` | - | none |  |
| `confirmLiveVoiceCapture` | sid: str, turn: str | json |  |
| `controlSpeech` | action: str | json |  |
| `copyImage` | path: str | json |  |
| `copyText` | value: str | json |  |
| `currentChat` | - | json |  |
| `deleteChat` | cid: str | json |  |
| `deleteLibraryImage` | image_id: str, delete_file: bool | json |  |
| `deleteMemory` | mid: str | json |  |
| `discardTemporaryChat` | cid: str | json |  |
| `downloadRequest` | raw: str (JSON) | json | Models > Downloads: op list, add (catalog id, or repo and file listed from Hugging Face), pause, resume, cancel, clear, delete (model file to the Recycle Bin). Progress arrives as downloads events. |
| `draftFlushFinished` | success: bool | none |  |
| `editImageRegion` | image_id: str, prompt: str, mask_data_url: str, feather: int | json | Image editor > Select & edit: re-render only the painted area of a Library image (FLUX reference edit + mask). |
| `emptyTrash` | - | json | Permanently deletes every conversation in Recently deleted. |
| `exportChat` | cid: str | json |  |
| `exportChats` | raw_ids: str (JSON) | json |  |
| `exportDiagnostics` | - | json | Writes this run's summary now and copies it (with the folder) to the clipboard, ready to paste to an assistant. |
| `exportResponsePdf` | content: str | json |  |
| `getAgentArtifacts` | - | json |  |
| `getAgentHistory` | - | json |  |
| `getAgentStatus` | - | json |  |
| `getAppearancePreferences` | - | json |  |
| `getBookmarks` | - | json |  |
| `getChatEffort` | cid: str | json | The chip's level for this chat: its own choice, else the Settings default. |
| `getChatModel` | cid: str | json |  |
| `getChats` | - | json |  |
| `getDesktopPreferences` | - | json | Summon shortcut, start at sign-in (read from the Run key of this user). |
| `getDiagnostics` | - | json | Settings > Diagnostics: on/off, this run's error/slowdown counts and where the reports are. |
| `getImageDetail` | - | json |  |
| `getIntelligenceState` | - | json |  |
| `getJobs` | - | json | Running and recently finished long jobs, so a reloaded window can resubscribe. |
| `getLibraryImages` | - | json |  |
| `getLibraryVersions` | image_id: str | json |  |
| `getLibraryView` | visibility: str | json |  |
| `getMCPServers` | - | json |  |
| `getMemories` | - | json |  |
| `getMessageFeedback` | - | json | Every saved 👍 / 👎, as {messageId: 'up' / 'down'}. Kept on this computer only. |
| `getModelLibraryVersion` | - | int | Model manager feature flag (always 1). |
| `getModelResidency` | - | json |  |
| `getModelStatus` | - | json |  |
| `getNetworkActivity` | - | json | The local ledger of trips off this PC in the last 7 days: host, purpose, process, count, times (never URLs or content). |
| `getPromptDraft` | cid: str | json |  |
| `getSettings` | - | json |  |
| `getSpeechStatus` | - | json |  |
| `getStorageUsage` | - | json | Sizes on disk for each kind of local data and free space on the data drive. |
| `getTrashedChats` | - | json |  |
| `imageVariation` | image_id: str, prompt: str, mode: str | json |  |
| `inspectAgentArtifact` | identifier: str | json |  |
| `inspectModel` | path: str | json |  |
| `interruptVoice` | - | json |  |
| `keepDictatedWords` | part: int | none | Dictation: the words shown so far were corrected by hand and stay; only what is said from here on is written, as this part. |
| `listLocalModels` | - | json |  |
| `listSystemFonts` | - | json |  |
| `liveTaskControl` | action: str | json | pause / resume / cancel the PC task that is running; speech and microphone are not touched. The task arrives as a studioLive event. |
| `liveVoiceControl` | sid: str, action: str | json |  |
| `loadChat` | cid: str | json |  |
| `logFrontendError` | details: str | json | POLISH P0: a page that fails to render writes its error and component stack to the app log (no content). |
| `manageChats` | raw_ids: str (JSON), restore: bool | json |  |
| `markLiveVoiceSpeech` | sid: str, turn: str | none |  |
| `markTemporaryChat` | cid: str | json | Temporary chat: hidden from history and memory from the first message; deleted when left. |
| `memoryAction` | raw: str (JSON) | json | {op: suggestions/confirm/refuse/correct/used/hide/show, id, text, chat, items}: suggested memories, corrections, the memories behind one answer and "not in this chat"; every answer carries the open suggestions. |
| `navigateMemorySource` | cid: str, mid: int | json |  |
| `newChat` | - | json |  |
| `newChatWithModel` | model: str | json |  |
| `notifyTaskComplete` | message: str | none |  |
| `openDataFolder` | key: str | json |  |
| `openDiagnosticsFolder` | - | json | Opens UserData/diagnostics/latest_run (or the diagnostics folder) in File Explorer. |
| `openDocumentSource` | document_id: str, page: int | json |  |
| `openFile` | path: str | none |  |
| `openImage` | path: str | none |  |
| `openIntelligenceSource` | run_id: str, source_id: str | json |  |
| `openRecycleBin` | - | json |  |
| `optimizerRequest` | raw: str (JSON) | json | Settings > This PC: status, optimize, check, repair or dismiss a card or check (by id), undo, cancel. Long work answers with optimizer events. |
| `pdfEditor` | raw: str (JSON) | json | PDF editor pane: open, page, apply, undo, redo, restore, save, extract, pickImage, pickPdfs. Work on a PDF answers with pdfEditor events. |
| `pickAgentWorkspace` | - | json |  |
| `pickAttachment` | kind: str | json |  |
| `pickKnowledgeSources` | folder: bool | json |  |
| `pickLibraryExportFile` | - | json |  |
| `pickMemoryImportFile` | - | json |  |
| `pinChat` | cid: str, pinned: bool | json |  |
| `previewVoice` | voice: str | json |  |
| `pushLiveVoiceAudio` | sid: str, turn: str, encoded: str, sample_rate: int | none |  |
| `pushVoiceAudio` | encoded: str, sample_rate: int | none |  |
| `recordAssistantTurn` | chat_id: str, request: str, reply: str | json | A PC command typed in chat is saved as an ordinary exchange, so the conversation shows what happened. |
| `recordRendering` | raw: str (JSON) | none |  |
| `recordVoiceTiming` | raw: str (JSON) | none |  |
| `refreshLibrary` | force: bool | json |  |
| `renameChat` | cid: str, title: str | json |  |
| `reportDiagnostics` | raw: str (JSON) | json | Run diagnostics from the page: screens, button names, long tasks, page errors, bridge timings (never message text). |
| `researchAnswerNow` | - | json | Ends the web research running for the open chat; the answer is written from the pages read so far. |
| `resetAppearancePreferences` | - | json |  |
| `retryLastMessage` | - | none |  |
| `retryLastMessageLighter` | - | json | Answer again with an installed model that fits in memory now; only this chat changes |
| `retryLastMessageStyled` | style: str | json | Regenerate menu: Shorter / Longer answer the same question again as a new version of the latest reply. |
| `revealFile` | path: str | none |  |
| `routeMessage` | text: str, has_files: bool | json | One smart chat box: 'agent' for multi-step file/project/code jobs, else 'chat' (web research is decided per qu |
| `saveAppearancePreferences` | raw: str (JSON) | json |  |
| `saveAssistantSettings` | raw: str (JSON) | json |  |
| `saveDesktopPreferences` | raw: str (JSON) | json | Turn the summon shortcut, start at sign-in, the automatic update check or the tray icon on or off. |
| `saveImage` | path: str | none |  |
| `savePromptDraft` | cid: str, raw: str (JSON) | json |  |
| `saveSettings` | raw: str (JSON) | none |  |
| `saveTextFile` | name: str, text: str | json | Save a code block or table from an answer: the user picks where (Downloads by default). |
| `searchConversations` | query: str | json |  |
| `searchMessages` | query: str | json |  |
| `sendMessage` | text: str, paths_json: str (JSON), client_t0: float? | none |  |
| `sendStudioPrompt` | text: str, options_json: str (JSON) | json | Image Studio Generate: the prompt goes through chat with an optional seed, negative prompt and brief; options.attachments (one photo) restyles that photo with the brief template. |
| `setAgentAutonomy` | mode: str | json | Agent permission level, saved at once: 'risky_only' (default) or 'full_access'. |
| `setAssistantVoiceMode` | enabled: bool | json |  |
| `setChatEffort` | cid: str, level: str | json | Effort chip / Ctrl+Shift+M. Without a chat yet, the level is kept for the chat the next message creates. |
| `setChatModel` | cid: str, model: str | json |  |
| `setDiagnosticsEnabled` | enabled: bool | json | Turns run diagnostics on (a new run starts now) or off (this run's report is finished and kept). |
| `setImageDetail` | level: str | json | Detail picker: saved at once; the next new image uses it. |
| `setIntelligenceSettings` | raw: str (JSON) | json |  |
| `setLiveScreen` | enabled: bool | json | Live Screen on or off: the Assistant may look at the screen when asked (memory only, never saved; tray icon while on; off at launch). |
| `setLiveVoiceMode` | enabled: bool | json |  |
| `setMessageFeedback` | message_id: str, value: str | json |  |
| `setMessageFeedbackReason` | message_id: str, reason: str | json | Why an answer was marked 👎: long, short, complicated, wrong or offtopic. |
| `setResearchApiKey` | raw: str | json |  |
| `setWakeWord` | enabled: bool | json | Turns listening for "Hey Studio" on or off (saved; tray icon while on). |
| `speakResponse` | message_id: str, content: str | json |  |
| `speechAudioEvent` | seq: int, kind: str, value: float | none |  |
| `speechSettings` | raw: str (JSON) | json |  |
| `startAgent` | prompt: str | json |  |
| `startAgentWithAttachments` | prompt: str, raw: str (JSON) | json |  |
| `startLiveVoiceInput` | sid: str, generation: int | json |  |
| `startReferenceImage` | ident: str, prompt: str, project: str | json |  |
| `startVoiceInput` | - | none |  |
| `startWakeVoice` | - | json | The wake word was heard: Live Voice on the Assistant, ended by "stop" or a quiet follow-up window. |
| `stop` | - | none |  |
| `stopLiveVoiceInput` | sid: str, turn: str | none |  |
| `stopVoiceInput` | - | none |  |
| `switchBranch` | fork_index: int, slot: int | json |  |
| `testModel` | - | none |  |
| `testVisionModel` | - | none |  |
| `toggleMCPTool` | tool: str, enabled: bool | json |  |
| `unloadModel` | kind: str | json | A5: per-model Unload in the status popover (chat, vision or speech) |
| `unloadModels` | - | json |  |
| `updateRequest` | raw: str (JSON) | json | Settings > Desktop > Updates: op status, download (only the files that changed), cancel or install (closes the app; the updater reopens it). Progress arrives as updateProgress events. |
| `windowCommand` | command: str | json | Window menu commands: full screen (F11) and page zoom (Ctrl =, Ctrl -, Ctrl 0). Zoom lasts for this session. |
| `workspaceRequest` | action: str, raw: str (JSON) | json |  |

### Events (52)

| Event | Fields | Notes |
|---|---|---|
| `activity` | id: id, activity: object | Search/tool activity rows for a streaming answer. |
| `agentStatus` | state: str, summary: any?, chatId: id? |  |
| `appearancePreferences` | preferences: object |  |
| `append` | id: id, text: str | Streamed answer text for message id. |
| `assistantAction` | card: object, chatId: id? |  |
| `assistantNotice` | message: str |  |
| `assistantRun` | run: object |  |
| `backgroundReply` | id: str, reply: str | The answer to askInBackground: what the named method returned. |
| `busy` | value: bool, status: str |  |
| `chat` | id: id, message: any | A streamed or finished message for chat id. |
| `chatChanged` | id: id, messages: array |  |
| `chatPicture` | picture: object | A smaller copy of a large picture is ready for the chat. |
| `downloads` | jobs: array, active: int | Model downloads: every job with state (queued, downloading, paused, verifying, installing, done, failed), done, total, speed (bytes per second), eta, note and error. |
| `intelligenceNotice` | chatId: id?, message: str, detail: any? |  |
| `intelligenceProgress` | runId: str, chatId: id?, stage: str, detail: str?, counts: object?, elapsedMs: number? | Local retrieval / web research stage for the current chat. A4: it was emitted on every turn but missing here, so every
send raised the "internal mismatch" toast (recording 2026-11-18, frames 03 and 05). |
| `intelligenceResult` | chatId: id?, packet: object |  |
| `intelligenceSettings` | value: object |  |
| `job` | job_id: str, kind: str, state: str, seq: int, message: str?, fraction: number?, error: str? | Long-job lifecycle (contracts.jobs): queued, started, progress*, then one of succeeded, failed, cancelled. |
| `libraryUpdated` | - |  |
| `liveScreen` | enabled: bool |  |
| `liveVoiceMode` | active: bool |  |
| `liveVoiceSession` | - | Live voice session snapshot (fields vary by state). |
| `localReminder` | reminder: object |  |
| `messageUpdate` | id: id, message: any |  |
| `messages` | messages: array |  |
| `modelHealth` | status: object, reason: any? |  |
| `modelsChanged` | - | A model was downloaded or deleted: lists of models on this PC should be read again. |
| `navigateChat` | targetChatId: id, messageId: id? |  |
| `notice` | text: str | One sentence shown as a toast: a due reminder or timer, a damaged settings file. |
| `optimizer` | op: str, state: str, message: str?, fraction: number?, value: any?, status: object?, error: str? | Settings > This PC: progress and result of optimize, check, the launch review, a repair or undo (system_optimizer.py). |
| `pdfEditor` | req: str, ok: bool, value: any?, error: str? | PDF editor pane: the answer to a pdfEditor request with that req id (pdf_editor.py). |
| `recolorRequested` | image: any |  |
| `reminderDismissed` | id: id? |  |
| `speechAudio` | op: str, seq: int | Web audio sink for Read aloud (op: start/chunk/end/stop). |
| `speechPlayback` | playback: object |  |
| `status` | id: id, status: any, activeKind: any? |  |
| `studioLive` | task: object?, revision: int | The PC task that is running (live_controller.py): id, voice, state (planning, running, awaiting, paused), doing, step, steps; null when none is. |
| `suggestion` | kind: str, id: str, text: str | An offer after an answer: kind memory (remember this?) or style (make a repeated wish the default?). |
| `summon` | - | The summon shortcut brought the window forward: show the chat and focus the message box. |
| `trayCommand` | command: str | A tray menu item: run that app command (newChat or voiceConversation) with the window in front. |
| `updateCheck` | manual: bool, result: object | An update check finished: result has ok, current, latest, newer, url or error. |
| `updateProgress` | status: object | In-app update: status has state (checking, downloading, ready, verifying, installing, updated, failed, cancelled), version, done, total, files, error; notice marks the start-up report of the last update. |
| `voiceError` | message: str, chatId: id? |  |
| `voiceHold` | turnId: any?, ms: int |  |
| `voiceLiveState` | value: str |  |
| `voicePartial` | text: str, part: int?, turnId: any?, chatId: id? |  |
| `voiceState` | value: str, turnId: any?, chatId: id? |  |
| `voiceText` | text: str, alternatives: any?, turnId: any?, chatId: id?, liveSessionId: any?, emittedEpochMs: number?, releasedEpochMs: number? |  |
| `wakeResult` | id: str, wake: bool, command: str, ready: bool, engine: str?, ms: number?, error: str? | Outcome of one wake-word check; command is what followed the wake phrase in the same breath. |
| `wakeWord` | enabled: bool |  |
| `workspaceProgress` | requestId: id, message: str |  |
| `workspaceResult` | requestId: id, action: str, ok: bool, value: any?, cancelled: bool?, error: any? |  |
<!-- END GENERATED BRIDGE CONTRACT -->
