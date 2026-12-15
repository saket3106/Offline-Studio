// Phase 2: "This PC" and the model catalog in Model Manager (filters, fit for this PC, vision parts, progress).
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {Catalog,PcLine,recommendationAction,gpuSummary,catalogRows} from './models.jsx';
afterEach(cleanup);

const GB=1024**3;
const gpu={level:'gpu',label:'Runs fully on your graphics card',speed:'Fast'};
const info={hardware:{cpu:{name:'Intel Core i7-14650HX',cores:16,threads:24},ram:{total:16*GB,available:6*GB},disk:{free:300*GB},
  gpus:[{name:'NVIDIA GeForce RTX 4060 Laptop GPU',vendor:'NVIDIA',vramBytes:8*GB,integrated:false},{name:'Intel UHD Graphics',vendor:'Intel',vramBytes:0.125*GB,integrated:true}]},
 tier:{label:'Mid-range graphics card',engine:'NVIDIA graphics card (CUDA)',image:{ok:true,reason:'Your NVIDIA graphics card can make images.'}},
 models:[
  {id:'qwen3.5-9b',kind:'chat',name:'Qwen3.5 9B',file:'Qwen3.5-9B-Q4_K_M.gguf',bytes:5.3*GB,blurb:'Strong',source:'huggingface.co',installed:true,path:'C:\\M\\Chat\\Qwen3.5-9B-Q4_K_M.gguf',fits:true,fit:gpu,caps:['chat','vision','reasoning'],extrasMissing:[],downloadBytes:0,recommended:true,enoughDisk:true},
  {id:'whisper-large-v3-turbo',kind:'voice',name:'Whisper large-v3 turbo',file:'ggml-large-v3-turbo-q5_0.bin',bytes:0.5*GB,blurb:'Voice',source:'huggingface.co',installed:true,path:'C:\\M\\Whisper\\ggml-large-v3-turbo-q5_0.bin',fits:true,fit:null,caps:['voice'],recommended:true,enoughDisk:true},
  {id:'gpt-oss-20b',kind:'chat',name:'gpt-oss 20B',file:'gpt-oss-20b-MXFP4.gguf',bytes:11.3*GB,blurb:'Reasoning',source:'huggingface.co',installed:false,path:'',fits:true,moe:true,
   fit:{level:'hybrid',label:'Splits between graphics card and memory',speed:'Good speed'},caps:['chat','reasoning','coding'],extrasMissing:[],downloadBytes:11.3*GB,recommended:false,enoughDisk:true},
  {id:'qwen3.5-4b',kind:'chat',name:'Qwen3.5 4B',file:'Qwen3.5-4B-Q4_K_M.gguf',bytes:2.6*GB,blurb:'Everyday',source:'huggingface.co',installed:false,path:'',fits:true,fit:gpu,caps:['chat','vision','reasoning'],extrasMissing:['vision'],downloadBytes:3.2*GB,recommended:false,enoughDisk:true},
 ]};

describe('Model Manager hardware panel',()=>{
 it('describes this PC and marks installed recommended models',()=>{
  render(<><PcLine info={info}/><Catalog info={info} models={[]} status={{modelPath:'C:\\M\\Chat\\Qwen3.5-9B-Q4_K_M.gguf'}} settings={{voice_model_path:'ggml-large-v3-turbo-q5_0.bin'}} onRun={()=>{}} act={vi.fn()}/></>);
  expect(screen.getByText('Intel Core i7-14650HX · 16 cores')).toBeTruthy();
  expect(screen.getByText(/RTX 4060 Laptop GPU · 8.0 GB, Intel UHD Graphics \(built-in\)/)).toBeTruthy();
  expect(screen.getByText('Default')).toBeTruthy();
  expect(screen.getByText('In use')).toBeTruthy();
  expect(screen.getAllByText('Best for this PC')).toHaveLength(2);
  expect(screen.getAllByText(/Runs fully on your graphics card · Fast/).length).toBeGreaterThan(0);
 });
 it('filters by capability and adds a download to the queue',()=>{
  const act=vi.fn(()=>Promise.resolve({jobs:[]}));
  render(<Catalog info={info} status={{}} act={act} onRun={()=>{}}/>);
  fireEvent.click(screen.getByRole('button',{name:'Coding'}));
  expect(screen.queryByText('Qwen3.5 4B')).toBeNull();
  expect(screen.getByText(/Splits between graphics card and memory · Good speed/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Download: gpt-oss 20B'}));
  expect(act).toHaveBeenCalledWith({op:'add',id:'gpt-oss-20b'});
 });
 it('shows progress, speed and the controls on the row being downloaded',()=>{
  const act=vi.fn(()=>Promise.resolve({jobs:[]}));
  const job={id:'d1',key:'gpt-oss-20b',name:'gpt-oss 20B',state:'downloading',done:4.7*GB,total:11.3*GB,speed:20e6,eta:360};
  render(<Catalog info={info} status={{}} act={act} onRun={()=>{}} jobs={[job]}/>);
  expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('41');
  expect(screen.getByText('4.7 GB of 11.3 GB · 20 MB/s · 6 min left')).toBeTruthy();
  expect(screen.queryByRole('button',{name:'Download: gpt-oss 20B'})).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Pause gpt-oss 20B'}));
  expect(act).toHaveBeenCalledWith({op:'pause',id:'d1'});
 });
 it('offers the next step for each state',()=>{
  const chat=info.models[0];
  expect(recommendationAction(chat,{status:{modelPath:'D:\\other.gguf'},models:[{id:'r1',path:chat.path}]})).toEqual({op:'select',id:'r1',label:'Use as default'});
  expect(recommendationAction(chat,{status:{},models:[]})).toEqual({op:'import',path:chat.path,label:'Add to models'});
  expect(recommendationAction(info.models[1],{voice:'ggml-tiny.en-q8_0.bin'})).toEqual({op:'useVoice',label:'Use for voice'});
  expect(recommendationAction({...info.models[2],enoughDisk:false})).toEqual({label:'Not enough disk space'});
  expect(recommendationAction({...chat,extrasMissing:['vision']})).toEqual({op:'download',label:'Add vision part'});
  expect(gpuSummary([])).toBe('None found');
 });
 it('lists installed models first, then the best fit',()=>{
  expect(catalogRows(info.models,'all').map(m=>m.id)).toEqual(['qwen3.5-9b','whisper-large-v3-turbo','qwen3.5-4b','gpt-oss-20b']);
  expect(catalogRows(info.models,'voice').map(m=>m.id)).toEqual(['whisper-large-v3-turbo']);
 });
});
