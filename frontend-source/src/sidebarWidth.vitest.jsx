// 2026-11-30 sweep: narrowing the window below 1100 px closed the sidebar and saved that, so after widening again
// (a half-screen snap, then maximise) the sidebar stayed collapsed. Widening must bring it back, but a collapse the
// user chose at full width must stay.
import {describe,it,expect,vi,beforeAll,afterAll} from 'vitest';
import {fireEvent,act,waitFor} from '@testing-library/react';

const flush=(ms=20)=>act(()=>new Promise(r=>setTimeout(r,ms)));
const media={matches:false,listeners:new Set()};
const setNarrow=async(v)=>{media.matches=v;await act(async()=>{for(const f of media.listeners)f({matches:v})});await flush();};
const open=()=>!document.querySelector('#workspace-sidebar').classList.contains('sidebar-collapsed');

beforeAll(async()=>{
 localStorage.clear();
 window.matchMedia=globalThis.matchMedia=(q)=>q.includes('1099px')?{get matches(){return media.matches},addEventListener:(_,f)=>media.listeners.add(f),removeEventListener:(_,f)=>media.listeners.delete(f)}:{matches:false,addEventListener(){},removeEventListener(){}};
 vi.spyOn(console,'error').mockImplementation(()=>{});
 Element.prototype.scrollIntoView=function(){};Element.prototype.scrollTo=function(){};window.scrollTo=()=>{};
 HTMLCanvasElement.prototype.getContext=function(){return new Proxy({},{get:(t,k)=>k in t?t[k]:()=>({data:new Uint8ClampedArray(4)}),set:(t,k,v)=>(t[k]=v,true)})};
 window.IntersectionObserver=class{observe(){}unobserve(){}disconnect(){}};
 history.replaceState(null,'','/?mock');
 Object.defineProperty(window,'innerWidth',{configurable:true,value:1600});
 const root=document.createElement('div');root.id='root';document.body.appendChild(root);
 await act(async()=>{await import('./main.jsx')});
 await waitFor(()=>expect(document.querySelector('#workspace-sidebar')).toBeTruthy(),{timeout:4000});
}, 15000);
afterAll(()=>vi.restoreAllMocks());

describe('sidebar across window widths',()=>{
 it('comes back after a narrow window closed it',async()=>{
  expect(open()).toBe(true);
  await setNarrow(true); expect(open()).toBe(false);
  await setNarrow(false); expect(open()).toBe(true);
 });
 it('stays collapsed when the user collapsed it at full width',async()=>{
  const btn=[...document.querySelectorAll('button')].find(b=>b.getAttribute('title')==='Collapse sidebar'||b.getAttribute('aria-label')==='Collapse sidebar');
  expect(btn).toBeTruthy(); await act(async()=>{fireEvent.click(btn)}); await flush();
  expect(open()).toBe(false);
  await setNarrow(true); await setNarrow(false); expect(open()).toBe(false);
 });
});
