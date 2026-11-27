import {formatModelName,friendlyState} from "./uiLogic.js";
import {confirmDialog} from "./appDialogs.jsx";
import React,{useEffect,useRef,useState} from 'react';
import {Cpu,HardDrive,ArrowDownToLine,MessageSquare,Eye,Brain,Check} from 'lucide-react';
import {workspaceCall} from './workspace.jsx';
const parse=v=>{try{return JSON.parse(v)??{}}catch{return {}}};
const call=(b,m,...a)=>new Promise(r=>b?.[m] ? b[m](...a,r):r(null));
const gib=n=>`${(n/1024**3).toFixed(1)} GB`;
// E5: a one-line plain description and capability icons for a model card.
export function modelBlurb(m={}){const t=(String(m.name||'')+' '+String(m.architecture||'')).toLowerCase();
 if(/vl\b|vision|llava|mmproj/.test(t))return 'Reads images and scanned pages';
 if(/gpt[-_ ]?oss/.test(t))return 'Reasoning with adjustable thinking effort';
 if(/qwen/.test(t))return 'Everyday chat, writing and reasoning';
 if(/llama|mistral|gemma|phi/.test(t))return 'General chat and writing';
 return 'Local chat model';}
export function modelCapabilities(m={}){const t=(String(m.name||'')+' '+String(m.architecture||'')).toLowerCase();
 return [['chat','Chat',MessageSquare],/vl\b|vision|llava/.test(t)&&['vision','Reads images',Eye],/gpt[-_ ]?oss|qwen3|r1|think/.test(t)&&['reasoning','Thinks before answering',Brain]].filter(Boolean);}
// Phase 2: this PC's hardware and the models that suit it. Downloads ask in a native dialog first.
const base=p=>String(p||'').split(/[\\/]/).pop().toLowerCase();
export function gpuSummary(gpus=[]){return gpus.length?gpus.map(g=>g.integrated?`${g.name} (built-in)`:`${g.name} · ${gib(g.vramBytes)}`).join(', '):'None found';}
export function recommendationAction(m,{models=[],status={},voice=''}={}){
 if(!m.installed)return m.enoughDisk?{op:'download',label:'Download'}:{label:'Not enough disk space'};
 if(m.kind==='voice')return base(voice)===m.file.toLowerCase()?{label:'In use'}:{op:'useVoice',label:'Use for voice'};
 if(m.kind==='engine')return {label:'Installed'};
 if(base(status.modelPath)===m.file.toLowerCase())return {label:'Default'};
 const ref=models.find(r=>String(r.path||'').toLowerCase()===String(m.path||'').toLowerCase());
 return ref?{op:'select',id:ref.id,label:'Use as default'}:{op:'import',path:m.path,label:'Add to models'};
}
export function HardwarePanel({info,models,status,voice,disabled,onRun}){
 const [all,setAll]=useState(false);
 if(!info)return null;
 const {hardware:hw,tier}=info,ram=hw.ram||{},rows=info.models.filter(m=>all||m.recommended);
 return <>
  <section className="model-pc" aria-label="This PC">
   <div className="model-pc-head"><strong>This PC</strong><span>{tier.label}</span></div>
   <dl className="model-manager-details model-pc-specs">
    <dt>Processor</dt><dd>{hw.cpu?.name} · {hw.cpu?.cores} cores</dd>
    <dt>Memory</dt><dd>{ram.total?`${gib(ram.total)} RAM${ram.available?` · ${gib(ram.available)} free`:''}`:'Unknown'}</dd>
    <dt>Graphics</dt><dd>{gpuSummary(hw.gpus)}</dd>
    <dt>Chat runs on</dt><dd>{tier.engine}</dd>
    <dt>Free disk</dt><dd>{hw.disk?.free!=null?gib(hw.disk.free):'Unknown'}</dd>
   </dl>
   <p className="model-manager-guidance">{tier.image.reason}</p>
  </section>
  <section className="model-recommended" aria-label="Recommended for this PC">
   <div className="model-pc-head"><strong>{all?'All models':'Recommended for this PC'}</strong><button type="button" className="secondary-button" onClick={()=>setAll(v=>!v)}>{all?'Show recommended':'Show all'}</button></div>
   {rows.map(m=>{const a=recommendationAction(m,{models,status,voice});return <div className="model-rec-row" key={m.id}>
    <div className="model-name-group"><strong>{m.name}</strong><small className="model-blurb">{m.blurb}</small><small className="model-manager-meta">{gib(m.bytes)} · {m.installed?'on this PC':`from ${m.source}`}{m.fits?'':' · may be too large for this PC'}</small></div>
    {a.op?<button type="button" className={a.op==='download'?'primary-button':'secondary-button'} disabled={disabled} onClick={()=>onRun({operation:a.op,id:a.id||m.id,...(a.path?{path:a.path}:{})})}>{a.label}</button>:<span className="model-state-label is-ready"><span className="model-state-dot" aria-hidden="true"/>{a.label}</span>}
   </div>})}
  </section>
 </>;
}
// A failed refresh must retain the last successful registry for this bridge.
const registryCache=new WeakMap();

export function ModelManager({bridge,busy,onSelection,onHealth}){
 const [models,setModels]=useState([]),[query,setQuery]=useState(''),[running,setRunning]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[status,setStatus]=useState({}),[details,setDetails]=useState(''),[fit,setFit]=useState({});
 const active=useRef(true),pending=useRef(''),gen=useRef(0);
 const [loaded,setLoaded]=useState(false);
 const [discovered,setDiscovered]=useState([]);
 const [pc,setPc]=useState(null),[voice,setVoice]=useState('');
 const readPc=async()=>{const g=gen.current;try{const r=await request({operation:'hardware'});const settings=parse(await call(bridge,'getSettings'));if(active.current&&g===gen.current){setPc(r.value);setVoice(settings.voice_model_path||'')}}catch{}};
 useEffect(()=>{active.current=true;return()=>{active.current=false}},[]);
 // A new bridge supersedes every read still in flight for the previous one.
 useEffect(()=>{gen.current++;return()=>{gen.current++}},[bridge]);
 // One source of truth: live modelHealth pushes (load/unload/memory guard) update this page too.
 useEffect(()=>{const receive=raw=>{const e=parse(raw);if(e.type==='workspaceProgress' && e.requestId===pending.current)setNotice(e.message);if(e.type==='modelHealth'&&e.status&&typeof e.status==='object')setStatus(s=>({...s,...e.status}))};bridge?.event?.connect(receive);return()=>{try{bridge?.event?.disconnect(receive)}catch{}}},[bridge]);
 const request=async args=>workspaceCall(bridge,'modelLibrary',args,id=>{pending.current=id;setRunning(id)});
 const refresh=async()=>{const g=gen.current;const result=await request({operation:'list'});if(active.current&&g===gen.current){const value=result.value;if(!Array.isArray(value?.models)||!value.status)throw new Error('The registry returned an invalid response. Retry the read.');registryCache.set(bridge,value);setModels(value.models);setStatus(value.status);setLoaded(true);onHealth?.(value.status)}};
 const run=async args=>{
  if(running || (busy && args.operation!=='list'))return;
  setRunning('starting');setError('');setNotice('');
  try{if(args.operation==='list'){await refresh();return;}const r=await request(args);if(args.operation==='discover'){setDiscovered(r.value.paths);setNotice(r.value.truncated?'Discovery bounded; narrow the folder to see more files.':'Found local GGUF filenames. Import individually to inspect compatibility.')}
   else if(args.operation==='estimate')setFit(old=>({...old,[args.id]:r.value}));
   else if(args.operation==='download'||args.operation==='useVoice'){await refresh();await readPc();setNotice(args.operation==='download'?`Downloaded and verified ${r.value.name}.`:'Voice input now uses this model.')}
   else{if(args.operation==='select'){const settings=parse(await call(bridge,'getSettings'));onSelection?.(settings)}await refresh();setNotice(args.operation==='remove'?'Reference removed. Model files are preserved.':args.operation==='import'?'Model reference imported. Native compatibility is not yet verified.':args.operation==='load'?'Model loaded. This does not certify tool reliability.':args.operation==='unload'?'Model unloaded.':args.operation==='select'?'Default model selected. Conversations preserved.':'')}
  }catch(e){if(active.current)setError(e.message)}finally{pending.current='';if(active.current)setRunning('')}
 };
 useEffect(()=>{if(!bridge?.getModelLibraryVersion)return;const cached=registryCache.get(bridge);if(cached){setModels(cached.models);setStatus(cached.status);setLoaded(true)}setRunning('starting');refresh().then(readPc).catch(e=>active.current&&setError(e.message)).finally(()=>{pending.current='';if(active.current)setRunning('')})},[bridge]);
 const browse=async()=>{const selected=parse(await call(bridge,'choosePath','file'));if(selected?.path)run({operation:'import',path:selected.path})};
 const visible=models.filter(m=>(m.name+' '+m.path+' '+m.architecture).toLowerCase().includes(query.toLowerCase()));
 if(!bridge?.getModelLibraryVersion)return <section className="model-manager"><p>This application backend does not provide Model Manager. Keep using the existing Models &amp; chat settings until a matching backend update is installed.</p></section>;
 return <section className="model-manager" aria-label="Model Manager" aria-busy={!!running}>
  <div className="model-manager-toolbar"><button type="button" className="primary-button" disabled={!!running||busy} onClick={browse}>Add a model file</button><button type="button" className="secondary-button" disabled={!!running||busy} onClick={async()=>{const result=parse(await call(bridge,'choosePath','directory'));if(result?.path)run({operation:'discover',directory:result.path})}}>Find in folder</button><button type="button" className="secondary-button" disabled={!!running} onClick={()=>run({operation:'list'})}>Refresh</button>{(status.runtimeLoaded??status.loaded)?<button type="button" className="secondary-button" disabled={!!running||busy} title="Free the memory used by the loaded model" onClick={()=>run({operation:'unload'})}>Unload model</button>:<button type="button" className="secondary-button" disabled={!!running||busy||!status.modelExists||!status.runtimePresent} title="Load the default model now so the first answer starts faster" onClick={()=>run({operation:'load'})}>Load default</button>}</div>
  <p className="model-manager-guidance" role="status">Default: {status.modelName?formatModelName(status.modelName).name:(loaded?'No model selected':'Reading registry…')}{' · '}Loaded: {(status.runtimeLoaded??status.loaded)?formatModelName(status.runtimeModelName||status.modelName||'').name:'None'}</p>
  <HardwarePanel info={pc} models={models} status={status} voice={voice} disabled={!!running||busy} onRun={run}/>
  <details className="model-compatibility-note"><summary>Compatibility & file safety</summary><p>Import references existing files; weights are never copied or deleted here. Metadata does not verify native, vision or Agent capabilities.</p></details>
  <input className="model-manager-search" aria-label="Search installed models" placeholder="Search models or paths…" value={query} onChange={e=>setQuery(e.target.value)}/>
  {(running||notice)&&<div className="model-manager-feedback" role="status"><span>{notice||'Reading local models…'}</span>{running&&<button type="button" onClick={()=>bridge?.cancelWorkspace?.(pending.current)}>Cancel</button>}</div>}
  {busy&&<p className="model-manager-guidance">A model task is active. Registry reads remain available; model changes wait until it finishes.</p>}
  {error&&<p className="settings-feedback is-error" role="alert">{error} {loaded?"Showing the last successful registry read.":"The registry could not be read. Use Refresh to retry."}</p>}
  {!!discovered.length&&<details className="model-manager-discovery"><summary>{discovered.length} discovered GGUF filenames</summary>{discovered.map(path=><div className="model-manager-path" key={path}>{path} <button type="button" className="secondary-button" disabled={!!running||busy} onClick={()=>run({operation:'import',path})}>Inspect and import</button></div>)}</details>}
  {loaded&&!error&&!models.length&&!running&&<div className="model-manager-empty"><strong>No model references imported</strong><p>Choose a local GGUF to inspect its architecture, template and hardware estimate.</p>{status.modelPath&&<button type="button" className="secondary-button" disabled={busy} onClick={()=>run({operation:'import',path:status.modelPath})}>Import current selection</button>}</div>}
  <div className="model-manager-list">{visible.map(m => {
    const isLoaded = Boolean((status.runtimeLoaded ?? status.loaded) && (status.runtimeModelPath || status.modelPath)?.toLowerCase() === m.path?.toLowerCase());
    const isDefault = Boolean(status.modelPath?.toLowerCase() === m.path?.toLowerCase());
    const envelope = fit[m.id]?.cpuEnvelopeBytes;
    return (
      <article className={`model-manager-item ${isLoaded ? 'is-active-runtime' : ''} ${isDefault ? 'is-default-selection' : ''}`} key={m.id}>
        <div className="model-manager-item-heading">
          <div className="model-name-group">
            <strong>{formatModelName(m.name).name}</strong>
            <div className="model-badges-group">
              <span className="model-size">{gib(m.fileBytes)}</span>
              {modelCapabilities(m).map(([id,label,Icon])=><span key={id} role="img" className="model-cap" title={label} aria-label={label}><Icon size={13} aria-hidden="true"/></span>)}
            </div>
            <small className="model-blurb">{modelBlurb(m)}</small>
          </div>
          <span className={`model-state-label is-${isLoaded?'loaded':m.fileState==='present'?'ready':'missing'}`}><span className="model-state-dot" aria-hidden="true"/>{isLoaded?'Loaded':m.fileState==='present'?'Ready':friendlyState(m.fileState)}</span>
        </div>
   
   <div className="model-manager-actions">{isDefault?<button type="button" className="primary-button is-current" disabled aria-label={`${formatModelName(m.name).name} is the default model`}>Default <Check size={14} aria-hidden="true"/></button>:<button type="button" className="primary-button" disabled={!!running||busy||!m.selectable||m.fileState!=='present'} onClick={()=>run({operation:'select',id:m.id})}>Use as default</button>}<button type="button" className="secondary-button" onClick={()=>setDetails(details===m.id?'':m.id)} aria-expanded={details===m.id}>Details</button>{details===m.id&&<><button type="button" className="secondary-button" disabled={!!running||busy||!m.selectable||m.fileState!=='present'} onClick={()=>run({operation:'estimate',id:m.id,context:2048})}>Hardware estimate</button><button type="button" className="secondary-button" disabled={!!running||busy} onClick={async()=>{if(await confirmDialog('The model file stays on disk; only this entry leaves Model Manager.',{title:'Remove model reference?',confirmLabel:'Remove'}))run({operation:'remove',id:m.id})}}>Remove reference</button></>}</div>
   {details===m.id&&<><div className="model-manager-meta">{m.architecture} · {m.quantizationLabel} · {gib(m.fileBytes)} file · {m.contextMetadata ? `${m.contextMetadata.toLocaleString()} declared context` : 'Context unknown'}{envelope?` · about ${gib(envelope)} of memory`:''}</div><p className="model-manager-path" title={m.path}>{m.path}</p><dl className="model-manager-details"><dt>Native capabilities verified</dt><dd>{m.executionVerified?.join(', ')||'None recorded for these exact inputs'}</dd><dt>Backend support</dt><dd>Not established for this exact binary</dd><dt>Selection</dt><dd>{m.selectionWarning}</dd><dt>Identity</dt><dd>Header and file observation only; tensor integrity unverified.</dd></dl></>}
   {fit[m.id]&&<p className="model-manager-fit" role="status">Advisory CPU envelope: {fit[m.id].cpuEnvelopeBytes?gib(fit[m.id].cpuEnvelopeBytes):'unknown for this allocation architecture'}. {fit[m.id].cpuLikelyFits===false?'Exceeds current free RAM. ':''}GPU/hybrid allocations require measured validation. This estimate does not authorize loading.</p>}
      </article>
    );
   })}</div>
 </section>
}
