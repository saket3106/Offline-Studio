import { Dialog } from "@base-ui/react/dialog";
import { onDismiss } from "./dialogDismiss.js";
import {SelectField} from "./controls.jsx";
import {trackJobs} from './jobs.js';
import React,{useState,useEffect,useRef,useMemo} from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  Folder,
  Plus,
  Search,
  MessageSquare,
  FileText,
  Image as ImageIcon,
  Check,
  CheckCircle2,
  Clock,
  Calendar,
  ChevronRight,
  Save,
  Layers,
  Trash2
} from 'lucide-react';

import {ErrorCard} from './errorCard.jsx';
import {confirmDialog} from './appDialogs.jsx';

const parse=(v,f={})=>{try{return JSON.parse(v)??f}catch{return f}};

const call=(b,m,...a)=>new Promise(r=>b?.[m] ? b[m](...a,r) : r(null));

// One styled, plain-language error banner for every workspace panel (never a raw internal string).
export function friendlyError(message){
  const m=String(message||'');
  if(/bridge unavailable/i.test(m))return 'This part of Offline Studio isn’t ready yet. Try again in a moment.';
  if(/read-only UI fixture/i.test(m))return 'Not available in this preview.';
  if(/timed out/i.test(m))return 'That took too long and was stopped. Try again.';
  return m||'Something went wrong.';
}
// A6: workspace and tool panels use the same error card as chat and images.
export function InlineError({message,onRetry,className=''}){
  if(!message)return null;
  return <ErrorCard text={friendlyError(message)} kind="tool" onRetry={onRetry||null} compact className={className}/>;
}

const fileUrl=p=>'file:///'+String(p).replace(/\\/g,'/').split('/').map((v,i)=>i?encodeURIComponent(v):v).join('/');



// Project edits the sidebar must show (it no longer reloads on every view change).
const PROJECT_CHANGES = new Set(['projectSave', 'projectAssign', 'projectDelete']);
export function workspaceCall(bridge,action,args={},onStart=()=>{}) {

  return new Promise((resolve,reject)=>{

    if(!bridge?.workspaceRequest || !bridge?.event)return reject(new Error('Workspace bridge unavailable.'));

    let requestId=null,early=[],timer;

    const cleanup=()=>{clearTimeout(timer);try{bridge.event.disconnect(receive)}catch{}};

    const receive=raw=>{const e=parse(raw);if(e.type!=='workspaceResult')return;if(!requestId){early.push(e);return}if(e.requestId!==requestId)return;cleanup();e.ok ? resolve(e) : reject(new Error(e.error||'Workspace task failed.'))};

    bridge.event.connect(receive);

    bridge.workspaceRequest(action,JSON.stringify(args),raw=>{const r=parse(raw);if(!r.ok){cleanup();reject(new Error(r.error||'Task could not start.'));return}requestId=r.requestId;onStart(requestId);timer=setTimeout(()=>{bridge.cancelWorkspace?.(requestId);cleanup();reject(new Error('Workspace task timed out.'))},900000);for(const e of early)receive(JSON.stringify(e));early=[]});

  });

}



// F5: a wait that runs past its usual time says so and offers Cancel instead of spinning silently.
export const SLOW_AFTER_MS=20000;
export function useSlow(active,ms=SLOW_AFTER_MS){const [slow,setSlow]=useState(false);useEffect(()=>{setSlow(false);if(!active)return;const t=setTimeout(()=>setSlow(true),ms);return()=>clearTimeout(t)},[active,ms]);return slow}
export function JobStatus({job,label='Working locally…'}){const slow=useSlow(!!job.running);if(!job.running)return null;return <p role="status" className={slow?'job-status is-slow':'job-status'}>{slow?'Taking longer than usual…':label} <button onClick={job.stop}>{slow?'Cancel':'Stop'}</button></p>}

function useJob(bridge,kinds=[]){

  const [running,setRunningState]=useState(''),[error,setError]=useState('');
  // The job listener outlives renders: it reads the live value, not the one captured when it subscribed.
  const runningRef=useRef('');const setRunning=v=>{runningRef.current=v;setRunningState(v)};

  // After a window reload, adopt a job of these kinds that is still running, and drop it when it ends.
  const adopted=useRef('');
  useEffect(()=>trackJobs(bridge,jobs=>{const own=Object.values(jobs).find(j=>kinds.includes(j.kind));if(own&&!adopted.current&&runningRef.current===''){adopted.current=own.job_id;setRunning(own.job_id)}else if(adopted.current&&!jobs[adopted.current]){adopted.current='';setRunning('')}}),[bridge]);
  const run=async(action,args)=>{setError('');setRunning('starting');try{return await workspaceCall(bridge,action,args,setRunning)}catch(e){setError(e.message);return null}finally{setRunning('')}};

  return {running,error,run,stop:()=>bridge?.cancelWorkspace?.(running)};

}



export function DocumentWorkspace({bridge,onPrompt,onAttach,view=''}){

  const [library,setLibrary]=useState({documents:[],collections:[]}),[collection,setCollection]=useState(''),[source,setSource]=useState(''),[name,setName]=useState(''),[filter,setFilter]=useState(''),[query,setQuery]=useState(''),[exact,setExact]=useState(false),[semantic,setSemantic]=useState(false),[result,setResult]=useState(null),[ownTab,setTab]=useState('documents');
  // POLISH 2: when the Library header owns the tabs (view prop), this page shows no second tab bar.
  const tab=view||ownTab;

  const job=useJob(bridge,['workspace:index','workspace:question','workspace:search']);

  const visibleDocuments=useMemo(()=>library.documents.filter(d=>(!collection||(d.collections||[]).includes(collection))&&d.name.toLowerCase().includes(filter.toLowerCase())),[library.documents,collection,filter]);

  const reload=async()=>{const r=await job.run('documents',{});if(r)setLibrary({documents:[],collections:[],...r.value})};

  const index=async paths=>{if(!paths?.length)return;const r=await job.run('index',{paths,collectionId:collection});if(r)reload()};

  useEffect(()=>{if(bridge)reload()},[bridge]);

  useEffect(()=>{const drop=raw=>{const files=parse(raw,[]);index(files.filter(f=>/\.(pdf|txt|md|docx|pptx)$/i.test(f.path)).map(f=>f.path))};bridge?.filesDropped?.connect(drop);return()=>{try{bridge?.filesDropped?.disconnect(drop)}catch{}}},[bridge,collection]);

  const add=async()=>{const files=parse(await call(bridge,'pickAttachment','document'),[]);index(Array.isArray(files)?files.map(f=>typeof f==='string'?f:f.path):files.path?[files.path]:[])};

  return <section className="workspace-view local-workspace documents-workspace"><div className="workspace-heading sr-only"><h1>Documents</h1></div>

    {!view&&<div className="workspace-toolbar documents-tabs" role="group" aria-label="Documents view"><button aria-pressed={tab==='documents'} onClick={()=>setTab('documents')}>Documents</button><button aria-pressed={tab==='code'} onClick={()=>setTab('code')}>Code tools</button></div>}

    {tab==='code'?<CodeWorkspace bridge={bridge}/>:<div className="knowledge-workbench"><aside className="knowledge-source-rail">

    <div className="workspace-toolbar"><button disabled={!!job.running} onClick={add}>Add files</button><SelectField aria-label="Document collection" value={collection} onChange={e=>{setCollection(e.target.value);setSource('')}}><option value="">All documents</option>{library.collections.map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</SelectField><input aria-label="New collection name" value={name} onChange={e=>setName(e.target.value)} placeholder="Name a new collection"/><button disabled={!name.trim()||!!job.running} onClick={async()=>{const r=await job.run('collection',{name});if(r){setCollection(r.value.id);setName('');reload()}}}>Create collection</button><button onClick={reload} disabled={!!job.running}>Refresh</button></div>

    <input className="workspace-input" aria-label="Filter documents" value={filter} onChange={e=>setFilter(e.target.value)} placeholder="Filter documents by filename…"/>

    <div className="document-list" aria-label="Indexed documents">{visibleDocuments.map(d=><article className="document-row" key={d.id}><div><strong>{d.name}</strong><small>{d.missing?'Source missing':d.metadata.pages?`${d.metadata.pages} physical PDF pages`:d.metadata.slides?`${d.metadata.slides} slides`:'Text source'} · {d.metadata.extraction}</small></div><button onClick={()=>call(bridge,'openDocumentSource',d.id,0)}>Open source</button><button disabled={!!job.running||d.missing} onClick={()=>index([d.path])}>Prepare again</button><button disabled={!!job.running} onClick={async()=>{await job.run('remove',{documentId:d.id});reload()}}>Remove from search</button></article>)}{!visibleDocuments.length&&<div className="document-empty"><span className="document-empty-mark" aria-hidden="true"><FileText size={22}/></span><strong>{library.documents.length?"No matching sources":"No documents yet"}</strong><p className="workspace-note">{library.documents.length?"Try another filename or collection. Your indexed files are unchanged.":"Add or drop PDF, TXT, Markdown, DOCX or PPTX files. Text is prepared for search on this computer; scanned pages are read as pictures."}</p>{!library.documents.length&&<button className="document-empty-add" disabled={!!job.running} onClick={add}><Plus size={15} aria-hidden="true"/>Add files</button>}</div>}</div>

    </aside><div className="knowledge-reading-pane"><form className="workspace-query" onSubmit={async e=>{e.preventDefault();setResult(null);const r=await job.run(exact?'search':'question',{query,exact,semantic,collectionId:collection,documentId:source});if(r)setResult({...r.value,durationMs:r.durationMs})}}><SelectField aria-label="Source filter" value={source} onChange={e=>setSource(e.target.value)}><option value="">All sources in collection</option>{library.documents.filter(d=>!collection||(d.collections||[]).includes(collection)).map(d=><option key={d.id} value={d.id}>{d.name}</option>)}</SelectField><textarea value={query} onChange={e=>setQuery(e.target.value)} placeholder="Ask a question, compare sources, or enter an exact phrase…" aria-label="Document question"/><label><input type="checkbox" checked={exact} onChange={e=>setExact(e.target.checked)}/> Match exact words</label>{!exact&&<details className="query-options"><summary>Search options</summary><label><input type="checkbox" checked={semantic} onChange={e=>setSemantic(e.target.checked)}/> Broaden the search (slower)</label></details>}<button disabled={!!job.running||!query.trim()}>{exact?'Search phrase':'Ask'}</button><button type="button" disabled={!!job.running||!library.documents.length} onClick={async()=>{setResult(null);const r=await job.run('question',{query:query||'Summarize these sources and their limitations.',summary:true,collectionId:collection,documentId:source});if(r)setResult({...r.value,durationMs:r.durationMs})}}>Summarize selected sources</button></form>

    <JobStatus job={job}/><InlineError message={job.error}/>

    {result&&<section className="workspace-answer" aria-label="Document answer"><small>{result.status} · {result.retrieval} · {(result.durationMs/1000).toFixed(2)} s</small>{result.coverage&&<p>{result.coverage.indexedPagesOrSections} indexed pages/sections · {result.modelCalls} local model calls · {result.coverage.scope}</p>}{result.answer&&<ReactMarkdown remarkPlugins={[remarkGfm]}>{result.answer}</ReactMarkdown>}{result.sourceCaveats?.length>0&&<details open><summary>Source caveats · verbatim excerpts</summary>{result.sourceCaveats.map((c,i)=><blockquote key={i}>[{c.citation}] {c.text}</blockquote>)}</details>}{result.status==='NO_DOCUMENT'&&<p>No indexed source is available in this selection.</p>}{result.matches.map((m,i)=><details key={m.chunkId}><summary><button onClick={e=>{e.preventDefault();call(bridge,'openDocumentSource',m.documentId,m.page||0)}}>[{i+1}] {m.filename}{m.page?` · physical page ${m.page}`:m.section?` · ${m.section}`:''}</button></summary><p>{m.snippet}</p><small>{m.chunkId} · offsets {m.start}–{m.end}</small></details>)}</section>}

    <div className="workspace-toolbar documents-create" role="group" aria-label="Create a document"><span className="documents-create-label">Create</span><button onClick={()=>onPrompt('Create a PDF about ')}>Create PDF</button><button onClick={()=>onPrompt('Create a Word document about ')}>Create Word document</button><button onClick={()=>onPrompt('Create a PowerPoint presentation about ')}>Create slides</button><button onClick={onAttach}>Attach for focused editing</button></div></div></div>}

  </section>

}



export function CodeWorkspace({bridge}){

  const [code,setCode]=useState(''),[kind,setKind]=useState('executable'),[result,setResult]=useState(null),[project,setProject]=useState(''),[query,setQuery]=useState(''),[overview,setOverview]=useState(null),[patchPath,setPatchPath]=useState(''),[original,setOriginal]=useState(''),[replacement,setReplacement]=useState(''),[patch,setPatch]=useState(null);

  const job=useJob(bridge,['workspace:codeCheck','workspace:project','workspace:patchPreview','workspace:patchApply']);

  const browse=async(folder)=>{const r=parse(await call(bridge,'choosePath',folder?'directory':'file'));if(r.path)setProject(r.path)};

  return <div className="code-workspace"><h2>Python checks</h2><p>Static validation never runs your program. Optional bounded checks support a small pure Python subset with instruction, value and output limits. Imports, files and network are unavailable.</p><SelectField aria-label="Code kind" value={kind} onChange={e=>setKind(e.target.value)}><option value="executable">Executable Python</option><option value="illustrative">Illustrative snippet</option><option value="pseudocode">Pseudocode</option></SelectField><textarea className="workspace-code" aria-label="Python source" value={code} onChange={e=>setCode(e.target.value)} spellCheck={false} placeholder="Paste Python code…"/><div className="workspace-toolbar"><button disabled={!!job.running||!code.trim()} onClick={async()=>{const r=await job.run('codeCheck',{code,kind});if(r)setResult(r.value)}}>Check syntax & names</button><button disabled={!!job.running||!code.trim()||kind==='pseudocode'} onClick={async()=>{const r=await job.run('codeCheck',{code,kind,execute:true});if(r)setResult(r.value)}}>Run bounded checks…</button></div>{result&&<div role="status"><strong>{result.valid===true?'Syntax passed':result.valid===false?'Syntax failed':'Pseudocode'}</strong><p>{result.error||result.limitation}</p>{result.warnings?.map(w=><p key={w}>{w}</p>)}{result.boundedCheck&&<pre>{result.boundedCheck.stdout||result.boundedCheck.error_message}</pre>}<small>{result.executed?'Restricted AST evaluation performed.':'Not executed.'}</small></div>}

  <h2>Project inspection</h2><div className="workspace-toolbar"><button onClick={()=>browse(true)}>Choose folder</button><button onClick={()=>browse(false)}>Choose ZIP</button><input aria-label="Project path" value={project} onChange={e=>setProject(e.target.value)} placeholder="Project folder or ZIP path"/><input aria-label="Code search" value={query} onChange={e=>setQuery(e.target.value)} placeholder="Search source text"/><button disabled={!!job.running||!project} onClick={async()=>{const r=await job.run('project',{path:project,query});if(r)setOverview(r.value)}}>Inspect</button></div>{overview&&<div className="project-files">{(overview.files||[]).map(f=><details key={f.name}><summary>{f.name} · {f.bytes} bytes</summary>{(f.symbols||[]).map(s=><p key={s.line+':'+s.name}>{s.kind} {s.name} · line {s.line}</p>)}{f.matches.map(m=><pre key={m.line}>{m.line}: {m.text}</pre>)}</details>)}</div>}

  <details><summary>Review a precise source patch</summary><p>Choose one source file. The target must match exactly once. Applying an edit requires a separate confirmation and saves a backup.</p><input className="workspace-input" aria-label="Patch source file" value={patchPath} onChange={e=>{setPatchPath(e.target.value);setPatch(null)}} placeholder="Full source file path"/><textarea aria-label="Exact patch target" value={original} onChange={e=>{setOriginal(e.target.value);setPatch(null)}} placeholder="Original text"/><textarea aria-label="Patch replacement" value={replacement} onChange={e=>{setReplacement(e.target.value);setPatch(null)}} placeholder="Replacement"/><button disabled={!!job.running||!patchPath||!original} onClick={async()=>{const r=await job.run('patchPreview',{path:patchPath,original,replacement});if(r)setPatch(r.value)}}>Preview patch</button>{patch&&<><pre>{patch.diff}</pre><button disabled={!!job.running} onClick={async()=>{const r=await job.run('patchApply',{path:patchPath,original,replacement,beforeHash:patch.beforeHash});if(r){setPatch(null);setResult({valid:true,executed:false,warnings:['Patch applied; backup: '+r.value.backup]})}}}>Apply reviewed patch…</button></>}</details>

  <JobStatus job={job} label="Checking locally…"/><InlineError message={job.error}/></div>

}



// F3: one plain sentence for the library check (counts only).
export function libraryHealthLine(h){
  if(!h)return '';
  if(!h.issues)return `No problems found in ${h.images||0} ${h.images===1?'image':'images'}.`;
  const parts=[[h.missing_files,'image file missing','image files missing'],[h.missing_thumbnails,'thumbnail missing','thumbnails missing'],[h.broken_parent_links,'broken version link','broken version links'],[h.images_with_missing_chat,'image from a deleted chat','images from deleted chats'],[h.orphan_files,'file on disk not in the Library','files on disk not in the Library'],[h.orphan_versions,'leftover version record','leftover version records'],[h.orphan_messages,'message without a chat','messages without a chat']]
   .filter(([n])=>n>0).map(([n,one,many])=>`${n} ${n===1?one:many}`);
  return `Found ${parts.join(', ')}.`;
}
export function RecoverySettings({bridge,settings,update,busy}){

  const job=useJob(bridge,['workspace:backup','workspace:restore','workspace:diagnostics','workspace:libraryCheck','workspace:libraryRepair']);const [result,setResult]=useState(null),[restore,setRestore]=useState(''),[health,setHealth]=useState(null),[repaired,setRepaired]=useState(null);
  const checkLibrary=async()=>{setRepaired(null);const r=await job.run('libraryCheck',{});if(r)setHealth(r.value)};
  const repairLibrary=async()=>{if(!(await confirmDialog('Images whose file is missing move to Trash and missing thumbnails are cleared. You can restore them from Trash. No file on disk is deleted.',{title:'Repair the library?',confirmLabel:'Repair'})))return;const r=await job.run('libraryRepair',{});if(r){setRepaired(r.value);setHealth(r.value.after)}};

  const run=async(a,args)=>{const r=await job.run(a,args);if(r)setResult(r.value)};

  // POLISH 2: plain copy, labels stacked above fields on one grid, no second H1-sized heading.
  return <section className="settings-section recovery-settings">
    <p className="settings-section-intro">Back up your conversations to a file you can restore later. Images and model files are not included. Restoring first saves a copy of what you have now and asks you to confirm.</p>
    <div className="workspace-toolbar"><button disabled={!!job.running} onClick={()=>run('backup',{folder:settings.backup_directory||'',retain:settings.backup_retention||10})}>Back up conversations</button><button disabled={!!job.running} onClick={()=>run('diagnostics',{})}>Create diagnostic report</button></div>
    <div className="recovery-grid">
      <label className="setting-field"><span className="field-label">Backup folder</span><input value={settings.backup_directory||''} placeholder="Default: the app's backup folder" onChange={e=>update('backup_directory',e.target.value)}/></label>
      <label className="setting-check"><input type="checkbox" checked={!!settings.backup_schedule_enabled} onChange={e=>update('backup_schedule_enabled',e.target.checked)}/> Back up automatically while the app is open</label>
      <div className="field-grid"><label className="setting-field"><span className="field-label">Every (hours)</span><input type="number" min="1" max="168" value={settings.backup_interval_hours||24} onChange={e=>update('backup_interval_hours',Number(e.target.value))}/></label><label className="setting-field"><span className="field-label">Backups to keep</span><input type="number" min="1" max="100" value={settings.backup_retention||10} onChange={e=>update('backup_retention',Number(e.target.value))}/></label></div>
      <label className="setting-field"><span className="field-label">Restore from a backup</span><div className="setting-input-row"><input aria-label="Restore backup path" value={restore} onChange={e=>setRestore(e.target.value)} placeholder="Choose a backup file…"/><button type="button" className="browse-button" onClick={async()=>{const r=parse(await call(bridge,'choosePath','file'));if(r.path)setRestore(r.path)}}>Browse</button><button type="button" disabled={busy||!!job.running||!restore} onClick={()=>run('restore',{path:restore})}>Restore…</button></div></label>
    </div>
    <p className="field-hint">Diagnostic reports stay on this computer and leave out chat text, document text, file paths and passwords.</p>
    <div className="library-health"><span className="field-label">Library health</span><p className="field-hint">Checks that every image in your Library still has its file. Repair moves images whose file is gone to Trash, where you can restore them; nothing on disk is deleted.</p>
      <div className="workspace-toolbar"><button disabled={!!job.running} onClick={checkLibrary}>Check library</button>{(health?.missing_files||health?.missing_thumbnails||health?.broken_parent_links)>0&&<button disabled={!!job.running||busy} onClick={repairLibrary}>Repair library</button>}</div>
      {health&&<p role="status">{repaired?`Moved ${repaired.movedToTrash} to Trash, cleared ${repaired.thumbnailsCleared} thumbnails, fixed ${repaired.linksCut} version links. `:''}{libraryHealthLine(health)}</p>}</div>
    <InlineError message={job.error}/>{job.running&&<p role="status">Working…</p>}{result&&<div className="workspace-answer">{result.path&&<><p>Saved: {result.path}</p><button onClick={()=>bridge?.revealFile?.(result.path)}>Show in folder</button></>}{result.report?<pre>{JSON.stringify(result.report,null,2)}</pre>:<pre>{JSON.stringify(result,null,2)}</pre>}</div>}</section>

}



export function LocalImageTools({bridge,image,onUpdated,onVariationStarted}){

  const job=useJob(bridge,['workspace:imageEdit']);const [operation,setOperation]=useState(image.recolorOptions?'recolor':'resize'),[options,setOptions]=useState({...image.recolorOptions,width:1024,height:1024,left:0,top:0,right:512,bottom:512,angle:90,format:'png'}),[result,setResult]=useState(null),[prompt,setPrompt]=useState(image.prompt||image.userPrompt||''),[variationError,setVariationError]=useState(''),[maskReady,setMaskReady]=useState(false);

  const variation=async mode=>{const r=parse(await call(bridge,'imageVariation',image.id,prompt,mode));setVariationError(r.ok?'':r.error||'Variation could not start.');if(r.ok)onVariationStarted?.();};

  return <details className="local-image-tools" open={image.recolorOptions?true:undefined}><summary>Versions & local image tools</summary><small>Native: {image.nativeDimensions||'unavailable'} · Saved: {image.finalDimensions||'unavailable'} · Parent: {image.parentId||'unavailable'}</small><textarea aria-label="Variation prompt" value={prompt} onChange={e=>setPrompt(e.target.value)}/><div className="workspace-toolbar"><button disabled={!prompt||!!job.running} onClick={()=>variation('new')}>New-seed variation</button><button disabled={!prompt||image.seed==null||image.seed===''||!!job.running} onClick={()=>variation('same')}>Reuse seed & settings</button><button disabled={!prompt||!!job.running} onClick={()=>variation('reference')}>Generative AI Edit</button></div>{variationError&&<p role="alert">{variationError}</p>}<p>Same-seed results depend on runtime, hardware and recorded settings. Reference editing uses the installed FLUX backend.</p><SelectField aria-label="Local image operation" value={operation} onChange={e=>setOperation(e.target.value)}>{['crop','resize','rotate','convert','recolor'].map(o=><option key={o} value={o}>{o==='recolor'?'Fast Recolor · paint a mask':o}</option>)}</SelectField>{operation==='recolor'&&<RecolorMask image={image} options={options} onChange={setOptions} onReady={setMaskReady} disabled={!!job.running}/>}<div className="workspace-toolbar">{(operation==='resize'?['width','height']:operation==='crop'?['left','top','right','bottom']:operation==='rotate'?['angle']:[]).map(k=><label key={k}>{k}<input type="number" value={options[k]} onChange={e=>setOptions({...options,[k]:Number(e.target.value)})}/></label>)}<label>Format<SelectField disabled={operation==='recolor'} value={operation==='recolor'?'png':options.format} onChange={e=>setOptions({...options,format:e.target.value})}><option>png</option><option>jpg</option><option>webp</option></SelectField></label><button disabled={!!job.running||(operation==='recolor'&&(!maskReady||(!options.strokes?.length&&!options.mask_path)))} onClick={async()=>{const r=await job.run('imageEdit',{path:image.path,parentId:image.id,operation,options:{...options,format:operation==='recolor'?'png':options.format}});if(r){setResult(r.value);onUpdated?.()}}}>Save new version</button></div><InlineError message={job.error}/>{job.running&&<p role="status">Processing locally… <button onClick={job.stop}>Stop</button></p>}{result&&<><div className="image-compare"><figure><img src={fileUrl(image.path)} alt="Original"/><figcaption>Original · preserved</figcaption></figure><figure><img src={fileUrl(result.path)} alt="Edited version"/><figcaption>{result.method||result.operation} · {result.dimensions}</figcaption></figure></div>{result.metrics&&<small>Mask: {result.metrics.maskMs} ms · Recolor: {result.metrics.recolorMs} ms · Save: {result.metrics.saveMs} ms · No model calls</small>}<button onClick={()=>bridge?.saveImage?.(result.path)}>Save as…</button></>}</details>

}

function RecolorMask({image,options,onChange,onReady,disabled}){
  const canvas=useRef(null),active=useRef(null),maskBase=useRef(null),drawRef=useRef(null),[maskError,setMaskError]=useState(''),[size,setSize]=useState([1024,576]),[radius,setRadius]=useState(.02),[erase,setErase]=useState(false);
  const strokes=options.strokes||[];
  const draw=(extra=null)=>{
    const c=canvas.current;if(!c)return;const x=c.getContext('2d');x.clearRect(0,0,c.width,c.height);
    if(maskBase.current){x.drawImage(maskBase.current,0,0,c.width,c.height);const pixels=x.getImageData(0,0,c.width,c.height);for(let i=0;i<pixels.data.length;i+=4){pixels.data[i+3]=pixels.data[i];pixels.data[i]=pixels.data[i+1]=pixels.data[i+2]=255;}x.putImageData(pixels,0,0);}
    for(const s of [...strokes,...(extra?[extra]:[])]){x.globalCompositeOperation=s.erase?'destination-out':'source-over';x.strokeStyle='#fff';x.fillStyle='#fff';x.lineWidth=2*s.radius*Math.min(c.width,c.height);x.lineCap='round';x.lineJoin='round';x.beginPath();s.points.forEach(([a,b],i)=>i?x.lineTo(a*c.width,b*c.height):x.moveTo(a*c.width,b*c.height));x.stroke();if(s.points.length===1){x.beginPath();x.arc(s.points[0][0]*c.width,s.points[0][1]*c.height,x.lineWidth/2,0,Math.PI*2);x.fill()}}x.globalCompositeOperation='source-over';
  };
  drawRef.current=draw;
  useEffect(()=>{const img=new Image();img.onload=()=>{const scale=Math.min(1,1024/Math.max(img.width,img.height));setSize([Math.max(1,Math.round(img.width*scale)),Math.max(1,Math.round(img.height*scale))]);};img.src=fileUrl(image.path);return()=>{img.onload=null}},[image.path]);
  useEffect(()=>{maskBase.current=null;setMaskError('');onReady?.(false);if(!options.mask_path){drawRef.current?.();onReady?.(true);return;}const img=new Image();img.onload=()=>{maskBase.current=img;drawRef.current?.();onReady?.(true);};img.onerror=()=>{setMaskError('The reviewed mask could not load. Clear it and paint a mask, or select a valid proposal.');onReady?.(false);};img.src=fileUrl(options.mask_path);return()=>{img.onload=null;img.onerror=null;maskBase.current=null;};},[options.mask_path,onReady]);
  useEffect(()=>{draw()},[strokes,size]);
  const point=e=>{const b=e.currentTarget.getBoundingClientRect();return [Math.max(0,Math.min(1,(e.clientX-b.left)/b.width)),Math.max(0,Math.min(1,(e.clientY-b.top)/b.height))]};
  const finish=()=>{if(active.current){onChange({...options,strokes:[...strokes,active.current]});active.current=null}};
  return <section className="recolor-mask"><p>Paint only the surface to recolor. Erase windows, wheels, lights and background. White overlay shows your editable mask. A suggested mask is a layout heuristic and needs visual review. Original pixels outside the mask remain unchanged in PNG output.</p><div className="workspace-toolbar">{image.maskPath&&<button disabled={disabled} onClick={()=>onChange({...options,auto_mask:false,mask_path:image.maskPath,strokes:[]})}>Review suggested mask</button>}<button disabled={disabled} aria-pressed={!erase} onClick={()=>setErase(false)}>Paint</button><button disabled={disabled} aria-pressed={erase} onClick={()=>setErase(true)}>Erase</button><label>Brush<input type="range" min=".002" max=".12" step=".002" value={radius} onChange={e=>setRadius(Number(e.target.value))}/></label><label>Paint color<input aria-label="Recolor paint color" type="color" value={options.color||'#b5121b'} onChange={e=>onChange({...options,color:e.target.value})}/></label><button disabled={disabled||!strokes.length} onClick={()=>onChange({...options,strokes:strokes.slice(0,-1)})}>Undo mask stroke</button><button disabled={disabled} onClick={()=>onChange({...options,mask_path:'',strokes:[]})}>Clear mask</button></div><div className="mask-surface" style={{backgroundImage:`url("${fileUrl(image.path)}")`}}><canvas ref={canvas} width={size[0]} height={size[1]} aria-label="Paint recolor mask" onPointerDown={e=>{if(disabled||strokes.length>=1000)return;e.currentTarget.setPointerCapture(e.pointerId);active.current={radius,erase,points:[point(e)]};draw(active.current)}} onPointerMove={e=>{if(active.current&&active.current.points.length<5000){active.current.points.push(point(e));draw(active.current)}}} onPointerUp={finish} onPointerCancel={()=>{active.current=null;draw();}}/></div>{maskError&&<p role="alert">{maskError}</p>}<small>Use PNG to preserve untouched pixels exactly. This is material recoloring, not generation of new objects.</small></section>
}



export function MemoryControls({bridge,onSource}) {
  const [status,setStatus]=useState(null),[query,setQuery]=useState(''),[result,setResult]=useState(null),[episodes,setEpisodes]=useState([]),[error,setError]=useState(''),[busy,setBusy]=useState(false);
  const run=async(action,args={})=>{setError('');setBusy(true);try{return (await workspaceCall(bridge,action,args)).value}catch(e){setError(e.message);return null}finally{setBusy(false)}};
  const refresh=async()=>{const r=await run('memoryStatus');if(r)setStatus(r)};
  useEffect(()=>{if(bridge)refresh()},[bridge]);
  const search=async(offset=0)=>{const r=await run('memorySearch',{query,offset,limit:12,timeline:false});if(r)setResult(r)};
  return <div className="memory-controls local-workspace"><h3>Conversation memory</h3><p>Search your past conversations here, with the date each answer came from. Chats from other apps can be added with Import.</p>
    <label><input type="checkbox" checked={status?.enabled??false} disabled={!status||busy} onChange={async e=>{const r=await run('memoryEnable',{enabled:e.target.checked});if(r)setStatus(r)}}/> Enable local long-term recall</label>
    <button disabled={busy} onClick={async()=>{const path=await call(bridge,"pickMemoryImportFile");if(path){await run("memoryImport",{path});await refresh()}}}>Import chats…</button><p>{status?.indexedMessages??0} indexed messages · {status?.pendingChats??0} chats still being prepared for search</p>
    <form className="workspace-toolbar" onSubmit={e=>{e.preventDefault();if(!busy)search()}}><input aria-label="Search past conversations" placeholder="Search past conversations" value={query} onChange={e=>setQuery(e.target.value)}/><button disabled={busy||!query.trim()}>Search</button><button type="button" disabled={busy} onClick={async()=>{await run('memoryRebuild');await refresh()}}>Rebuild index</button><button type="button" disabled={busy||!query.trim()} onClick={async()=>{const r=await run('memoryExport',{query});if(r)bridge?.revealFile?.(r.path)}}>Export results</button></form>
    <InlineError message={error} onRetry={refresh}/>{busy&&<p role="status">Working…</p>}
    {result&&<section aria-label="Memory search results"><p>{result.total??0} matching records · {result.coverageComplete?'complete result set':'partial result set'}</p>{(result.sources||[]).map(source=><article className="model-placement-note" key={source.id}><button onClick={()=>onSource?.(source)||bridge?.navigateMemorySource?.(source.chatId,source.messageId)}>{source.title} · {source.id}</button><small>{source.date} · {source.evidenceKind}</small><p>{source.excerpt}</p></article>)}{result.nextOffset!=null&&<button onClick={()=>search(result.nextOffset)}>Next results</button>}</section>}
    <details><summary>Privacy and source exclusions</summary><p>Excluding a chat removes its derived index and summaries; its original conversation remains intact. Disabling recall stops retrieval and indexing without deleting chats.</p>{(status?.chats||[]).map(chat=><label key={chat.id} style={{display:'block'}}><input type="checkbox" checked={chat.excluded} disabled={busy} onChange={async e=>{const r=await run('memoryExclude',{chatId:chat.id,excluded:e.target.checked});if(r)setStatus(r)}}/> Exclude {chat.title}</label>)}</details>
    <details onToggle={async e=>{if(e.currentTarget.open){const r=await run('memoryEpisodes');if(r)setEpisodes(Array.isArray(r)?r:Array.isArray(r.episodes)?r.episodes:[])}}}><summary>Conversation summaries</summary><p>These are extractive notes, not verified implementation reports. A correction is labelled as a user edit. Hiding a summary preserves searchable source messages.</p>{episodes.map(episode=><EpisodeEditor key={episode.id} episode={episode} run={run} onHidden={()=>setEpisodes(v=>v.filter(x=>x.id!==episode.id))}/>)}</details>
  </div>
}
function EpisodeEditor({episode,run,onHidden}){const [text,setText]=useState(episode.summary),[saved,setSaved]=useState(false);return <article className="model-placement-note"><small>{episode.id} · {episode.corrected?'user-corrected':'extractive'}</small><textarea aria-label="Episodic summary" value={text} onChange={e=>setText(e.target.value)}/><div className="workspace-toolbar"><button onClick={async()=>{const r=await run('memoryCorrect',{id:episode.id,summary:text});if(r)setSaved(true)}}>{saved?'Correction saved':'Save correction'}</button><button onClick={async()=>{if(await confirmDialog('Its source conversation stays intact.',{title:'Hide this summary?',confirmLabel:'Hide'})){const r=await run('memoryCorrect',{id:episode.id,hide:true});if(r)onHidden()}}}>Hide summary</button></div></article>}

/** E5: "New project" asks for a name and optional instructions in a small dialog. */
function NewProjectDialog({ busy, onCancel, onCreate }) {
  const [draft, setDraft] = useState({ name: '', instructions: '' });
  const nameRef = useRef(null);
  return <Dialog.Root open onOpenChange={onDismiss(() => onCancel(), { outside: false })}>
    <Dialog.Portal>
      <Dialog.Backdrop className="new-project-backdrop" />
      <div className="new-project-positioner">
        <Dialog.Popup className="new-project-dialog" initialFocus={nameRef}>
          <form onSubmit={event => { event.preventDefault(); if (!busy && draft.name.trim()) onCreate(draft); }}>
            <Dialog.Title>New project</Dialog.Title>
            <label><span>Name</span><input ref={nameRef} aria-label="Project name" value={draft.name} maxLength={120} placeholder="e.g. Kitchen renovation" onChange={e => setDraft(d => ({ ...d, name: e.target.value }))}/></label>
            <label><span>Instructions <small>(optional)</small></span><textarea aria-label="Project instructions" rows={4} value={draft.instructions} maxLength={4000} placeholder="How should answers in this project sound or what should they focus on?" onChange={e => setDraft(d => ({ ...d, instructions: e.target.value }))}/></label>
            <div className="new-project-actions"><button type="button" className="secondary-button" onClick={onCancel}>Cancel</button><button type="submit" className="primary-button" disabled={busy || !draft.name.trim()}>Create project</button></div>
          </form>
        </Dialog.Popup>
      </div>
    </Dialog.Portal>
  </Dialog.Root>;
}

export function ProjectWorkspace({bridge, chatId, onSelectChat, requestedProject = ''}) {
  const [projects, setProjects] = useState([]);
  const [selected, setSelected] = useState(requestedProject || '');
  useEffect(() => { if (requestedProject) setSelected(requestedProject); }, [requestedProject]);
  const [details, setDetails] = useState(null);
  const [name, setName] = useState('');
  const [instructions, setInstructions] = useState('');
  const [note, setNote] = useState('');
  const [noteState, setNoteState] = useState('NOTE');
  const [reminders, setReminders] = useState([]);
  const [reminderTitle, setReminderTitle] = useState('');
  const [due, setDue] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const [searchQuery, setSearchQuery] = useState('');
  const [activeTab, setActiveTab] = useState('conversations');
  const [savedFeedback, setSavedFeedback] = useState('');

  const run = async (action, args = {}) => {
    setError('');
    setBusy(true);
    try {
      const value = (await workspaceCall(bridge, action, args)).value;
      if (PROJECT_CHANGES.has(action)) window.dispatchEvent(new Event('studio:projects-changed'));
      return value;
    } catch (e) {
      setError(e.message);
      return null;
    } finally {
      setBusy(false);
    }
  };

  const refresh = async () => {
    const r = await run('projectsList');
    // Accept a bare list or {projects:[…]}; anything else is an empty list, never a crash.
    if (r) {
      const list = Array.isArray(r) ? r : Array.isArray(r?.projects) ? r.projects : [];
      setProjects(list);
      // Opening Projects with nothing requested shows the first project, never the empty state.
      if (list.length) setSelected(current => current && list.some(p => p.id === current) ? current : list[0].id);
    }
    const rem = await run('remindersList');
    if (rem) setReminders(Array.isArray(rem) ? rem : Array.isArray(rem?.reminders) ? rem.reminders : []);
  };

  // The bridge arrives a moment after first paint; wait for it instead of showing a startup error.
  useEffect(() => {
    if (bridge) refresh();
  }, [bridge]);

  useEffect(() => {
    let current = true;
    if (selected && bridge) {
      run('projectDetails', { id: selected }).then(r => r && current && setDetails(r));
    } else {
      setDetails(null);
    }
    return () => {
      current = false;
    };
  }, [selected, bridge]);

  // Hydrate once per selection, including a project opened from the sidebar.
  // Refreshing the catalog while editing must preserve the local draft.
  const draftProject = useRef(null);
  useEffect(() => {
    if (!selected) { draftProject.current = null; return; }
    const project = projects.find(item => item.id === selected);
    if (!project || draftProject.current === selected) return;
    draftProject.current = selected;
    setName(project.name || '');
    setInstructions(project.instructions || '');
    setSavedFeedback('');
  }, [projects, selected]);

  const [creating, setCreating] = useState(false);
  const createProject = async (draft) => {
    const r = await run('projectSave', { id: '', name: draft.name.trim(), instructions: draft.instructions.trim() });
    if (r) { setCreating(false); await refresh(); setSelected(r.id); setName(draft.name.trim()); setInstructions(draft.instructions.trim()); }
  };
  const handleSaveProject = async () => {
    if (!name.trim()) return;
    const r = await run('projectSave', { id: selected, name, instructions });
    if (r) {
      setSavedFeedback('Saved');
      setTimeout(() => setSavedFeedback(''), 2500);
      await refresh();
      setSelected(r.id);
    }
  };

  // Delete asks twice (the button turns into "Delete for good?" for 4 s); the project's chats are kept.
  const [deleteArmed, setDeleteArmed] = useState(false);
  useEffect(() => { if (!deleteArmed) return undefined; const t = setTimeout(() => setDeleteArmed(false), 4000); return () => clearTimeout(t); }, [deleteArmed]);
  useEffect(() => { setDeleteArmed(false); }, [selected]);
  const handleDeleteProject = async () => {
    if (!selected) return;
    if (!deleteArmed) { setDeleteArmed(true); return; }
    setDeleteArmed(false);
    const r = await run('projectDelete', { id: selected });
    if (r?.deleted) {
      setSelected(''); setName(''); setInstructions(''); setDetails(null);
      setSavedFeedback(r.chatsKept ? `Project deleted · ${r.chatsKept} ${r.chatsKept === 1 ? 'chat' : 'chats'} kept` : 'Project deleted');
      setTimeout(() => setSavedFeedback(''), 3000);
      await refresh();
    }
  };

  const handleAssignChat = async () => {
    if (!selected || !chatId) return;
    await run('projectAssign', { chatId, projectId: selected });
    setDetails(await run('projectDetails', { id: selected }));
    await refresh();
  };

  const handleAddNote = async () => {
    if (!note.trim() || !selected) return;
    await run('projectNote', {
      projectId: selected,
      title: note.slice(0, 100),
      body: note,
      state: noteState
    });
    setNote('');
    setDetails(await run('projectDetails', { id: selected }));
  };

  const handleAttachFile = async () => {
    const files = parse(await call(bridge, 'pickAttachment', 'document'), []);
    const pathList = Array.isArray(files)
      ? files.map(f => typeof f === 'string' ? f : f.path)
      : files?.path ? [files.path] : [];
    if (pathList.length && selected) {
      for (const p of pathList) {
        if (p) await run('projectAttach', { projectId: selected, path: p }).catch(() => {});
      }
      setDetails(await run('projectDetails', { id: selected }));
    }
  };

  const filteredProjects = useMemo(() => {
    if (!searchQuery.trim()) return projects;
    const q = searchQuery.toLowerCase();
    return projects.filter(p => (p.name || '').toLowerCase().includes(q));
  }, [projects, searchQuery]);

  return (
    <section className="document-workspace workspace-view local-workspace project-workspace">
      {creating && <NewProjectDialog busy={busy} onCancel={() => setCreating(false)} onCreate={createProject}/>}
      <header className="page-head"><h1>Projects</h1></header>
      <InlineError message={error} onRetry={refresh} className="workspace-error-banner"/>

      <div className={"project-workbench" + (projects.length ? "" : " is-blank")}>
        {/* Left Rail: Project Catalog & Setup */}
        <aside className="project-setup" aria-label="Projects catalog">
          <div className="project-rail-header">
            <span className="project-rail-title"><Folder size={16}/> Projects</span>
            <button
              type="button"
              className="secondary-button project-new-btn"
              disabled={busy}
              onClick={() => setCreating(true)}
              title="Create a new workspace project"
            >
              <Plus size={14}/> New
            </button>
          </div>

          <div className="project-search-bar">
            <Search size={14} className="project-search-icon"/>
            <input
              className="project-search-input"
              aria-label="Search projects"
              placeholder="Search projects…"
              value={searchQuery}
              onChange={e => setSearchQuery(e.target.value)}
            />
          </div>

          {projects.length > 0 && <div className="project-compact-picker">
            <SelectField
              aria-label="Current project"
              value={selected}
              onChange={event => setSelected(event.target.value)}
            >
              {!selected && <option value="">Choose a project</option>}
              {projects.map(p => (
                <option key={p.id} value={p.id}>{p.name} ({p.chatCount} chats)</option>
              ))}
            </SelectField>
          </div>}

          <div className="project-list" role="list" aria-label="Project list">
            {filteredProjects.map(p => {
              const isCurrent = selected === p.id;
              return (
                <button
                  key={p.id}
                  type="button"
                  role="listitem"
                  className={`project-card ${isCurrent ? 'is-selected' : ''}`}
                  onClick={() => setSelected(p.id)}
                >
                  <div className="project-card-header">
                    <span className="project-card-title">{p.name || 'Untitled project'}</span>
                    <span className="project-card-count">
                      {p.chatCount ?? 0} {p.chatCount === 1 ? 'chat' : 'chats'}
                    </span>
                  </div>
                  {p.instructions && (
                    <span className="project-card-snippet">
                      {p.instructions.slice(0, 60)}{p.instructions.length > 60 ? '…' : ''}
                    </span>
                  )}
                </button>
              );
            })}
            {!filteredProjects.length && (
              <div className="project-empty-state">
                <p>{projects.length ? 'No matching projects.' : 'No projects yet.'}</p>
              </div>
            )}
          </div>
        </aside>

        {/* Right Pane: Project Workbench Details */}
        <div className="project-content">
          {!details && !selected ? (
            <div className="project-overview-empty">
              <Layers size={36} className="project-empty-icon"/>
              <h2>Start a project</h2>
              <p>Keep chats, files, instructions and notes together in private projects on this computer.</p>
              <div className="project-empty-actions">
                <button type="button" className="primary-button" disabled={busy} onClick={() => setCreating(true)}><Plus size={16}/> New project</button>
              </div>
              <div className="project-starter-templates">
                <span className="templates-label">Or start from a template</span>
                <div className="templates-grid">
                  <button
                    type="button"
                    className="template-card"
                    disabled={busy}
                    onClick={async () => {
                      const r = await run('projectSave', {
                        id: '',
                        name: 'Research and notes',
                        instructions: 'Focus on clear, well-structured explanations with key takeaways and structured notes.'
                      });
                      if (r) { await refresh(); setSelected(r.id); }
                    }}
                  >
                    <strong>Research and notes</strong>
                    <span>Private offline research, synthesis, and structured note keeping.</span>
                  </button>
                  <button
                    type="button"
                    className="template-card"
                    disabled={busy}
                    onClick={async () => {
                      const r = await run('projectSave', {
                        id: '',
                        name: 'Software projects',
                        instructions: 'Provide minimal, clean, robust code with syntax highlighting, root-cause explanations, and no filler.'
                      });
                      if (r) { await refresh(); setSelected(r.id); }
                    }}
                  >
                    <strong>Software projects</strong>
                    <span>Help with code, with checks for mistakes.</span>
                  </button>
                  <button
                    type="button"
                    className="template-card"
                    disabled={busy}
                    onClick={async () => {
                      const r = await run('projectSave', {
                        id: '',
                        name: 'Document review',
                        instructions: 'Extract key figures, verify citations against provided document pages, and highlight discrepancies.'
                      });
                      if (r) { await refresh(); setSelected(r.id); }
                    }}
                  >
                    <strong>Document review</strong>
                    <span>Answers that quote your PDFs, text files and reports.</span>
                  </button>
                </div>
              </div>
            </div>
          ) : (
            <>
              {/* Project Header Bar */}
              <div className="project-header-bar">
                <div className="project-title-wrap">
                  <input
                    className="project-title-input"
                    aria-label="Project name"
                    placeholder="Project name…"
                    value={name}
                    onChange={e => setName(e.target.value)}
                  />
                  <div className="project-badges">
                    <span className="project-meta-pill">{details?.chats?.length ?? 0} chats</span>
                    <span className="project-meta-pill">{(details?.documents?.length ?? 0) + (details?.images?.length ?? 0)} files</span>
                    <span className="project-meta-pill">{details?.notes?.length ?? 0} notes</span>
                  </div>
                </div>

                <div className="project-header-actions">
                  <button
                    type="button"
                    className="primary-button project-save-btn"
                    disabled={busy || !name.trim()}
                    onClick={handleSaveProject}
                  >
                    {savedFeedback ? <Check size={14}/> : <Save size={14}/>}
                    {savedFeedback || 'Save project'}
                  </button>
                  <button
                    type="button"
                    className="secondary-button project-assign-btn"
                    disabled={busy || !selected || !chatId}
                    onClick={handleAssignChat}
                    title={chatId ? 'Attach the currently open chat to this project' : 'Open a chat first to link it'}
                  >
                    <Plus size={14}/> Link current chat
                  </button>
                  <button
                    type="button"
                    className={`secondary-button project-delete-btn${deleteArmed ? ' is-armed' : ''}`}
                    disabled={busy || !selected}
                    onClick={handleDeleteProject}
                    title="Delete this project. Its chats are kept."
                  >
                    <Trash2 size={14}/> {deleteArmed ? 'Delete for good?' : 'Delete'}
                  </button>
                </div>
              </div>

              {/* Instructions Card */}
              <div className="project-instructions-card">
                <div className="project-card-heading">
                  <strong>Project instructions</strong>
                  <span className="project-card-sub">Every chat in this project follows these.</span>
                </div>
                <textarea
                  aria-label="Project instructions"
                  value={instructions}
                  onChange={e => setInstructions(e.target.value)}
                  placeholder="Preferences, rules, coding guidelines, or project constraints for this project…"
                  rows={3}
                />
              </div>

              {/* Segmented View Tabs */}
              <div className="project-tabs" role="tablist" aria-label="Project views">
                <button
                  type="button"
                  role="tab"
                  aria-pressed={activeTab === 'conversations'}
                  aria-selected={activeTab === 'conversations'}
                  onClick={() => setActiveTab('conversations')}
                >
                  <MessageSquare size={14}/> Conversations ({details?.chats?.length ?? 0})
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-pressed={activeTab === 'documents'}
                  aria-selected={activeTab === 'documents'}
                  onClick={() => setActiveTab('documents')}
                >
                  <FileText size={14}/> Files & Documents ({(details?.documents?.length ?? 0) + (details?.images?.length ?? 0)})
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-pressed={activeTab === 'notes'}
                  aria-selected={activeTab === 'notes'}
                  onClick={() => setActiveTab('notes')}
                >
                  <CheckCircle2 size={14}/> Notes & Milestones ({details?.notes?.length ?? 0})
                </button>
                <button
                  type="button"
                  role="tab"
                  aria-pressed={activeTab === 'reminders'}
                  aria-selected={activeTab === 'reminders'}
                  onClick={() => setActiveTab('reminders')}
                >
                  <Clock size={14}/> Reminders ({reminders.length})
                </button>
              </div>

              {/* Tab 1: Conversations */}
              {activeTab === 'conversations' && (
                <div className="project-pane project-chats-pane">
                  {details?.chats?.length ? (
                    <div className="project-chats-list">
                      {details.chats.map(c => (
                        <div className="project-chat-item" key={c.id}>
                          <div className="project-chat-info">
                            <MessageSquare size={16} className="project-chat-icon"/>
                            <span className="project-chat-title">{c.title || 'Untitled chat'}</span>
                          </div>
                          <button
                            type="button"
                            className="secondary-button"
                            onClick={() => onSelectChat?.(c.id)}
                          >
                            Open Chat <ChevronRight size={13}/>
                          </button>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="project-empty-tab">
                      <p>No conversations linked to this project yet.</p>
                      <small>Use “Link current chat” above to add the chat you have open.</small>
                    </div>
                  )}
                </div>
              )}

              {/* Tab 2: Files & Documents */}
              {activeTab === 'documents' && (
                <div className="project-pane project-files-pane">
                  <div className="workspace-toolbar">
                    <button
                      type="button"
                      className="secondary-button"
                      disabled={busy}
                      onClick={handleAttachFile}
                    >
                      <Plus size={14}/> Add File to Project
                    </button>
                  </div>
                  <div className="project-files-strip">
                    {details?.documents?.map(path => (
                      <button
                        key={path}
                        type="button"
                        className="project-file-card"
                        onClick={() => bridge?.openFile?.(path)}
                        title={`Open ${path}`}
                      >
                        <FileText size={18}/>
                        <span className="project-file-name">{path.split(/[\\/]/).at(-1)}</span>
                      </button>
                    ))}
                    {details?.images?.map(image => (
                      <button
                        key={image.id}
                        type="button"
                        className="project-file-card"
                        onClick={() => bridge?.openImage?.(image.path)}
                        title={`Open ${image.path}`}
                      >
                        <ImageIcon size={18}/>
                        <span className="project-file-name">{image.path.split(/[\\/]/).at(-1)}</span>
                      </button>
                    ))}
                  </div>
                  {!details?.documents?.length && !details?.images?.length && (
                    <div className="project-empty-tab">
                      <p>No files or images attached to this project.</p>
                      <small>Attached documents provide source context for your project workflows.</small>
                    </div>
                  )}
                </div>
              )}

              {/* Tab 3: Notes & Milestones */}
              {activeTab === 'notes' && (
                <div className="project-pane project-notes-pane">
                  <div className="project-notes-list">
                    {details?.notes?.map(n => (
                      <article className="project-note-card" key={n.id}>
                        <div className="project-note-header">
                          <strong className="project-note-title">{n.title}</strong>
                          <span className={`note-state-badge state-${(n.state || 'note').toLowerCase()}`}>
                            {n.state}
                          </span>
                        </div>
                        <p className="project-note-body">{n.body}</p>
                      </article>
                    ))}
                    {!details?.notes?.length && (
                      <div className="project-empty-tab">
                        <p>No notes or milestones logged yet.</p>
                        <small>Use notes to track decisions, verified tests, and pending engineering items.</small>
                      </div>
                    )}
                  </div>

                  <div className="project-note-composer">
                    <textarea
                      aria-label="Project note"
                      value={note}
                      onChange={e => setNote(e.target.value)}
                      placeholder="Add a milestone, decision, or outstanding work item…"
                      rows={2}
                    />
                    <div className="workspace-toolbar">
                      <SelectField
                        aria-label="Note status"
                        value={noteState}
                        onChange={e => setNoteState(e.target.value)}
                      >
                        {['NOTE', 'REQUESTED', 'IMPLEMENTED_ACCORDING_TO_REPORT', 'USER_TESTED', 'VERIFIED', 'PARTIAL', 'UNRESOLVED'].map(x => (
                          <option key={x} value={x}>{x}</option>
                        ))}
                      </SelectField>
                      <button
                        type="button"
                        className="primary-button"
                        disabled={busy || !note.trim()}
                        onClick={handleAddNote}
                      >
                        <Plus size={14}/> Save Note
                      </button>
                    </div>
                  </div>
                </div>
              )}

              {/* Tab 4: Local Reminders */}
              {activeTab === 'reminders' && (
                <div className="project-pane project-reminders-pane">
                  <div className="project-card-heading">
                    <strong>Local offline reminders</strong>
                    <span className="project-card-sub">Reminders notify locally while Offline Studio is active; no background execution.</span>
                  </div>
                  <div className="workspace-toolbar project-reminder-form">
                    <input
                      aria-label="Reminder title"
                      value={reminderTitle}
                      onChange={e => setReminderTitle(e.target.value)}
                      placeholder="Reminder title or milestone…"
                    />
                    <input
                      aria-label="Reminder time"
                      type="datetime-local"
                      value={due}
                      onChange={e => setDue(e.target.value)}
                    />
                    <button
                      type="button"
                      className="primary-button"
                      disabled={busy || !reminderTitle || !due}
                      onClick={async () => {
                        await run('reminderCreate', {
                          title: reminderTitle,
                          due: new Date(due).getTime() / 1000
                        });
                        setReminderTitle('');
                        await refresh();
                      }}
                    >
                      <Calendar size={14}/> Set Reminder
                    </button>
                  </div>
                  <div className="project-reminders-list">
                    {reminders.map(r => (
                      <div className="project-reminder-item" key={r.id}>
                        <div className="project-reminder-text">
                          <Clock size={15}/>
                          <span>{r.title}</span>
                          <small>Due: {new Date(r.due * 1000).toLocaleString()}</small>
                        </div>
                        <button
                          type="button"
                          className="secondary-button"
                          onClick={async () => {
                            await run('reminderDismiss', { id: r.id });
                            await refresh();
                          }}
                        >
                          Dismiss
                        </button>
                      </div>
                    ))}
                    {!reminders.length && (
                      <div className="project-empty-tab">
                        <p>No active reminders.</p>
                      </div>
                    )}
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </section>
  );
}
