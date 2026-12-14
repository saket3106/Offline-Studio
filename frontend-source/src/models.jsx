import {formatModelName,friendlyState} from "./uiLogic.js";
import {confirmDialog} from "./appDialogs.jsx";
import React,{useEffect,useRef,useState} from 'react';
import {Cpu,HardDrive,ArrowDownToLine,MessageSquare,Eye,Brain,Check,Code,Ear,Mic,Gauge} from 'lucide-react';
import {workspaceCall} from './workspaceCore.jsx';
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
 if(m.extrasMissing?.length)return m.enoughDisk?{op:'download',label:`Add ${m.extrasMissing.join(' and ')} part`}:{label:'Not enough disk space'};
 if(m.kind==='voice')return base(voice)===m.file.toLowerCase()?{label:'In use'}:{op:'useVoice',label:'Use for voice'};
 if(m.kind==='engine')return {label:'Installed'};
 if(base(status.modelPath)===m.file.toLowerCase())return {label:'Default'};
 const ref=models.find(r=>String(r.path||'').toLowerCase()===String(m.path||'').toLowerCase());
 return ref?{op:'select',id:ref.id,label:'Use as default'}:{op:'import',path:m.path,label:'Add to models'};
}
// Catalog filters: what the model can do, plus the PC's own picks first.
export const CATALOG_FILTERS=[['recommended','Recommended'],['all','All'],['vision','Reads images'],['reasoning','Reasoning'],['coding','Coding'],['voice','Voice']];
const CAPS={vision:['Reads images',Eye],reasoning:['Thinks before answering',Brain],coding:['Good at code',Code],hearing:['Hears speech',Ear],voice:['Voice input',Mic]};
export function catalogRows(models=[],filter='recommended'){
 const keep=m=>filter==='all'?true:filter==='recommended'?m.recommended:filter==='voice'?(m.kind==='voice'||(m.caps||[]).includes('hearing')):(m.caps||[]).includes(filter);
 // Installed first, then what fits this PC best, then size: the first row is the one to pick.
 const rank={gpu:0,hybrid:1,cpu:2,'too-large':3};
 return models.filter(keep).sort((a,b)=>(b.installed-a.installed)||((rank[a.fit?.level]??1)-(rank[b.fit?.level]??1))||(a.bytes-b.bytes));
}
export function downloadPercent(text=''){const m=/Downloading .*?(\d{1,3})%/.exec(String(text));return m?Math.min(100,Number(m[1])):null;}
export function HardwarePanel({info,models,status,voice,disabled,onRun,progress='',downloading=''}){
 const [filter,setFilter]=useState('recommended');
 if(!info)return null;
 const {hardware:hw,tier}=info,ram=hw.ram||{},rows=catalogRows(info.models,filter),percent=downloadPercent(progress);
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
   {tier.needsNvidiaPack&&<p className="model-manager-guidance">This PC has an NVIDIA graphics card, but some of Offline Studio’s files for it are missing, so models run on the processor. Download Offline Studio again and replace its folder (your chats and settings are kept) to use the graphics card.</p>}
   {tier.needsCpuEngine&&<p className="model-manager-guidance">This processor has no AVX2, which the built-in chat engine needs. Download “AMD and Intel graphics support” below: it also runs chat on older processors.</p>}
   <p className="model-manager-guidance">{tier.image.reason}</p>
  </section>
  <section className="model-recommended" aria-label="Recommended for this PC">
   <div className="model-pc-head"><strong>Model catalog</strong><span>Sizes and checksums are the publishers' own</span></div>
   <div className="model-catalog-filters" role="group" aria-label="Show models">{CATALOG_FILTERS.map(([id,label])=><button type="button" key={id} className={"model-filter"+(filter===id?" is-active":"")} aria-pressed={filter===id} onClick={()=>setFilter(id)}>{label}</button>)}</div>
   {!rows.length&&<p className="model-manager-guidance">No models in this group.</p>}
   {rows.map(m=>{const a=recommendationAction(m,{models,status,voice}),active=downloading===m.id;return <div className="model-rec-row" key={m.id}>
    <div className="model-name-group">
     <span className="model-rec-title"><strong>{m.name}</strong>{m.recommended&&filter!=='recommended'&&<span className="model-rec-badge">For this PC</span>}{(m.caps||[]).map(c=>CAPS[c]&&<span key={c} role="img" className="model-cap" title={CAPS[c][0]} aria-label={CAPS[c][0]}>{React.createElement(CAPS[c][1],{size:13,'aria-hidden':true})}</span>)}</span>
     <small className="model-blurb">{m.blurb}</small>
     <small className="model-manager-meta">{gib(m.bytes)}{m.installed?(m.extrasMissing?.length?` · on this PC, ${m.extrasMissing.join(' and ')} part ${gib(m.downloadBytes)} to add`:' · on this PC'):` · ${gib(m.downloadBytes||m.bytes)} download from ${m.source}`}</small>
     {m.fit?<small className={"model-fit is-"+m.fit.level}><Gauge size={12} aria-hidden="true"/>{m.fit.label}{m.fit.speed?` · ${m.fit.speed}`:''}{m.moe&&m.fit.level!=='too-large'?' (mixture of experts)':''}</small>:!m.fits&&<small className="model-fit is-too-large">May be too large for this PC</small>}
     {active&&percent!=null&&<div className="model-download-progress" role="progressbar" aria-label={`Downloading ${m.name}`} aria-valuemin={0} aria-valuemax={100} aria-valuenow={percent}><span style={{width:percent+'%'}}/></div>}
    </div>
    {a.op?<button type="button" className={a.op==='download'?'primary-button':'secondary-button'} disabled={disabled} title={a.op==='download'&&m.fit?.level==='too-large'?'This model probably needs more memory than this PC has.':undefined} onClick={()=>onRun({operation:a.op,id:a.id||m.id,...(a.path?{path:a.path}:{})})}>{active?'Downloading…':a.label}</button>:<span className="model-state-label is-ready"><span className="model-state-dot" aria-hidden="true"/>{a.label}</span>}
   </div>})}
  </section>
 </>;
}
// A failed refresh must retain the last successful registry for this bridge.
const registryCache=new WeakMap();

export function externalScanNotice(found){
  const rows=found?.models||[];const chat=rows.filter(m=>m.kind==='chat');
  if(!rows.length)return 'No Ollama or LM Studio models were found on this PC.';
  const apps=[...new Set(rows.map(m=>m.source))].join(' and ');
  return `Found ${chat.length} chat ${chat.length===1?'model':'models'} in ${apps}. Use one in place: nothing is copied, and the other app keeps working with it.`;
}
// Ollama and LM Studio models used where they are (owner 2026-12-14): a reference to the file, never a copy.
export function ExternalModels({found,disabled,onAdd}){
  const rows=found?.models||[];
  return <section className="external-models" aria-label="Models from Ollama and LM Studio">
    {!rows.length&&<p className="model-manager-guidance">Looked in {found?.ollamaFolder} and {(found?.lmstudioFolders||[]).join(', ')}.</p>}
    {rows.map(m=><div className="external-model" key={m.path}>
      <div className="external-model-name"><strong>{m.name}</strong><small>{m.source} · {gib(m.sizeBytes)}{m.architecture?` · ${m.architecture}`:''}{m.projector?' · reads images':''}</small></div>
      {m.kind!=='chat'?<span className="external-model-note">Picture model, not for chat</span>
        :m.added?<span className="external-model-note is-added"><Check size={14} aria-hidden="true"/> Added</span>
        :<button type="button" className="secondary-button" disabled={disabled} onClick={()=>onAdd(m)}>Use in place</button>}
    </div>)}
  </section>;
}
export function ModelManager({bridge,busy,onSelection,onHealth}){
 const [models,setModels]=useState([]),[query,setQuery]=useState(''),[running,setRunning]=useState(''),[error,setError]=useState(''),[notice,setNotice]=useState(''),[status,setStatus]=useState({}),[details,setDetails]=useState(''),[fit,setFit]=useState({});
 const active=useRef(true),pending=useRef(''),gen=useRef(0);
 const [loaded,setLoaded]=useState(false);
 const [discovered,setDiscovered]=useState([]);
 const [external,setExternal]=useState(null);
 const [pc,setPc]=useState(null),[voice,setVoice]=useState(''),[downloading,setDownloading]=useState('');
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
  setRunning('starting');setError('');setNotice('');if(args.operation==='download')setDownloading(args.id);
  try{if(args.operation==='list'){await refresh();return;}const r=await request(args);if(args.operation==='externalScan'){setExternal(r.value);setNotice(externalScanNotice(r.value))}
   else if(args.operation==='discover'){setDiscovered(r.value.paths);setNotice(r.value.truncated?'Discovery bounded; narrow the folder to see more files.':'Found local GGUF filenames. Import individually to inspect compatibility.')}
   else if(args.operation==='estimate')setFit(old=>({...old,[args.id]:r.value}));
   else if(args.operation==='download'||args.operation==='useVoice'){await refresh();await readPc();setNotice(args.operation==='download'?`Downloaded and verified ${r.value.name}.${r.value.reference?' Use as default to chat with it.':''}`:'Voice input now uses this model.')}
   else{if(args.operation==='select'){const settings=parse(await call(bridge,'getSettings'));onSelection?.(settings)}await refresh();setNotice(args.operation==='remove'?'Reference removed. Model files are preserved.':args.operation==='import'?(args.sourceApp?`Added from ${args.sourceApp}. The file stays where it is; nothing was copied.`:'Model reference imported. Native compatibility is not yet verified.'):args.operation==='load'?'Model loaded. This does not certify tool reliability.':args.operation==='unload'?'Model unloaded.':args.operation==='select'?'Default model selected. Conversations preserved.':'')}
  }catch(e){if(active.current)setError(e.message)}finally{pending.current='';if(active.current){setRunning('');setDownloading('')}}
 };
 useEffect(()=>{if(!bridge?.getModelLibraryVersion)return;const cached=registryCache.get(bridge);if(cached){setModels(cached.models);setStatus(cached.status);setLoaded(true)}setRunning('starting');refresh().then(readPc).catch(e=>active.current&&setError(e.message)).finally(()=>{pending.current='';if(active.current)setRunning('')})},[bridge]);
 const browse=async()=>{const selected=parse(await call(bridge,'choosePath','file'));if(selected?.path)run({operation:'import',path:selected.path})};
 const visible=models.filter(m=>(m.name+' '+m.path+' '+m.architecture).toLowerCase().includes(query.toLowerCase()));
 if(!bridge?.getModelLibraryVersion)return <section className="model-manager"><p>This application backend does not provide Model Manager. Keep using the existing Models &amp; chat settings until a matching backend update is installed.</p></section>;
 return <section className="model-manager" aria-label="Model Manager" aria-busy={!!running}>
  <div className="model-manager-toolbar"><button type="button" className="primary-button" disabled={!!running||busy} onClick={browse}>Add a model file</button><button type="button" className="secondary-button" disabled={!!running||busy} onClick={async()=>{const result=parse(await call(bridge,'choosePath','directory'));if(result?.path)run({operation:'discover',directory:result.path})}}>Find in folder</button><button type="button" className="secondary-button" disabled={!!running} title="List the models Ollama and LM Studio keep on this PC; they can be used where they are, without copying" onClick={()=>run({operation:'externalScan'})}>From Ollama &amp; LM Studio</button><button type="button" className="secondary-button" disabled={!!running} onClick={()=>run({operation:'list'})}>Refresh</button>{(status.runtimeLoaded??status.loaded)?<button type="button" className="secondary-button" disabled={!!running||busy} title="Free the memory used by the loaded model" onClick={()=>run({operation:'unload'})}>Unload model</button>:<button type="button" className="secondary-button" disabled={!!running||busy||!status.modelExists||!status.runtimePresent} title="Load the default model now so the first answer starts faster" onClick={()=>run({operation:'load'})}>Load default</button>}</div>
  <p className="model-manager-guidance" role="status">Default: {status.modelName?formatModelName(status.modelName).name:(loaded?'No model selected':'Reading registry…')}{' · '}Loaded: {(status.runtimeLoaded??status.loaded)?formatModelName(status.runtimeModelName||status.modelName||'').name:'None'}</p>
  <HardwarePanel info={pc} models={models} status={status} voice={voice} disabled={!!running||busy} onRun={run} progress={notice} downloading={downloading}/>
  <details className="model-compatibility-note"><summary>Compatibility & file safety</summary><p>Import references existing files; weights are never copied or deleted here. Metadata does not verify native, vision or Agent capabilities.</p></details>
  <input className="model-manager-search" aria-label="Search installed models" placeholder="Search models or paths…" value={query} onChange={e=>setQuery(e.target.value)}/>
  {(running||notice)&&<div className="model-manager-feedback" role="status"><span>{notice||'Reading local models…'}</span>{running&&<button type="button" onClick={()=>bridge?.cancelWorkspace?.(pending.current)}>Cancel</button>}</div>}
  {busy&&<p className="model-manager-guidance">A model task is active. Registry reads remain available; model changes wait until it finishes.</p>}
  {error&&<p className="settings-feedback is-error" role="alert">{error} {loaded?"Showing the last successful registry read.":"The registry could not be read. Use Refresh to retry."}</p>}
  {external&&<ExternalModels found={external} disabled={!!running||busy} onAdd={m=>run({operation:'import',path:m.path,sourceApp:m.source,sourceName:m.name}).then(()=>run({operation:'externalScan'}))}/>}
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
              {m.sourceApp&&<span className="model-source" title={`Used in place from ${m.sourceApp}${m.sourceName?` (${m.sourceName})`:''}; that app still owns the file`}>{m.sourceApp}</span>}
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
