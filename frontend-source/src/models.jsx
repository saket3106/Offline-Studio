import {formatModelName,friendlyState} from "./uiLogic.js";
import {confirmDialog} from "./appDialogs.jsx";
import React,{useEffect,useRef,useState} from 'react';
import {MessageSquare,Eye,Brain,Check,Code,Ear,Mic,Image as ImageIcon,Search,Trash2} from 'lucide-react';
import {DownloadsPanel,InlineJob,KindIcon,downloadRequest,gib,size,unfinished,useDownloads} from './downloads.jsx';
import {Fit,HubBrowser,confirmTooLarge} from './modelHub.jsx';
import {FeatureSetup} from './modelSetup.jsx';
import {workspaceCall} from './workspaceCore.jsx';
const parse=v=>{try{return JSON.parse(v)??{}}catch{return {}}};
const call=(b,m,...a)=>new Promise(r=>b?.[m] ? b[m](...a,r):r(null));
// E5: a one-line plain description and capability icons for a model card.
export function modelBlurb(m={}){const t=(String(m.name||'')+' '+String(m.architecture||'')).toLowerCase();
 if(/vl\b|vision|llava|mmproj/.test(t))return 'Reads images and scanned pages';
 if(/gpt[-_ ]?oss/.test(t))return 'Reasoning with adjustable thinking effort';
 if(/qwen/.test(t))return 'Everyday chat, writing and reasoning';
 if(/llama|mistral|gemma|phi/.test(t))return 'General chat and writing';
 return 'Local chat model';}
export function modelCapabilities(m={}){const t=(String(m.name||'')+' '+String(m.architecture||'')).toLowerCase();
 return [['chat','Chat',MessageSquare],/vl\b|vision|llava/.test(t)&&['vision','Reads images',Eye],/gpt[-_ ]?oss|qwen3|r1|think/.test(t)&&['reasoning','Thinks before answering',Brain]].filter(Boolean);}
// Phase 2: this PC's hardware and the models that suit it. A click on Download is the permission: the name, size and
// source are on the same row.
const base=p=>String(p||'').split(/[\\/]/).pop().toLowerCase();
export function gpuSummary(gpus=[]){return gpus.length?gpus.map(g=>g.integrated?`${g.name} (built-in)`:`${g.name} · ${gib(g.vramBytes)}`).join(', '):'None found';}
export function recommendationAction(m,{models=[],status={},voice='',image=''}={}){
 if(!m.installed)return m.enoughDisk?{op:'download',label:'Download'}:{label:'Not enough disk space'};
 if(m.extrasMissing?.length)return m.enoughDisk?{op:'download',label:`Add ${m.extrasMissing.map(x=>x==='vision'?'vision part':x).join(' and ')}`}:{label:'Not enough disk space'};
 if(m.kind==='voice')return base(voice)===m.file.toLowerCase()?{label:'In use'}:{op:'useVoice',label:'Use for voice'};
 if(m.kind==='image')return base(image)===m.file.toLowerCase()?{label:'In use'}:{op:'useImages',label:'Use for images'};
 if(m.kind==='engine')return {label:'Installed'};
 if(base(status.modelPath)===m.file.toLowerCase())return {label:'Default'};
 const ref=models.find(r=>String(r.path||'').toLowerCase()===String(m.path||'').toLowerCase());
 return ref?{op:'select',id:ref.id,label:'Use as default'}:{op:'import',path:m.path,label:'Add to models'};
}
// Catalog filters: what runs here first, then what the model can do.
export const CATALOG_FILTERS=[['fits','Fits this PC'],['vision','Reads images'],['reasoning','Reasoning'],['coding','Coding'],['images','Makes images'],['voice','Voice'],['all','All']];
const CAPS={vision:['Reads images',Eye],reasoning:['Thinks before answering',Brain],coding:['Good at code',Code],hearing:['Hears speech',Ear],voice:['Voice input',Mic],image:['Makes images',ImageIcon]};
export function catalogRows(models=[],filter='fits',words=''){
 const keep=m=>filter==='all'?true:filter==='fits'?m.fits!==false:filter==='images'?m.kind==='image':filter==='voice'?(m.kind==='voice'||(m.caps||[]).includes('hearing')):(m.caps||[]).includes(filter);
 const q=words.trim().toLowerCase();
 // This PC's own picks first, then installed, then what runs best here, then the larger (more capable) one.
 const rank={gpu:0,hybrid:1,cpu:2,'too-large':3};
 return models.filter(m=>keep(m)&&(!q||`${m.name} ${m.blurb} ${m.file}`.toLowerCase().includes(q))).sort((a,b)=>(!!b.recommended-!!a.recommended)||(b.installed-a.installed)||((rank[a.fit?.level]??1)-(rank[b.fit?.level]??1))||(b.bytes-a.bytes));
}
export function PcLine({info}){
 const {hardware:hw,tier}=info,ram=hw.ram||{};
 return <section className="model-pc" aria-label="This PC">
  <dl><div><dt>Graphics</dt><dd>{gpuSummary(hw.gpus)}</dd></div><div><dt>Memory</dt><dd>{ram.total?gib(ram.total):'Unknown'}</dd></div><div><dt>Processor</dt><dd>{hw.cpu?.name}{hw.cpu?.cores?` · ${hw.cpu.cores} cores`:''}</dd></div><div><dt>Free disk</dt><dd>{hw.disk?.free!=null?gib(hw.disk.free):'Unknown'}</dd></div><div><dt>Chat runs on</dt><dd>{tier.engine}</dd></div></dl>
  {tier.needsNvidiaPack&&<p className="models-hint">This PC has an NVIDIA graphics card, but some of Offline Studio’s files for it are missing, so models run on the processor. Download Offline Studio again and replace its folder (your chats and settings are kept) to use the graphics card.</p>}
  {tier.needsCpuEngine&&<p className="models-hint">This processor has no AVX2, which the built-in chat engine needs. Download “AMD and Intel graphics support” below: it also runs chat on older processors.</p>}
 </section>;
}
export function Catalog({info,models=[],status={},settings={},disabled,onRun,jobs=[],act,onError}){
 const [filter,setFilter]=useState('fits'),[words,setWords]=useState('');
 const rows=catalogRows(info.models,filter,words);
 const add=async m=>{if(m.fit?.level==='too-large'&&!await confirmTooLarge(m.name))return;try{await act({op:'add',id:m.id})}catch(e){onError?.(e.message)}};
 return <section aria-label="Model catalog">
  <div className="models-section-head"><h2>Model catalog</h2><label className="models-search is-small"><Search size={15} aria-hidden="true"/><input type="search" aria-label="Search the catalog" placeholder="Search" value={words} onChange={e=>setWords(e.target.value)}/></label></div>
  <div className="model-catalog-filters" role="group" aria-label="Show models">{CATALOG_FILTERS.map(([id,label])=><button type="button" key={id} className={"model-filter"+(filter===id?" is-active":"")} aria-pressed={filter===id} onClick={()=>setFilter(id)}>{label}</button>)}</div>
  {!rows.length&&<p className="models-hint">No models in this group.</p>}
  <ul className="model-rows">{rows.map(m=>{const a=recommendationAction(m,{models,status,voice:settings.voice_model_path,image:settings.flux_model}),job=jobs.find(j=>j.key===m.id&&unfinished(j));return <li className="model-row" key={m.id}><div className="model-row-head">
   <KindIcon kind={m.kind}/>
   <div className="model-row-main"><span className="model-rec-title"><strong>{m.name}</strong>{m.recommended&&<span className="model-rec-badge">Best for this PC</span>}{(m.caps||[]).map(c=>CAPS[c]&&<span key={c} role="img" className="model-cap" title={CAPS[c][0]} aria-label={CAPS[c][0]}>{React.createElement(CAPS[c][1],{size:13,'aria-hidden':true})}</span>)}</span>
    <small>{m.blurb}</small>
    {job?<InlineJob job={job} act={act} onError={onError}/>:<span className="model-row-tags"><span className="model-row-size">{m.installed?(m.extrasMissing?.length?`On this PC, ${size(m.downloadBytes)} to add`:`${size(m.bytes)} · on this PC`):`${size(m.downloadBytes||m.bytes)} from ${m.source}`}</span>{m.fit?<Fit fit={m.fit}/>:!m.fits&&<span className="model-fit is-too-large">May be too large for this PC</span>}</span>}
   </div>
   {!job&&(a.op?<button type="button" className={a.op==='download'?'primary-button':'secondary-button'} disabled={a.op!=='download'&&disabled} aria-label={`${a.label}: ${m.name}`} onClick={()=>a.op==='download'?add(m):onRun({operation:a.op,id:a.id||m.id,...(a.path?{path:a.path}:{})})}>{a.label}</button>:<span className="feature-state">{/^(In use|Default|Installed)$/.test(a.label)&&<Check size={14} aria-hidden="true"/>}{a.label}</span>)}
  </div></li>})}</ul>
 </section>;
}
// A failed refresh must retain the last successful registry for this bridge.
const registryCache=new WeakMap();
const DONE={remove:'Removed from the list. The model file is still on this PC.',import:'Added. Choose “Use as default” to chat with it.',load:'Model loaded.',unload:'Model unloaded.',select:'New chats use this model now.',useVoice:'Voice input now uses this model.',useAssistant:'Live Voice and the Assistant now use this model.',useImages:'New pictures use this model now.'};
const ROLE_LABEL={chat:'Default for chat',assistant:'Live Voice and Assistant',voice:'Voice input',images:'Images'};
export const TABS=[['discover','Discover'],['hub','Hugging Face'],['installed','On this PC'],['downloads','Downloads']];

export function ModelManager({bridge,busy,onSelection,onHealth,openTab}){
 const [models,setModels]=useState([]),[query,setQuery]=useState(''),[running,setRunning]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[status,setStatus]=useState({}),[details,setDetails]=useState(''),[fit,setFit]=useState({});
 const [tab,setTab]=useState(openTab?.tab||'discover');
 const {jobs,act}=useDownloads(bridge),openJobs=jobs.filter(unfinished).length;
 const active=useRef(true),pending=useRef(''),gen=useRef(0);
 const [loaded,setLoaded]=useState(false);
 const [discovered,setDiscovered]=useState([]);
 const [pc,setPc]=useState(null),[settings,setSettings]=useState({});
 const request=async args=>workspaceCall(bridge,'modelLibrary',args,id=>{pending.current=id;setRunning(id)});
 // Reads that follow a download or a deletion run beside whatever else is going on, so they never touch `running`.
 const read=async args=>workspaceCall(bridge,'modelLibrary',args);
 const readPc=async()=>{const g=gen.current;try{const r=await read({operation:'hardware'});const s=parse(await call(bridge,'getSettings'));if(active.current&&g===gen.current){setPc(r.value);setSettings(s)}}catch{}};
 useEffect(()=>{active.current=true;return()=>{active.current=false}},[]);
 useEffect(()=>{if(openTab?.tab)setTab(openTab.tab)},[openTab]);
 // A new bridge supersedes every read still in flight for the previous one.
 useEffect(()=>{gen.current++;return()=>{gen.current++}},[bridge]);
 const refresh=async(how=request)=>{const g=gen.current;const result=await how({operation:'list'});if(active.current&&g===gen.current){const value=result.value;if(!Array.isArray(value?.models)||!value.status)throw new Error('The model list could not be read.');registryCache.set(bridge,value);setModels(value.models);setStatus(value.status);setLoaded(true);onHealth?.(value.status)}};
 // One source of truth: live modelHealth pushes (load/unload/memory guard) update this page too.
 useEffect(()=>{const receive=raw=>{const e=parse(raw);if(e.type==='workspaceProgress'&&e.requestId===pending.current)setNotice(e.message);if(e.type==='modelHealth'&&e.status&&typeof e.status==='object')setStatus(s=>({...s,...e.status}));if(e.type==='modelsChanged'){refresh(read).catch(()=>{});readPc()}};bridge?.event?.connect(receive);return()=>{try{bridge?.event?.disconnect(receive)}catch{}}},[bridge]);
 const run=async args=>{
  if(running||(busy&&args.operation!=='list'))return;
  const op=args.operation;setRunning('starting');setError('');setNotice('');
  try{if(op==='list'){await refresh();await readPc();return;}
   const r=await request(args);
   if(op==='discover'){setDiscovered(r.value.paths);setNotice(!r.value.paths.length?'No model files in that folder.':r.value.truncated?'Showing the first files found. Choose a smaller folder to see the rest.':`Found ${r.value.paths.length} model ${r.value.paths.length===1?'file':'files'}.`)}
   else if(op==='estimate')setFit(old=>({...old,[args.id]:r.value}));
   else{if(op==='select')onSelection?.(parse(await call(bridge,'getSettings')));await refresh();await readPc();setNotice(DONE[op]||'')}
   return r.value;
  }catch(e){if(active.current)setError(e.message)}finally{pending.current='';if(active.current)setRunning('')}
 };
 // "Use" for a chat model file that may not be in the list yet: add it, then choose it.
 const use=async(m,op)=>{if(running||busy)throw new Error('A model is answering. Try again when it finishes.');if(op!=='useChat')return run({operation:op,id:m.id});
  setRunning('starting');setError('');setNotice('');
  try{const ref=await request({operation:'import',path:m.path});await request({operation:'select',id:ref.value.id});onSelection?.(parse(await call(bridge,'getSettings')));await refresh();await readPc();setNotice(DONE.select)}
  catch(e){if(active.current)setError(e.message)}finally{pending.current='';if(active.current)setRunning('')}};
 const remove=async f=>{
  if(!await confirmDialog(`${f.name} (${size(f.bytes)}${f.parts>1?`, ${f.parts} files`:''}) moves to the Recycle Bin.${f.uses.length?' It is in use now, so choose another model afterwards.':''} Your chats are kept.`,{title:'Delete this model?',confirmLabel:'Delete',danger:true}))return;
  setError('');setNotice('');
  try{const r=await downloadRequest(bridge,{op:'delete',path:f.path});setNotice(`Deleted ${f.name}. Empty the Recycle Bin to free ${size(r.bytes)}.`)}catch(e){setError(e.message)}
  await Promise.allSettled([refresh(read),readPc()]);
 };
 useEffect(()=>{if(!bridge?.getModelLibraryVersion)return;const cached=registryCache.get(bridge);if(cached){setModels(cached.models);setStatus(cached.status);setLoaded(true)}setRunning('starting');refresh().then(readPc).catch(e=>active.current&&setError(e.message)).finally(()=>{pending.current='';if(active.current)setRunning('')})},[bridge]);
 const browse=async()=>{const selected=parse(await call(bridge,'choosePath','file'));if(selected?.path)run({operation:'import',path:selected.path})};
 if(!bridge?.getModelLibraryVersion)return <section className="model-manager"><p>This version of the app does not provide the model library. Update Offline Studio to use it.</p></section>;
 const match=text=>String(text).toLowerCase().includes(query.trim().toLowerCase()),same=(a,b)=>!!a&&String(a).toLowerCase()===String(b||'').toLowerCase();
 const files=pc?.files||[],visible=models.filter(m=>match(m.name+' '+m.path+' '+m.architecture)),others=files.filter(f=>!models.some(m=>same(m.path,f.path))&&match(f.name+' '+f.file));
 const loadedNow=status.runtimeLoaded??status.loaded,blocked=!!running||busy;
 const keys=e=>{const step=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;if(!step)return;e.preventDefault();const next=TABS[(TABS.findIndex(([id])=>id===tab)+step+TABS.length)%TABS.length][0];setTab(next);e.currentTarget.querySelector(`[data-tab="${next}"]`)?.focus()};
 return <section className="model-manager" aria-label="Model Manager" aria-busy={!!running}>
  <div className="models-tabs" role="tablist" aria-label="Models" onKeyDown={keys}>{TABS.map(([id,label])=><button type="button" role="tab" key={id} data-tab={id} aria-selected={tab===id} tabIndex={tab===id?0:-1} onClick={()=>setTab(id)}>{label}{id==='downloads'&&openJobs>0&&<span className="models-count">{openJobs}</span>}</button>)}</div>
  {running&&notice&&<div className="model-manager-feedback" role="status"><span>{notice}</span><button type="button" onClick={()=>bridge?.cancelWorkspace?.(pending.current)}>Cancel</button></div>}
  {!running&&notice&&<p className="models-notice" role="status"><Check size={14} aria-hidden="true"/>{notice}</p>}
  {busy&&(tab==='discover'||tab==='installed')&&<p className="models-hint">A model is working. You can browse and download; switching models waits until it finishes.</p>}
  {error&&<p className="settings-feedback is-error" role="alert">{error} {loaded?'':'Choose Refresh under “On this PC” to try again.'}</p>}
  {tab==='discover'&&(pc?<>
   <PcLine info={pc}/>
   <FeatureSetup info={pc} settings={settings} jobs={jobs} act={act} onUse={use}/>
   <Catalog info={pc} models={models} status={status} settings={settings} disabled={blocked} onRun={run} jobs={jobs} act={act} onError={setError}/>
   <button type="button" className="models-more" onClick={()=>setTab('hub')}><Search size={16} aria-hidden="true"/><span><strong>Looking for another model?</strong><small>Browse everything on Hugging Face that this PC can run.</small></span></button>
  </>:!error&&<div className="list-skeleton hub-skeleton" aria-label="Looking at this computer">{Array.from({length:6},(_,i)=><span key={i} className="skeleton-row"/>)}</div>)}
  {tab==='hub'&&<HubBrowser bridge={bridge} jobs={jobs} act={act}/>}
  {tab==='downloads'&&<DownloadsPanel jobs={jobs} act={act} onError={setError} onDiscover={()=>setTab('discover')}/>}
  {tab==='installed'&&<>
   <div className="model-manager-toolbar"><button type="button" className="secondary-button" disabled={blocked} onClick={browse}>Add a model file</button><button type="button" className="secondary-button" disabled={blocked} onClick={async()=>{const result=parse(await call(bridge,'choosePath','directory'));if(result?.path)run({operation:'discover',directory:result.path})}}>Find in folder</button><button type="button" className="secondary-button" disabled={!!running} onClick={()=>run({operation:'list'})}>Refresh</button>{loadedNow?<button type="button" className="secondary-button" disabled={blocked} title="Free the memory used by the loaded model" onClick={()=>run({operation:'unload'})}>Unload model</button>:<button type="button" className="secondary-button" disabled={blocked||!status.modelExists||!status.runtimePresent} title="Load the default model now so the first answer starts faster" onClick={()=>run({operation:'load'})}>Load default</button>}
    <label className="models-search is-small"><Search size={15} aria-hidden="true"/><input type="search" aria-label="Search installed models" placeholder="Search" value={query} onChange={e=>setQuery(e.target.value)}/></label></div>
   <p className="models-hint" role="status">Default: {status.modelName?formatModelName(status.modelName).name:(loaded?'No model selected':'Reading…')}{' · '}Loaded: {loadedNow?formatModelName(status.runtimeModelName||status.modelName||'').name:'None'}{files.length?` · ${size(files.reduce((n,f)=>n+f.bytes,0))} of models`:''}{pc?.hardware?.disk?.free!=null?` · ${gib(pc.hardware.disk.free)} free`:''}</p>
   {!!discovered.length&&<details className="model-manager-discovery" open><summary>{discovered.length} model {discovered.length===1?'file':'files'} found</summary>{discovered.map(path=><div className="model-manager-path" key={path}>{path} <button type="button" className="secondary-button" disabled={blocked} onClick={()=>run({operation:'import',path})}>Add</button></div>)}</details>}
   {loaded&&!error&&!models.length&&!files.length&&!running&&<div className="models-empty"><strong>No models on this PC yet</strong><p>Download one that suits this PC, or add a GGUF file you already have.</p><button type="button" className="primary-button" onClick={()=>setTab('discover')}>Find a model</button>{status.modelPath&&<button type="button" className="secondary-button" disabled={busy} onClick={()=>run({operation:'import',path:status.modelPath})}>Add the current model file</button>}</div>}
   <ul className="model-rows">{visible.map(m=>{
    const isLoaded=Boolean(loadedNow&&same(status.runtimeModelPath||status.modelPath,m.path)),isDefault=same(status.modelPath,m.path),file=files.find(f=>same(f.path,m.path)),name=formatModelName(m.name).name,envelope=fit[m.id]?.cpuEnvelopeBytes,extra=(file?.uses||[]).filter(u=>u!=='chat');
    return <li className={`model-row model-manager-item ${isLoaded?'is-active-runtime':''} ${isDefault?'is-default-selection':''}`} key={m.id}><div className="model-row-head">
     <KindIcon kind="chat"/>
     <div className="model-row-main"><span className="model-rec-title"><strong>{name}</strong>{modelCapabilities(m).map(([id,label,Icon])=><span key={id} role="img" className="model-cap" title={label} aria-label={label}><Icon size={13} aria-hidden="true"/></span>)}</span>
      <small>{modelBlurb(m)} · {size(file?.bytes||m.fileBytes)}{m.quantizationLabel?` · ${m.quantizationLabel}`:''}{extra.length?` · ${extra.map(u=>ROLE_LABEL[u]).join(', ')}`:''}</small></div>
     <span className={`model-state-label is-${isLoaded?'loaded':m.fileState==='present'?'ready':'missing'}`}><span className="model-state-dot" aria-hidden="true"/>{isLoaded?'Loaded':m.fileState==='present'?'Ready':friendlyState(m.fileState)}</span>
     <div className="model-row-actions">{extra.includes('assistant')&&!isDefault&&<button type="button" className="text-action" disabled={blocked} title="Live Voice and the Assistant use the chat model again, so only one model is loaded" onClick={()=>run({operation:'useAssistant',id:''})}>Use the chat model for voice</button>}{isDefault?<span className="feature-state" aria-label={`${name} is the default model`}><Check size={14} aria-hidden="true"/>Default</span>:<button type="button" className="secondary-button" disabled={blocked||!m.selectable||m.fileState!=='present'} onClick={()=>run({operation:'select',id:m.id})}>Use as default</button>}
      <button type="button" className="text-action" onClick={()=>setDetails(details===m.id?'':m.id)} aria-expanded={details===m.id}>Details</button>
      {file?<button type="button" className="dl-icon" disabled={blocked} title="Delete this model" aria-label={`Delete ${name}`} onClick={()=>remove({...file,name})}><Trash2 size={15} aria-hidden="true"/></button>
       :<button type="button" className="text-action" disabled={blocked} onClick={async()=>{if(await confirmDialog('The model file stays where it is; only this entry leaves the list.',{title:'Remove from the list?',confirmLabel:'Remove'}))run({operation:'remove',id:m.id})}}>Remove</button>}</div></div>
     {details===m.id&&<div className="model-row-details"><p className="model-manager-path" title={m.path}>{m.path}</p><dl className="model-manager-details"><dt>Family</dt><dd>{m.architecture}</dd><dt>Reads at most</dt><dd>{m.contextMetadata?`${m.contextMetadata.toLocaleString()} tokens`:'Unknown'}</dd>{m.executionVerified?.length?<><dt>Checked here</dt><dd>{m.executionVerified.join(', ')}</dd></>:null}{m.selectionWarning?<><dt>Note</dt><dd>{m.selectionWarning}</dd></>:null}</dl>
      <button type="button" className="secondary-button" disabled={blocked||!m.selectable||m.fileState!=='present'} onClick={()=>run({operation:'estimate',id:m.id,context:2048})}>Estimate memory</button>
      {fit[m.id]&&<p className="models-hint" role="status">{envelope?`Needs about ${gib(envelope)} of memory on the processor alone.`:'The memory need is unknown for this model family.'}{fit[m.id].cpuLikelyFits===false?' That is more than is free now.':''}</p>}</div>}
    </li>})}
    {others.map(f=>{const entry=pc.models.find(m=>m.file===f.file);return <li className="model-row" key={f.path}><div className="model-row-head"><KindIcon kind={f.kind}/><div className="model-row-main"><strong>{f.kind==='chat'?formatModelName(f.name).name:f.name}</strong><small>{f.kind==='image'?'Makes images':f.kind==='voice'?'Turns speech into text':'Chat model'} · {size(f.bytes)}</small></div>
     <div className="model-row-actions">{f.uses.length?<span className="feature-state"><Check size={14} aria-hidden="true"/>{f.uses.map(u=>ROLE_LABEL[u]).join(', ')}</span>:f.kind==='chat'?<button type="button" className="secondary-button" disabled={blocked} onClick={()=>run({operation:'import',path:f.path})}>Add to the list</button>:f.kind==='image'&&f.usable?<button type="button" className="secondary-button" disabled={blocked} onClick={()=>run({operation:'useImages',path:f.path})}>Use for images</button>:f.kind==='voice'&&entry?<button type="button" className="secondary-button" disabled={blocked} onClick={()=>run({operation:'useVoice',id:entry.id})}>Use for voice</button>:null}
      <button type="button" className="dl-icon" disabled={blocked} title="Delete this model" aria-label={`Delete ${f.name}`} onClick={()=>remove(f)}><Trash2 size={15} aria-hidden="true"/></button></div></div></li>})}</ul>
  </>}
 </section>
}
