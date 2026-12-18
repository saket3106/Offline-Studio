// The research panel under an answer and the image Detail setting (moved out of Intelligence.jsx on 2026-12-14): the
// chat needs them from the start, while the Knowledge page and Internet settings load on first use.
import React,{useCallback,useEffect,useState} from 'react';
import {Globe,ExternalLink,WifiOff} from 'lucide-react';
import {desktopCall} from './dataAccess.js';
import {InlineError,workspaceCall} from './workspaceCore.jsx';
import {SelectField} from './controls.jsx';
import './intelligence.css';

export const parse=value=>{try{return typeof value==='string'?JSON.parse(value):value}catch{return null}};
export async function native(bridge,method,...args){const value=parse(await desktopCall(bridge,method,...args));if(!value?.ok)throw new Error(value?.error||'This build does not expose Intelligence services.');return value.value??value;}

/** Keeps the pages of one search in a project: its chats can answer from them later, other chats cannot. */
function SaveToProject({bridge,runId}){
  const [projects,setProjects]=useState(null),[saved,setSaved]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const load=async()=>{setError('');try{const value=(await workspaceCall(bridge,'projectsList',{})).value;setProjects(Array.isArray(value)?value:value?.projects||[])}catch(e){setError(e.message)}};
  const save=async id=>{if(!id)return;setBusy(true);setError('');try{const value=(await workspaceCall(bridge,'intelligence',{operation:'saveToProject',runId,targetProject:id})).value;
    const name=projects.find(p=>p.id===id)?.name||'the project';setSaved(value?.sources?`Saved to ${name} · ${plural(value.sources,'page')}`:`Saved to ${name}. No page text was kept, only the list of sources.`)}catch(e){setError(e.message)}finally{setBusy(false)}};
  if(saved)return <p className="research-saved" role="status">{saved}</p>;
  return <div className="research-save">{projects===null?<button type="button" onClick={load}>Save to project</button>:projects.length===0?<span>You have no projects yet. Make one on the Projects page.</span>
    :<SelectField aria-label="Save to project" value="" disabled={busy} onChange={e=>save(e.target.value)}><option value="">Choose a project</option>{projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</SelectField>}<InlineError message={error}/></div>;
}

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
  if(['UNDERSTANDING','SEARCHING','CHECKING','FETCHING','LOCAL_RETRIEVAL','ANALYZING','PREPARING'].includes(packet?.stage||packet?.state))return read?`Researching · ${plural(read,'page')} read`:'Researching…';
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
  // One line for each thing that was asked: where it was found, or that it was not.
  const asked=(record.parts||[]).filter(part=>part.status&&part.question),covered=asked.length>1?asked:[],listed=new Set(covered.map(part=>part.question));
  const open=[...new Set([...(record.parts||[]).filter(part=>part.status==='not found').map(part=>part.question),...(record.unanswered||[])])].filter(text=>!listed.has(text));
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
    {covered.length>0&&<div className="research-asked"><strong className="research-heading">What you asked</strong><ul>{covered.map(part=>{const marks=(part.sourceIds||[]).map(number).filter(Boolean);return <li key={part.question} className={part.status==='covered'?'':'is-missing'}><span>{part.question}</span><small>{part.status==='covered'?`Found ${marks.map(n=>`[${n}]`).join('')}`:'Not found in the pages read'}</small>{part.evidence&&<p>“{part.evidence}”</p>}</li>})}</ul></div>}
    {numbers.length>0&&<div className="research-counts">{numbers.join(' · ')}</div>}
    {used.length>0&&<><strong className="research-heading">Used in the answer</strong>{used.map(row)}</>}
    {other.length>0&&(used.length?<details className="research-other"><summary>{plural(other.length,'more source')} found, not used in the answer</summary>{other.map(row)}</details>:other.map(row))}
    {notes.length>0&&<dl className="research-notes">{notes.map(([title,text])=><div key={title}><dt>{title}</dt><dd>{text}</dd></div>)}</dl>}
    {packet.providerBreadth&&<p className="dev-only">{packet.providerBreadth}{record.stopped?` Stopped: ${record.stopped}.`:''}</p>}
    {!live&&packet.id&&packet.mode!=='offline'&&sources.some(source=>source.fetchStatus==='FETCHED')&&bridge?.workspaceRequest&&<SaveToProject bridge={bridge} runId={packet.id}/>}
    <InlineError message={error}/>
  </details></>;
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
