// F0.5 control smoke for the app shell in main.jsx: mount the real App on the mock adapter (?mock, as the QA probe
// does in a browser) and drive the controls the probe cannot reach: sidebar and header controls, the chat image card,
// the lightbox, the library image viewer and menu, and Settings field edits.
import {describe,it,expect,vi,beforeAll,afterAll} from 'vitest';
import {fireEvent,act,waitFor} from '@testing-library/react';

const errors=[];
const flush=(ms=20)=>act(()=>new Promise(r=>setTimeout(r,ms)));
const label=el=>el.getAttribute('aria-label')||el.getAttribute('title')||el.getAttribute('data-tip')||el.textContent.trim();
const find=(name,root=document)=>[...root.querySelectorAll('button,a,input,select,textarea,[role="button"],[role="menuitem"],[role="option"]')].find(el=>label(el)===name||label(el).startsWith(name));
async function click(name,root){const el=find(name,root);expect(el,`control "${name}"`).toBeTruthy();await act(async()=>{fireEvent.click(el)});await flush();return el}
function clean(){const out=errors.filter(e=>!/not wrapped in act|Warning: |ReactDOMTestUtils|Not implemented: (HTMLMediaElement|navigation)/.test(e));if(out.length)console.log('ERRORS',JSON.stringify(out.map(e=>e.slice(0,300))));return out}

beforeAll(async()=>{
 vi.spyOn(console,'error').mockImplementation((...a)=>errors.push(a.map(String).join(' ')));
 window.addEventListener('error',e=>errors.push(String(e.message)));
 Element.prototype.scrollIntoView=function(){};Element.prototype.scrollTo=function(){};window.scrollTo=()=>{};
 HTMLCanvasElement.prototype.getContext=function(){return new Proxy({},{get:(t,k)=>k in t?t[k]:()=>({data:new Uint8ClampedArray(4)}),set:(t,k,v)=>(t[k]=v,true)})};
 HTMLMediaElement.prototype.play=()=>Promise.resolve();HTMLMediaElement.prototype.pause=()=>{};
 window.IntersectionObserver=class{observe(){}unobserve(){}disconnect(){}};
 window.confirm=()=>true;
 history.replaceState(null,'','/?mock');
 const root=document.createElement('div');root.id='root';document.body.appendChild(root);
 await act(async()=>{await import('./main.jsx')});
 await waitFor(()=>expect(find('New chat')).toBeTruthy(),{timeout:4000});
}, 15000);
afterAll(()=>vi.restoreAllMocks());

describe('app shell controls (main.jsx on the mock adapter)',()=>{
 it('sidebar and header: Skip to content, Collapse sidebar, Filter chats, no Workspace context',async()=>{
  await click('Skip to content');
  expect(find('Filter chats'),'no permanent filter field').toBeFalsy();
  await click('Search chats');
  const filter=find('Filter chats');expect(filter).toBeTruthy();await act(async()=>{fireEvent.change(filter,{target:{value:'research'}})});await flush();
  await act(async()=>{fireEvent.change(filter,{target:{value:''}})});
  // 2026-12-13 clean-up: no Workspace context button and no menu bar; the "..." menu keeps shortcuts, updates and About.
  expect(find('Workspace context'),'Workspace context removed').toBeFalsy();expect(document.querySelector('.app-menubar-wrap')).toBeNull();
  await click('Collapse sidebar');const expand=find('Expand sidebar')||find('Open sidebar');if(expand)await act(async()=>{fireEvent.click(expand)});await flush();
  expect(clean()).toEqual([]);
 });
 it('chat image card and lightbox: View full size, Reset zoom (0), Copy image bitmap, Save copy to disk, Show in Windows Explorer, Close (Esc)',async()=>{
  const row=[...document.querySelectorAll('a,button,[role="button"]')].find(el=>/Local research 2\b/.test(el.textContent));expect(row,'fixture image chat').toBeTruthy();
  await act(async()=>{fireEvent.click(row)});await flush(60);
  await waitFor(()=>expect(document.querySelector('.image-card-actions')).toBeTruthy(),{timeout:3000});
  const overlay=document.querySelector('.image-card-actions');
  for(const n of ['Edit','Variations','Upscale','Download','More image actions'])expect(find(n,overlay),n).toBeTruthy();
  await click('Open',overlay);
  for(const n of ['Reset zoom','Copy image bitmap','Image details','Save copy to disk','Show in Windows Explorer'])await click(n);
  expect(document.querySelector('.lightbox-details'),'details panel').toBeTruthy();
  await click('Close (Esc)');
  expect(clean()).toEqual([]);
 });
 it('library: Image gallery, Select ${promptDisplay}, Actions for ${promptDisplay}, Image actions, Clear selection, Compare Versions (${side} version), Image details, Close (Esc)',async()=>{
  await click('Library');await flush(60);
  await click('Image management');await flush(40);
  const pick=[...document.querySelectorAll('[role="menuitem"]')].find(el=>el.textContent.includes('Select images'));expect(pick,'Select images menu item').toBeTruthy();
  await act(async()=>{fireEvent.click(pick)});await flush(40);
  const select=document.querySelector('.library-selection input[aria-label^="Select "]');expect(select,'Select ${promptDisplay}').toBeTruthy();
  await act(async()=>{fireEvent.click(select)});await flush();
  await click('Clear selection');
  const actions=document.querySelector('.library-menu-trigger[aria-label^="Actions for "]');expect(actions).toBeTruthy();
  await act(async()=>{fireEvent.click(actions)});await flush();
  const menu=document.querySelector('[aria-label="Image actions"]');
  expect(document.querySelector('[aria-label="Image gallery"]'),'Image gallery').toBeTruthy();
  await click('Compare versions',menu);await flush(80);
  const compare=document.querySelector('.library-compare-dialog');expect(compare,'Compare image versions').toBeTruthy();
  // The two "${side} version" selects pick which versions are shown side by side.
  const sides=[...compare.querySelectorAll('[role="combobox"]')];expect(sides.length,'two version pickers').toBe(2);
  for(const trigger of sides){const before=trigger.textContent;await act(async()=>{fireEvent.click(trigger)});await flush(40);
   const lists=[...document.querySelectorAll('[role="listbox"]')];const o=[...(lists.at(-1)||document).querySelectorAll('[role="option"]')].find(o=>o.getAttribute('aria-selected')!=='true');expect(o).toBeTruthy();
   await act(async()=>{fireEvent.pointerDown(o,{pointerType:'mouse'});fireEvent.mouseDown(o);fireEvent.pointerUp(o,{pointerType:'mouse'});fireEvent.mouseUp(o);fireEvent.click(o)});await flush(40);
   expect(trigger.textContent).not.toBe(before);}
  for(let i=0;i<3&&document.querySelector('.library-compare-dialog');i++){await act(async()=>{fireEvent.keyDown(document.activeElement||compare,{key:'Escape'})});await flush(200);}
  expect(document.querySelector('.library-compare-dialog'),'compare dialog closes on Escape').toBeNull();
  const again=document.querySelector('.library-menu-trigger[aria-label^="Actions for "]');await act(async()=>{fireEvent.click(again)});await flush();
  await click('Show details',document.querySelector('[aria-label="Image actions"]'));await flush(80);
  const viewer=document.querySelector('[aria-label="Image details"]');expect(viewer,'Image details viewer').toBeTruthy();
  await click('Close (Esc)',viewer);await flush(200);
  expect(document.querySelector('[role="dialog"],[role="menu"]'),'every dialog and menu closed').toBeNull();
  expect(clean()).toEqual([]);
 });
 it('Images ▸ My images lists the library (it used to stay empty until a reload)',async()=>{
  const rail=[...document.querySelectorAll('.rail-button')].find(b=>b.getAttribute('aria-label')==='Images');expect(rail).toBeTruthy();
  await act(async()=>{fireEvent.click(rail)});await flush(80);
  const tab=[...document.querySelectorAll('[role="tab"]')].find(t=>t.textContent.trim()==='My images');expect(tab).toBeTruthy();
  await act(async()=>{fireEvent.click(tab)});await flush(120);
  await waitFor(()=>expect(document.querySelectorAll('.my-image').length).toBeGreaterThan(0),{timeout:3000});
  expect(document.querySelector('.my-images')?.textContent).not.toContain('Images you create or edit appear here');
  expect(clean()).toEqual([]);
 });
 it('every icon-only button has an accessible name (POLISH Step 3), on Home, Images, Library and Settings',async()=>{
  const nameless=()=>[...document.querySelectorAll('button,[role="button"]')].filter(b=>!b.closest('[aria-hidden="true"]')&&!(b.getAttribute('aria-label')||b.getAttribute('aria-labelledby')||b.getAttribute('title')||b.textContent.trim()))
   .map(b=>b.outerHTML.slice(0,120));
  const seen=[];
  for(const view of ['Home','Images','Library']){const rail=[...document.querySelectorAll('.rail-button')].find(b=>b.getAttribute('aria-label')===view);if(rail){await act(async()=>{fireEvent.click(rail)});await flush(80);}seen.push(...nameless());}
  await act(async()=>{fireEvent.keyDown(document.body,{key:',',ctrlKey:true})});await flush(120);seen.push(...nameless());
  await act(async()=>{fireEvent.keyDown(document.querySelector('.settings-dialog')||document.body,{key:'Escape'})});await flush(200);
  expect([...new Set(seen)]).toEqual([]);
 });
 it('Settings dialog: SettingField edits autosave and Escape closes',async()=>{
  await act(async()=>{fireEvent.keyDown(document.body,{key:',',ctrlKey:true})});await flush(80);
  await waitFor(()=>expect(document.querySelector('.settings-dialog')).toBeTruthy(),{timeout:3000});const dialog=document.querySelector('.settings-dialog');
  // E5: engineer rows live under "Model files (advanced)"; open it to reach a text field.
  const adv=dialog.querySelector('.settings-disclosure-toggle[aria-expanded="false"]');if(adv)await act(async()=>{fireEvent.click(adv)});
  const field=[...dialog.querySelectorAll('input[type="text"],input:not([type]),input[type="number"]')].find(el=>!el.disabled&&el.getAttribute('aria-hidden')!=='true'&&!/search/i.test(el.getAttribute('aria-label')||el.placeholder||''));expect(field,'a setting field').toBeTruthy();
  const fieldName=el=>el.getAttribute('aria-label')||el.id||el.closest('label')?.textContent.trim()||el.closest('.field,.setting-field')?.querySelector('label,.field-label')?.textContent.trim(),name=fieldName(field),final=field.type==='number'?'3':'QA value 2';
  expect(name,'the field has a label').toBeTruthy();
  await act(async()=>{fireEvent.change(field,{target:{value:field.type==='number'?'2':'QA value'}})});await flush();
  await act(async()=>{fireEvent.change(field,{target:{value:final}})});await flush(1600);
  await act(async()=>{fireEvent.keyDown(dialog,{key:'Escape'})});await flush(200);
  await waitFor(()=>expect(document.querySelector('.settings-dialog'),'Escape closes Settings').toBeNull(),{timeout:3000});
  // Autosave waits 900 ms after the last edit; reopen and the edit is there without pressing a Save button.
  await act(async()=>{fireEvent.keyDown(document.body,{key:',',ctrlKey:true})});await flush(120);
  await waitFor(()=>expect(document.querySelector('.settings-dialog')).toBeTruthy(),{timeout:3000});
  {const adv2=document.querySelector('.settings-dialog .settings-disclosure-toggle[aria-expanded="false"]');if(adv2)await act(async()=>{fireEvent.click(adv2)});}
  const again=[...document.querySelectorAll('.settings-dialog input')].find(el=>el.getAttribute('aria-hidden')!=='true'&&fieldName(el)===name);
  expect(again?.value,'autosaved value after reopening').toBe(final);
  await act(async()=>{fireEvent.keyDown(document.querySelector('.settings-dialog'),{key:'Escape'})});await flush(200);
  expect(clean()).toEqual([]);
 });
});
