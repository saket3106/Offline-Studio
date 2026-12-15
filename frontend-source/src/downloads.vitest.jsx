// Downloads (owner 2026-12-15): progress, speed, pause, resume, cancel, and the Hugging Face browser.
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent,waitFor,act as settle} from '@testing-library/react';
import {DownloadIndicator,DownloadsPanel,etaText,jobText,percentOf,size,speedText} from './downloads.jsx';
import {HubBrowser,ago,count} from './modelHub.jsx';
import {setupAction,setupRows} from './modelSetup.jsx';
afterEach(cleanup);

const GB=1024**3;
const job=(extra={})=>({id:'d1',key:'k',name:'Qwen3.5 4B',kind:'chat',source:'huggingface.co',state:'downloading',done:GB,total:4*GB,speed:41.3e6,eta:78,...extra});

describe('download text',()=>{
 it('says how much, how fast and how long',()=>{
  expect(jobText(job())).toBe('1.0 GB of 4.0 GB · 41 MB/s · 1 min left');
  expect(jobText(job({speed:0,eta:null}))).toBe('1.0 GB of 4.0 GB · Connecting…');
  expect(jobText(job({state:'paused'}))).toBe('Paused · 1.0 GB of 4.0 GB');
  expect(jobText(job({state:'verifying',checked:40}))).toBe('Checking the file… 40%');
  expect(jobText(job({state:'failed',error:'The disk is full.'}))).toBe('The disk is full.');
  expect([size(0),size(43.5e6),size(5.3*GB)]).toEqual(['0 MB','41 MB','5.3 GB']);
  expect([speedText(0),speedText(2.34e6),speedText(800)]).toEqual(['','2.3 MB/s','1 KB/s']);
  expect([etaText(0),etaText(30),etaText(3900)]).toEqual(['','under a minute left','1 h 5 min left']);
  expect([percentOf(job()),percentOf(job({done:4*GB-1})),percentOf({})]).toEqual([25,99,0]);
 });
});

describe('downloads list',()=>{
 it('pauses a running download and resumes a stopped one',()=>{
  const act=vi.fn(()=>Promise.resolve());
  render(<DownloadsPanel jobs={[job(),job({id:'d2',name:'Other',state:'failed',error:'No connection.'}),job({id:'d3',name:'Done one',state:'done'})]} act={act}/>);
  fireEvent.click(screen.getByRole('button',{name:'Pause Qwen3.5 4B'}));
  fireEvent.click(screen.getByRole('button',{name:'Resume Other'}));
  expect(act.mock.calls.map(c=>c[0])).toEqual([{op:'pause',id:'d1'},{op:'resume',id:'d2'}]);
  expect(screen.getByText('No connection.')).toBeTruthy();
  expect(screen.getByRole('region',{name:'Finished'}).textContent).toContain('Done one');
 });
 it('cancels a download that has barely started without asking',async()=>{
  const act=vi.fn(()=>Promise.resolve());
  render(<DownloadsPanel jobs={[job({done:1e6})]} act={act}/>);
  fireEvent.click(screen.getByRole('button',{name:'Cancel Qwen3.5 4B'}));
  await waitFor(()=>expect(act).toHaveBeenCalledWith({op:'cancel',id:'d1'}));
 });
 it('follows the queue from the sidebar and hides when nothing is left',async()=>{
  const listeners=new Set(),onOpen=vi.fn();
  const bridge={event:{connect:f=>listeners.add(f),disconnect:f=>listeners.delete(f)},downloadRequest:(raw,cb)=>cb(JSON.stringify({ok:true,value:{jobs:[job()],active:1}}))};
  render(<DownloadIndicator bridge={bridge} expanded onOpen={onOpen}/>);
  await waitFor(()=>expect(screen.getByText('25% · 41 MB/s')).toBeTruthy());
  fireEvent.click(screen.getByRole('button'));expect(onOpen).toHaveBeenCalled();
  settle(()=>listeners.forEach(f=>f(JSON.stringify({type:'downloads',jobs:[job({state:'done'})],active:0}))));
  expect(screen.queryByRole('button')).toBeNull();
 });
});

describe('Hugging Face browser',()=>{
 const listeners=new Set(),sent=[];
 const bridge={event:{connect:f=>listeners.add(f),disconnect:f=>listeners.delete(f)},workspaceRequest:(action,raw,cb)=>{
  const a=JSON.parse(raw),requestId='h'+sent.length;sent.push(a);cb(JSON.stringify({ok:true,requestId}));
  const value=a.operation==='hubSearch'?{results:[{repo:'unsloth/X-9B-GGUF',name:'X-9B',publisher:'unsloth',kind:'chat',params:9e9,downloads:1250000,updated:'2026-12-01',approxBytes:5*GB,fit:{level:'gpu',label:'Runs fully on your graphics card',speed:'Fast'},caps:['chat','vision'],usable:true}],hidden:3}
   :{repo:a.repo,name:'X-9B',usable:true,versions:[{file:'X-Q4_K_M.gguf',bytes:5*GB,quant:'Q4_K_M',fit:{level:'gpu',label:'Runs fully on your graphics card',speed:''},recommended:true,installed:false}]};
  setTimeout(()=>listeners.forEach(f=>f(JSON.stringify({type:'workspaceResult',requestId,ok:true,value}))),0);}};
 it('lists what runs here, opens the versions and queues the chosen file',async()=>{
  const act=vi.fn(()=>Promise.resolve({jobs:[]}));
  render(<HubBrowser bridge={bridge} jobs={[]} act={act}/>);
  await waitFor(()=>expect(screen.getByText('X-9B')).toBeTruthy());
  expect(sent[0]).toMatchObject({operation:'hubSearch',kind:'chat',fits:true});
  expect(screen.getByText(/3 more models are too large/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:/X-9B/}));
  await waitFor(()=>expect(sent.some(a=>a.operation==='hubFiles'&&a.repo==='unsloth/X-9B-GGUF')).toBe(true));
  fireEvent.click(await screen.findByRole('button',{name:/^Download/}));
  await waitFor(()=>expect(act).toHaveBeenCalledWith({op:'add',repo:'unsloth/X-9B-GGUF',file:'X-Q4_K_M.gguf'}));
 });
 it('writes counts and ages briefly',()=>{
  expect([count(5400),count(1250000),count(12)]).toEqual(['5K','1.3M','12']);
  expect([ago('2026-12-01',Date.parse('2026-12-15')),ago('bad')]).toEqual(['14 days ago','']);
 });
});

describe('models for each feature',()=>{
 const m=(id,kind,extra={})=>({id,kind,name:id,file:id+'.gguf',installed:false,extrasMissing:[],enoughDisk:true,bytes:GB,...extra});
 it('lists one model once when it serves two features, and covers pictures',()=>{
  const info={tier:{chat:'a',voiceChat:'a',voice:'w',imageModel:'i'},models:[m('a','chat'),m('w','voice'),m('i','image')]};
  expect(setupRows(info).map(r=>[r.id,r.roles])).toEqual([['a',['chat','voiceChat']],['w',['voice']],['i',['images']]]);
 });
 it('counts a feature served by another installed model as ready',()=>{
  expect(setupAction({...m('a','chat'),role:'chat'},{gpt_oss_gguf:'D:/M/other.gguf'},[{path:'D:/M/other.gguf'}])).toEqual({label:'Ready'});
  expect(setupAction({...m('a','chat'),role:'chat'},{gpt_oss_gguf:'D:/M/gone.gguf'},[])).toEqual({op:'download',label:'Download'});
 });
});
