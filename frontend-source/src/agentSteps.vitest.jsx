import React from 'react';
import {test,expect,vi} from 'vitest';
import {render,screen,fireEvent,act} from '@testing-library/react';
import {AgentLiveSteps,AgentWorkspacePanel} from './agent.jsx';
globalThis.IS_REACT_ACT_ENVIRONMENT=true;

function setup(){
 const listeners=new Set();const bridge={event:{connect:fn=>listeners.add(fn),disconnect:fn=>listeners.delete(fn)},cancelAgent:vi.fn()};
 const request=vi.fn(async()=>({ok:true}));
 return {bridge,request,send:event=>act(()=>listeners.forEach(fn=>fn(JSON.stringify({type:'agentStatus',chatId:'one',taskId:'task',...event}))))};
}
const ask=(tool,preview,extra={})=>({state:'AWAITING_APPROVAL',approval:{requestId:'r1',digest:'d'.repeat(64),expiresInSeconds:90,tool,preview,canAlwaysAllow:true,...extra}});

test('a file change asks inline with Approve, Deny and Always allow',async()=>{
 const env=setup();render(<AgentLiveSteps bridge={env.bridge} chatId="one" request={env.request}/>);
 await env.send(ask('write_workspace_file',{target:'notes.md',effects:'Write one file',diff:'+hello'}));
 expect(screen.getByRole('group',{name:'Approval needed'})).toBeTruthy();
 expect(screen.getByText('Allow this change?')).toBeTruthy();
 await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Always allow'}));});
 expect(env.request).toHaveBeenCalledWith('approveAgentAlways','task','r1','d'.repeat(64));
 expect(screen.queryByRole('group',{name:'Approval needed'})).toBeNull();
 expect(screen.getByRole('status').textContent).toMatch(/until Offline Studio restarts/);
});

test('approve and deny send one answer each',async()=>{
 const env=setup();render(<AgentLiveSteps bridge={env.bridge} chatId="one" request={env.request}/>);
 await env.send(ask('run_command',{command:'npm test'}));
 expect(screen.getByText('npm test')).toBeTruthy();
 await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Approve'}));});
 expect(env.request).toHaveBeenLastCalledWith('approveAgent','task','r1','d'.repeat(64),true);
 await env.send({...ask('run_command',{command:'rm x'}),approval:{...ask('run_command',{command:'rm x'}).approval,requestId:'r2'}});
 await act(async()=>{fireEvent.click(screen.getByRole('button',{name:'Deny'}));});
 expect(env.request).toHaveBeenLastCalledWith('approveAgent','task','r2','d'.repeat(64),false);
});

test('reviewed-code execution needs trust and never offers Always allow',async()=>{
 const env=setup();render(<AgentLiveSteps bridge={env.bridge} chatId="one" request={env.request}/>);
 await env.send(ask('run_python_tests',{target:'t.py',files:[]},{canAlwaysAllow:false}));
 expect(screen.queryByRole('button',{name:'Always allow'})).toBeNull();
 expect(screen.getByRole('button',{name:'Approve'}).disabled).toBe(true);
});

test('another chat\'s request is ignored and the side panel skips its dialog when inline',async()=>{
 const env=setup();
 render(<><AgentLiveSteps bridge={env.bridge} chatId="two" request={env.request}/><AgentWorkspacePanel inlineApprovals bridge={env.bridge} chatId="one" request={vi.fn(async()=>[])} info={{available:true}} onInfo={()=>{}} onDisable={()=>{}}/></>);
 await env.send(ask('write_workspace_file',{target:'a'}));
 expect(screen.queryByRole('group',{name:'Approval needed'})).toBeNull();
 expect(screen.queryByRole('dialog')).toBeNull();
});
