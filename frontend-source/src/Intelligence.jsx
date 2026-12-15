import React,{useCallback,useEffect,useRef,useState} from 'react';
import {BookOpen,Globe,Search,Settings2,FolderPlus,FilePlus,StopCircle,RefreshCw,Trash2,Save,ChevronDown,Check,WifiOff,Sparkles} from 'lucide-react';
import {desktopCall} from './dataAccess.js';
import {usePresence} from './presence.js';
import {workspaceCall,InlineError} from './workspaceCore.jsx';
import {ThemedSelect,SlidingTabs,MenuButton} from './controls.jsx';
import {PrefRow,PrefSwitch} from './product.jsx';
import './intelligence.css';
import {parse,native,ResearchPanel,researchRan,researchSummary,sourceExtent,failureReason,missingValuesPrompt,DETAIL_LEVELS,useImageDetail} from './research.jsx';

export {ResearchPanel,researchRan,researchSummary,sourceExtent,failureReason,missingValuesPrompt,DETAIL_LEVELS,useImageDetail};

const modes=[['offline','Offline','Saved knowledge only; research makes no external requests.'],['web','Web','Research public sources with permission, then answer locally.'],['hybrid','Smart Hybrid','Research current questions; use local knowledge for other requests.']];


/** Compact composer-toolbar chip: current mode + menu, and a Knowledge shortcut. */
const INTERNET_ACCESS=[['hybrid','Automatic','Searches the web only when a question needs current facts, and shows its sources. Say “don’t search the web” in a message to skip it.'],['web','Always search','Every question is researched on the web first.'],['offline','Never use the internet','Answers come from the model and your saved knowledge only.']];
const WEB_PERMISSION=[['ask','Ask each time','A dialog shows the exact search before anything leaves this PC.'],['always','Always allow','Search without asking.']];
// Settings > Internet & privacy: the chat box decides when to search; this is the owner's override.
export function InternetSettings({bridge}){
  const [state,setState]=useState(null),[error,setError]=useState('');
  useEffect(()=>{
    let active=true;native(bridge,'getIntelligenceState').then(v=>active&&setState(v)).catch(e=>setError(e.message));
    const event=raw=>{const e=parse(raw);if(e?.type==='intelligenceSettings')setState(e.value)};
    bridge?.event?.connect(event);return()=>{active=false;try{bridge?.event?.disconnect(event)}catch{}};
  },[bridge]);
  const save=async patch=>{setError('');try{setState(await native(bridge,'setIntelligenceSettings',JSON.stringify(patch)))}catch(e){setError(e.message)}};
  const s=state?.settings||{};
  const group=(label,key,options,value)=><div className="settings-field internet-field"><span className="settings-label">{label}</span><div className="internet-options" role="radiogroup" aria-label={label}>{options.map(([id,name,tip])=><button key={id} type="button" role="radio" aria-checked={value===id} className={'internet-option'+(value===id?' selected':'')} disabled={!state} onClick={()=>save({[key]:id})}><strong>{name}</strong><small>{tip}</small></button>)}</div></div>;
  return <>{group('Internet access','intelligence_mode',INTERNET_ACCESS,s.intelligence_mode||'hybrid')}
    {s.intelligence_mode!=='offline'&&group('Before searching','research_permission',WEB_PERMISSION,s.research_permission||'ask')}
    <InlineError message={error} className="intelligence-warning"/>
    <NetworkActivity bridge={bridge}/></>;
}

const SEARCH_ENGINES=[['web','Web search (recommended)'],['public','Encyclopedias, papers'],['searxng','My own SearXNG server'],['brave','Brave Search (needs a key)'],['none','No search, links only']];
const SEARCH_NOTES={web:'Free and unlimited. This PC asks several search engines at once, plus news and Wikipedia.',public:'Wikipedia, scholarly papers and Wikimedia Commons. It does not cover the whole web.',searxng:'Uses a SearXNG server you run. It must allow JSON results.',brave:'A paid service with its own index of the web.',none:'Only opens links you put in a message.'};
/** The search engine's state in words; the raw codes stay in the logs. */
export function searchStatus(state){
  const p=state?.providerProbe;
  if(p)return p.status==='AVAILABLE'?`Working. ${p.resultsCount??0} results in ${((p.latencyMs||0)/1000).toFixed(1)} seconds at the last check.`:`Not working at the last check${p.error?`: ${p.error}`:'.'}`;
  return state?.providerConfigured?'Ready. Not checked yet.':'Not set up.';
}
// Saves by itself: on leaving the field, on Enter, and when the page closes while the field still has the cursor.
function SavedInput({value,onSave,...rest}){
  const [text,setText]=useState(value);const now=useRef({});now.current={text,value,onSave};
  useEffect(()=>setText(value),[value]);
  const commit=()=>{const c=now.current;let next=c.text;if(rest.type==='number'){next=Math.max(rest.min,Math.min(rest.max,Math.round(Number(next))||rest.min));setText(next)}if(String(next)!==String(c.value))c.onSave(next)};
  useEffect(()=>()=>commit(),[]);
  return <input {...rest} value={text} onChange={e=>setText(e.target.value)} onBlur={commit} onKeyDown={e=>{if(e.key==='Enter'){e.preventDefault();commit()}}}/>;
}
/** Settings > Internet & privacy > Search engine and limits. Every change saves on its own (2026-12-15). */
export function SearchSettings({bridge,busy}){
  const [state,setState]=useState(null),[error,setError]=useState(''),[key,setKey]=useState(''),[checking,setChecking]=useState(false);
  useEffect(()=>{
    let active=true;native(bridge,'getIntelligenceState').then(v=>active&&setState(v)).catch(e=>active&&setError(e.message));
    const event=raw=>{const e=parse(raw);if(e?.type==='intelligenceSettings'&&e.value)setState(e.value)};
    bridge?.event?.connect(event);return()=>{active=false;try{bridge?.event?.disconnect(event)}catch{}};
  },[bridge]);
  const save=async patch=>{setError('');try{setState(await native(bridge,'setIntelligenceSettings',JSON.stringify(patch)))}catch(e){setError(e.message)}};
  const storeKey=async value=>{setError('');try{setState(await native(bridge,'setResearchApiKey',value));setKey('')}catch(e){setError(e.message)}};
  const check=async()=>{setError('');setChecking(true);try{await workspaceCall(bridge,'intelligence',{operation:'providerProbe',query:'Wikipedia'});setState(await native(bridge,'getIntelligenceState'))}catch(e){setError(e.message)}finally{setChecking(false)}};
  if(!state)return <InlineError message={error} className="intelligence-warning"/>;
  const s=state.settings||{},engine=s.research_provider||'none';
  const number=(label,name,min,max,fallback,hint)=><PrefRow label={label} hint={hint}><SavedInput className="pref-input is-number" type="number" aria-label={label} min={min} max={max} value={s[name]??fallback} onSave={v=>save({[name]:v})}/></PrefRow>;
  const path=(label,name,hint)=><PrefRow stacked label={label} hint={hint}><SavedInput type="text" aria-label={label} placeholder="Not set" value={s[name]||''} onSave={v=>save({[name]:v.trim()})}/></PrefRow>;
  return <fieldset className="pref-list search-settings" disabled={busy}>
    {busy&&<p className="settings-feedback" role="status">These can be changed when the current answer is finished.</p>}
    <InlineError message={error} className="intelligence-warning"/>
    <h3 className="pref-group">Search engine</h3>
    <PrefRow label="Search with" hint={SEARCH_NOTES[engine]}><ThemedSelect label="Search with" value={engine} options={SEARCH_ENGINES} onChange={research_provider=>save({research_provider})}/></PrefRow>
    {engine==='searxng'&&path('Server address','research_endpoint','For example https://search.example/search. Addresses inside your own network are blocked.')}
    {engine==='brave'&&<PrefRow stacked label="Brave key" hint={state.secretStored?'A key is stored, encrypted for your Windows account.':'Stored encrypted for your Windows account.'}><div className="pref-field-row"><input type="password" aria-label="Brave key" autoComplete="off" value={key} onChange={e=>setKey(e.target.value)}/><button type="button" className="secondary-button" disabled={!key.trim()} onClick={()=>storeKey(key)}>Store key</button>{state.secretStored&&<button type="button" className="secondary-button" onClick={()=>storeKey('')}>Remove</button>}</div></PrefRow>}
    {engine!=='none'&&<PrefRow label="Connection" hint={checking?'Checking…':searchStatus(state)}><button type="button" className="secondary-button" disabled={checking} onClick={check}>Check now</button></PrefRow>}
    <h3 className="pref-group">How much is read</h3>
    {number('Pages per answer','research_max_pages',1,8,6,'More pages take longer.')}
    {number('Searches per answer','research_max_queries',1,4,3,'Different wordings of the same question.')}
    {number('Search rounds','research_max_rounds',1,4,2,'After reading, it can search again for what is still missing. 1 turns that off.')}
    {number('Time limit','research_timeout',15,150,75,'In seconds. The answer is written from what was found by then.')}
    {number('Try a busy website again','research_retries',0,3,1,'How many times.')}
    {number('Reuse a page for','research_cache_minutes',0,1440,60,'In minutes. Kept in memory only, and at most ten minutes for current news and prices.')}
    <PrefRow label="Source numbers in answers" hint="Shown beside the sentences they support. When off, sources are only listed above the answer."><PrefSwitch label="Source numbers in answers" checked={s.research_citations!==false} onChange={on=>save({research_citations:on})}/></PrefRow>
    <h3 className="pref-group">Search by meaning</h3>
    <p className="settings-section-intro">Optional. Your files are already searchable by their words. With a compatible text model (ONNX, BERT type) they can also be found by meaning.</p>
    {path('Text model file','embedding_model_path')}
    {path('Vocabulary file','embedding_vocab_path')}
  </fieldset>;
}

/** One line that says whether anything left this PC (Settings > Internet & privacy > Network activity). */
export function networkHeadline(summary){
  if(!summary)return 'Loading…';
  if(summary.watching===false)return 'Network activity is not being recorded in this build.';
  const days=summary.days||7;
  if(!summary.connections)return `Nothing has left this PC in the last ${days} days.`;
  const places=summary.hosts===1?'1 place':`${summary.hosts} places`;
  return `${summary.connections} ${summary.connections===1?'trip':'trips'} off this PC in the last ${days} days, to ${places}.`;
}
export function strictOfflineLine(blocked){
  const n=Number(blocked?.count)||0;
  return n?`Strict Offline is on: ${n} ${n===1?'attempt':'attempts'} to reach the internet stopped since the app started.`:'Strict Offline is on: nothing can reach the internet.';
}
const NET_WHEN=t=>{const d=new Date(t*1000);const today=new Date();return d.toDateString()===today.toDateString()?d.toLocaleTimeString([], {hour:'numeric',minute:'2-digit'}):d.toLocaleDateString([], {month:'short',day:'numeric'})+' '+d.toLocaleTimeString([], {hour:'numeric',minute:'2-digit'});};
// Proof, not policy: what Offline Studio and the helpers it started actually reached outside this PC and home network.
export function NetworkActivity({bridge}){
  const [summary,setSummary]=useState(null),[error,setError]=useState(''),[open,setOpen]=useState(false);
  const load=useCallback(()=>{native(bridge,'getNetworkActivity').then(setSummary).catch(e=>setError(e.message));},[bridge]);
  useEffect(()=>{load();},[load]);
  const clear=async()=>{setError('');try{await native(bridge,'clearNetworkActivity');load();}catch(e){setError(e.message)}};
  const entries=summary?.entries||[];
  return <div className="settings-field network-activity">
    <span className="settings-label">Network activity</span>
    {(summary||!error)&&<p className="network-headline" role="status">{networkHeadline(summary)}</p>}
    {summary?.strictOffline&&<p className="network-strict" role="status"><WifiOff size={14} aria-hidden="true"/> {strictOfflineLine(summary.blocked)}</p>}
    <small className="network-note">Recorded on this PC only: the place, the reason and the time, never what was sent. Your home network and this PC are not listed.</small>
    <div className="network-actions">
      {entries.length>0&&<button type="button" className="secondary-button" aria-expanded={open} onClick={()=>setOpen(v=>!v)}>{open?'Hide details':'Show details'}</button>}
      <button type="button" className="secondary-button" onClick={load}><RefreshCw size={14} aria-hidden="true"/> Refresh</button>
      {entries.length>0&&<button type="button" className="secondary-button" onClick={clear}><Trash2 size={14} aria-hidden="true"/> Clear</button>}
    </div>
    {open&&entries.length>0&&<ul className="network-list">{entries.map((e,i)=><li key={i}>
      <strong>{e.host}</strong>
      <span>{e.purpose||(e.process&&e.process!=='Offline Studio'?e.process:'Other')}{e.count>1?` · ${e.count} times`:''}</span>
      <time>{NET_WHEN(e.last)}</time>
    </li>)}</ul>}
    <InlineError message={error}/>
  </div>;
}

export function ModeChip({bridge,busy,onKnowledge}){
  const [state,setState]=useState(null),[open,setOpen]=useState(false),[error,setError]=useState('');
  const presence=usePresence(open);
  useEffect(()=>{
    let active=true;native(bridge,'getIntelligenceState').then(v=>active&&setState(v)).catch(()=>{});
    const event=raw=>{const e=parse(raw);if(e?.type==='intelligenceSettings')setState(e.value)};
    bridge?.event?.connect(event);return()=>{active=false;try{bridge?.event?.disconnect(event)}catch{}};
  },[bridge]);
  useEffect(()=>{if(!open)return;const close=e=>{if(e.key==='Escape')setOpen(false)};window.addEventListener('keydown',close);return()=>window.removeEventListener('keydown',close)},[open]);
  if(!state)return null;
  const current=state.settings?.intelligence_mode||'offline';
  const label=(modes.find(m=>m[0]===current)||modes[0])[1];
  const Icon=current==='offline'?WifiOff:current==='web'?Globe:Sparkles;
  const change=async mode=>{setError('');setOpen(false);try{setState(await native(bridge,'setIntelligenceSettings',JSON.stringify({intelligence_mode:mode})))}catch(e){setError(e.message)}};
  return <div className="composer-chip-group">
    <div className="mode-chip-wrap">
      <button type="button" className="composer-chip mode-chip" aria-haspopup="menu" aria-expanded={open} disabled={busy} title={error||'Where answers get their information'} onClick={()=>setOpen(v=>!v)}><Icon size={14}/><span>{label}</span><ChevronDown size={13}/></button>
      {presence.mounted&&<>{open&&<button type="button" className="menu-dismiss" aria-label="Close mode menu" onClick={()=>setOpen(false)}/>}<div className={"mode-chip-menu"+(presence.closing?" is-closing":"")} role="menu" aria-label="Intelligence mode" {...presence.props}>{modes.map(([id,name,tip])=><button type="button" role="menuitemradio" aria-checked={current===id} aria-label={name} title={tip} key={id} onClick={()=>change(id)}><span className="mode-chip-check">{current===id&&<Check size={14}/>}</span><span><strong>{name}</strong><small>{tip}</small></span></button>)}</div></>}
    </div>
    <button type="button" className="composer-chip" onClick={onKnowledge} title="Knowledge and research settings"><BookOpen size={14}/><span>{state.providerConfigured?'Knowledge':'Set up search'}</span></button>
  </div>;
}


export function IntelligenceBar({bridge,busy,chatId,onKnowledge}){
  const [state,setState]=useState(null),[packet,setPacket]=useState(null),[error,setError]=useState('');
  useEffect(()=>{setPacket(null)},[chatId]);
  useEffect(()=>{
    let active=true;native(bridge,'getIntelligenceState').then(v=>active&&setState(v)).catch(()=>{});
    const event=raw=>{const e=parse(raw);if(e?.type==='intelligenceSettings')setState(e.value);if(['intelligenceProgress','intelligenceResult'].includes(e?.type)&&e.chatId===(chatId||''))setPacket(e.packet||e)};
    bridge?.event?.connect(event);return()=>{active=false;try{bridge?.event?.disconnect(event)}catch{}};
  },[bridge,chatId]);
  if(!state)return null;
  const change=async mode=>{setError('');try{setState(await native(bridge,'setIntelligenceSettings',JSON.stringify({intelligence_mode:mode})))}catch(e){setError(e.message)}};
  return <div className="intelligence-composer"><div className="intelligence-toolbar"><div className="intelligence-modes" role="group" aria-label="Intelligence mode">{modes.map(([id,label,tip])=><button type="button" key={id} title={tip} disabled={busy} aria-pressed={state.settings.intelligence_mode===id} onClick={()=>change(id)}>{label}</button>)}</div><button className="intelligence-setup" title="Knowledge and research settings" onClick={onKnowledge}><Settings2 size={14}/><span>{state.providerConfigured?'Knowledge':'Set up search'}</span></button></div>{error&&<p role="alert">{error}</p>}{busy&&packet&&<ResearchPanel packet={packet} bridge={bridge} live/>}</div>;
}

/** Plain-language index status; technical details stay behind Developer details. */
export function knowledgeStatusText(library={},state={}){
  const files=(library.documents||[]).length,passages=library.chunks||0;
  if(!files)return '';  // the empty state below already says so
  const last=library.embeddingIndex?.lastSuccessfulIndexing;
  const when=last?` · indexed ${relativeTime(last*1000)}`:'';
  const smart=state?.embeddingAvailable&&library.embeddedChunks?' · meaning search on':'';
  return `${files.toLocaleString()} file${files===1?'':'s'} · ${passages.toLocaleString()} passages${smart}${when}`;
}
function relativeTime(ms){const s=Math.max(0,(Date.now()-ms)/1000);if(s<90)return 'just now';const m=s/60;if(m<90)return `${Math.round(m)} min ago`;const h=m/60;if(h<36)return `${Math.round(h)} h ago`;return `${Math.round(h/24)} days ago`;}

// `only` shows one view inside Settings (2026-12-13): 'memory' under Memory. Search setup is SearchSettings.
// The Knowledge page itself keeps Sources, Research and References, so nothing appears in two places.
export function KnowledgeWorkspace({bridge,busy,onPrompt,only=''}){
  const [tab,setTab]=useState(only||'sources'),[state,setState]=useState(null),[library,setLibrary]=useState({documents:[]}),[runs,setRuns]=useState([]),[memories,setMemories]=useState([]),[projects,setProjects]=useState([]),[project,setProject]=useState(''),[query,setQuery]=useState(''),[result,setResult]=useState(null),[job,setJob]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[memory,setMemory]=useState({title:'',content:'',kind:'preference'});
  const action=async(operation,args={})=>{const r=await workspaceCall(bridge,'intelligence',{operation,projectId:project,...args},setJob);return r.value};
  // `alive` goes false when a newer refresh (other project/bridge) or unmount supersedes this one: no stale writes.
  const refresh=async(alive=()=>true)=>{const s=await native(bridge,'getIntelligenceState');if(!alive())return;setState(s);const data=await action('list');if(!alive())return;setLibrary(data);const runsNow=(await action('runs')).runs;if(!alive())return;setRuns(runsNow);const memoriesNow=(await action('memories')).memories;if(!alive())return;setMemories(memoriesNow)};
  useEffect(()=>{let active=true;setError('');refresh(()=>active).catch(e=>active&&setError(e.message)).finally(()=>active&&setJob(''));workspaceCall(bridge,'projectsList').then(r=>active&&setProjects(Array.isArray(r.value) ? r.value : r.value?.projects || [])).catch(()=>{});return()=>{active=false}},[bridge,project]);
  useEffect(()=>{const receive=raw=>{const event=parse(raw);if(event?.type==='intelligenceSettings'&&event.value){setState(event.value)}};bridge?.event?.connect(receive);return()=>{try{bridge?.event?.disconnect(receive)}catch{}}},[bridge]);
  const run=async task=>{setError('');setNotice('');setJob('starting');try{return await task()}catch(e){setError(e.message);return null}finally{setJob('')}};
  const importSources=folder=>run(async()=>{const chosen=await native(bridge,'pickKnowledgeSources',folder);if(chosen.cancelled)return;const r=await action('index',chosen);setNotice(`${r.indexed.length} sources indexed in the existing document library.`);await refresh()});
  const buildSemantic=()=>run(async()=>{const v=await action('embed',{filterProject:!!project});setNotice(`${v.embedded} indexed sources embedded locally with the configured ONNX encoder.`);await refresh()});
  const chooseTab=t=>{setTab(t);if(t==='research')run(async()=>setRuns((await action('runs')).runs));if(t==='memory')run(async()=>setMemories((await action('memories')).memories))};
  const shownResult = result?.project === project && result.query === query.trim() ? result : null;
  function searchKnowledge(event) {
    event.preventDefault();
    const term = query.trim();
    if (!term || busy || job) return;
    setResult(null);
    run(async () => {
      const response = await action('search', {query: term});
      if (!Array.isArray(response?.sources)) throw new Error('Search returned an incomplete response. Try again.');
      setResult({project, query: term, sources: response.sources});
    });
  }
  const disabled=busy||!!job;
  return <section className={only?'knowledge-workspace knowledge-embedded':'workspace-view knowledge-workspace'}>{!only&&<div className="workspace-heading"><h1>Knowledge</h1></div>}
    {!only&&<SlidingTabs className="knowledge-tabs" label="Knowledge views" value={tab} onChange={chooseTab} options={[['sources','Sources'],['research','Research']]}/>}
    <InlineError message={error} className="intelligence-warning"/>{notice&&<p role="status">{notice}</p>}{job&&<p role="status">Working… <button disabled={job==='starting'} onClick={()=>bridge?.cancelWorkspace?.(job)}><StopCircle size={14}/>Stop</button></p>}
    {tab==='sources'&&<><div className="knowledge-actions"><MenuButton primary label="Add" icon={<FilePlus size={16} aria-hidden="true"/>} disabled={disabled} items={[{id:'files',label:'Add files',Icon:FilePlus,run:()=>importSources(false)},{id:'folder',label:'Add folder',Icon:FolderPlus,run:()=>importSources(true)}]}/><MenuButton label="Index" icon={<RefreshCw size={15} aria-hidden="true"/>} disabled={disabled} items={[{id:'refresh',label:'Check for changed files',Icon:RefreshCw,run:()=>run(refresh)},{id:'semantic',label:'Prepare files for search',Icon:Sparkles,disabled:!library.documents?.length||!state?.embeddingAvailable,run:buildSemantic}]}/><ThemedSelect label="Knowledge project" value={project} options={[["","General knowledge"],...projects.map(p=>[p.id,p.name||p.title||p.id])]} onChange={setProject}/></div><p className="knowledge-muted knowledge-status">{knowledgeStatusText(library,state)}</p><p className="knowledge-muted dev-only">{library.chunks||0} chunks · {library.embeddedChunks||0} embedded · {Math.round((library.databaseBytes||0)/1024)} KB database · {state?.semantic}</p><p className="knowledge-muted dev-only">Encoder: {state?.embeddingModel?.modelExists&&state?.embeddingModel?.vocabExists?state.embeddingModel.path:'not configured'} · vectors {library.embeddingIndex?.vectorCount||0} · last indexed {library.embeddingIndex?.lastSuccessfulIndexing?new Date(library.embeddingIndex.lastSuccessfulIndexing*1000).toLocaleString():'never'} · {state?.semantic}</p><form className="knowledge-search" onSubmit={searchKnowledge}><input aria-label="Search local knowledge" placeholder="Search your files…" value={query} onChange={e=>setQuery(e.target.value)}/><button disabled={disabled||!query.trim()}><Search size={16}/>Search</button></form>{shownResult && <p role="status" className="knowledge-results-count">{shownResult.sources.length
      ? `${shownResult.sources.length} ${shownResult.sources.length === 1 ? 'match' : 'matches'} for “${shownResult.query}”`
      : `No matches for “${shownResult.query}”. Try another word or phrase.`}</p>}{shownResult?.sources.map(s=><div className="knowledge-card" key={s.id}><strong>{s.title}</strong><small>{[s.domain||s.sourceType,s.page?`page ${s.page}`:''].filter(Boolean).join(' · ')}<span className="dev-only"> · {s.id}</span></small><p>{s.excerpt}</p></div>)}{!shownResult && !library.documents.length&&<div className="knowledge-empty"><BookOpen size={28}/><h2>Your files, searchable on this computer</h2><p>Add documents or a selected folder. Originals stay in place. If a file changes or moves, prepare it again to use it in answers.</p><div className="knowledge-empty-actions"><button className="knowledge-empty-primary" disabled={disabled} onClick={()=>importSources(false)}><FilePlus size={15} aria-hidden="true"/>Add files</button><button disabled={disabled} onClick={()=>importSources(true)}><FolderPlus size={15} aria-hidden="true"/>Add folder</button></div></div>}{library.documents.map(d=><article className="knowledge-card" key={d.id}><strong>{d.title}</strong><small>{d.state}{d.expired?' · expired':''} · {Math.round(d.bytes/1024)} KB · {d.path}</small><div className="knowledge-actions"><button disabled={disabled} onClick={()=>run(async()=>{await action('reindex',{documentId:d.id});await refresh()})}><RefreshCw size={14}/>Reindex</button><button disabled={disabled} onClick={()=>run(async()=>{await action('remove',{documentId:d.id});await refresh()})}><Trash2 size={14}/>Remove from search</button></div></article>)}</>}
    {tab==='research'&&(()=>{const failedRun=r=>['FAILED','CANCELLED'].includes(r.state||r.packet?.state);const good=runs.filter(r=>!failedRun(r)),failed=runs.filter(failedRun);const card=r=>{const sources=r.packet?.sources?.length||0,isFailed=failedRun(r);return <article className={'knowledge-card research-run'+(isFailed?' is-failed':'')} key={r.id}><div className="research-run-head"><strong>{r.query}</strong><span className={'research-run-state'+(isFailed?' is-failed':'')}>{(r.state||r.packet?.state||'RECORDED').replaceAll('_',' ').toLowerCase()}</span></div><ResearchPanel packet={r.packet} bridge={bridge}/>{!isFailed&&<div className="knowledge-actions"><button disabled={disabled||!sources} title={sources?'':'No fetched evidence to retain'} onClick={()=>run(async()=>{const v=await action('retain',{runId:r.id});setNotice(`${v.savedDocuments.length} fetched excerpts retained.`);await refresh()})}><Save size={14}/>{r.saved?'Keep again':'Keep for offline use'}</button><button disabled={disabled||r.state!=='COMPLETED'} onClick={()=>run(async()=>{await action('saveProcedure',{runId:r.id});setNotice('Observed research procedure saved with its trace. Future actions still require fresh permission.')})}>Save these steps</button></div>}</article>};return <div className="knowledge-section"><p className="knowledge-lead">Your research is saved on this computer. Keep the parts you want to read again offline. Nothing here changes the model.</p>{!runs.length&&<div className="knowledge-empty"><Globe size={28}/><h2>No research yet</h2><p>Turn on web search beside the message box, then ask a question.</p></div>}{good.map(card)}{failed.length>0&&<details className="knowledge-failed-group"><summary>{failed.length} unsuccessful attempt{failed.length===1?'':'s'}</summary>{failed.map(card)}</details>}</div>})()}
    {tab==='memory'&&<><p className="settings-section-intro">Preferences, project facts and research steps used as background. They never let the assistant act on its own.</p><form className="knowledge-form memory-fact-form" onSubmit={e=>{e.preventDefault();run(async()=>{await action('saveMemory',memory);setMemory({title:'',content:'',kind:'preference'});await refresh()})}}><ThemedSelect label="Memory category" value={memory.kind} options={[['preference','Preference'],['project','Project fact'],['research','Research step']]} onChange={kind=>setMemory(m=>({...m,kind}))}/><input aria-label="Memory title" placeholder="Title" value={memory.title} maxLength={200} onChange={e=>setMemory(m=>({...m,title:e.target.value}))}/><textarea aria-label="Memory content" placeholder="What should Offline Studio remember?" value={memory.content} maxLength={8000} onChange={e=>setMemory(m=>({...m,content:e.target.value}))}/><button className="primary-button" disabled={disabled||!memory.content.trim()}>Save fact</button></form>{memories.map(m=><article className="knowledge-card" key={m.id}><strong>{m.title||m.kind}</strong><small>{({preference:'Preference',project:'Project fact',research:'Research step'})[m.kind]||m.kind} · version {m.version}</small><p>{m.content}</p><div className="knowledge-actions"><button disabled={disabled} onClick={()=>setMemory(m)}>Edit record</button><button disabled={disabled} onClick={()=>run(async()=>{await action('saveMemory',{...m,enabled:m.enabled===false});await refresh()})}>{m.enabled===false?'Enable':'Disable'}</button>{m.kind==='procedure'&&<button disabled={disabled||m.enabled===false} onClick={()=>run(async()=>{const v=await action('reuseProcedure',{id:m.id});onPrompt?.(v.prompt);setNotice('Procedure retrieved. Review the request in chat before sending; fresh permissions still apply.')})}>Reuse with fresh permissions</button>}</div><button disabled={disabled} onClick={()=>run(async()=>{await action('deleteMemory',{id:m.id});await refresh()})}><Trash2 size={14}/>Delete</button></article>)}</>}
  </section>;
}
