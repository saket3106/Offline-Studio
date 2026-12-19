"""Contract for the desktop bridge (QWebChannel object ``offline``): every method the frontend may call and every
event the backend may send on ``DesktopBridge.event``. This file is the single source of truth.

- ``tools/gen_contracts.py`` writes ``frontend-source/src/contracts.generated.js`` (+ ``.d.ts``) from it; the test
  suite fails when that output is stale (``tools/gen_contracts.py --check``).
- ``tests/test_contracts.py`` fails when DesktopBridge's public slots and this list disagree, and when a method or
  event is missing from ARCHITECTURE.md.
- ``contracts.validate`` checks every incoming call (``checked`` decorator on each slot); the generated JS checks every
  incoming event and outgoing call.

Param types are the Qt slot types. ``json=True`` marks a string argument that carries JSON (an empty string is
allowed: the slot treats it as "nothing"). Event field types: str, int, number, bool, object, array, id (str or int),
any. A trailing ``?`` makes a field optional.
"""
from dataclasses import dataclass, field

PARAM_TYPES = ('str', 'int', 'bool', 'float', 'object', 'dict')
FIELD_TYPES = ('str', 'int', 'number', 'bool', 'object', 'array', 'id', 'any')


@dataclass(frozen=True)
class P:
    name: str
    type: str
    json: bool = False

    def __post_init__(self):
        if self.type not in PARAM_TYPES:
            raise ValueError(f'{self.name}: unknown param type {self.type!r}')


@dataclass(frozen=True)
class M:
    name: str
    params: tuple = ()
    returns: str = 'json'          # 'json' (a JSON string), 'int', 'none'
    min_args: int = -1             # Qt overloads may accept fewer trailing args; -1 = all required
    doc: str = ''

    @property
    def required(self):
        return len(self.params) if self.min_args < 0 else self.min_args


@dataclass(frozen=True)
class E:
    type: str
    fields: dict = field(default_factory=dict)   # name -> FIELD_TYPES entry, "?" suffix = optional
    doc: str = ''

    def __post_init__(self):
        for k, v in self.fields.items():
            if v.rstrip('?') not in FIELD_TYPES:
                raise ValueError(f'{self.type}.{k}: unknown field type {v!r}')


METHODS = (
    M('getAgentStatus', (), returns='json'),
    M('pickAgentWorkspace', (), returns='json'),
    M('authorizeAgentWorkspace', (P('path', 'str'),), returns='json'),
    M('setAgentAutonomy', (P('mode', 'str'),), returns='json', doc="Agent permission level, saved at once: 'risky_only' (default) or 'full_access'."),
    M('authorizeAgentAttachment', (P('path', 'str'),), returns='json'),
    M('startAgent', (P('prompt', 'str'),), returns='json'),
    M('startAgentWithAttachments', (P('prompt', 'str'), P('raw', 'str', json=True)), returns='json'),
    M('cancelAgent', (), returns='none'),
    M('approveAgent', (P('task', 'str'), P('rid', 'str'), P('digest', 'str'), P('allow', 'bool')), returns='json'),
    M('approveAgentAlways', (P('task', 'str'), P('rid', 'str'), P('digest', 'str')), returns='json'),
    M('getMCPServers', (), returns='json'),
    M('toggleMCPTool', (P('tool', 'str'), P('enabled', 'bool')), returns='json'),
    M('getAgentHistory', (), returns='json'),
    M('getAgentArtifacts', (), returns='json'),
    M('inspectAgentArtifact', (P('identifier', 'str'),), returns='json'),
    M('closeApp', (), returns='none'),
    M('workspaceRequest', (P('action', 'str'), P('raw', 'str', json=True)), returns='json'),
    M('pickMemoryImportFile', (), returns='json'),
    M('pinChat', (P('cid', 'str'), P('pinned', 'bool')), returns='json'),
    M('navigateMemorySource', (P('cid', 'str'), P('mid', 'int')), returns='json'),
    M('branchChat', (P('cid', 'str'), P('message_id', 'str')), returns='json'),
    M('getJobs', (), doc='Running and recently finished long jobs, so a reloaded window can resubscribe.'),
    M('cancelWorkspace', (P('request_id', 'str'),), returns='none'),
    M('imageVariation', (P('image_id', 'str'), P('prompt', 'str'), P('mode', 'str')), returns='json'),
    M('editImageRegion', (P('image_id', 'str'), P('prompt', 'str'), P('mask_data_url', 'str'), P('feather', 'int')), returns='json', doc='Image editor > Select & edit: re-render only the painted area of a Library image (FLUX reference edit + mask).'),
    M('openDocumentSource', (P('document_id', 'str'), P('page', 'int')), returns='json'),
    M('getSpeechStatus', (), returns='json'),
    M('assistantCommand', (P('text', 'str'),), returns='json'),
    M('assistantDecide', (P('run_id', 'str'), P('index', 'int'), P('allow', 'bool')), returns='json'),
    M('assistantStop', (P('run_id', 'str'),), returns='json'),
    M('assistantQuick', (P('tool', 'str'), P('args', 'str', json=True)), returns='json'),
    M('assistantOpenFile', (P('path', 'str'),), returns='json'),
    M('routeMessage', (P('text', 'str'), P('has_files', 'bool')), returns='json', doc="One smart chat box: 'agent' for multi-step file/project/code jobs, else 'chat' (web research is decided per qu"),
    M('assistantPlan', (P('text', 'str'),), returns='json'),
    M('askInBackground', (P('request_id', 'str'), P('method', 'str'), P('args', 'str', json=True)), returns='json', doc="assistantPlan or routeMessage off the window's thread; the answer follows as a backgroundReply event"),
    M('recordAssistantTurn', (P('chat_id', 'str'), P('request', 'str'), P('reply', 'str')), returns='json', doc='A PC command typed in chat is saved as an ordinary exchange, so the conversation shows what happened.'),
    M('assistantExecute', (P('card_id', 'str'), P('overrides', 'str', json=True)), returns='json'),
    M('assistantCancel', (P('card_id', 'str'),), returns='json'),
    M('assistantSettings', (), returns='json'),
    M('saveAssistantSettings', (P('raw', 'str', json=True),), returns='json'),
    M('speechAudioEvent', (P('seq', 'int'), P('kind', 'str'), P('value', 'float')), returns='none'),
    M('speakResponse', (P('message_id', 'str'), P('content', 'str')), returns='json'),
    M('previewVoice', (P('voice', 'str'),), returns='json'),
    M('controlSpeech', (P('action', 'str'),), returns='json'),
    M('speechSettings', (P('raw', 'str', json=True),), returns='json'),
    M('recordRendering', (P('raw', 'str', json=True),), returns='none'),
    M('getModelResidency', (), returns='json'),
    M('getChats', (), returns='json'),
    M('markTemporaryChat', (P('cid', 'str'),), returns='json', doc='Temporary chat: hidden from history and memory from the first message; deleted when left.'),
    M('logFrontendError', (P('details', 'str'),), returns='json', doc='POLISH P0: a page that fails to render writes its error and component stack to the app log (no content).'),
    M('getMessageFeedback', (), returns='json', doc="Every saved 👍 / 👎, as {messageId: 'up' | 'down'}. Kept on this computer only."),
    M('setMessageFeedback', (P('message_id', 'str'), P('value', 'str')), returns='json'),
    M('setMessageFeedbackReason', (P('message_id', 'str'), P('reason', 'str')), returns='json', doc='Why an answer was marked 👎: long, short, complicated, wrong or offtopic.'),
    M('answerStyles', (P('raw', 'str', json=True),), returns='json', doc='{op: list|choose|default|save|delete|accept|refuse, chat, id, name, spec, memory}: answer styles, the default, the choice of one chat and the offer to keep a repeated wish.'),
    M('getChatEffort', (P('cid', 'str'),), returns='json', doc="The chip's level for this chat: its own choice, else the Settings default."),
    M('setChatEffort', (P('cid', 'str'), P('level', 'str')), returns='json', doc='Effort chip / Ctrl+Shift+M. Without a chat yet, the level is kept for the chat the next message creates.'),
    M('discardTemporaryChat', (P('cid', 'str'),), returns='json'),
    M('getChatModel', (P('cid', 'str'),), returns='json'),
    M('setChatModel', (P('cid', 'str'), P('model', 'str')), returns='json'),
    M('newChatWithModel', (P('model', 'str'),), returns='json'),
    M('currentChat', (), returns='json'),
    M('listLocalModels', (), returns='json'),
    M('loadChat', (P('cid', 'str'),), returns='json'),
    M('newChat', (), returns='json'),
    M('renameChat', (P('cid', 'str'), P('title', 'str')), returns='json'),
    M('getMemories', (), returns='json'),
    M('addMemory', (P('text', 'str'), P('category', 'str')), returns='json'),
    M('deleteMemory', (P('mid', 'str'),), returns='json'),
    M('memoryAction', (P('raw', 'str', json=True),), returns='json', doc='{op: suggestions|confirm|refuse|correct|used|hide|show, id, text, chat, items}: suggested memories, corrections, the memories behind one answer and "not in this chat"; every answer carries the open suggestions.'),
    M('clearAllMemories', (), returns='json'),
    M('deleteChat', (P('cid', 'str'),), returns='json'),
    M('manageChats', (P('raw_ids', 'str', json=True), P('restore', 'bool')), returns='json'),
    M('getTrashedChats', (), returns='json'),
    M('exportChat', (P('cid', 'str'),), returns='json'),
    M('exportChats', (P('raw_ids', 'str', json=True),), returns='json'),
    M('sendMessage', (P('text', 'str'), P('paths_json', 'str', json=True), P('client_t0', 'float')), returns='none', min_args=2),
    M('sendStudioPrompt', (P('text', 'str'), P('options_json', 'str', json=True)), returns='json', doc='Image Studio Generate: the prompt goes through chat with an optional seed, negative prompt and brief; options.attachments (one photo) restyles that photo with the brief template.'),
    M('stop', (), returns='none'),
    M('unloadModels', (), returns='json'),
    M('unloadModel', (P('kind', 'str'),), returns='json', doc='A5: per-model Unload in the status popover (chat, vision or speech)'),
    M('startVoiceInput', (), returns='none'),
    M('recordVoiceTiming', (P('raw', 'str', json=True),), returns='none'),
    M('cancelVoiceInput', (), returns='none'),
    M('keepDictatedWords', (P('part', 'int'),), returns='none', doc='Dictation: the words shown so far were corrected by hand and stay; only what is said from here on is written, as this part.'),
    M('stopVoiceInput', (), returns='none'),
    M('pushVoiceAudio', (P('encoded', 'str'), P('sample_rate', 'int')), returns='none'),
    M('startLiveVoiceInput', (P('sid', 'str'), P('generation', 'int')), returns='json'),
    M('confirmLiveVoiceCapture', (P('sid', 'str'), P('turn', 'str')), returns='json'),
    M('pushLiveVoiceAudio', (P('sid', 'str'), P('turn', 'str'), P('encoded', 'str'), P('sample_rate', 'int')), returns='none'),
    M('markLiveVoiceSpeech', (P('sid', 'str'), P('turn', 'str')), returns='none'),
    M('stopLiveVoiceInput', (P('sid', 'str'), P('turn', 'str')), returns='none'),
    M('liveVoiceControl', (P('sid', 'str'), P('action', 'str')), returns='json'),
    M('setLiveVoiceMode', (P('enabled', 'bool'),), returns='json'),
    M('setAssistantVoiceMode', (P('enabled', 'bool'),), returns='json'),
    M('startWakeVoice', (), returns='json', doc='The wake word was heard: Live Voice on the Assistant, ended by "stop" or a quiet follow-up window.'),
    M('setWakeWord', (P('enabled', 'bool'),), returns='json', doc='Turns listening for "Hey Studio" on or off (saved; tray icon while on).'),
    M('setLiveScreen', (P('enabled', 'bool'),), returns='json', doc='Live Screen on or off: the Assistant may look at the screen when asked (memory only, never saved; tray icon while on; off at launch).'),
    M('checkWakeWord', (P('request_id', 'str'), P('data', 'str'), P('rate', 'int')), returns='json', doc='One speech burst (base64 16-bit mono PCM, at most 8 s) to check for the wake phrase; answered by a wakeResult event.'),
    M('interruptVoice', (), returns='json'),
    M('researchAnswerNow', (), returns='json', doc='Ends the web research running for the open chat; the answer is written from the pages read so far.'),
    M('liveTaskControl', (P('action', 'str'),), returns='json', doc='pause | resume | cancel the PC task that is running; speech and microphone are not touched. The task arrives as a studioLive event.'),
    M('pickAttachment', (P('kind', 'str'),), returns='json'),
    M('attachPastedImage', (P('data_url', 'str'),), returns='json', doc="Ctrl V of a picture in the message box: saved under the app's data folder and attached like a picked file."),
    M('chatPicture', (P('path', 'str'),), returns='json', doc='A right-sized copy of a picture in a message: {state: ready|making|missing, src, width, height}; a chatPicture event follows when it was making.'),
    M('attachPastedText', (P('text', 'str'),), returns='json', doc='A paste over 2,000 characters is attached as a "Pasted text" file the model reads like any .txt.'),
    M('choosePath', (P('kind', 'str'),), returns='json'),
    M('getSettings', (), returns='json'),
    M('getImageDetail', (), returns='json'),
    M('setImageDetail', (P('level', 'str'),), returns='json', doc='Detail picker: saved at once; the next new image uses it.'),
    M('getIntelligenceState', (), returns='json'),
    M('setIntelligenceSettings', (P('raw', 'str', json=True),), returns='json'),
    M('startReferenceImage', (P('ident', 'str'), P('prompt', 'str'), P('project', 'str')), returns='json'),
    M('setResearchApiKey', (P('raw', 'str'),), returns='json'),
    M('pickKnowledgeSources', (P('folder', 'bool'),), returns='json'),
    M('openIntelligenceSource', (P('run_id', 'str'), P('source_id', 'str')), returns='json'),
    M('getNetworkActivity', (), returns='json', doc='The local ledger of trips off this PC in the last 7 days: host, purpose, process, count, times (never URLs or content).'),
    M('clearNetworkActivity', (), returns='json', doc='Empty the network activity ledger.'),
    M('getDesktopPreferences', (), returns='json', doc='Summon shortcut, start at sign-in (read from the Run key of this user).'),
    M('saveDesktopPreferences', (P('raw', 'str', json=True),), returns='json', doc='Turn the summon shortcut, start at sign-in, the automatic update check or the tray icon on or off.'),
    M('checkForUpdates', (), returns='json', doc='Ask GitHub for the latest release now; the answer arrives as an updateCheck event.'),
    M('updateRequest', (P('raw', 'str', json=True),), returns='json', doc='Settings > Desktop > Updates: op status, download (only the files that changed), cancel or install (closes the app; the updater reopens it). Progress arrives as updateProgress events.'),
    M('downloadRequest', (P('raw', 'str', json=True),), returns='json', doc='Models > Downloads: op list, add (catalog id, or repo and file listed from Hugging Face), pause, resume, cancel, clear, delete (model file to the Recycle Bin). Progress arrives as downloads events.'),
    M('reportDiagnostics', (P('raw', 'str', json=True),), returns='json', doc='Run diagnostics from the page: screens, button names, long tasks, page errors, bridge timings (never message text).'),
    M('getDiagnostics', (), returns='json', doc="Settings > Diagnostics: on/off, this run's error/slowdown counts and where the reports are."),
    M('setDiagnosticsEnabled', (P('enabled', 'bool'),), returns='json', doc="Turns run diagnostics on (a new run starts now) or off (this run's report is finished and kept)."),
    M('exportDiagnostics', (), returns='json', doc="Writes this run's summary now and copies it (with the folder) to the clipboard, ready to paste to an assistant."),
    M('openDiagnosticsFolder', (), returns='json', doc='Opens UserData/diagnostics/latest_run (or the diagnostics folder) in File Explorer.'),
    M('pdfEditor', (P('raw', 'str', json=True),), returns='json', doc='PDF editor pane: open, page, apply, undo, redo, restore, save, extract, pickImage, pickPdfs. Work on a PDF answers with pdfEditor events.'),
    M('optimizerRequest', (P('raw', 'str', json=True),), returns='json', doc='Settings > This PC: status, optimize, check, repair or dismiss a card or check (by id), undo, cancel. Long work answers with optimizer events.'),
    M('getAppearancePreferences', (), returns='json'),
    M('saveAppearancePreferences', (P('raw', 'str', json=True),), returns='json'),
    M('resetAppearancePreferences', (), returns='json'),
    M('listSystemFonts', (), returns='json'),
    M('archiveChats', (P('raw_ids', 'str', json=True), P('archived', 'bool')), returns='json', doc='Archive or restore chats; archived chats leave Recents and keep every message.'),
    M('getStorageUsage', (), returns='json', doc='Sizes on disk for each kind of local data and free space on the data drive.'),
    M('openDataFolder', (P('key', 'str'),), returns='json'),
    M('clearSpeechCache', (), returns='json', doc='Deletes cached spoken audio; previews and audio playing now are kept.'),
    M('emptyTrash', (), returns='json', doc='Permanently deletes every conversation in Recently deleted.'),
    M('getModelStatus', (), returns='json'),
    M('getModelLibraryVersion', (), returns='int', doc='Model manager feature flag (always 1).'),
    M('inspectModel', (P('path', 'str'),), returns='json'),
    M('testModel', (), returns='none'),
    M('testVisionModel', (), returns='none'),
    M('saveSettings', (P('raw', 'str', json=True),), returns='none'),
    M('openImage', (P('path', 'str'),), returns='none'),
    M('openFile', (P('path', 'str'),), returns='none'),
    M('saveImage', (P('path', 'str'),), returns='none'),
    M('copyImage', (P('path', 'str'),), returns='json'),
    M('copyText', (P('value', 'str'),), returns='json'),
    M('revealFile', (P('path', 'str'),), returns='none'),
    M('draftFlushFinished', (P('success', 'bool'),), returns='none'),
    M('getPromptDraft', (P('cid', 'str'),), returns='json'),
    M('savePromptDraft', (P('cid', 'str'), P('raw', 'str', json=True)), returns='json'),
    M('getLibraryVersions', (P('image_id', 'str'),), returns='json'),
    M('notifyTaskComplete', (P('message', 'str'),), returns='none'),
    M('pickLibraryExportFile', (), returns='json'),
    M('bookmarkMessage', (P('message_id', 'str'), P('enabled', 'bool')), returns='json'),
    M('getBookmarks', (), returns='json'),
    M('searchConversations', (P('query', 'str'),), returns='json'),
    M('searchMessages', (P('query', 'str'),), returns='json'),
    M('getLibraryImages', (), returns='json'),
    M('getLibraryView', (P('visibility', 'str'),), returns='json'),
    M('openRecycleBin', (), returns='json'),
    M('refreshLibrary', (P('force', 'bool'),), returns='json'),
    M('deleteLibraryImage', (P('image_id', 'str'), P('delete_file', 'bool')), returns='json'),
    M('retryLastMessage', (), returns='none'),
    M('retryLastMessageLighter', (), returns='json', doc='Answer again with an installed model that fits in memory now; only this chat changes'),
    M('retryLastMessageStyled', (P('style', 'str'),), returns='json', doc='Regenerate menu: Shorter / Longer answer the same question again as a new version of the latest reply.'),
    M('windowCommand', (P('command', 'str'),), returns='json', doc='Window menu commands: full screen (F11) and page zoom (Ctrl =, Ctrl -, Ctrl 0). Zoom lasts for this session.'),
    M('saveTextFile', (P('name', 'str'), P('text', 'str')), returns='json', doc='Save a code block or table from an answer: the user picks where (Downloads by default).'),
    M('branchFromMessage', (P('source_id', 'str'), P('text', 'str')), returns='json', doc='Edit any of your messages: the old path from it is kept as a sibling version (‹ n / m ›) and the visible'),
    M('switchBranch', (P('fork_index', 'int'), P('slot', 'int')), returns='json'),
    M('exportResponsePdf', (P('content', 'str'),), returns='json'),

)

# Events on DesktopBridge.event (a JSON string with a "type"). Long jobs use the job lifecycle in contracts.jobs.
EVENTS = (
    E('activity', {'id': 'id', 'activity': 'object'}, 'Search/tool activity rows for a streaming answer.'),
    E('append', {'id': 'id', 'text': 'str'}, 'Streamed answer text for message id.'),
    E('agentStatus', {'state': 'str', 'summary': 'any?', 'chatId': 'id?'}),
    E('appearancePreferences', {'preferences': 'object'}),
    E('assistantAction', {'card': 'object', 'chatId': 'id?'}),
    E('assistantNotice', {'message': 'str'}),
    E('pdfEditor', {'req': 'str', 'ok': 'bool', 'value': 'any?', 'error': 'str?'}, 'PDF editor pane: the answer to a pdfEditor request with that req id (pdf_editor.py).'),
    E('optimizer', {'op': 'str', 'state': 'str', 'message': 'str?', 'fraction': 'number?', 'value': 'any?', 'status': 'object?', 'error': 'str?'},
      'Settings > This PC: progress and result of optimize, check, the launch review, a repair or undo (system_optimizer.py).'),
    E('notice', {'text': 'str'}, 'One sentence shown as a toast: a due reminder or timer, a damaged settings file.'),
    E('assistantRun', {'run': 'object'}),
    E('studioLive', {'task': 'object?', 'revision': 'int'}, 'The PC task that is running (live_controller.py): id, voice, state (planning, running, awaiting, paused), doing, step, steps; null when none is.'),
    E('busy', {'value': 'bool', 'status': 'str'}),
    E('trayCommand', {'command': 'str'}, 'A tray menu item: run that app command (newChat or voiceConversation) with the window in front.'),
    E('summon', {}, 'The summon shortcut brought the window forward: show the chat and focus the message box.'),
    E('updateCheck', {'manual': 'bool', 'result': 'object'}, 'An update check finished: result has ok, current, latest, newer, url or error.'),
    E('updateProgress', {'status': 'object'}, 'In-app update: status has state (checking, downloading, ready, verifying, installing, updated, failed, cancelled), version, done, total, files, error; notice marks the start-up report of the last update.'),
    E('downloads', {'jobs': 'array', 'active': 'int'}, 'Model downloads: every job with state (queued, downloading, paused, verifying, installing, done, failed), done, total, speed (bytes per second), eta, note and error.'),
    E('modelsChanged', {}, 'A model was downloaded or deleted: lists of models on this PC should be read again.'),
    E('chat', {'id': 'id', 'message': 'any'}, 'A streamed or finished message for chat id.'),
    E('chatChanged', {'id': 'id', 'messages': 'array'}),
    E('intelligenceNotice', {'chatId': 'id?', 'message': 'str', 'detail': 'any?'}),
    E('intelligenceProgress', {'runId': 'str', 'chatId': 'id?', 'stage': 'str', 'detail': 'str?', 'counts': 'object?', 'elapsedMs': 'number?'},
      'Local retrieval / web research stage for the current chat. A4: it was emitted on every turn but missing here, so every\n'
      'send raised the "internal mismatch" toast (recording 2026-11-18, frames 03 and 05).'),
    E('intelligenceResult', {'chatId': 'id?', 'packet': 'object'}),
    E('intelligenceSettings', {'value': 'object'}),
    E('job', {'job_id': 'str', 'kind': 'str', 'state': 'str', 'seq': 'int', 'message': 'str?', 'fraction': 'number?', 'error': 'str?'}, 'Long-job lifecycle (contracts.jobs): queued, started, progress*, then one of succeeded, failed, cancelled.'),
    E('libraryUpdated', {}),
    E('liveVoiceMode', {'active': 'bool'}),
    E('liveVoiceSession', {}, 'Live voice session snapshot (fields vary by state).'),
    E('localReminder', {'reminder': 'object'}),
    E('messageUpdate', {'id': 'id', 'message': 'any'}),
    E('messages', {'messages': 'array'}),
    E('modelHealth', {'status': 'object', 'reason': 'any?'}),
    E('navigateChat', {'targetChatId': 'id', 'messageId': 'id?'}),
    E('recolorRequested', {'image': 'any'}),
    E('reminderDismissed', {'id': 'id?'}),
    E('speechAudio', {'op': 'str', 'seq': 'int'}, 'Web audio sink for Read aloud (op: start/chunk/end/stop).'),
    E('speechPlayback', {'playback': 'object'}),
    E('status', {'id': 'id', 'status': 'any', 'activeKind': 'any?'}),
    E('backgroundReply', {'id': 'str', 'reply': 'str'}, 'The answer to askInBackground: what the named method returned.'),
    E('chatPicture', {'picture': 'object'}, 'A smaller copy of a large picture is ready for the chat.'),
    E('voiceError', {'message': 'str', 'chatId': 'id?'}),
    E('voiceLiveState', {'value': 'str'}),
    E('wakeResult', {'id': 'str', 'wake': 'bool', 'command': 'str', 'ready': 'bool', 'engine': 'str?', 'ms': 'number?', 'error': 'str?'}, 'Outcome of one wake-word check; command is what followed the wake phrase in the same breath.'),
    E('wakeWord', {'enabled': 'bool'}),
    E('suggestion', {'kind': 'str', 'id': 'str', 'text': 'str'}, 'An offer after an answer: kind memory (remember this?) or style (make a repeated wish the default?).'),
    E('liveScreen', {'enabled': 'bool'}),
    E('voiceState', {'value': 'str', 'turnId': 'any?', 'chatId': 'id?'}),
    E('voicePartial', {'text': 'str', 'part': 'int?', 'turnId': 'any?', 'chatId': 'id?'}),  # Live Voice words while the person speaks
    E('voiceHold', {'turnId': 'any?', 'ms': 'int'}),  # the sentence is not finished: wait longer before ending the turn
    E('voiceText', {'text': 'str', 'alternatives': 'any?', 'turnId': 'any?', 'chatId': 'id?', 'liveSessionId': 'any?',
                    'emittedEpochMs': 'number?', 'releasedEpochMs': 'number?'}),
    E('workspaceProgress', {'requestId': 'id', 'message': 'str'}),
    E('workspaceResult', {'requestId': 'id', 'action': 'str', 'ok': 'bool', 'value': 'any?', 'cancelled': 'bool?', 'error': 'any?'}),
)

METHOD_BY_NAME = {m.name: m for m in METHODS}
EVENT_BY_TYPE = {e.type: e for e in EVENTS}
