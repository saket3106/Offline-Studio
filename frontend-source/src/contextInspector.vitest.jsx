import React from 'react';
import {afterEach,expect,test} from 'vitest';
import {cleanup,fireEvent,render,screen,waitFor} from '@testing-library/react';
import {AnswerStyles,ContextInspector} from './contextInspector.jsx';
afterEach(cleanup);
const pick=async(label,option)=>{fireEvent.click(await screen.findByRole('combobox',{name:label}));const found=await screen.findByRole('option',{name:option});fireEvent.pointerDown(found,{pointerType:'mouse'});fireEvent.mouseMove(found);fireEvent.click(found)};
const spec={length:'default',extra:''},base={ok:true,own:'',default:'standard',current:'standard',extraLimit:200,styles:[{id:'standard',name:'Standard',memory:true,spec},{id:'teacher',name:'Teacher',memory:true,spec}],fields:[{id:'length',label:'Length',choices:['default','short','long']}]};
const bridgeWith=(items,calls=[])=>({calls,
  memoryAction:(raw,cb)=>{const a=JSON.parse(raw);calls.push(a);cb(JSON.stringify({ok:true,items}))},
  answerStyles:(raw,cb)=>{const a=JSON.parse(raw);calls.push(a);cb(JSON.stringify({...base,default:a.op==='default'?a.id:base.default,id:a.op==='save'?'own-1':a.id}))}});
test('the panel shows the style, the memories that were used and what became of them',async()=>{
  const bridge=bridgeWith([{id:'m:1',text:'I live in Pune'},{id:'m:2',text:'',forgotten:true},{id:'m:3',text:'I use Linux',corrected:true,hidden:true}]);
  render(<ContextInspector bridge={bridge} onClose={()=>{}} shaped={{profile:{name:'Teacher',lines:['Plain everyday words.']},situation:'learning',memories:[{id:'m:1',h:'a'},{id:'m:2',h:'b'},{id:'m:3',h:'c'}],project:{id:'p',name:'Thesis'}}}/>);
  expect(await screen.findByText('I live in Pune')).toBeTruthy();
  expect(screen.getByText('A memory that has since been forgotten.')).toBeTruthy();
  expect(screen.getByText(/corrected since this answer/)).toBeTruthy();
  expect(screen.getByText('Plain everyday words.')).toBeTruthy();
  expect(screen.getByText(/Thesis/)).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Not in this chat'}));
  await waitFor(()=>expect(bridge.calls.some(c=>c.op==='hide'&&c.id==='m:1')).toBe(true));
  expect(await screen.findByText('Not used in this chat any more.')).toBeTruthy();
  expect(screen.getByRole('button',{name:'Use here again'})).toBeTruthy();
});
test('an answer without memories says so and the chat can get its own style',async()=>{
  const bridge=bridgeWith([]);
  render(<ContextInspector bridge={bridge} onClose={()=>{}} shaped={{profile:{name:'Standard',lines:[]},memories:[]}}/>);
  expect(await screen.findByText('No saved memory was used.')).toBeTruthy();
  await pick('Style for this chat','Teacher');
  await waitFor(()=>expect(bridge.calls.some(c=>c.op==='choose'&&c.chat==='current'&&c.id==='teacher')).toBe(true));
});
test('settings: choose the default, make a new style and use it',async()=>{
  const bridge=bridgeWith([]);render(<AnswerStyles bridge={bridge}/>);
  await pick('Answer style','Teacher');
  await waitFor(()=>expect(bridge.calls.at(-1)).toMatchObject({op:'default',id:'teacher'}));
  fireEvent.click(await screen.findByRole('button',{name:'New style'}));
  fireEvent.change(screen.getByLabelText('Style name'),{target:{value:'Night'}});
  await pick('Length','Short');
  fireEvent.click(screen.getByRole('button',{name:'Save'}));
  await waitFor(()=>expect(bridge.calls.find(c=>c.op==='save')).toMatchObject({name:'Night',spec:{length:'short'}}));
  await waitFor(()=>expect(bridge.calls.at(-1)).toMatchObject({op:'default',id:'own-1'}));
});
test('an answer about a file names the pages it rests on and what the file does not contain',async()=>{
  render(<ContextInspector bridge={bridgeWith([])} onClose={()=>{}} shaped={{profile:{name:'Standard',lines:[]},memories:[]}} coverage={[{source:'lease.pdf',complete:false,pages:[2,5],sections:2,of:31}]} check={{checked:2,missing:['26500'],pages:{'lease.pdf':[5]}}}/>);
  expect(await screen.findByText(/pages 2, 5 were read/)).toBeTruthy();
  expect(screen.getByText(/rests on page 5/)).toBeTruthy();
  expect(screen.getByText('Not found in the file: 26500.')).toBeTruthy();
});
