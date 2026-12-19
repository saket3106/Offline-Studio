// Audit 2026-12-03: results of an action are shown, Find opens, one message at a time, edits keep their files.
import {describe,it,expect,vi,beforeAll,afterAll} from 'vitest';
import {fireEvent,act,waitFor} from '@testing-library/react';

const flush=(ms=30)=>act(()=>new Promise(r=>setTimeout(r,ms)));
const label=el=>el.getAttribute('aria-label')||el.getAttribute('title')||el.textContent.trim();
const find=(name,root=document)=>[...root.querySelectorAll('button,a,textarea,input,[role="menuitem"]')].find(el=>label(el)===name||label(el).startsWith(name));
const fixture=()=>window.__offlineStudioFixture;
let deliver=()=>{},paths='';
const box=()=>document.querySelector('.composer textarea')||find('Message');

beforeAll(async()=>{
 vi.spyOn(console,'error').mockImplementation(()=>{});
 Element.prototype.scrollIntoView=function(){};Element.prototype.scrollTo=function(){};window.scrollTo=()=>{};
 HTMLCanvasElement.prototype.getContext=function(){return new Proxy({},{get:(t,k)=>k in t?t[k]:()=>({data:new Uint8ClampedArray(4)}),set:(t,k,v)=>(t[k]=v,true)})};
 window.IntersectionObserver=class{observe(){}unobserve(){}disconnect(){}};
 history.replaceState(null,'','/?mock');
 const root=document.createElement('div');root.id='root';document.body.appendChild(root);
 await act(async()=>{await import('./main.jsx')});
 await waitFor(()=>expect(fixture()&&find('New chat')).toBeTruthy(),{timeout:4000});
 fixture().sendMessage=(text,files)=>{paths=files;deliver(text)};
},15000);
afterAll(()=>vi.restoreAllMocks());

describe('action feedback',()=>{
 it('Ctrl F opens the chat filter and puts the cursor in it',async()=>{
  expect(document.getElementById('history-filter')).toBeNull();
  await act(async()=>{fireEvent.keyDown(window,{key:'f',ctrlKey:true})});await flush(120);
  expect(document.activeElement).toBe(document.getElementById('history-filter'));
  fireEvent.keyDown(document.activeElement,{key:'Escape'});await flush();
 });
 it('two quick sends reach the app once',async()=>{
  const sent=[];deliver=text=>sent.push(text);
  const input=box();expect(input,'message box').toBeTruthy();
  await act(async()=>{fireEvent.change(input,{target:{value:'first words'}})});
  await act(async()=>{fireEvent.keyDown(input,{key:'Enter'});fireEvent.keyDown(input,{key:'Enter'})});await flush(120);
  expect(sent).toEqual(['first words']);
 });
 it('an edited message goes out with its files and is never read as a PC command',async()=>{
  const sent=[],planned=[];
  fixture().assistantPlan=(text,cb)=>{planned.push(text);cb('{}')};
  fixture().branchFromMessage=(id,text,cb)=>cb(JSON.stringify({ok:true,forkIndex:0,count:2,messages:[]}));
  deliver=text=>sent.push(text);
  await act(async()=>{fixture().event.emit(JSON.stringify({type:'busy',value:false,status:'Ready'}))});
  await act(async()=>{fixture().event.emit(JSON.stringify({type:'messages',messages:[{id:71,sourceMessageId:71,role:'user',content:'open the report',attachments:['C:/mock/report.pdf'],attachment:'C:/mock/report.pdf'},{id:72,role:'assistant',content:'Done.'}]}))});await flush(60);
  const edit=find('Edit message');expect(edit,'Edit message').toBeTruthy();
  await act(async()=>{fireEvent.click(edit)});await flush();
  const field=document.querySelector('textarea[aria-label="Edit message"]');expect(field).toBeTruthy();
  await act(async()=>{fireEvent.change(field,{target:{value:'open the report and sum it up'}})});
  await act(async()=>{fireEvent.click([...document.querySelectorAll('.message-edit button')].find(b=>/send/i.test(b.textContent)))});await flush(120);
  expect(sent).toEqual(['open the report and sum it up']);
  expect(JSON.parse(paths)).toEqual(['C:/mock/report.pdf']);
  expect(planned).toEqual([]);
 });
 it('a thumbs down asks why once, and a new version of the answer starts without a mark',async()=>{
  const reasons=[],ask={id:81,sourceMessageId:81,role:'user',content:'How does it work?'},answer={id:82,sourceMessageId:82,role:'assistant',content:'It moves heat.'};
  fixture().setMessageFeedbackReason=(id,reason,cb)=>{reasons.push([id,reason]);cb('{"ok":true}')};
  const show=messages=>act(async()=>{fixture().event.emit(JSON.stringify({type:'messages',messages}))});
  await show([ask,answer]);await flush(120);
  await act(async()=>{fireEvent.click(find('Bad response'))});await flush();
  await act(async()=>{fireEvent.click([...document.querySelectorAll('.feedback-why button')].find(b=>b.textContent==='Too long'))});await flush();
  expect(reasons).toEqual([['82','long']]);expect(document.querySelector('.feedback-why')).toBeNull();
  expect(find('Bad response').getAttribute('aria-pressed')).toBe('true');
  await show([ask,{...answer,content:'Shorter.',responseVersions:[{id:'a',content:'It moves heat.'}]}]);await flush(120);
  expect(find('Bad response').getAttribute('aria-pressed')).toBe('false');
 });
});
