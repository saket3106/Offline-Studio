// Phase 2 polish (owner 2026-12-14): live context meter, Ollama / LM Studio models in place, Strict Offline line.
import React from 'react';
import {describe,it,expect,afterEach} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {readFileSync} from 'node:fs';
import path from 'node:path';
import {contextEstimate,historyTokens,attachmentTokens,compactTokens,contextMeterTitle,estimateTokens} from './uiLogic.js';
import {ExternalModels,externalScanNotice} from './models.jsx';
import {strictOfflineLine} from './Intelligence.jsx';
import {localApiHint} from './product.jsx';

afterEach(cleanup);

describe('live context meter',()=>{
 it('counts the conversation from the latest measured turn, plus what came after it',()=>{
  const messages=[{role:'user',content:'x'.repeat(3600)},{role:'assistant',content:'y',metrics:{prompt_tokens:1200,generated_tokens:300}},{role:'user',content:'z'.repeat(36)}];
  expect(historyTokens(messages)).toBe(1510);
  expect(historyTokens([{role:'user',content:'a'.repeat(72)}])).toBe(20);
  expect(historyTokens([...messages,{role:'assistant',content:'partial',streaming:true,metrics:{prompt_tokens:9,generated_tokens:1}}])).toBe(1512);
  expect(historyTokens()).toBe(0);
 });
 it('adds the message being typed and text attachments, not pictures',()=>{
  expect(attachmentTokens([{name:'notes.md',size:360},{kind:'Pasted text',name:'Pasted text',size:36},{name:'photo.png',size:900000}])).toBe(110);
  const e=contextEstimate({history:1000,draft:'w'.repeat(360),attachments:[{name:'a.py',size:3600}],context:4096});
  expect(e).toMatchObject({used:2100,history:1000,message:1100,context:4096,level:'ok'});
  expect(contextEstimate({history:3600,draft:'',context:4096}).level).toBe('high');
  const over=contextEstimate({history:5000,context:4096});
  expect([over.level,over.share]).toEqual(['over',1]);
  expect(contextMeterTitle(over)).toMatch(/oldest messages will be left out/);
  expect(contextEstimate({history:10,context:0})).toBeNull();
  expect(estimateTokens(-5)).toBe(0);
 });
 it('writes sizes the way the window is chosen',()=>{
  expect([compactTokens(812),compactTokens(3200),compactTokens(16384),compactTokens(131072)]).toEqual(['812','3.1k','16k','128k']);
 });
 it('sits beside the send button and changes with every keystroke',()=>{
  const main=readFileSync(path.resolve(process.cwd(),'src','main.jsx'),'utf8');
  expect(main).toContain('<ContextMeter estimate={contextEstimate({ history: contextHistory, draft: text, attachments: attachment, context: contextWindow })} />');
  expect(main).toContain('contextHistory: historyTokens(messages), contextWindow: Number(modelHealth?.effectiveContext || modelHealth?.context || 0)');
 });
});

describe('Ollama and LM Studio models, used in place',()=>{
 const found={models:[
  {source:'Ollama',name:'llama3.2:3b',path:'C:/o/blobs/sha256-aa',sizeBytes:2*1024**3,architecture:'llama',kind:'chat',added:false,projector:''},
  {source:'LM Studio',name:'Qwen/Qwen3-VL-8B',path:'C:/l/q.gguf',sizeBytes:5*1024**3,architecture:'qwen3vl',kind:'chat',added:true,projector:'C:/l/mmproj.gguf'},
  {source:'LM Studio',name:'unsloth/flux',path:'C:/l/f.gguf',sizeBytes:1024**3,architecture:'flux',kind:'picture',added:false,projector:''}]};
 it('offers chat models once, and says what each one is',()=>{
  const added=[];
  render(<ExternalModels found={found} disabled={false} onAdd={m=>added.push(m.path)}/>);
  const use=screen.getAllByRole('button',{name:'Use in place'});
  expect(use).toHaveLength(1);
  fireEvent.click(use[0]);
  expect(added).toEqual(['C:/o/blobs/sha256-aa']);
  expect(screen.getByText('Added')).toBeTruthy();
  expect(screen.getByText('Picture model, not for chat')).toBeTruthy();
  expect(screen.getByText(/LM Studio · 5.0 GB · qwen3vl · reads images/)).toBeTruthy();
 });
 it('tells the user nothing is copied, or where it looked',()=>{
  expect(externalScanNotice(found)).toBe('Found 2 chat models in Ollama and LM Studio. Use one in place: nothing is copied, and the other app keeps working with it.');
  expect(externalScanNotice({models:[]})).toBe('No Ollama or LM Studio models were found on this PC.');
  render(<ExternalModels found={{models:[],ollamaFolder:'C:/u/.ollama/models',lmstudioFolders:['C:/u/.lmstudio/models']}} disabled={false} onAdd={()=>{}}/>);
  expect(screen.getByText(/Looked in C:\/u\/.ollama\/models and C:\/u\/.lmstudio\/models/)).toBeTruthy();
 });
});

describe('Strict Offline line',()=>{
 it('says what was stopped',()=>{
  expect(strictOfflineLine({count:0})).toBe('Strict Offline is on: nothing can reach the internet.');
  expect(strictOfflineLine({count:1})).toBe('Strict Offline is on: 1 attempt to reach the internet stopped since the app started.');
  expect(strictOfflineLine({count:3})).toMatch(/^Strict Offline is on: 3 attempts/);
  expect(strictOfflineLine()).toBe('Strict Offline is on: nothing can reach the internet.');
 });
});

describe('Local API switch',()=>{
 it('is off until turned on, then gives both addresses for this PC only',()=>{
  expect(localApiHint(null)).toMatch(/^Off\. .*Other devices and web pages cannot\.$/);
  expect(localApiHint({local_api:false,local_api_running:false})).toMatch(/^Off/);
  const on=localApiHint({local_api:true,local_api_running:true,local_api_url:'http://127.0.0.1:11434',local_api_requests:2});
  expect(on).toContain('base URL http://127.0.0.1:11434/v1');
  expect(on).toContain('Ollama address http://127.0.0.1:11434.');
  expect(on).toContain('2 requests answered so far.');
  expect(localApiHint({local_api:true,local_api_running:false,local_api_error:'Port 11434 is in use.'})).toBe('Port 11434 is in use.');
  expect(on).not.toMatch(/OpenAI|ChatGPT/);
 });
});
