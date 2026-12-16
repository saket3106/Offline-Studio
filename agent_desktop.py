"""Qt adapter for the in-application local agent. All inference is off the GUI thread."""
import asyncio
import json
import os
import sqlite3
import tempfile
import re
from pathlib import Path
import time
from PySide6.QtCore import QObject,QThread,Signal,Slot,Qt
from PySide6.QtWidgets import QFileDialog,QSplitter
from PySide6.QtGui import QPalette,QColor
from agent_mcp import sdk_ready,SDK_VERSION
from agent_runtime import AgentRuntime,AgentTaskStore,LocalAgentModel,_TEST_COMMAND
from router import request_title
from agent_workspace import WorkspaceAccess


def agent_followup_prompt(prompt,rows):
    """The new request plus the previous Agent turn of this chat, so "go ahead" continues that job.

    Real app 1109f: "Go ahead" after the Agent described a plan started a fresh run that answered
    "Please provide your task". rows are (role, content, attachment, metrics) oldest first; only the
    user's own earlier request and the Agent's reply are carried, bounded, and only for short follow-ups.
    """
    text=str(prompt or '')
    if not rows or len(text)>300:return text
    rows=list(rows)
    if rows and rows[-1][0]=='user' and rows[-1][1]==text:rows=rows[:-1]
    def left_open(value):
        """"Continue" starts with what the last job left open, as the runtime recorded it, not as the reply worded it."""
        parts=((parsed(value).get('task_run') or {}).get('open') or [])
        return ['Parts of it that stayed open: '+'; '.join(str(part) for part in parts[:8])] if parts else []
    def parsed(value):
        try:data=json.loads(value or '{}') if isinstance(value,str) else (value or {})
        except ValueError:data={}
        return data if isinstance(data,dict) else {}
    # Real app 13s: "Create a CHANGELOG.md that summarizes the fixes you made" came after a chat turn about an
    # image, so the Agent job two turns back was missed and the answer said no fixes were made. Use the most
    # recent Agent exchange among the last few turns, not only the one directly before.
    # Real app 13s (second run): after an image turn, "Create a CHANGELOG.md that summarizes the fixes you made"
    # saw only the image exchange and answered the image question again. Carry the last two Agent exchanges and
    # say plainly that the earlier turns are background, so a new task is done as asked.
    pairs=[]
    for index in range(len(rows)-1,0,-1):
        if len(rows)-index>8 or len(pairs)==2:break
        if rows[index][0]=='assistant' and rows[index-1][0]=='user' and ('agent_traces' in parsed(rows[index][3]) or 'agent_resources' in parsed(rows[index-1][3])):
            if str(rows[index-1][1] or '').strip():pairs.append((rows[index-1],rows[index]))
    # The Agent accepts at most 8000 bytes; non-English history can exceed that in characters-bounded form
    # (review BUG-044), so the oldest exchange is dropped first and the request alone is the last resort.
    for keep in range(len(pairs),0,-1):
        lines=[]
        for asked,answered in reversed(pairs[:keep]):
            lines+=['My previous request: '+' '.join(str(asked[1]).split())[:1000],'Your previous reply: '+' '.join(str(answered[1] or '').split())[:1500],*left_open(answered[3])]
        joined=(text+chr(10)+chr(10)+'[Earlier in this chat - context for this request]'+chr(10)+chr(10).join(lines)+chr(10)
                +'This is background only. Do exactly what the new request at the top asks, with tools. If it says to go ahead or continue, '
                +'carry on the latest job instead of describing it again. Never redo or re-answer an earlier request the new one does not ask for.')
        if len(joined.encode('utf-8'))<=8000:return joined
    return text


def earlier_tests_verified(rows):
    """True when a recent Agent turn in this chat actually ran tests that passed (stored runtime traces, not reply text).

    Real app 13za: "Create a CHANGELOG.md that summarizes the fixes you made" repeated "All tests now pass" from the
    previous turn, which had run them, and the answer was marked "Task is partial".
    """
    for row in list(rows or [])[-8:]:
        if not row or row[0]!='assistant':continue
        try:data=json.loads(row[3] or '{}') if isinstance(row[3],str) else (row[3] or {})
        except ValueError:continue
        for trace in (data.get('agent_traces') or []) if isinstance(data,dict) else []:
            if not isinstance(trace,dict) or trace.get('status')=='error':continue
            out=trace.get('output') if isinstance(trace.get('output'),dict) else {}
            args=trace.get('input_args') if isinstance(trace.get('input_args'),dict) else {}
            if trace.get('tool')=='run_python_tests' and out.get('passed') is True and type(out.get('testsRun')) is int and out['testsRun']>0:return True
            if trace.get('tool')=='run_command' and out.get('exitCode')==0 and _TEST_COMMAND.search(str(args.get('command') or out.get('command') or '')):return True
    return False


AUTONOMY_MODES=('risky_only','full_access')
def normalize_autonomy(value):
    """Saved Agent permission level; anything unknown falls back to the default 'risky_only'."""
    value=str(value or '').strip().casefold()
    return value if value in AUTONOMY_MODES else 'risky_only'


class AgentWorker(QThread):
    activity=Signal(str)
    def __init__(self,backend,root,protected,prompt,parent=None,resources=None):
        super().__init__(parent);self.backend=backend;self.root=root;self.protected=protected;self.prompt=prompt
        self.runtime=None;self.answer='';self.cancelled=False;self.error='';self.chat=backend.current;self.started=time.monotonic();self.model_identity={}
        self.resources=resources;self.files=[];self.evidence=[];self.visual_evidence=[]
        self.network_grant=None;self.intelligence_config={};self.project_id=''
    def cancel(self):
        self.cancelled=True
        if self.runtime:self.runtime.cancel()
    def run(self):
        temporary=None;access=None
        try:
            from agent_resources import AgentSpecialists,AttachmentRegistry
            if not self.root:temporary=tempfile.TemporaryDirectory(prefix='offlinegpt-agent-readonly-')
            root=self.root or temporary.name
            chat_model = ''
            if hasattr(self.backend, 'store') and hasattr(self.backend.store, 'get_chat_model'):
                chat_model = self.backend.store.get_chat_model(self.chat)
            if not chat_model and hasattr(self.backend, 'model'):
                chat_model = getattr(self.backend, 'model', '')
            if not chat_model and hasattr(self.backend, 'engines') and hasattr(self.backend.engines, 'cfg'):
                chat_model = self.backend.engines.cfg.get('chat_model', '')
            store=AgentTaskStore(self.backend.store.workspace)
            planner=LocalAgentModel(self.backend.engines, model_target=chat_model or None)
            runtime=AgentRuntime(planner,root,store,self.chat,
                         lambda e:self.activity.emit(json.dumps(e,ensure_ascii=False)),protected=self.protected,
                         interpreter=os.environ.get('OFFLINE_GPT_MCP_PYTHON') or None,autonomy=getattr(self,'autonomy',None))
            self.runtime=runtime
            runtime.earlier_tests_verified=bool(getattr(self,'earlier_tests_verified',False))
            access=WorkspaceAccess(root,self.protected)
            def progress(event):
                if not runtime.cancel_event.is_set() and runtime.state not in {'COMPLETED','FAILED','CANCELED','PARTIAL','BUDGET_EXHAUSTED','ANSWERED'}:
                    runtime.emit('SPECIALIST',event.get('summary','Running local specialist'))
            runtime.workspace_authorized=bool(self.root)
            from integrated_runtime import load_config
            runtime.task_parts=str(load_config().get('task_parts','on')).lower()!='off'
            runtime.specialists=AgentSpecialists(self.backend.engines,access,self.resources or AttachmentRegistry(),progress,bool(self.root))
            runtime.resources=(self.resources.public() if self.resources else [])
            from agent_memory import AgentHistory
            # Exclude the current command itself: an agent request is not
            # historical corroboration of whatever it asks the model to claim.
            with self.backend.store.lock:
                row=self.backend.store.con.execute("SELECT id FROM messages WHERE chat_id=? AND role='user' ORDER BY id DESC LIMIT 1",(self.chat,)).fetchone()
            runtime.history=AgentHistory(self.backend.store.recall,row[0] if row else None,(self.backend.store.recall.project_context(self.chat) or {}).get('id',''))
            if self.backend.store.recall.enabled() and str(load_config().get('memory_service','on')).lower()!='off':
                from memory_service import lines
                runtime.personal=lines(self.backend.store.facts.relevant(self.prompt,self.project_id or '',budget=200))
            from intelligence_actions import AgentIntelligence
            runtime.intelligence=AgentIntelligence(self.backend.store.workspace,self.intelligence_config,self.prompt,self.network_grant,self.project_id,self.chat,lambda event:self.activity.emit(json.dumps(event)))
            if self.cancelled:runtime.cancel()
            self.answer=asyncio.run(runtime.run(getattr(self,'task_prompt','') or self.prompt))
            if runtime.state not in {"CANCELED","FAILED"}:self.answer=runtime.intelligence.complete(self.answer)
            self.model_identity=dict(getattr(planner,'completion_identity',{}))
            self.files=runtime.specialists.completed_files;self.evidence=runtime.evidence
            self.visual_evidence=runtime.specialists.visual_evidence
        except Exception as exc:
            self.error=str(exc)[:1000]
            if self.runtime:self.runtime.state='FAILED'
            self.answer='Agent runtime stopped: '+self.error+'. Inspect any separate artifacts before retrying; no operation will be replayed automatically.'
        finally:
            if access:access.close()
            if temporary:temporary.cleanup()


class DesktopAgentController(QObject):
    def __init__(self,bridge,app_dir,data_dir):
        super().__init__(bridge);self.bridge=bridge;self.backend=bridge.backend;self.worker=None;self.root=''
        self.protected=[str(app_dir),str(data_dir)]
        self.autonomy='risky_only'
        self.final_error=''
        self.attachment_grants={}
        self.attachment_grant_errors={}
    def status(self):
        import agent_mcp
        from agent_mcp import capability_catalog
        vision=self.backend.engines.vision_model_status()
        from agent_mcp import MCPRegistry,TOOL_FIELDS
        selected=self.backend.store.get_chat_model(self.backend.current) if self.backend.current else ''
        selected=selected or self.backend.engines.cfg.get('gpt_oss_gguf','') or (getattr(self.backend,'model','') if self.backend.engines.cfg.get('chat_backend')=='lmstudio' else '')
        counts={'registered':len(TOOL_FIELDS),'enabled':sum(MCPRegistry.get_default().is_tool_enabled(name) for name in TOOL_FIELDS)}
        from intelligence_host import host
        autonomy=getattr(self,'autonomy','risky_only')
        # The intelligence host attaches after startup; until then status reports Offline instead of failing.
        attached=host(self.backend)
        intelligence_state=attached.state() if attached is not None else {'settings':{'intelligence_mode':'offline'},'attached':False}
        web_enabled=intelligence_state['settings']['intelligence_mode']!='offline'
        catalog=capability_catalog(vision)
        catalog['research_web']['availability']='permission required for submitted request' if web_enabled else 'unavailable in Offline mode'
        catalog['save_research']['permission']='approve exact local retention';catalog['save_research']['sideEffect']='save fetched evidence excerpts locally'
        return {'selectedModel':str(selected),'toolCounts':counts,'available':sdk_ready(),'sdkVersion':SDK_VERSION,'workspace':self.root,'active':self.worker is not None,'autonomy':autonomy,
                'capabilityCatalog':catalog,'intelligence':intelligence_state,
                'capabilities':{'transport':'stdio','planner':'bounded local-model JSON actions; acceptance is model-specific',
                                'fileWrites':'recoverable edits inside the authorized folder; deletes and renames '+('run without asking' if autonomy=='full_access' else 'ask'),'shell':'authorized folder; risky commands '+('run without asking; system commands refused' if autonomy=='full_access' else 'ask'),'arbitraryPython':False,'networkTools':web_enabled,
                                'nativeImageAgentTools':bool(vision.get('visionAvailable')),'nativeVoiceAgentTools':False},
                'sdkStartupMs':agent_mcp.SDK_STARTUP_MS,
                'reason':agent_mcp.SDK_STARTUP_ERROR or ('' if sdk_ready() else f'Agent Mode needs the reviewed mcp=={SDK_VERSION} dependency set in this build. Ordinary chat remains available.')}
    def pick(self):
        if self.backend.busy or self.worker:return {'ok':False,'error':'Finish or cancel the active task first.'}
        if self.use_native_picker():
            # Native Windows folder picker (owner request): same choose-then-authorize contract.
            start=getattr(self,'_last_workspace_location','') or self.root or str(Path.home()/'Documents')
            chosen=QFileDialog.getExistingDirectory(self.bridge.window,'Choose an Agent workspace',start if Path(start).is_dir() else str(Path.home()),QFileDialog.Option.ShowDirsOnly)
            if not chosen:return {'ok':False,'cancelled':True}
            selected=[chosen]
        else:
            dialog=self.workspace_dialog()
            if dialog.exec()!=QFileDialog.DialogCode.Accepted:return {'ok':False,'cancelled':True}
            selected=dialog.selectedFiles()
        if len(selected)!=1 or not Path(selected[0]).is_dir():return {'ok':False,'error':'Choose one existing folder.'}
        self._last_workspace_location=str(Path(selected[0]).absolute())
        # Choosing is not granting. React shows the exact scope and requires a
        # separate explicit authorization before authorize_workspace runs.
        return {'ok':True,'selectedWorkspace':self._last_workspace_location,'requiresAuthorization':True}
    @staticmethod
    def use_native_picker():
        """Native OS dialog in the real app; the scripted Qt dialog only for headless runs."""
        import os
        return os.name=='nt' and os.environ.get('QT_QPA_PLATFORM','').lower()!='offscreen'
    def workspace_dialog(self):
        parent=self.bridge.window;dialog=QFileDialog(parent,'Choose an Agent workspace')
        dialog.setOption(QFileDialog.Option.DontUseNativeDialog,True)
        dialog.setOption(QFileDialog.Option.ShowDirsOnly,True)
        dialog.setFileMode(QFileDialog.FileMode.Directory);dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptOpen)
        dialog.setLabelText(QFileDialog.DialogLabel.FileName,'Workspace folder:')
        dialog.setLabelText(QFileDialog.DialogLabel.Accept,'Use this folder')
        dialog.setSizeGripEnabled(True);dialog.setViewMode(QFileDialog.ViewMode.Detail)
        start=getattr(self,'_last_workspace_location','') or self.root or str(Path.home()/'Documents')
        if Path(start).is_dir():dialog.setDirectory(start)
        screen=parent.screen();area=screen.availableGeometry();margin=32
        width=min(960,max(640,int(area.width()*.72)),max(240,area.width()-margin))
        height=min(680,max(420,int(area.height()*.76)),max(240,area.height()-margin))
        dialog.setMinimumSize(min(640,width),min(420,height));dialog.resize(width,height)
        for splitter in dialog.findChildren(QSplitter):
            if splitter.orientation()==Qt.Orientation.Horizontal and splitter.count()==2:splitter.setSizes([180,max(320,width-220)])
        settings=getattr(self.bridge,'getSettings',None)
        try:theme=json.loads(settings()).get('theme','dark') if callable(settings) else 'dark'
        except (ValueError,TypeError):theme='dark'
        palette=dialog.palette()
        colors={'Window':'#101013','Base':'#08080a','AlternateBase':'#101013','Button':'#18181c','Text':'#f4f4f5','WindowText':'#f4f4f5','ButtonText':'#f4f4f5','Highlight':'#38383e','HighlightedText':'#ffffff'} if theme!='light' else {'Window':'#ffffff','Base':'#ffffff','AlternateBase':'#f6f7f8','Button':'#f0f1f3','Text':'#18181b','WindowText':'#18181b','ButtonText':'#18181b','Highlight':'#e4e5e8','HighlightedText':'#18181b'}
        for role,color in colors.items():palette.setColor(getattr(QPalette.ColorRole,role),QColor(color))
        dialog.setPalette(palette)
        center=parent.frameGeometry().center();dialog.move(max(area.left()+16,min(center.x()-width//2,area.right()-width-16)),max(area.top()+16,min(center.y()-height//2,area.bottom()-height-16)))
        return dialog
    def set_autonomy(self,mode):
        if self.worker:return {'ok':False,'error':'Finish or cancel the active task first.'}
        if str(mode or '').strip().casefold() not in AUTONOMY_MODES:return {'ok':False,'error':'Unknown permission level.'}
        self.autonomy=normalize_autonomy(mode);return {'ok':True,'autonomy':self.autonomy}
    def authorize_workspace(self,root):
        if self.backend.busy or self.worker:return {'ok':False,'error':'Finish or cancel the active task first.'}
        try:
            if not isinstance(root,str) or not Path(root).is_absolute():raise ValueError('Enter the exact absolute folder to authorize.')
            access=WorkspaceAccess(root,self.protected);access.close();self.root=str(Path(root).resolve())
            return {'ok':True,'workspace':self.root}
        except (OSError,ValueError,PermissionError) as exc:return {'ok':False,'error':str(exc)}
    def grant_attachments(self,paths):
        from agent_resources import AttachmentRegistry
        registry=AttachmentRegistry()
        # An optional Agent intake limit must not break ordinary document chat.
        for path in paths[:4]:
            try:
                for record in registry.register([path],self.backend.current or 'draft','native file selection'):
                    self.attachment_grants[record['path']]=record;self.attachment_grant_errors.pop(record['path'],None)
            except (OSError,ValueError,PermissionError) as exc:self.attachment_grant_errors[str(Path(path).absolute())]=str(exc)
    def start(self,prompt,attachments=None):
        try:
            if getattr(self.backend,'voice_mode_active',False):raise ValueError('End Live Voice before starting Agent Mode; its microphone and model ownership are preserved.')
            if self.worker or self.backend.busy or self.bridge.workspace_jobs:raise ValueError('A local task is already running.')
            if not sdk_ready():raise ValueError(self.status()['reason'])
            if not isinstance(prompt,str) or not prompt.strip() or len(prompt.encode())>8000:raise ValueError('Use a nonempty task under8KiB.')
            if not self.backend.current:self.backend.new_chat()
            from agent_resources import AttachmentRegistry
            def attachment_paths(raw):
                if not raw:return []
                try:value=json.loads(raw) if isinstance(raw,str) and raw.startswith('[') else [raw]
                except ValueError:return []
                return [p for p in value if isinstance(p,str)] if isinstance(value,list) else []
            resources=AttachmentRegistry();current_paths=attachments or []
            if not isinstance(current_paths,list) or len(current_paths)>4 or any(not isinstance(p,str) for p in current_paths):raise ValueError('Choose up to four actual attachment files.')
            prior=[]
            for row in self.backend.store.messages(self.backend.current)[-12:]:prior+=attachment_paths(row[2])
            for path in current_paths:
                absolute=str(Path(path).absolute());grant=self.attachment_grants.get(absolute)
                if grant is None and absolute in self.attachment_grant_errors:raise ValueError(self.attachment_grant_errors[absolute])
                if grant is None and path not in prior:raise PermissionError('Choose or drop this attachment through the application before using it.')
                loaded=resources.register([path],self.backend.current)
                if grant and loaded[0]['sha256']!=grant['sha256']:raise ValueError('Attachment changed after selection. Select it again.')
            if not current_paths and re.search(r'\b(?:image|photo|picture|attachment|uploaded|document|file|it|earlier)\b',prompt,re.I):
                from agent_workspace import READ_TYPES
                existing=[p for p in dict.fromkeys(reversed(prior)) if Path(p).suffix.casefold() in READ_TYPES-{'.sqlite','.sqlite3','.db'}][:4]
                # An earlier attachment that was since moved or deleted is skipped, not a reason to refuse the task (review BUG-044).
                for earlier_path in existing:
                    try:resources.register([earlier_path],self.backend.current,'prior attachment in this conversation')
                    except (OSError,ValueError,PermissionError):continue
            from intelligence_host import host
            intelligence_host=host(self.backend);network_grant=intelligence_host.grant(prompt)
            if not self.root and not resources.entries and not network_grant and not intelligence_host.engine().knowledge.documents()['documents']:raise ValueError('Authorize a workspace, attach a supported file, index Knowledge, or enable Web research before starting Agent Mode.')
            if self.root:
                access=WorkspaceAccess(self.root,self.protected);access.close()
            self.bridge._cancel_pending_speech()
            self.backend.cancel_voice_input()
            if self.bridge.speech is not None:self.bridge.speech.shutdown()
            worker=AgentWorker(self.backend,self.root,self.protected,prompt,self,resources)
            worker.autonomy=self.autonomy
            earlier=self.backend.store.messages(self.backend.current)[-8:]
            worker.task_prompt=agent_followup_prompt(prompt,earlier[-6:]);worker.earlier_tests_verified=earlier_tests_verified(earlier)
            worker.network_grant=network_grant;worker.intelligence_config=intelligence_host.engine().config;worker.project_id=intelligence_host.project();self.worker=worker
            worker.activity.connect(self.bridge.event.emit);worker.finished.connect(self.finished)
            # Real app 13zd: Agent chats kept "New chat" and the sidebar hid them as blank drafts after a restart.
            # The first request titles the chat now (as chat turns do); the model-written title follows on finish.
            worker.first_title='' if earlier else request_title(prompt)
            if worker.first_title:self.backend.store.title(self.backend.current,worker.first_title);getattr(self.backend,'title',None) and self.backend.title.setText(worker.first_title)
            self.backend.store.add(self.backend.current,'user',prompt,attachment=json.dumps(current_paths) if current_paths else '',metrics={'agent_resources':resources.public()})
            self.backend.operation_event_id=''
            self.backend.push_messages();self.backend.set_busy(True,'Preparing local Agent task')
            self.backend.active_worker=worker;self.backend.active_thread=worker;self.backend.active_kind='agent'
            worker.start();return {'ok':True,'chatId':self.backend.current}
        except Exception as exc:return {'ok':False,'error':str(exc)}
    def cancel(self):
        if self.worker:self.worker.cancel()
    def approve(self,task,rid,digest,allow,always=False):
        worker=self.worker;runtime=worker.runtime if worker else None
        return bool(runtime and runtime.id==task and runtime.broker.decide(task,rid,digest,allow,always))
    def artifacts(self):
        workspace=self.backend.store.workspace
        try:
            with workspace.lock:
                exists=workspace.con.execute("SELECT 1 FROM sqlite_master WHERE name='agent_artifacts'").fetchone()
            if not exists:return []
            from agent_artifacts import ArtifactJournal
            return ArtifactJournal(workspace).recent(self.backend.current)
        except (sqlite3.DatabaseError,ValueError,KeyError) as exc:return {'ok':False,'error':'Artifact history could not be read: '+str(exc)[:300]}
    def inspect_artifact(self,identifier):
        if self.backend.busy or self.worker:return {'ok':False,'error':'Finish or cancel the current task before inspecting an artifact.'}
        from agent_artifacts import ArtifactJournal
        try:return {'ok':True,**ArtifactJournal(self.backend.store.workspace).inspect(identifier,self.backend.current,self.protected)}
        except (OSError,ValueError,PermissionError,RuntimeError,sqlite3.DatabaseError) as exc:return {'ok':False,'error':str(exc)}
    @Slot()
    def finished(self):
        worker=self.worker
        if worker is None:return
        try:
            self.backend.store.add(worker.chat,'assistant',worker.answer,attachment=json.dumps(worker.files) if worker.files else '',metrics={'agent_task_id':worker.runtime.id if worker.runtime else '',
                                  'agent_state':worker.runtime.state if worker.runtime else 'FAILED',
                                  'model_identity':worker.model_identity,
                                  'agent_evidence':worker.evidence,
                                  'agent_specialist_evidence':worker.visual_evidence,
                                  'agent_traces':getattr(worker.runtime,'traces',[]) if worker.runtime else [],
                                  **({'task_run':worker.runtime.task.summary()} if getattr(getattr(worker.runtime,'task',None),'steps',None) else {}),
                                  'duration_seconds':round(time.monotonic()-worker.started,3)})
            auto=getattr(type(self.backend),'_auto_title',None)
            if auto and getattr(worker,'first_title','') and not worker.error and str(worker.answer or '').strip():
                try:auto(self.backend,(worker.chat,worker.first_title,worker.prompt),worker.answer)
                except Exception:pass
            self.backend.refresh_history();self.backend.push_messages()
        except Exception as exc:
            self.final_error='Agent result could not be saved: '+str(exc)[:500]
            self.bridge.event.emit(json.dumps({'type':'agentStatus','state':'FAILED','summary':self.final_error,'chatId':worker.chat}))
        finally:
            self.worker=None;self.backend.set_busy(False,'Agent stopped' if worker.error else 'Ready');worker.deleteLater()


    def get_mcp_servers(self):
        from agent_mcp import MCPRegistry
        return {'ok': True, 'servers': MCPRegistry.get_default().get_catalog_manifest()}

    def toggle_mcp_tool(self, tool, enabled):
        from agent_mcp import MCPRegistry
        if self.worker or self.backend.busy:return {'ok':False,'error':'Finish or cancel the current task before changing MCP permissions.'}
        try:MCPRegistry.get_default().toggle_tool(tool, bool(enabled))
        except ValueError as exc:return {'ok':False,'error':str(exc)}
        return {'ok': True, 'tool': tool, 'enabled': bool(enabled)}

    def toggle_mcp_server(self, server, enabled):
        from agent_mcp import MCPRegistry
        if self.worker or self.backend.busy:return {'ok':False,'error':'Finish or cancel the current task before changing MCP permissions.'}
        try:MCPRegistry.get_default().toggle_server(server, bool(enabled))
        except ValueError as exc:return {'ok':False,'error':str(exc)}
        return {'ok': True, 'server': server, 'enabled': bool(enabled)}
