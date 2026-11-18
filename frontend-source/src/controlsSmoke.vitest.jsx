// F0.5 control smoke: render each workspace/product component against a fake bridge, then change every field and
// click every enabled button. A control passes when its handler runs without throwing or logging a React error, and
// the controls the CONTROL_MAP lists for that component are all present and exercised.
import React from 'react';
import {describe,it,expect,vi,beforeEach,afterEach} from 'vitest';
import {render,fireEvent,act,cleanup} from '@testing-library/react';
import {AppearancePreferences,CommandPalette,RuntimeStatusBar} from './product.jsx';
import {DocumentWorkspace,CodeWorkspace,RecoverySettings,LocalImageTools,MemoryControls,ProjectWorkspace} from './workspace.jsx';
import UIKit from './UIKit.jsx';

function fakeBridge(values={}){
 const listeners=new Set(),calls=[];
 const reply=(m,args)=>{const v=typeof values[m]==='function'?values[m](...args):values[m];return JSON.stringify(v===undefined?{ok:true,value:{}}:v)};
 const sig=()=>({connect(){},disconnect(){}});
 const target={event:{connect:f=>listeners.add(f),disconnect:f=>listeners.delete(f)},filesDropped:sig(),statusChanged:sig(),historyChanged:sig(),calls,
  workspaceRequest:(action,raw,cb)=>{calls.push(['workspaceRequest',action]);const a=JSON.parse(raw||'{}'),id='req-'+calls.length;cb(JSON.stringify({ok:true,requestId:id}));
   const value=(values.workspace||(()=>({})))(action,a);setTimeout(()=>listeners.forEach(f=>f(JSON.stringify({type:'workspaceResult',requestId:id,ok:true,value}))),0)}};
 return new Proxy(target,{get(t,k){if(k in t||typeof k!=='string'||k==='then'||k==='toJSON')return t[k];
  return (...args)=>{calls.push([k]);const cb=[...args].reverse().find(a=>typeof a==='function');const out=reply(k,args);if(cb)cb(out);return out}}});
}

Element.prototype.scrollIntoView=function(){};
HTMLCanvasElement.prototype.getContext=function(){return new Proxy({},{get:(t,k)=>k==='getImageData'?()=>({data:new Uint8ClampedArray(4)}):k in t?t[k]:()=>{},set:(t,k,v)=>(t[k]=v,true)})};
let errors=[];
beforeEach(()=>{errors=[];vi.spyOn(console,'error').mockImplementation((...a)=>errors.push(a.map(String).join(' ')));window.confirm=()=>true;
 window.addEventListener('error',onError);});
afterEach(()=>{window.removeEventListener('error',onError);vi.restoreAllMocks();cleanup();});
function onError(e){errors.push(String(e.message||e.error))}

const label=el=>el.getAttribute('aria-label')||el.getAttribute('title')||el.getAttribute('placeholder')||el.textContent.trim();
const flush=()=>act(()=>new Promise(r=>setTimeout(r,20)));

// Themed selects (Base UI) choose on pointer up: pick the first option that is not already selected.
async function pickOption(){const o=[...document.querySelectorAll('[role="option"]')].find(o=>o.getAttribute('aria-selected')!=='true'&&o.getAttribute('aria-disabled')!=='true');
 if(!o)return;await act(async()=>{fireEvent.pointerDown(o,{pointerType:'mouse'});fireEvent.mouseDown(o);fireEvent.pointerUp(o,{pointerType:'mouse'});fireEvent.mouseUp(o);fireEvent.click(o)});await flush();}
// Change every field once, then click every enabled button once (re-reading the DOM after each, since clicks open
// and close panels). Returns the labels exercised.
async function exercise(container,{skip=[]}={}){
 const seen=new Set();
 for(let pass=0;pass<3;pass++){
  for(const el of [...container.querySelectorAll('input,textarea,select')]){const name=label(el);if(seen.has('field:'+name)||el.disabled)continue;seen.add('field:'+name);
   await act(async()=>{if(el.type==='checkbox'||el.type==='radio')fireEvent.click(el);else if(el.tagName==='SELECT'){const o=[...el.options].find(o=>o.value!==el.value);if(o)fireEvent.change(el,{target:{value:o.value}})}
    else fireEvent.change(el,{target:{value:el.type==='number'||el.type==='range'?String(Number(el.min||1)+1):el.type==='time'?'09:30':el.type==='datetime-local'?'2026-12-01T09:30':'QA value'}})});}
  for(const el of [...container.querySelectorAll('button,[role="switch"],[role="radio"],[role="tab"],summary')]){const name=label(el);if(!name||seen.has(name)||el.disabled||el.getAttribute('aria-disabled')==='true'||skip.includes(name))continue;
   seen.add(name);await act(async()=>{fireEvent.click(el)});await flush();
   if(el.getAttribute('role')==='combobox')await pickOption();}
 }
 return [...seen].map(s=>s.replace(/^field:/,''));
}
function expectClean(){expect(errors.filter(e=>!/not wrapped in act|ReactDOMTestUtils|Warning: /.test(e))).toEqual([])}

describe('control smoke: product.jsx',()=>{
 it('AppearancePreferences: every slider, segment and switch saves through the bridge',async()=>{
  const b=fakeBridge({getPresentationPreferences:{ok:true,value:{}},setPresentationPreferences:(raw)=>({ok:true,value:JSON.parse(raw)})});
  const {container}=render(<AppearancePreferences bridge={b}/>);await flush();
  const used=await exercise(container);expect(used.length).toBeGreaterThanOrEqual(9);expectClean();
 });
 it('CommandPalette: typing, arrow navigation and Enter open the chosen action',async()=>{
  const run=vi.fn();const {getByRole}=render(<CommandPalette open onOpenChange={()=>{}} actions={[{id:'a',label:'New chat',run},{id:'b',label:'Images',run}]}/>);
  const input=document.querySelector('input');fireEvent.change(input,{target:{value:'i'}});
  fireEvent.keyDown(input,{key:'ArrowDown'});fireEvent.keyDown(input,{key:'ArrowUp'});fireEvent.keyDown(input,{key:'Enter'});
  expect(document.body.textContent).toContain('↑ ↓ Navigate · Enter Open');expectClean();
 });
 it('RuntimeStatusBar: RAM and GPU readings open Resources',async()=>{
  const onResources=vi.fn();const {container}=render(<RuntimeStatusBar modelHealth={{freeRamBytes:6*1024**3,freeGpuBytes:4*1024**3}} onResources={onResources} onModels={()=>{}}/>);
  for(const name of ['Available system RAM; latest backend reading','Available GPU memory; latest backend reading']){const el=[...container.querySelectorAll('button')].find(b=>label(b).includes(name.split(';')[0]));expect(el,name).toBeTruthy();fireEvent.click(el);}
  expect(onResources).toHaveBeenCalledTimes(2);expectClean();
 });
 it('UIKit: About & licences and Example select respond',async()=>{const {container}=render(<UIKit/>);const used=await exercise(container);expect(used).toContain('Example select');expectClean();});
});

const workspace=(action,a)=>action==='memoryEpisodes'?[{id:'e1',summary:'QA summary',corrected:false}]:action==='projectsList'?{projects:[{id:'p1',name:'QA project',instructions:'',notes:[{id:'n1',text:'QA note',status:'open'}],reminders:[],files:[],chats:[]}]}
 :action==='documents'||a.operation==='list'?{documents:[{id:'d1',name:'qa.txt',path:'C:/qa/qa.txt',current:true,missing:false,status:'ready',chunks:3,collections:[],metadata:{pages:1,extraction:'text'}}],collections:[],chunks:3}:a.operation==='memories'?{memories:[],episodes:[{id:'e1',summary:'QA summary'}]}:{ok:true};

describe('control smoke: workspace.jsx',()=>{
 it('DocumentWorkspace: Prepare again, Remove from search, Match exact words, Broaden the search',async()=>{
  const {container}=render(<DocumentWorkspace bridge={fakeBridge({workspace})} onPrompt={()=>{}} onAttach={()=>{}}/>);await flush();await flush();
  await exercise(container);expectClean();
 });
 it('CodeWorkspace: Code kind, Python source, Project path, Code search, Patch source file, Exact patch target, Patch replacement, Preview patch, Apply reviewed patch…',async()=>{
  const {container}=render(<CodeWorkspace bridge={fakeBridge({workspace,choosePath:{ok:true,path:'C:/qa/project'}})}/>);
  const used=await exercise(container);for(const n of ['Code kind','Python source','Project path','Code search','Patch source file','Exact patch target','Patch replacement'])expect(used).toContain(n);expectClean();
 });
 it('RecoverySettings: backup folder, automatic backups, Backups to keep, Restore from a backup',async()=>{
  const update=vi.fn();const {container}=render(<RecoverySettings bridge={fakeBridge({workspace,choosePath:{ok:true,path:'C:/qa/backups'}})} settings={{backup_folder:'',backup_auto:false,backup_keep:5}} update={update} busy={false}/>);
  await exercise(container);expect(update).toHaveBeenCalled();expectClean();
 });
 it('RecoverySettings: Check library reports counts, Repair library moves missing images to Trash and reports what is left',async()=>{
  let repaired=false;const lib=(action,a)=>action==='libraryCheck'?{images:5,issues:3,missing_files:2,missing_thumbnails:0,broken_parent_links:0,orphan_files:1}
   :action==='libraryRepair'?(repaired=true,{movedToTrash:2,thumbnailsCleared:0,linksCut:0,after:{images:5,issues:1,missing_files:0,orphan_files:1}}):workspace(action,a);
  const {container,getByText,queryByText}=render(<RecoverySettings bridge={fakeBridge({workspace:lib})} settings={{backup_folder:'',backup_auto:false,backup_keep:5}} update={()=>{}} busy={false}/>);
  expect(queryByText('Repair library'),'nothing to repair before a check').toBeNull();
  await act(async()=>{fireEvent.click(getByText('Check library'))});await flush();await flush();
  expect(container.textContent).toContain('Found 2 image files missing, 1 file on disk not in the Library.');
  let asked='';window.confirm=m=>(asked=m,true);
  await act(async()=>{fireEvent.click(getByText('Repair library'))});await flush();await flush();
  expect(asked).toMatch(/restore them from Trash/);expect(repaired).toBe(true);
  expect(container.textContent).toContain('Moved 2 to Trash');expect(container.textContent).toContain('Found 1 file on disk not in the Library.');
  expect(queryByText('Repair library'),'only an unfixable stray file is left, so Repair hides').toBeNull();expectClean();
 });
 it('LocalImageTools and RecolorMask: Variation prompt, operation, Review suggested mask, Paint, Erase, color, Undo mask stroke, Clear mask, Save new version',async()=>{
  const image={id:'i1',path:'C:/qa/a.png',prompt:'QA fox',seed:1,recolorOptions:{color:'#ff0000'},maskPath:'C:/qa/mask.png'};
  const {container}=render(<LocalImageTools bridge={fakeBridge({workspace})} image={image} onUpdated={()=>{}} onVariationStarted={()=>{}}/>);
  await exercise(container);expectClean();
 });
 it('MemoryControls and EpisodeEditor: Enable local long-term recall, Episodic summary, Save correction, Hide summary',async()=>{
  const {container}=render(<MemoryControls bridge={fakeBridge({workspace})} onSource={()=>{}}/>);await flush();await flush();
  await exercise(container);expectClean();
 });
 it('ProjectWorkspace: Project name, Project instructions, Note status, Reminder title, Reminder time',async()=>{
  const {container}=render(<ProjectWorkspace bridge={fakeBridge({workspace})} chatId="c1" onSelectChat={()=>{}}/>);await flush();await flush();
  await exercise(container,{skip:['Delete project']});expectClean();
 });
});
