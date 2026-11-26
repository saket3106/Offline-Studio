// Phase 2: "This PC" and "Recommended for this PC" in Model Manager.
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {HardwarePanel,recommendationAction,gpuSummary} from './models.jsx';
afterEach(cleanup);

const GB=1024**3;
const info={hardware:{cpu:{name:'Intel Core i7-14650HX',cores:16,threads:24},ram:{total:16*GB,available:6*GB},disk:{free:300*GB},
  gpus:[{name:'NVIDIA GeForce RTX 4060 Laptop GPU',vendor:'NVIDIA',vramBytes:8*GB,integrated:false},{name:'Intel UHD Graphics',vendor:'Intel',vramBytes:0.125*GB,integrated:true}]},
 tier:{label:'Mid-range graphics card',engine:'NVIDIA graphics card (CUDA)',image:{ok:true,reason:'Your NVIDIA graphics card can make images.'}},
 models:[
  {id:'gpt-oss-20b',kind:'chat',name:'gpt-oss 20B',file:'gpt-oss-20b-MXFP4.gguf',bytes:12*GB,blurb:'Strongest',source:'huggingface.co',installed:true,path:'C:\\M\\Chat\\gpt-oss-20b-MXFP4.gguf',fits:true,recommended:true,enoughDisk:true},
  {id:'whisper-large-v3-turbo',kind:'voice',name:'Whisper large-v3 turbo',file:'ggml-large-v3-turbo-q5_0.bin',bytes:0.5*GB,blurb:'Voice',source:'huggingface.co',installed:true,path:'C:\\M\\Whisper\\ggml-large-v3-turbo-q5_0.bin',fits:true,recommended:true,enoughDisk:true},
  {id:'qwen3-8b',kind:'chat',name:'Qwen3 8B',file:'Qwen3-8B-Q4_K_M.gguf',bytes:4.7*GB,blurb:'Stronger',source:'huggingface.co',installed:false,path:'',fits:true,recommended:false,enoughDisk:true},
 ]};

describe('Model Manager hardware panel',()=>{
 it('describes this PC and marks installed recommended models',()=>{
  render(<HardwarePanel info={info} models={[]} status={{modelPath:'C:\\M\\Chat\\gpt-oss-20b-MXFP4.gguf'}} voice="ggml-large-v3-turbo-q5_0.bin" onRun={()=>{}}/>);
  expect(screen.getByText('Intel Core i7-14650HX · 16 cores')).toBeTruthy();
  expect(screen.getByText(/RTX 4060 Laptop GPU · 8.0 GB, Intel UHD Graphics \(built-in\)/)).toBeTruthy();
  expect(screen.getByText('Default')).toBeTruthy();
  expect(screen.getByText('In use')).toBeTruthy();
  expect(screen.queryByText('Qwen3 8B')).toBeNull();
 });
 it('shows all models and starts a download for one',()=>{
  const onRun=vi.fn();
  render(<HardwarePanel info={info} models={[]} status={{}} voice="" onRun={onRun}/>);
  fireEvent.click(screen.getByText('Show all'));
  fireEvent.click(screen.getByText('Download'));
  expect(onRun).toHaveBeenCalledWith({operation:'download',id:'qwen3-8b'});
 });
 it('offers the next step for each state',()=>{
  const chat=info.models[0];
  expect(recommendationAction(chat,{status:{modelPath:'D:\\other.gguf'},models:[{id:'r1',path:chat.path}]})).toEqual({op:'select',id:'r1',label:'Use as default'});
  expect(recommendationAction(chat,{status:{},models:[]})).toEqual({op:'import',path:chat.path,label:'Add to models'});
  expect(recommendationAction(info.models[1],{voice:'ggml-tiny.en-q8_0.bin'})).toEqual({op:'useVoice',label:'Use for voice'});
  expect(recommendationAction({...info.models[2],enoughDisk:false})).toEqual({label:'Not enough disk space'});
  expect(gpuSummary([])).toBe('None found');
 });
});
