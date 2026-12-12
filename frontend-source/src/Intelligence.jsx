import React,{useCallback,useEffect,useRef,useState} from 'react';
import {BookOpen,Globe,Search,Settings2,FolderPlus,FilePlus,StopCircle,ExternalLink,RefreshCw,Trash2,Save,ChevronDown,Check,WifiOff,Sparkles} from 'lucide-react';
import {desktopCall} from './dataAccess.js';
import {usePresence} from './presence.js';
import {workspaceCall,InlineError} from './workspace.jsx';
import {ThemedSelect,SlidingTabs,MenuButton} from './controls.jsx';
import './intelligence.css';
import {ReferenceControls} from './ReferenceControls.jsx';

const parse=value=>{try{return typeof value==='string'?JSON.parse(value):value}catch{return null}};
async function native(bridge,method,...args){const value=parse(await desktopCall(bridge,method,...args));if(!value?.ok)throw new Error(value?.error||'This build does not expose Intelligence services.');return value.value??value;}
const modes=[['offline','Offline','Saved knowledge only; research makes no external requests.'],['web','Web','Research public sources with permission, then answer locally.'],['hybrid','Smart Hybrid','Research current questions; use local knowledge for other requests.']];

/** Research ran when something was actually searched, fetched or retrieved. */
export function researchRan(packet){
  if(!packet)return false;
  const counts=packet.counts||{};
  return Boolean((packet.sources||[]).length||counts.queries||counts.fetched||counts.discovered);
}

const plural=(n,word,many=word+'s')=>`${n} ${n===1?word:many}`;
export function researchSummary(packet){
  const counts=packet?.counts||{},sources=(packet?.sources||[]).length;
  const read=counts.analyzed??(counts.fetched||sources);
  if(['SEARCHING','FETCHING','LOCAL_RETRIEVAL','ANALYZING','PREPARING'].includes(packet?.stage||packet?.state))return read?`Researching · ${plural(read,'page')} read`:'Researching…';
  if(packet?.mode==='offline'||!(counts.queries||counts.fetched))return `Used ${plural(sources,'saved source')}`+(counts.cited?` · ${counts.cited} cited`:'');
  const lead=counts.queries?'Searched the web · ':'';
  if(!read)return `${lead||'Opened the link · '}no page could be read`+(counts.cited?` · ${plural(counts.cited,'search summary','search summaries')} used`:'');
  return `${lead}${lead?'read':'Read'} ${plural(read,'page')}`+(counts.cited?` · ${counts.cited} used in the answer`:'');
}

const KIND={official:'Official source',published:'Research paper',reference:'Reference or news',user:'Written by users'};
const day=value=>{const time=typeof value==='number'?value*1000:Date.parse(String(value||''));return Number.isFinite(time)&&time>0?new Date(time).toLocaleDateString(undefined,{day:'numeric',month:'short',year:'numeric'}):''};
const minute=value=>value?new Date(value*1000).toLocaleString(undefined,{day:'numeric',month:'short',hour:'numeric',minute:'2-digit'}):'';
/** How much of a source the answer could use, said exactly: a search summary is never called a page that was read. */
export function sourceExtent(source){
  const status=source.fetchStatus||'';
  if(status==='SEARCH_RESULT_SNIPPET')return 'Search summary only, page not read';
  if(status==='FETCHED_API_METADATA')return 'Description only';
  if(status.startsWith('CACHED'))return 'From earlier in this chat';
  if(status==='FETCHED')return source.coverage?.extent==='partial'?'Page read, the fitting passages used':'Page read in full';
  return 'Your saved files';
}
/** Why a page could not be used, without the internal wording. */
export function failureReason(error){
  const text=String(error||''),site=(text.match(/^https?:\/\/(?:www\.)?([^/\s:]+)/)||[])[1]||'',low=text.toLowerCase();
  const why=/robots|denies|http 40[13]|http 451|http 999/.test(low)?'does not allow automated reading':/http 404|http 410/.test(low)?'page no longer exists':/http 429/.test(low)?'too many requests just now':/http 5\d\d|busy/.test(low)?'site not working just now':/loading|timed out|time budget|timeout/.test(low)?'did not answer in time':/insufficient readable|browser rendering|supported text/.test(low)?'no readable text':/resolve|getaddrinfo|reset|connection|ssl|certificate/.test(low)?'could not be reached':'could not be read';
  return site?{site,why}:{site:'',why:text.slice(0,160)};
}

// A follow-up request for the comparison-table values no source gave (app-built table, 2026-11-15).
export function missingValuesPrompt(packet){
  const table=packet?.factTable,missing=table?.missing||[];
  // A prose answer has no table, so "table values not found" would refer to nothing (real app 15m).
  if(table?.placed===false||!missing.length||!(table.items||[]).length)return '';
  const attributes=[...new Set(missing.map(row=>String(row.attribute||'').toLowerCase()).filter(Boolean))];
  if(!attributes.length)return '';
  const items=table.items.filter(item=>missing.some(row=>row.item===item));
  const list=attributes.length>1?attributes.slice(0,-1).join(', ')+' and '+attributes[attributes.length-1]:attributes[0];
  return items.length>1?`Search the web and compare ${items.slice(0,-1).join(', ')} and ${items[items.length-1]}: ${list}.`:`Search the web for the ${list} of ${items[0]}.`;
}

export function ResearchPanel({packet,bridge,live=false,onPrefill=null}){
  const [error,setError]=useState('');
  if(packet?.state==='UNAVAILABLE')return <div className="research-unavailable" role="note"><WifiOff size={13}/><span>No web page was read for this answer: {packet.reason||'web search was not available'}.</span></div>;
  if(!researchRan(packet))return null;
  const counts=packet.counts||{},sources=packet.sources||[],check=packet.citationValidation||{},record=packet.research||{};
  const retry=!live&&onPrefill?missingValuesPrompt(packet):'';
  const gaps=packet.factTable?.missing?.length||0;
  const number=id=>sources.findIndex(source=>source.id===id)+1;
  const cited=new Set(check.citedSourceIds||[]);
  const used=sources.filter(source=>cited.has(source.id)),other=sources.filter(source=>!cited.has(source.id));
  const rounds=(record.rounds||[]).filter(round=>round.queries?.length);
  const row=source=><div className="research-source" key={source.id}><button title="Open this source" onClick={async()=>{try{await native(bridge,'openIntelligenceSource',packet.id,source.id)}catch(e){setError(e.message)}}}><span className="research-source-index" aria-hidden="true">{number(source.id)}</span><ExternalLink size={13}/>{source.title}</button>
    <small>{[source.domain||(source.url||'').replace(/^https?:\/\/(?:www\.)?([^/]+).*$/,'$1')||source.sourceType,KIND[source.kind],sourceExtent(source),source.page&&`page ${source.page}`,day(source.published)&&`dated ${day(source.published)}`,source.stale&&'marked by its site as out of date',source.retrievedAt&&`${source.fromCache?'read earlier, ':'read '}${minute(source.retrievedAt)}`].filter(Boolean).join(' · ')}<span className="dev-only"> · {source.id}</span></small>
    <p>{source.excerpt?.slice(0,360)}{source.excerpt?.length>360?'…':''}</p></div>;
  const failed=(packet.errors||[]).map(failureReason),unsupported=check.unsupported||[],partly=(check.marks||[]).filter(mark=>mark.support==='partly').length;
  const drawn=(check.diagrams||[]).flatMap(diagram=>diagram.unmatched||[]),orders=(packet.removedInstructions||[]).length;
  const open=[...new Set([...(record.parts||[]).filter(part=>part.status==='not found').map(part=>part.question),...(record.unanswered||[])])];
  const conflicts=(packet.potentialConflicts||[]).map(item=>`${item.unit}: `+(item.values||[]).map(value=>typeof value==='object'?`${value.value} ${(value.sourceIds||[]).map(number).filter(Boolean).map(n=>`[${n}]`).join('')}${value.asOf?` (${value.asOf})`:value.published?` (${day(value.published)})`:''}`:value).join(' · '));
  const notes=[
    open.length>0&&['Not found in the pages read',open.join('; ')],
    conflicts.length>0&&['Pages that differ',conflicts.join('; ')],
    unsupported.length>0&&[`${plural(unsupported.length,'statement')} without a matching page`,unsupported.map(text=>`“${text.slice(0,140)}”`).join(' ')],
    partly>0&&['Dashed numbers','The page covers the statement only in part. Check it before relying on it.'],
    drawn.length>0&&['Drawn, but not found in the pages',drawn.join('; ')],
    orders>0&&['Left out',`Text addressed to AI assistants on ${plural(orders,'page')}. It did not reach the model.`],
    failed.length>0&&[`${plural(failed.length,'page or search','pages or searches')} failed`,failed.map(item=>item.site?`${item.site}: ${item.why}`:item.why).join('; ')],
  ].filter(Boolean);
  const numbers=[counts.discovered>0&&`${plural(counts.discovered,'result')} found`,counts.opened>0&&`${plural(counts.opened,'page')} opened`,counts.analyzed!=null&&`${counts.analyzed} read`,packet.duplicates>0&&`${plural(packet.duplicates,'copy','copies')} skipped`,counts.queries>0&&`${plural(counts.queries,'request')} to search services`,record.seconds>0&&`${Math.round(record.seconds)} s`].filter(Boolean);
  return <>{retry&&<div className="research-gaps"><span>{gaps} table value{gaps===1?' was':'s were'} not found in the pages read.</span><button type="button" onClick={()=>onPrefill(retry)}>Search again for {gaps===1?'it':'them'}</button></div>}<details className="research-panel research-line" open={live||undefined}>
    <summary><Globe size={13}/><span>{researchSummary(packet)}</span></summary>
    {packet.detail&&<p role="status">{packet.detail}</p>}
    {packet.mode==='offline'&&<p>From your saved files and research. Nothing was looked up on the web.</p>}
    {rounds.length>0&&<div className="research-rounds">{rounds.map((round,index)=><div key={index}><strong>{index===0?'Searched for':'Then searched for what was missing'}</strong><ul>{round.queries.map(query=><li key={query}>{query}</li>)}</ul></div>)}</div>}
    {numbers.length>0&&<div className="research-counts">{numbers.join(' · ')}</div>}
    {used.length>0&&<><strong className="research-heading">Used in the answer</strong>{used.map(row)}</>}
    {other.length>0&&(used.length?<details className="research-other"><summary>{plural(other.length,'more source')} found, not used in the answer</summary>{other.map(row)}</details>:other.map(row))}
    {notes.length>0&&<dl className="research-notes">{notes.map(([title,text])=><div key={title}><dt>{title}</dt><dd>{text}</dd></div>)}</dl>}
    {packet.providerBreadth&&<p className="dev-only">{packet.providerBreadth}{record.stopped?` Stopped: ${record.stopped}.`:''}</p>}
    <InlineError message={error}/>
  </details></>;
}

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

/** One line that says whether anything left this PC (Settings > Internet & privacy > Network activity). */
export function networkHeadline(summary){
  if(!summary)return 'Loading…';
  if(summary.watching===false)return 'Network activity is not being recorded in this build.';
  const days=summary.days||7;
  if(!summary.connections)return `Nothing has left this PC in the last ${days} days.`;
  const places=summary.hosts===1?'1 place':`${summary.hosts} places`;
  return `${summary.connections} ${summary.connections===1?'trip':'trips'} off this PC in the last ${days} days, to ${places}.`;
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
    <p className="network-headline" role="status">{networkHeadline(summary)}</p>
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

/** Image detail levels (owner request 2026-11-09). A size typed in the prompt (4k, 1080p) still wins. */
export const DETAIL_LEVELS=[
  ['standard','Standard','Normal size, fastest'],
  ['detailed','Detailed','1080p (1920 × 1080) · about 1 minute'],
  ['high','Highly detailed','4K (3840 × 2160) · about 1 minute'],
  ['extreme','Extremely detailed','4K plus a fine-detail pass · about 4–5 minutes'],
];

/** Shared Detail state for the composer chip and Image Studio; saved in the app settings. */
export function useImageDetail(bridge){
  const [state,setState]=useState({level:'standard',fast:true,ready:false}),[error,setError]=useState('');
  useEffect(()=>{let active=true;native(bridge,'getImageDetail').then(v=>active&&setState({...v,ready:true})).catch(()=>{});return()=>{active=false}},[bridge]);
  const change=useCallback(async level=>{setError('');setState(s=>({...s,level}));try{const v=await native(bridge,'setImageDetail',level);setState({...v,ready:true})}catch(e){setError(e.message)}},[bridge]);
  return {level:state.level,fast:state.fast,ready:state.ready,error,change};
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

// `only` shows one view inside Settings (2026-12-13): 'memory' under Memory, 'setup' under Internet & privacy.
// The Knowledge page itself keeps Sources, Research and References, so nothing appears in two places.
export function KnowledgeWorkspace({bridge,busy,onAttach,onPrompt,referencesOnly=false,only=''}){
  const [tab,setTab]=useState(only||(referencesOnly?'references':'sources')),[state,setState]=useState(null),[cfg,setCfg]=useState({}),[library,setLibrary]=useState({documents:[]}),[runs,setRuns]=useState([]),[memories,setMemories]=useState([]),[projects,setProjects]=useState([]),[project,setProject]=useState(''),[query,setQuery]=useState(''),[result,setResult]=useState(null),[job,setJob]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[key,setKey]=useState(''),[memory,setMemory]=useState({title:'',content:'',kind:'preference'}),[refs,setRefs]=useState([]),[savedRefs,setSavedRefs]=useState([]),[probe,setProbe]=useState(null),[selectedRun,setSelectedRun]=useState(''),[downloaded,setDownloaded]=useState({});
  const action=async(operation,args={})=>{const r=await workspaceCall(bridge,'intelligence',{operation,projectId:project,...args},setJob);return r.value};
  // Settings arriving from the host replace the form only while it holds no unsaved edits (force after Save).
  const synced=useRef('');
  const adoptSettings=(s,force=false)=>{const next=JSON.stringify(s);setCfg(c=>force||!Object.keys(c).length||JSON.stringify(c)===synced.current?s:c);synced.current=next};
  // `alive` goes false when a newer refresh (other project/bridge) or unmount supersedes this one: no stale writes.
  const refresh=async(alive=()=>true)=>{const s=await native(bridge,'getIntelligenceState');if(!alive())return;setState(s);adoptSettings(s.settings);const data=await action('list');if(!alive())return;setLibrary(data);const runsNow=(await action('runs')).runs;if(!alive())return;setRuns(runsNow);const memoriesNow=(await action('memories')).memories;if(!alive())return;setMemories(memoriesNow);const refsNow=(await action('savedReferences')).references||[];if(alive())setSavedRefs(refsNow)};
  useEffect(()=>{let active=true;setError('');refresh(()=>active).catch(e=>active&&setError(e.message)).finally(()=>active&&setJob(''));workspaceCall(bridge,'projectsList').then(r=>active&&setProjects(Array.isArray(r.value) ? r.value : r.value?.projects || [])).catch(()=>{});return()=>{active=false}},[bridge,project]);
  useEffect(()=>{const receive=raw=>{const event=parse(raw);if(event?.type==='intelligenceSettings'&&event.value){setState(event.value);adoptSettings(event.value.settings)}};bridge?.event?.connect(receive);return()=>{try{bridge?.event?.disconnect(receive)}catch{}}},[bridge]);
  const run=async task=>{setError('');setNotice('');setJob('starting');try{return await task()}catch(e){setError(e.message);return null}finally{setJob('')}};
  const importSources=folder=>run(async()=>{const chosen=await native(bridge,'pickKnowledgeSources',folder);if(chosen.cancelled)return;const r=await action('index',chosen);setNotice(`${r.indexed.length} sources indexed in the existing document library.`);await refresh()});
  const saveSettings=()=>run(async()=>{const {intelligence_mode:_m,research_permission:_p,...rest}=cfg;const s=await native(bridge,'setIntelligenceSettings',JSON.stringify(only?rest:cfg));setState(s);adoptSettings(s.settings,true);setNotice(s.providerConfigured?'Settings saved. Provider is configured; connectivity has not been probed.':'Settings saved. No search provider configured; direct public URL research remains available in Web or Hybrid mode.')});
  const testProvider=()=>run(async()=>{await native(bridge,'setIntelligenceSettings',JSON.stringify(cfg));const v=await action('providerProbe',{query:'Royal Enfield Hunter 350'});setProbe(v);setState(await native(bridge,'getIntelligenceState'));setNotice(v.status==='AVAILABLE'?`Provider responded: ${v.resultsCount??0} results in ${Math.round(v.latencyMs||0)} ms.`:`Provider responded: ${v.status||'UNKNOWN'}${v.error?' · '+v.error:''}`)});
  const buildSemantic=()=>run(async()=>{const v=await action('embed',{filterProject:!!project});setNotice(`${v.embedded} indexed sources embedded locally with the configured ONNX encoder.`);await refresh()});
  const removeSavedReference=id=>run(async()=>{await action('removeReference',{referenceId:id});setSavedRefs((await action('savedReferences')).references||[]);setNotice('Saved reference record removed; cached image bytes and the original source remain.')});
  const selectRun=id=>run(async()=>{setSelectedRun(id);setDownloaded({});setRefs((await action('references',{runId:id})).references)});
  const chooseTab=t=>{setTab(t);if(['research','references'].includes(t))run(async()=>setRuns((await action('runs')).runs));if(t==='memory')run(async()=>setMemories((await action('memories')).memories))};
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
  const fileUrl=path=>'file:///'+String(path||'').replaceAll('\\','/').split('/').map((v,n)=>n?encodeURIComponent(v):v).join('/');
  const referenceState=state?.referenceConditioning||{};
  return <section className={only?'knowledge-workspace knowledge-embedded':'workspace-view knowledge-workspace '+(referencesOnly?'knowledge-studio':'')}>{!only&&<div className="workspace-heading"><h1>{referencesOnly?'Web references':'Knowledge'}</h1>{referencesOnly&&<p>Find permitted reference photos for a real subject, save them locally and use one as an edit image.</p>}</div>}
    {!referencesOnly&&!only&&<SlidingTabs className="knowledge-tabs" label="Knowledge views" value={tab} onChange={chooseTab} options={['sources','research','references'].map(t=>[t,t[0].toUpperCase()+t.slice(1)])}/>}
    <InlineError message={error} className="intelligence-warning"/>{notice&&<p role="status">{notice}</p>}{job&&<p role="status">Working… <button disabled={job==='starting'} onClick={()=>bridge?.cancelWorkspace?.(job)}><StopCircle size={14}/>Stop</button></p>}
    {tab==='sources'&&<><div className="knowledge-actions"><MenuButton primary label="Add" icon={<FilePlus size={16} aria-hidden="true"/>} disabled={disabled} items={[{id:'files',label:'Add files',Icon:FilePlus,run:()=>importSources(false)},{id:'folder',label:'Add folder',Icon:FolderPlus,run:()=>importSources(true)}]}/><MenuButton label="Index" icon={<RefreshCw size={15} aria-hidden="true"/>} disabled={disabled} items={[{id:'refresh',label:'Check for changed files',Icon:RefreshCw,run:()=>run(refresh)},{id:'semantic',label:'Prepare files for search',Icon:Sparkles,disabled:!library.documents?.length||!state?.embeddingAvailable,run:buildSemantic}]}/><ThemedSelect label="Knowledge project" value={project} options={[["","General knowledge"],...projects.map(p=>[p.id,p.name||p.title||p.id])]} onChange={setProject}/></div><p className="knowledge-muted knowledge-status">{knowledgeStatusText(library,state)}</p><p className="knowledge-muted dev-only">{library.chunks||0} chunks · {library.embeddedChunks||0} embedded · {Math.round((library.databaseBytes||0)/1024)} KB database · {state?.semantic}</p><p className="knowledge-muted dev-only">Encoder: {state?.embeddingModel?.modelExists&&state?.embeddingModel?.vocabExists?state.embeddingModel.path:'not configured'} · vectors {library.embeddingIndex?.vectorCount||0} · last indexed {library.embeddingIndex?.lastSuccessfulIndexing?new Date(library.embeddingIndex.lastSuccessfulIndexing*1000).toLocaleString():'never'} · {state?.semantic}</p><form className="knowledge-search" onSubmit={searchKnowledge}><input aria-label="Search local knowledge" placeholder="Search your files…" value={query} onChange={e=>setQuery(e.target.value)}/><button disabled={disabled||!query.trim()}><Search size={16}/>Search</button></form>{shownResult && <p role="status" className="knowledge-results-count">{shownResult.sources.length
      ? `${shownResult.sources.length} ${shownResult.sources.length === 1 ? 'match' : 'matches'} for “${shownResult.query}”`
      : `No matches for “${shownResult.query}”. Try another word or phrase.`}</p>}{shownResult?.sources.map(s=><div className="knowledge-card" key={s.id}><strong>{s.title}</strong><small>{[s.domain||s.sourceType,s.page?`page ${s.page}`:''].filter(Boolean).join(' · ')}<span className="dev-only"> · {s.id}</span></small><p>{s.excerpt}</p></div>)}{!shownResult && !library.documents.length&&<div className="knowledge-empty"><BookOpen size={28}/><h2>Your files, searchable on this computer</h2><p>Add documents or a selected folder. Originals stay in place. If a file changes or moves, prepare it again to use it in answers.</p><div className="knowledge-empty-actions"><button className="knowledge-empty-primary" disabled={disabled} onClick={()=>importSources(false)}><FilePlus size={15} aria-hidden="true"/>Add files</button><button disabled={disabled} onClick={()=>importSources(true)}><FolderPlus size={15} aria-hidden="true"/>Add folder</button></div></div>}{library.documents.map(d=><article className="knowledge-card" key={d.id}><strong>{d.title}</strong><small>{d.state}{d.expired?' · expired':''} · {Math.round(d.bytes/1024)} KB · {d.path}</small><div className="knowledge-actions"><button disabled={disabled} onClick={()=>run(async()=>{await action('reindex',{documentId:d.id});await refresh()})}><RefreshCw size={14}/>Reindex</button><button disabled={disabled} onClick={()=>run(async()=>{await action('remove',{documentId:d.id});await refresh()})}><Trash2 size={14}/>Remove from search</button></div></article>)}</>}
    {tab==='research'&&(()=>{const failedRun=r=>['FAILED','CANCELLED'].includes(r.state||r.packet?.state);const good=runs.filter(r=>!failedRun(r)),failed=runs.filter(failedRun);const card=r=>{const sources=r.packet?.sources?.length||0,isFailed=failedRun(r);return <article className={'knowledge-card research-run'+(isFailed?' is-failed':'')} key={r.id}><div className="research-run-head"><strong>{r.query}</strong><span className={'research-run-state'+(isFailed?' is-failed':'')}>{(r.state||r.packet?.state||'RECORDED').replaceAll('_',' ').toLowerCase()}</span></div><ResearchPanel packet={r.packet} bridge={bridge}/>{!isFailed&&<div className="knowledge-actions"><button disabled={disabled||!sources} title={sources?'':'No fetched evidence to retain'} onClick={()=>run(async()=>{const v=await action('retain',{runId:r.id});setNotice(`${v.savedDocuments.length} fetched excerpts retained.`);await refresh()})}><Save size={14}/>{r.saved?'Keep again':'Keep for offline use'}</button><button disabled={disabled||r.state!=='COMPLETED'} onClick={()=>run(async()=>{await action('saveProcedure',{runId:r.id});setNotice('Observed research procedure saved with its trace. Future actions still require fresh permission.')})}>Save these steps</button><button disabled={!sources} onClick={()=>{setTab('references');selectRun(r.id)}}>Find pictures on this page</button></div>}</article>};return <div className="knowledge-section"><p className="knowledge-lead">Your research is saved on this computer. Keep the parts you want to read again offline. Nothing here changes the model.</p>{!runs.length&&<div className="knowledge-empty"><Globe size={28}/><h2>No research yet</h2><p>Turn on web search beside the message box, then ask a question.</p></div>}{good.map(card)}{failed.length>0&&<details className="knowledge-failed-group"><summary>{failed.length} unsuccessful attempt{failed.length===1?'':'s'}</summary>{failed.map(card)}</details>}</div>})()}
    {tab==='memory'&&<><p>Preferences, project facts and saved steps the assistant can use as background. They never let it take actions on its own.</p><form className="knowledge-form" onSubmit={e=>{e.preventDefault();run(async()=>{await action('saveMemory',memory);setMemory({title:'',content:'',kind:'preference'});await refresh()})}}><ThemedSelect label="Memory category" value={memory.kind} options={[['preference','Preference'],['project','Project fact'],['research','Research step']]} onChange={kind=>setMemory(m=>({...m,kind}))}/><input aria-label="Memory title" placeholder="Title" value={memory.title} maxLength={200} onChange={e=>setMemory(m=>({...m,title:e.target.value}))}/><textarea aria-label="Memory content" placeholder="What should this workspace remember?" value={memory.content} maxLength={8000} onChange={e=>setMemory(m=>({...m,content:e.target.value}))}/><button disabled={disabled||!memory.content.trim()}>Save memory</button></form>{memories.map(m=><article className="knowledge-card" key={m.id}><strong>{m.title||m.kind}</strong><small>{({preference:'Preference',project:'Project fact',research:'Research step'})[m.kind]||m.kind} · version {m.version}</small><p>{m.content}</p><div className="knowledge-actions"><button disabled={disabled} onClick={()=>setMemory(m)}>Edit record</button><button disabled={disabled} onClick={()=>run(async()=>{await action('saveMemory',{...m,enabled:m.enabled===false});await refresh()})}>{m.enabled===false?'Enable':'Disable'}</button>{m.kind==='procedure'&&<button disabled={disabled||m.enabled===false} onClick={()=>run(async()=>{const v=await action('reuseProcedure',{id:m.id});onPrompt?.(v.prompt);setNotice('Procedure retrieved. Review the request in chat before sending; fresh permissions still apply.')})}>Reuse with fresh permissions</button>}</div><button disabled={disabled} onClick={()=>run(async()=>{await action('deleteMemory',{id:m.id});await refresh()})}><Trash2 size={14}/>Delete</button></article>)}</>}
    {tab==='references'&&<><p>Pick a page you researched, then download a picture to use as a reference. Nothing loads from the web until you ask. Check that you may use the picture.</p><p className="knowledge-muted dev-only">Native reference input: {referenceState.referenceEditing||'not probed'} · {referenceState.inferenceVerified?'native inference verified':'generation acceptance still required'} · {referenceState.conditioningMethod||''}</p><h2>Saved references</h2>{!savedRefs.length&&<p>No saved references yet. Download a picture to keep a copy on this computer.</p>}{savedRefs.map(r=><article className="knowledge-card" key={r.id}><strong>{r.metadata?.title||r.sourceUrl||r.id}</strong><small>{r.state} · {r.width} × {r.height} · {r.license} · {r.artist||'artist unknown'}</small>{r.state==='saved'&&<img className="knowledge-reference-image" alt={r.metadata?.title||'Saved reference'} src={fileUrl(r.path)}/>}<div className="knowledge-actions"><button disabled={busy||r.state!=='saved'} onClick={()=>onAttach?.(r.path,'Edit this saved reference image. Preserve its key composition and describe your requested changes here.')}>Use as edit attachment</button><ReferenceControls bridge={bridge} busy={busy} reference={r} project={project}/><button disabled={disabled} onClick={()=>removeSavedReference(r.id)}><Trash2 size={14}/>Remove</button></div></article>)}<h2>Find vehicle or product references</h2><form className="knowledge-search" onSubmit={e=>{e.preventDefault();run(async()=>{const v=await action('discoverImages',{query});setSelectedRun(v.id);setRefs((await action('references',{runId:v.id})).references);setRuns((await action('runs')).runs)})}}><input aria-label="Visual discovery query" value={query} placeholder="Electric bicycle" onChange={e=>setQuery(e.target.value)}/><button disabled={disabled||!query.trim()}>Search free-to-use pictures</button></form><p>Searches openly licensed pictures. Check the details and licence before you use one.</p><h2>Pictures from your research</h2><ThemedSelect label="Research for references" value={selectedRun} options={[["","Choose a research record"],...runs.map(r=>[r.id,r.query.slice(0,90)])]} onChange={selectRun}/>{selectedRun&&!refs.length&&<p>No usable pictures found here. Try another record.</p>}{refs.map((r,i)=><article className="knowledge-card" key={r.url+i}><strong>{r.alt||r.sourceTitle}</strong><small>{r.url}</small><p>{r.license}</p>{downloaded[i]?<><img className="knowledge-reference-image" alt={r.alt||'Selected web reference'} src={'file:///'+downloaded[i].path.replaceAll('\\','/').split('/').map((v,n)=>n?encodeURIComponent(v):v).join('/')}/><button disabled={busy} onClick={()=>onAttach?.(downloaded[i].path,`Edit this selected reference image. Preserve its key composition. Describe your requested changes here.`)}>Use as edit attachment</button><p>Saved on this computer. {referenceState.referenceEditing==='AVAILABLE_REQUIRES_NATIVE_ACCEPTANCE'?'Attach it to an edit request to use it as a reference.':'This image engine cannot use reference pictures directly. Describe the subject instead.'}</p></>:<button disabled={disabled} onClick={()=>run(async()=>{const v=await action('downloadReference',{runId:selectedRun,index:i});setDownloaded(old=>({...old,[i]:v}));setSavedRefs((await action('savedReferences')).references||[])})}>Download selected reference</button>}<button onClick={()=>onPrompt?.(`Create an image inspired by this researched visual description: ${r.alt||r.sourceTitle}. This is text guidance only.`)}>Use text guidance</button></article>)}</>}
    {tab==='setup'&&<>{!only&&<h2>Search provider</h2>}<p className="knowledge-setup-lead">Web search is free and unlimited. It runs through this PC’s own search engine, adds current news and Wikipedia, and reads a page only where its robots rules allow.</p><details className="knowledge-setup-more"><summary>How the providers differ</summary><p>The built-in engine (SearXNG) asks several engines such as Bing, Yahoo and Mojeek at once. If it is not installed, search falls back to DuckDuckGo, which can ask for a human check. Brave Search is an optional paid alternative with its own web index. Direct public URLs work in Web and Smart Hybrid mode with any provider.</p></details><div className="knowledge-form">{!only&&<div className="knowledge-field"><span className="knowledge-field-label">Intelligence mode</span><ThemedSelect label="Intelligence mode" value={cfg.intelligence_mode||'offline'} options={modes.map(([id,label])=>[id,label])} onChange={intelligence_mode=>setCfg(c=>({...c,intelligence_mode}))}/></div>}<div className="knowledge-field"><span className="knowledge-field-label">Discovery provider</span><ThemedSelect label="Search provider" value={cfg.research_provider||'none'} options={[["web","Web search - free and unlimited: several engines at once, news and Wikipedia (recommended)"],["none","None - direct URLs only"],["public","Public discovery - encyclopedia, scholarly and Commons (not internet-wide)"],["searxng","SearXNG - your JSON endpoint"],["brave","Brave Search - API key required"]]} onChange={research_provider=>setCfg(c=>({...c,research_provider}))}/></div>{cfg.research_provider==='searxng'&&<label>SearXNG search endpoint<input placeholder="https://search.example/search" value={cfg.research_endpoint||''} onChange={e=>setCfg(c=>({...c,research_endpoint:e.target.value}))}/><small>JSON output must be enabled by the instance owner. Private/internal network services are blocked.</small></label>}{cfg.research_provider==='brave'&&<label>Brave API key<input type="password" autoComplete="off" value={key} onChange={e=>setKey(e.target.value)}/><button disabled={disabled} onClick={()=>run(async()=>{const s=await native(bridge,'setResearchApiKey',key);setState(s);setKey('');setNotice('Key stored with Windows current-user encryption; it is not included in research records.')})}>Store key securely</button><button disabled={disabled||!state?.secretStored} onClick={()=>run(async()=>{const s=await native(bridge,'setResearchApiKey','');setState(s);setNotice('Stored research key removed.')})}>Remove stored key</button><small>{state?.secretStored?'An encrypted key is stored.':'No key stored.'}</small></label>}{!only&&<div className="knowledge-field"><span className="knowledge-field-label">Web permission</span><ThemedSelect label="Web permission" value={cfg.research_permission||'ask'} options={[["ask","Ask for each submitted request"],["always","Allow submitted requests in Web/Hybrid mode"]]} onChange={research_permission=>setCfg(c=>({...c,research_permission}))}/></div>}<label>Maximum pages<input type="number" min={1} max={8} value={cfg.research_max_pages||4} onChange={e=>setCfg(c=>({...c,research_max_pages:Number(e.target.value)}))}/></label><label>Maximum discovery queries<input type="number" min={1} max={4} value={cfg.research_max_queries||2} onChange={e=>setCfg(c=>({...c,research_max_queries:Number(e.target.value)}))}/></label><label>Research timeout (seconds)<input type="number" min={15} max={150} value={cfg.research_timeout||75} onChange={e=>setCfg(c=>({...c,research_timeout:Number(e.target.value)}))}/></label><label>Search rounds<input type="number" min={1} max={4} value={cfg.research_max_rounds??2} onChange={e=>setCfg(c=>({...c,research_max_rounds:Number(e.target.value)}))}/><small>After reading, the app can search again for what is still missing. Detailed requests may use one round more than this; 1 turns it off.</small></label><label>Retries for a busy website<input type="number" min={0} max={3} value={cfg.research_retries??1} onChange={e=>setCfg(c=>({...c,research_retries:Number(e.target.value)}))}/></label><label>Keep pages for (minutes)<input type="number" min={0} max={1440} value={cfg.research_cache_minutes??60} onChange={e=>setCfg(c=>({...c,research_cache_minutes:Number(e.target.value)}))}/><small>A page read a short while ago is used again instead of being loaded again. It stays in memory only and is gone when the app closes. Questions about current things accept ten minutes at most.</small></label><div className="knowledge-field"><span className="knowledge-field-label">Source numbers in answers</span><ThemedSelect label="Source numbers in answers" value={cfg.research_citations===false?'off':'on'} options={[['on','Show beside the sentences they support'],['off','Only list the sources above the answer']]} onChange={value=>setCfg(c=>({...c,research_citations:value==='on'}))}/></div><h2>Optional local embeddings</h2><p>FTS5 works immediately. Semantic retrieval requires a compatible local dynamic-shape BERT/WordPiece ONNX encoder and vocabulary. No model is downloaded automatically.</p><label>ONNX encoder path<input value={cfg.embedding_model_path||''} onChange={e=>setCfg(c=>({...c,embedding_model_path:e.target.value}))}/></label><label>WordPiece vocabulary path<input value={cfg.embedding_vocab_path||''} onChange={e=>setCfg(c=>({...c,embedding_vocab_path:e.target.value}))}/></label><button disabled={disabled} onClick={saveSettings}>{only?'Save search settings':'Save Intelligence settings'}</button><button disabled={disabled||!cfg.research_provider||cfg.research_provider==='none'} onClick={testProvider}>Test provider connection</button><p role="status">{state?.providerHealth} · {state?.semantic}</p>{state?.providerProbe&&<p className="knowledge-muted">Last probe: {state.providerProbe.status||state.providerProbe.availability||'unknown'} · {state.providerProbe.resultsCount??0} results · {Math.round(state.providerProbe.latencyMs||0)} ms · {state.providerProbe.error||state.providerProbe.breadth||''}</p>}{probe&&<p className="knowledge-muted">Fresh test: {probe.status} · {probe.resultsCount??0} results · {Math.round(probe.latencyMs||0)} ms · {probe.error||probe.verification||''}</p>}<p className="knowledge-muted">Reference input: {referenceState.referenceEditing||'not probed'} · {referenceState.inferenceVerified?'native verified':'not yet native-verified'}</p><p>JavaScript-only pages, paywalls, signed-in services, private hosts and unsupported media are reported as unavailable. The reader does not execute web page scripts.</p></div></>}
  </section>;
}
