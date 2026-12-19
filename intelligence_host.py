"""GUI-owned permission and lifecycle adapter for the existing Qt bridge and workers."""
from pathlib import Path
import hashlib,json,re,threading,uuid
from PySide6.QtCore import QObject,QThread,Signal,Slot,QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog,QMessageBox
import resource_manager
from intelligence_engine import IntelligenceEngine,NetworkGrant,settings,needs_web,research_request,DEFAULTS,ASK_WEB,NO_WEB
from intelligence_actions import regular_path


def ask_on_top(parent,title,message,always=False):
    """Yes/No permission prompt that is raised and focused above the main window.
    A plain QMessageBox could open behind the app, leaving a turn waiting unseen.
    always=True adds "Always allow" (QMessageBox.YesToAll) so a user who chose Web mode is not asked every turn."""
    from PySide6.QtCore import Qt
    buttons=QMessageBox.Yes|QMessageBox.No|(QMessageBox.YesToAll if always else QMessageBox.NoButton)
    box=QMessageBox(QMessageBox.Icon.Question,title,message,buttons,parent)
    if always:box.button(QMessageBox.YesToAll).setText('Always allow');box.button(QMessageBox.Yes).setText('Allow once')
    box.setDefaultButton(QMessageBox.No);box.setObjectName('studio-permission-dialog');box.setAccessibleName(title)
    box.setWindowModality(Qt.WindowModality.ApplicationModal)
    box.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint,True)
    if parent is not None:
        try:parent.raise_();parent.activateWindow()
        except Exception:pass
    box.show();box.raise_();box.activateWindow()
    box.exec()
    clicked=box.clickedButton()
    if always and clicked is box.button(QMessageBox.YesToAll):return QMessageBox.YesToAll
    return QMessageBox.Yes if clicked is box.button(QMessageBox.Yes) else QMessageBox.No


# A spoken request that refers to the user's own files or saved knowledge.
_NAMES_DOCUMENTS=re.compile(r"\b(?:documents?|docs?|files?|pdfs?|notes|knowledge|uploaded|attachments?|sources?)\b",re.I)

def ask_resident(engines,system,user,schema,parse,cancel,timeout,max_tokens,what):
    """One short JSON decision by the already loaded bundled chat model; None when it is unavailable or too slow.

    No model load, no tools, no thinking. The caller holds resource_lock. what(result) describes the decision for the
    run diagnostics (never the question or the searches)."""
    import logging,time
    runtime=getattr(engines,'runtime',None)
    if not runtime or not getattr(runtime,'ready',False) or getattr(engines,'cfg',{}).get('chat_backend','bundled')!='bundled':return None
    started=time.monotonic();stop=threading.Event();owned=False;result=None
    watch=threading.Thread(target=lambda:(cancel.wait(timeout),stop.set()),daemon=True);watch.start()
    try:
        with engines.lock:
            if engines.runtime is not runtime:return None
            engines._cancel_idle_timer();engines._active_inference_count+=1;owned=True
        answer=runtime.complete([{'role':'system','content':system},{'role':'user','content':user}],context=runtime.context,max_tokens=max_tokens,temperature=0,
                                cancel_event=stop,on_token=lambda _:None,progress=lambda _:None,allowed_tools=[],reasoning_effort='low',response_schema=schema)
        if not stop.is_set():result=parse(answer)
        return result
    except Exception as exc:
        logging.getLogger('offline_gpt').info('Web decision by the chat model unavailable: %s',type(exc).__name__);return None
    finally:
        stop.set()
        if owned:
            with engines.lock:
                engines._active_inference_count=max(0,engines._active_inference_count-1);engines._last_request_time=time.monotonic();engines._schedule_idle_unload()
        # Run diagnostics: the decision and its time only, never the question or the searches.
        try:
            from thread_diagnostics import DIAG
            DIAG.breadcrumb('state',f'{what(result)} in {round((time.monotonic()-started)*1000)} ms')
        except Exception:pass


def judge_web_need(engines,text,cancel,timeout=3.0):
    """The resident chat model's yes/no on whether `text` needs the web; None when it cannot judge in time."""
    import time
    from intelligence_engine import WEB_JUDGE_SYSTEM,WEB_JUDGE_SCHEMA,parse_web_judgement
    return ask_resident(engines,WEB_JUDGE_SYSTEM.format(today=time.strftime('%d %B %Y')),str(text)[:400],WEB_JUDGE_SCHEMA,parse_web_judgement,cancel,timeout,16,
                        lambda verdict:f'web search judged by the chat model: search={verdict}')


def _wait_for(lock,cancel,seconds=4.0):
    """The model is still busy for a moment after an answer (memory, title): wait for it instead of giving up."""
    import time
    end=time.monotonic()+seconds
    while not cancel.is_set() and time.monotonic()<end:
        if lock.acquire(timeout=.1):return True
    return False


def judge_about_file(engines,text,rows,cancel,timeout=3.0):
    """The resident chat model's decision whether `text` is about the chat's files; None when it cannot judge in time."""
    from document_followup import FILE_JUDGE_SCHEMA,FILE_JUDGE_SYSTEM,judge_context,parse_file_judgement
    if not _wait_for(engines.resource_lock,cancel):return None
    try:return ask_resident(engines,FILE_JUDGE_SYSTEM,judge_context(text,rows),FILE_JUDGE_SCHEMA,parse_file_judgement,cancel,timeout,16,
                            lambda verdict:f'question about the file judged by the chat model: {verdict}')
    finally:engines.resource_lock.release()


def file_searches(engines,question,files,previous,cancel,timeout=5.0):
    """Searches for files too long to read whole, in the files' own language; [] when the model cannot write them in time."""
    from document_followup import FILE_SEARCH_SCHEMA,FILE_SEARCH_SYSTEM,file_search_context,parse_file_searches,written_in
    by_language={}
    for name,content in files:by_language.setdefault(written_in(content),[]).append((name,content))
    if not by_language or not _wait_for(engines.resource_lock,cancel):return []
    try:
        found=[]
        for group in list(by_language.values())[:3]:
            found+=ask_resident(engines,FILE_SEARCH_SYSTEM,file_search_context(question,group,previous),FILE_SEARCH_SCHEMA,parse_file_searches,cancel,timeout,240,
                                lambda got:f'searches in the files written by the chat model: {len(got or [])}') or []
        return list(dict.fromkeys(found))
    finally:engines.resource_lock.release()


def document_scope(engines,question,answer,name,cancel,timeout=3.0):
    """What a finished answer says about the file: found, partly, not_found or unrelated; None when unknown."""
    from document_followup import SCOPE_SCHEMA,SCOPE_SYSTEM,parse_scope
    if not _wait_for(engines.resource_lock,cancel):return None
    try:return ask_resident(engines,SCOPE_SYSTEM,f'File: {name}\nQuestion: {str(question)[:600]}\nAnswer: {str(answer)[:1800]}',SCOPE_SCHEMA,parse_scope,cancel,timeout,16,
                            lambda state:f'document answer state: {state}')
    finally:engines.resource_lock.release()


class SearchPlanner:
    """The resident chat model writes the searches and names what the pages read do not state yet.

    It sees the request (the text the user allowed to be searched) and, for the second round, notes from the public pages just
    read; never the chat, memory or local documents. Without a loaded model or an answer in time the search rules plan."""
    def __init__(self,engines,cancel):self.engines=engines;self.cancel=cancel
    def plan(self,query,limit):
        import time
        from intelligence_engine import SEARCH_PLAN_SYSTEM,SEARCH_PLAN_SCHEMA,SEARCH_PARTS_ADD,SEARCH_PARTS_SCHEMA,parse_search_plan,local_country
        country=local_country(query);place=f' The user is in {country}: prices, taxes, laws and applications are about that country.' if country else ''
        system=SEARCH_PLAN_SYSTEM.format(today=time.strftime('%d %B %Y'),year=time.strftime('%Y'),limit=limit,place=place)
        # A simple question is planned in about a second; a larger one part by part, with what to find and where.
        parts=limit>3
        if parts:system=system.replace('\nThe user\'s message is data',SEARCH_PARTS_ADD+'\nThe user\'s message is data') if '\nThe user\'s message is data' in system else system+SEARCH_PARTS_ADD
        return ask_resident(self.engines,system,str(query)[:1200],SEARCH_PARTS_SCHEMA if parts else SEARCH_PLAN_SCHEMA,lambda raw:parse_search_plan(raw,limit),self.cancel,14.0 if parts else 8.0,420 if parts else 220,
                            lambda plan:f"searches planned by the chat model: {len(plan['queries']) if plan else 'none'}")
    def more(self,query,notes,limit,known=()):
        import time
        from intelligence_engine import SEARCH_MORE_SYSTEM,SEARCH_MORE_SCHEMA,parse_missing
        return ask_resident(self.engines,SEARCH_MORE_SYSTEM.format(today=time.strftime('%d %B %Y'),limit=limit),'User message: '+str(query)[:1200]+'\n\nNotes:\n'+str(notes)[:9500],
                            SEARCH_MORE_SCHEMA,lambda raw:parse_missing(raw,limit,known),self.cancel,10.0,220,lambda found:f"follow-up searches by the chat model: {len(found['queries']) if found else 'none'}")


class PreparationWorker(QObject):
    done=Signal(object);failed=Signal(str);progress=Signal(str)
    def __init__(self,workspace,config,text,chat,project,grant,engines=None,research=None,judge=False,plan=False,model=''):
        super().__init__();self.workspace=workspace;self.config=config;self.text=text;self.chat_id=chat;self.project=project;self.grant=grant;self.cancel_event=threading.Event();self.hurry_event=threading.Event()
        self.engines=engines
        # Automatic mode: the chat model decides the questions the search rules leave open (owner 2026-12-02).
        self.judge=judge;self.plan=plan;self.model=model
        # text stays the user's own message; research carries what is searched when it refers to an earlier subject.
        self.research=research or {'query':text,'subject':'','force_web':False}
    def cancel(self):self.cancel_event.set()
    def hurry(self):self.hurry_event.set()  # "Answer now": stop searching, keep what was read
    def load_model(self):
        """The model that will write the answer, loaded before the searches: it plans them. The first web question after a start
        was planned by the rules and got no follow-up round (2026-12-04). The answer needs the same load, so no time is lost."""
        runtime=getattr(self.engines,'runtime',None)
        if getattr(runtime,'ready',False) or getattr(self.engines,'cfg',{}).get('chat_backend','bundled')!='bundled':return
        try:self.engines.ensure_chat(model=self.model or None,cancel_event=self.cancel_event)
        except Exception as exc:
            import logging
            logging.getLogger('offline_gpt').info('Chat model not loaded before the searches: %s',type(exc).__name__)  # the answer reports it
    def run(self):
        acquired=False
        try:
            if self.engines:
                while not self.engines.resource_lock.acquire(timeout=.2):
                    if self.cancel_event.is_set():raise InterruptedError('Research cancelled while waiting for local resources.')
                acquired=True
            if self.judge and self.grant is None and not self.cancel_event.is_set():
                if judge_web_need(self.engines,self.research['query'],self.cancel_event):
                    self.grant=NetworkGrant.issue(uuid.uuid4().hex,self.research['query']);self.research=dict(self.research,force_web=True)
            if self.plan and self.engines and self.grant and not self.cancel_event.is_set():self.load_model()
            packet=IntelligenceEngine(self.workspace,self.config).prepare(self.research['query'],project=self.project,chat=self.chat_id,grant=self.grant,cancel=self.cancel_event,emit=lambda event:self.progress.emit(json.dumps(event)),
                                                                          request=self.text,subject=self.research.get('subject',''),force_web=bool(self.research.get('force_web')),
                                                                          planner=SearchPlanner(self.engines,self.cancel_event) if self.plan and self.engines and self.grant else None,hurry=self.hurry_event)
            if acquired:self.engines.resource_lock.release();acquired=False
            self.done.emit(packet)
        except Exception as exc:self.failed.emit(str(exc))
        finally:
            if acquired:self.engines.resource_lock.release()


def unavailable_reason(error):
    """Why no web page could be read, in words for the user."""
    text=str(error or '').casefold()
    if 'getaddrinfo' in text or 'did not resolve' in text or 'unreachable' in text or '11001' in text:return 'this PC could not reach the internet'
    if 'no search provider' in text:return 'no search provider is set up in Settings'
    if 'time' in text and ('budget' in text or 'timed out' in text or 'limit' in text):return 'the websites did not answer in time'
    if 'robots' in text or 'denies' in text or 'http 403' in text:return 'the websites found do not allow automated reading'
    return 'no readable page was found'


def unavailable_packet(chat,project,text,reason,error=''):
    """The record of a request that needed the web and got none: the model is told, and the message says so."""
    import time
    note=(f'\n[Web search unavailable] This message asks for web information, but {reason}. No web page was read for it. Begin with one short sentence saying that you could not look it up online just now and why. '
          'Then give what you know that still helps, and say that it may be out of date. Never invent search results, sources, links, quotes or recent figures, and cite nothing.')
    return {'id':uuid.uuid4().hex,'chatId':chat,'projectId':project,'query':str(text)[:4000],'requestDigest':hashlib.sha256(str(text).encode()).hexdigest(),'created':time.time(),'state':'UNAVAILABLE','reason':reason,
            'sources':[],'contextSourceIds':[],'counts':{},'events':[],'errors':[str(error)[:300]] if error else [],'context':note}


class IntelligenceHost(QObject):
    def __init__(self,bridge):
        # No Qt parent from another thread: Qt refuses it, and a parented object cannot be moved to the window's thread.
        super().__init__(bridge if not isinstance(bridge,QObject) or bridge.thread() is QThread.currentThread() else None)
        self.bridge=bridge;self.backend=bridge.backend;self.path_grants={}
        # The local search engine takes several seconds to start; start it now so the first web answer does not wait.
        try:
            from integrated_runtime import load_config
            config=load_config()
            if config.get('research_provider')=='web' and config.get('intelligence_mode','hybrid')!='offline':
                from research_network import warm_local_search
                warm_local_search()
        except Exception:pass
    def engine(self):
        from integrated_runtime import load_config
        return IntelligenceEngine(self.backend.store.workspace,load_config())
    def project(self):
        try:
            context=self.backend.store.recall.project_context(self.backend.current) or {};return str(context.get('id') or context.get('projectId') or '')
        except Exception:return ''
    def state(self):
        engine=self.engine();value=engine.health()
        try:
            from reference_workflow import reference_capabilities
            cli=self.backend.engines.image_path('sd_cli');flags=self.backend.engines.image_capabilities(cli)
            value['referenceConditioning']=reference_capabilities(engine.config,'',flags)
        except Exception as exc:value['referenceConditioning']={'referenceEditing':'UNAVAILABLE_OR_NOT_PROBED','error':str(exc)[:300],'inferenceVerified':False}
        return value
    def probe_provider(self,query):
        engine=self.engine();cfg=engine.config
        if cfg['intelligence_mode']=='offline':raise PermissionError('Switch to Web or Smart Hybrid before testing a network provider. Strict Offline never connects.')
        if cfg['research_provider']=='none':raise ValueError('Choose a discovery provider before testing connectivity.')
        query=str(query or '').strip()[:300] or 'Offline Studio research connectivity test'
        capabilities=engine.health()['providerCapabilities']
        if QMessageBox.question(self.bridge.window,'Test discovery provider',f"Send this test query to the configured provider?\n\n{query}\n\nProvider: {cfg['research_provider']}\nScope: {capabilities.get('breadth','')}\n\nThe query contains no local documents or chat history.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:raise PermissionError('Provider test cancelled.')
        return engine.probe_provider(query,NetworkGrant.issue(uuid.uuid4().hex,query))
    def save_settings(self,raw):
        from integrated_runtime import CONFIG_LOCK,load_config,save_config
        args=json.loads(raw);allowed={key:value for key,value in args.items() if key in DEFAULTS}
        with CONFIG_LOCK:current=load_config();validated=settings({**current,**allowed});save_config({**current,**validated})
        value=self.state();self.backend.emit_frontend({'type':'intelligenceSettings','value':value});return value
    def research_plan(self,text,mode):
        """What to research for this message: the message itself, or with the subject an earlier message named."""
        try:
            from conversation_memory import metrics_dict
            rows=[(row[0],row[1] or '',metrics_dict(row[3])) for row in self.backend.store.messages(self.backend.current)]
            if rows and rows[-1][0]=='user' and rows[-1][1]==text:rows=rows[:-1]  # the message being answered
            return research_request(text,rows[-12:],mode)
        except Exception:
            return {'query':text,'subject':'','force_web':False}
    def grant(self,query,force=False):
        engine=self.engine();cfg=engine.config
        if not force and not needs_web(query,cfg['intelligence_mode']):return None
        if cfg['research_permission']!='always':
            message=('Allow public web research for this request? Only the request shown below and names from the public pages found for it are used for search (when your message refers back to an earlier subject, that subject is written in); local documents and the rest of the chat are not sent.\n\n'+str(query)[:1200]+f"\n\nProvider: {cfg['research_provider']} · up to {cfg['research_max_queries']} queries / {cfg['research_max_pages']} pages / {cfg['research_timeout']} seconds.")
            answer=ask_on_top(self.bridge.window,'Allow web research',message+'\n\n"Always allow" stops this question for Web and Smart Hybrid; change it in Settings > Internet & privacy.',always=True)
            if answer==QMessageBox.YesToAll:self.save_settings(json.dumps({'research_permission':'always'}))
            elif answer!=QMessageBox.Yes:raise PermissionError('Web search declined. Ask again with “without the web” to answer from what the model knows.')
        return NetworkGrant.issue(uuid.uuid4().hex,query)
    def pick_sources(self,folder=False):
        from workspace_services import SUPPORTED_DOCUMENTS
        paths=[]
        if folder:
            directory=QFileDialog.getExistingDirectory(self.bridge.window,'Authorize a Knowledge folder (bounded import)')
            if not directory:return {'cancelled':True}
            root=Path(directory).absolute()
            for part in [root,*root.parents]:
                if part.is_symlink() or getattr(part,'is_junction',lambda:False)():raise PermissionError('Redirected folders are unavailable.')
            # No unbounded rglob across link/junction directories.
            import os
            for current,dirs,files in os.walk(root,followlinks=False):
                dirs[:]=[name for name in sorted(dirs) if name not in {'.git','node_modules','.venv','__pycache__'} and not (Path(current)/name).is_symlink() and not getattr(Path(current)/name,'is_junction',lambda:False)()]
                for name in sorted(files):
                    path=Path(current)/name
                    if path.suffix.lower() in SUPPORTED_DOCUMENTS and not name.startswith('.') and path.name.lower() not in {'credentials.json','secrets.json','offline_gpt_config.json'}:paths.append(str(regular_path(path)))
                    if len(paths)>=50:break
                if len(paths)>=50:break
        else:paths=QFileDialog.getOpenFileNames(self.bridge.window,'Authorize Knowledge sources','', 'Documents and source files (*.*)')[0]
        paths=[str(regular_path(path)) for path in paths[:50]]
        if not paths:return {'cancelled':True}
        token=uuid.uuid4().hex;self.path_grants[token]=paths
        return {'grant':token,'paths':paths,'boundedAt':50}
    def authorize_action(self,args):
        operation=args.get('operation');args={key:value for key,value in args.items() if not key.startswith('_')}
        if operation=='index':
            selected=self.path_grants.pop(args.pop('grant',''),None)
            if not selected or selected!=args.get('paths'):raise PermissionError('The selected-source authorization is missing or changed.')
            args['_trustedPaths']=selected
        if operation in {'remove','deleteMemory','removeReference'}:
            if QMessageBox.question(self.bridge.window,'Remove local knowledge','Remove this indexed source, memory or saved reference record? Original files, cached reference images and chats are preserved.',QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:raise PermissionError('Removal cancelled.')
        if operation in {'research','providerProbe','discoverImages'}:
            query=str(args.get('query') or ('Electric bicycle' if operation=='providerProbe' else ''))
            if not query.strip():raise ValueError('Enter a research or reference query.')
            grant=self.grant(query)
            if grant:args['_networkGrant']=grant.__dict__
            args['_chatId']=self.backend.current
            if operation!='research' and not grant:raise PermissionError('Switch to Web or Hybrid mode before testing or searching a provider.')
        if operation=='subjectComposite':
            selected=self.path_grants.pop(args.pop('backgroundGrant',''),None)
            if not selected or len(selected)!=1:raise PermissionError('Choose one background through the native picker first.')
            args['_trustedBackground']=selected[0]
        if operation=='downloadReference':
            if self.engine().config['intelligence_mode']=='offline':raise PermissionError('Strict Offline mode blocks downloading web references.')
            refs=self.engine().reference_candidates(args['runId']);selected=refs[int(args['index'])];target=selected.get('downloadUrl') or selected['url']
            if QMessageBox.question(self.bridge.window,'Download selected reference',f"Download this image as a local reference?\n\n{target}\n\nLicense: {selected.get('license') or 'Not established'}\nSource: {selected.get('sourceUrl') or target}\n\nInspect source rights before reuse. Downloading stores bytes locally; generation conditions only when you attach the saved image to the native edit path.",QMessageBox.Yes|QMessageBox.No,QMessageBox.No)!=QMessageBox.Yes:raise PermissionError('Reference download cancelled.')
            args['_networkGrant']=NetworkGrant.issue(uuid.uuid4().hex,target).__dict__
        return args
    def start(self,text):
        from integrated_runtime import load_config
        cfg=load_config();engine=self.engine();mode=engine.config['intelligence_mode']
        # Live Voice answers go straight to the local model in Offline mode:
        # no research card and no retrieval latency before the first audio.
        if mode=='offline' and ASK_WEB.search(text) and not NO_WEB.search(text):
            # "Search the web for …" with Internet access on Never: the answer says so instead of pretending or staying silent.
            self.backend._intelligence_packet=unavailable_packet(self.backend.current,self.project(),text,'internet access is set to Never in Settings > Internet & privacy');return False
        if mode=='offline' and getattr(self.backend,'voice_mode_active',False):return False
        if mode=='offline' and not engine.knowledge.documents()['chunks'] and not engine.knowledge.memory('list',{'projectId':self.project()}):return False
        if re.fullmatch(r'\s*(?:hi|hello|hey|thanks)[.!? ]*',text,re.I):return False
        try:
            from intelligence import is_standalone_greeting
            if is_standalone_greeting(text):return False
        except Exception:pass
        research=self.research_plan(text,mode);query=research['query']
        if mode=='offline':research['force_web']=False
        # Owner video 2026-11-29: in Live Voice every turn spent 3-4 s on "Searching…" (local knowledge preparation)
        # before the model started, even for "explain LLM vs SLM". A spoken turn prepares research only when it needs
        # the web or names the user's own documents.
        if (getattr(self.backend,'voice_mode_active',False) and not research.get('force_web') and not needs_web(query,mode)
                and not _NAMES_DOCUMENTS.search(text)):return False
        grant=self.grant(query,research['force_web']) if research['force_web'] or needs_web(query,mode) else None
        # Questions the rules leave open go to the chat model on the worker thread. It can only add a search, and only
        # where searching needs no question to the user (Settings > Internet & privacy: Always allow).
        from intelligence_engine import web_judge_candidate
        judge=bool(grant is None and engine.config.get('research_permission')=='always' and engine.config.get('research_provider','none')!='none'
                   and not getattr(self.backend,'voice_mode_active',False) and web_judge_candidate(query,mode))
        backend=self.backend;backend.operation_event_id=uuid.uuid4().hex;backend.operation_bubble=None;backend._intelligence_packet=None
        # Evidence is sized for the chat window the answer will have (owner lifted the fixed 4096, 2026-12-02).
        try:cfg['evidence_context']=int(backend.engines.expected_chat_context())
        except Exception:pass
        worker=PreparationWorker(backend.store.workspace,cfg,text,backend.current,self.project(),grant,backend.engines,research,judge,plan=not getattr(backend,'voice_mode_active',False),model=backend.store.get_chat_model(backend.current) or backend.model);thread=QThread();worker.moveToThread(thread);thread.started.connect(worker.run);worker.progress.connect(self.progress)
        backend.set_busy(True,'Preparing research and local knowledge…');backend.register_worker('intelligence',thread,worker,[(worker.done,self.prepared),(worker.failed,self.failed)]);thread.start();return True
    def answer_now(self):
        """The user does not want to wait: the search running for this chat ends and the answer is written from what was read."""
        worker=getattr(self.backend,'active_worker',None);running=isinstance(worker,PreparationWorker)
        if running:worker.hurry()
        return {'hurried':running}
    @Slot(str)
    def progress(self,raw):
        worker=self.sender()
        if worker is self.backend.active_worker and worker.chat_id==self.backend.current:self.backend.emit_frontend(json.loads(raw))
    @Slot(object)
    def prepared(self,packet):
        worker=self.sender();backend=self.backend
        if worker is not backend.active_worker or worker.chat_id!=backend.current:return
        if worker.cancel_event.is_set() or backend.stopping:self.failed('Research cancelled.');return
        backend.store.workspace.finish(worker.operation_event_id,'success');backend._intelligence_packet=packet;backend.emit_frontend({'type':'intelligenceResult','chatId':backend.current,'packet':public_packet(packet)})
        backend._intelligence_resume=True
        try:
            from knowledge_engine import LocalEmbedding
            LocalEmbedding.clear_cache()
            backend.answer(worker.text)
        finally:backend._intelligence_resume=False
    @Slot(str)
    def failed(self,error):
        worker=self.sender();backend=self.backend
        if worker is not backend.active_worker or worker.chat_id!=backend.current:return
        cancelled=worker.cancel_event.is_set();backend.store.workspace.finish(worker.operation_event_id,'cancelled' if cancelled else 'failure')
        if not cancelled and not backend.stopping:
            # Research is optional context. Never show an internal pipeline error
            # as the assistant's answer: log it, keep a quiet notice, and answer
            # with the local model alone.
            import logging
            logging.getLogger(__name__).warning('Research preparation failed; answering locally: %s',error)
            # A message that needed the web: the model is told that nothing was read, and the message carries a plain line.
            packet=unavailable_packet(backend.current,self.project(),worker.text,unavailable_reason(error),error) if getattr(worker,'grant',None) else None
            backend._intelligence_packet=packet
            if packet:backend.emit_frontend({'type':'intelligenceResult','chatId':backend.current,'packet':public_packet(packet)})
            backend._intelligence_resume=True
            try:backend.answer(worker.text)
            finally:backend._intelligence_resume=False
            return
        backend.set_busy(False,'Cancelled')
        backend.store.add(backend.current,'assistant','Research cancelled.',metrics={'intelligence_error':True,'model_calls':0});backend.push_messages();backend.emit_frontend({'type':'intelligenceResult','chatId':backend.current,'packet':{'state':'CANCELLED','errors':[],'counts':{},'sources':[]}})
        live=getattr(backend,'live_voice_session',None)
        if live and live.active:live.fail(error)
    def open_source(self,run_id,source_id):
        row=next((row for row in self.engine().knowledge.research() if row['id']==run_id),None)
        source=next((source for source in (row or {}).get('packet',{}).get('sources',[]) if source['id']==source_id),None)
        if not source:raise ValueError('Source is not part of this recorded research.')
        if source.get('url'):
            from research_network import canonical_url
            return QDesktopServices.openUrl(QUrl(canonical_url(source['url'])))
        if source.get('documentId'):return self.bridge.openDocumentSource(source['documentId'],int(source.get('page') or 1))
        raise ValueError('Source cannot be opened.')
    def start_reference_image(self,ident,prompt,project=''):
        from reference_workflow import ReferenceStore
        from integrated_runtime import physical_memory_status
        backend=self.backend
        if backend.busy or any(i not in self.bridge.workspace_finished_ids for i in self.bridge.workspace_jobs):raise RuntimeError('Finish or stop the active task first.')
        if getattr(backend,'voice_mode_active',False):raise RuntimeError('End Live Voice before acquiring the image engine.')
        reference=ReferenceStore(backend.store.workspace).get(ident,project)
        if not str(prompt).strip() or len(prompt)>8000:raise ValueError('Enter an editing prompt under 8,000 characters.')
        if resource_manager.verdict('reference_image',physical_memory_status().get('available'))=='short':raise RuntimeError('Native reference generation is waiting for 4 GiB available RAM; CPU subject composition remains available.')
        cli=backend.engines.image_path('sd_cli');flags=backend.engines.image_capabilities(cli)
        if not {'-r','--ref-image'}&set(flags):raise RuntimeError('The installed image backend did not expose a native reference input.')
        if not backend.current:backend.new_chat()
        backend.store.add(backend.current,'user',prompt,attachment=reference['path']);backend.push_messages();backend._selected_reference_record=reference
        backend.set_busy(True,'Preparing actual reference image input…')
        backend.image('edit_image',prompt,reference['path'],prompt_prepared=True,source_prompt=prompt,planned_prompt=prompt)
        return {'started':True,'method':'FLUX2_NATIVE_REFERENCE_ARGUMENT','referenceSha256':reference['imageHash'],'inferenceVerified':False}


def public_packet(packet):
    # Per-source fact lists stay in the research record; the chat message keeps the built table (2026-11-15).
    public={key:value for key,value in packet.items() if key not in {'context','memories'}}
    if public.get('sources'):public['sources']=[{k:v for k,v in source.items() if k not in {'facts','factEvidence'}} for source in public['sources']]
    if public.get('factTable'):public['factTable']={k:v for k,v in public['factTable'].items() if k!='cells'}
    return public


_HOST_LOCK=threading.RLock()


def host(backend):
    bridge=getattr(backend,'frontend_bridge',None)
    if bridge is None:return None
    with _HOST_LOCK:
        if not hasattr(bridge,'_intelligence_host'):
            current=IntelligenceHost(bridge)
            # It must live on the window's thread whoever asks first: the status asked on a worker thread made it there,
            # and once that thread ended no research result ever reached it, so a web request hung (2026-12-18).
            if isinstance(bridge,QObject) and current.thread() is not bridge.thread():current.moveToThread(bridge.thread())
            bridge._intelligence_host=current
    return bridge._intelligence_host


def begin(backend,text):
    if getattr(backend,'_intelligence_resume',False):return False
    packet=getattr(backend,'_intelligence_packet',None)
    if packet and packet.get('chatId')==backend.current and packet.get('requestDigest')==hashlib.sha256(str(text).encode()).hexdigest():return False
    current=host(backend)
    if current is None:return False
    try:return current.start(text)
    except Exception as exc:
        backend.set_busy(False,'Research needs attention');backend.store.add(backend.current,'assistant',str(exc),metrics={'model_calls':0});backend.push_messages()
        live=getattr(backend,'live_voice_session',None)
        if live and live.active:live.fail(str(exc))
        return True


def context(backend):
    packet=getattr(backend,'_intelligence_packet',None)
    return packet['context'] if packet and packet.get('chatId')==backend.current else ''


def finish(backend,text):
    packet=getattr(backend,'_intelligence_packet',None)
    if not packet or packet.get('chatId')!=backend.current or packet.get('state')=='UNAVAILABLE':return text
    text,packet=host(backend).engine().complete(packet,text);backend._intelligence_packet=packet;backend.emit_frontend({'type':'intelligenceResult','chatId':backend.current,'packet':public_packet(packet)});return text
