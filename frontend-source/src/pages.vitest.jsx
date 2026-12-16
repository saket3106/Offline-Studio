// E5: Library captions, Projects empty state, Knowledge menus, Assistant switch row.
import {pageSource} from './pageSource.testutil.js';
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,act,cleanup} from '@testing-library/react';
import {ProjectWorkspace} from './workspace.jsx';
import {libraryTitle,libraryMetaLine} from './presentation.js';
afterEach(cleanup);

function bridgeWith(handler){
  const listeners=new Set(),calls=[];
  const sig=()=>({connect(){},disconnect(){}});
  const target={event:{connect:f=>listeners.add(f),disconnect:f=>listeners.delete(f)},filesDropped:sig(),statusChanged:sig(),historyChanged:sig(),calls,
    workspaceRequest:(action,raw,cb)=>{const a=JSON.parse(raw||'{}'),id='r'+calls.length;calls.push([action,a]);cb(JSON.stringify({ok:true,requestId:id}));
      setTimeout(()=>listeners.forEach(f=>f(JSON.stringify({type:'workspaceResult',requestId:id,ok:true,value:handler(action,a)}))),0)}};
  return new Proxy(target,{get(t,k){if(k in t||typeof k!=='string'||k==='then')return t[k];return (...args)=>{const cb=[...args].reverse().find(x=>typeof x==='function');const out=JSON.stringify({ok:true,value:{}});if(cb)cb(out);return out}}});
}
const flush=()=>act(()=>new Promise(r=>setTimeout(r,10)));

describe('A project saves by itself',()=>{
  const open=async()=>{
    const list=[{id:'p1',name:'Kitchen',instructions:'',chatCount:0},{id:'p2',name:'Garden',instructions:'',chatCount:0}];
    const b=bridgeWith((action,a)=>action==='projectsList'?{projects:list.map(p=>({...p}))}:action==='projectSave'?{id:a.id}:{chats:[],notes:[],documents:[]});
    render(<ProjectWorkspace bridge={b} busy={false} onOpen={()=>{}}/>);await flush();await flush();
    const card=name=>[...document.querySelectorAll('.project-card')].find(x=>x.textContent.includes(name));
    if(!document.querySelector('.project-title-input')){fireEvent.click(card('Kitchen'));await flush();}
    return {b,card,title:()=>document.querySelector('.project-title-input'),saves:()=>b.calls.filter(c=>c[0]==='projectSave').map(c=>c[1])};
  };
  it('has no Save button and saves once the field is left',async()=>{
    const {title,saves}=await open();
    expect(screen.queryByText('Save project')).toBeNull();
    fireEvent.change(title(),{target:{value:'Kitchen plan'}});expect(saves()).toHaveLength(0);
    fireEvent.blur(title());await flush();
    expect(saves()).toEqual([expect.objectContaining({id:'p1',name:'Kitchen plan'})]);
    expect(screen.getByText('Saved')).toBeTruthy();
    fireEvent.blur(title());await flush();expect(saves()).toHaveLength(1);
  });
  it('an edit goes to the project it was typed in, also when another one is opened at once',async()=>{
    const {title,card,saves}=await open();
    fireEvent.change(title(),{target:{value:'Kitchen two'}});
    fireEvent.click(card('Garden'));await flush();await flush();
    expect(saves()).toEqual([expect.objectContaining({id:'p1',name:'Kitchen two'})]);
    expect(title().value).toBe('Garden');
  });
  it('never saves an empty name, and saves on leaving the page',async()=>{
    const {title,saves}=await open();
    fireEvent.change(title(),{target:{value:'  '}});fireEvent.blur(title());await flush();
    expect(saves()).toHaveLength(0);expect(screen.getByText('A project needs a name')).toBeTruthy();
    fireEvent.change(title(),{target:{value:'Kitchen three'}});cleanup();await flush();
    expect(saves()).toEqual([expect.objectContaining({id:'p1',name:'Kitchen three'})]);
  });
});

describe('A project with files',()=>{
  const open=async(answers={})=>{
    const b=bridgeWith((action,a)=>answers[action]?.(a)??(action==='projectsList'?{projects:[{id:'p1',name:'Lease',instructions:'',chatCount:1}]}:action==='projectDetails'?{chats:[],notes:[],documents:[],images:[],outputs:['C:/x/letter.docx'],files:[{path:'C:/x/lease.pdf',name:'lease.pdf',searchable:true}],research:[],brief:'Project: Lease'}:{deleted:true,chatsKept:1,restored:true,detached:true,attached:true,searchable:false,reason:'No selectable text'}));
    const toasts=[];const on=e=>toasts.push(e.detail);window.addEventListener('studio:toast',on);
    render(<ProjectWorkspace bridge={b}/>);await flush();await flush();await flush();
    return {b,toasts,did:name=>b.calls.filter(c=>c[0]===name).map(c=>c[1])};
  };
  it('deletes at once and Undo brings it back',async()=>{
    const {toasts,did}=await open();
    await act(async()=>{fireEvent.click(screen.getByText('Delete'));});await flush();await flush();
    expect(did('projectDelete')).toEqual([{id:'p1'}]);expect(toasts[0].text).toContain('1 chat kept');
    await act(async()=>{await toasts[0].action.run();});expect(did('projectRestore')).toEqual([{id:'p1'}]);
  });
  it('lists added files, removes one, and says when a file cannot be searched',async()=>{
    const {b,toasts,did}=await open();fireEvent.click(screen.getByText('Files (2)'));
    expect(screen.getByText('Chats here can read it')).toBeTruthy();expect(screen.getByText('letter.docx')).toBeTruthy();
    fireEvent.click(screen.getByLabelText('Remove lease.pdf from this project'));await flush();await flush();
    expect(did('projectDetach')).toEqual([{projectId:'p1',path:'C:/x/lease.pdf'}]);
    b.pickAttachment=(kind,cb)=>cb(JSON.stringify(['C:/x/scan.pdf']));
    fireEvent.click(screen.getByText('Add file'));await flush();await flush();await flush();
    expect(did('projectAttach')).toEqual([{projectId:'p1',path:'C:/x/scan.pdf'}]);expect(toasts.at(-1).text).toContain('No selectable text');
  });
  it('shows what its chats are told',async()=>{await open();fireEvent.click(screen.getByText('What chats know'));expect(screen.getByText('Project: Lease')).toBeTruthy();});
});

describe('Library captions',()=>{
  it('uses the stored title, else the first clause in sentence case, at most 40 characters',()=>{
    expect(libraryTitle({displayName:'Acrylic forest'})).toBe('Acrylic forest');
    expect(libraryTitle({userPrompt:'a red fox in snow, golden hour, 85mm'})).toBe('A red fox in snow');
    expect(libraryTitle({userPrompt:'x'.repeat(60)}).length).toBe(40);
    expect(libraryTitle({})).toBe('Image');
  });
  it('one muted line: resolution, kind, day',()=>{
    const now=new Date(2026,10,19,12).getTime();
    expect(libraryMetaLine({finalDimensions:'3840x2160',upscaled:true,created:now/1000},now)).toBe('4K · Upscaled · Today');
    expect(libraryMetaLine({finalDimensions:'1024x1024',parentId:3,created:(now-86400000)/1000},now)).toBe('1K · Edited · Yesterday');
  });
  it('the Library has no Refresh button and a New menu',()=>{
    const main=pageSource();
    expect(main).not.toMatch(/<span>Refresh<\/span>/);
    expect(main).toMatch(/className="library-new" label="New"/);
    expect(main).toMatch(/window\.addEventListener\('focus', onFocus\)/);
  });
});

describe('Projects empty state',()=>{
  it('one primary New project opens a dialog that creates the project',async()=>{
    let projects=[];
    const b=bridgeWith((action,a)=>{if(action==='projectsList')return {projects};if(action==='projectSave'){projects=[{id:'p9',name:a.name,instructions:a.instructions,chatCount:0}];return {id:'p9'};}return {};});
    render(<ProjectWorkspace bridge={b} chatId="" onSelectChat={()=>{}}/>);await flush();await flush();
    expect(screen.getByText('Start a project')).toBeTruthy();
    expect(screen.queryByLabelText('New project name')).toBeNull();
    expect(document.querySelectorAll('.template-card').length).toBe(3);
    fireEvent.click(screen.getAllByRole('button',{name:/New project/}).find(x=>x.closest('.project-empty-actions')));
    const dialog=screen.getByRole('dialog',{name:'New project'});
    const create=screen.getByRole('button',{name:'Create project'});expect(create.disabled).toBe(true);
    fireEvent.change(dialog.querySelector('input'),{target:{value:'QA kitchen'}});
    fireEvent.click(create);await flush();await flush();
    expect(b.calls.find(c=>c[0]==='projectSave')[1]).toMatchObject({id:'',name:'QA kitchen'});
    expect(screen.queryByRole('dialog',{name:'New project'})).toBeNull();
  });
  it('a saved project tells the sidebar; the sidebar does not reload projects on every view change',async()=>{
    let projects=[];const seen=vi.fn();window.addEventListener('studio:projects-changed',seen);
    const b=bridgeWith((action,a)=>{if(action==='projectsList')return {projects};if(action==='projectSave'){projects=[{id:'p9',name:a.name,instructions:'',chatCount:0}];return {id:'p9'};}return {};});
    render(<ProjectWorkspace bridge={b} chatId="" onSelectChat={()=>{}}/>);await flush();await flush();
    expect(seen).not.toHaveBeenCalled();
    fireEvent.click(screen.getAllByRole('button',{name:/New project/}).find(x=>x.closest('.project-empty-actions')));
    fireEvent.change(screen.getByRole('dialog',{name:'New project'}).querySelector('input'),{target:{value:'QA kitchen'}});
    fireEvent.click(screen.getByRole('button',{name:'Create project'}));await flush();await flush();
    expect(seen).toHaveBeenCalledTimes(1);window.removeEventListener('studio:projects-changed',seen);
    const main=pageSource();
    expect(main).toMatch(/useEffect\(\(\) => \{ loadSidebarProjects\(\); \}, \[loadSidebarProjects\]\);/);
  });
});

describe('Knowledge and Assistant',()=>{
  it('Knowledge uses shared tabs and Add / Index menus',()=>{
    const src=readFileSync('src/Intelligence.jsx','utf8');
    expect(src).toMatch(/<SlidingTabs className="knowledge-tabs"/);
    expect(src).toMatch(/<MenuButton primary label="Add"/);
    expect(src).toMatch(/<MenuButton label="Index"/);
    expect(src).not.toMatch(/<RefreshCw size=\{15\}\/>Refresh<\/button>/);
  });
});

describe('Settings de-engineering',()=>{
  it('advanced rows sit in a collapsed disclosure; Diagnostics holds the tests',async()=>{
    const {SettingsDisclosure}=await import('./controls.jsx');
    localStorage.removeItem('offlinegpt-ui-developer');
    render(<SettingsDisclosure title="Model files (advanced)"><p>path row</p></SettingsDisclosure>);
    const t=screen.getByRole('button',{name:/Model files \(advanced\)/});
    expect(t.getAttribute('aria-expanded')).toBe('false');expect(screen.queryByText('path row')).toBeNull();
    fireEvent.click(t);expect(screen.getByText('path row')).toBeTruthy();
    cleanup();localStorage.setItem('offlinegpt-ui-developer','true');
    render(<SettingsDisclosure title="Diagnostics"><p>diag</p></SettingsDisclosure>);
    expect(screen.getByText('diag')).toBeTruthy();localStorage.removeItem('offlinegpt-ui-developer');
    const main=pageSource();
    expect(main).toMatch(/SettingsDisclosure title="Diagnostics"[^\n]*<ModelStatusSection/);
    // 2026-12-13 clean-up: the Performance profile is one choice inside "Unload after idle".
    expect(main).toMatch(/field\("Unload after idle", "model_keepalive_seconds", \{ options: keepLoadedOptions/);
    expect(main).not.toMatch(/field\("Performance profile"/);
    expect(main).not.toMatch(/field\("Qwen3-VL/);
  });
  it('model cards use plain copy and one primary action',async()=>{
    const {modelBlurb,modelCapabilities}=await import('./models.jsx');
    expect(modelBlurb({name:'Qwen3-VL-8B'})).toBe('Reads images and scanned pages');
    expect(modelCapabilities({name:'gpt-oss-20b'}).map(c=>c[0])).toEqual(['chat','reasoning']);
    const src=readFileSync('src/models.jsx','utf8');
    expect(src).toMatch(/>Use as default</);expect(src).not.toMatch(/Loaded in Memory|Select as default|Import GGUF/);
  });
});
