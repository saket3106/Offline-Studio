import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup,waitFor} from '@testing-library/react';
import {AgentPermissionChoice} from './agent.jsx';
afterEach(cleanup);

describe('Agent permission level (owner 2026-11-13: a true Full access mode)',()=>{
 it('shows the saved level and saves a new one',async()=>{
  const request=vi.fn(async()=>({ok:true,autonomy:'full_access'}));const onInfo=vi.fn();
  render(<AgentPermissionChoice info={{autonomy:'risky_only'}} onInfo={onInfo} request={request}/>);
  expect(screen.getByRole('radio',{name:'Ask for risky steps'}).getAttribute('aria-checked')).toBe('true');
  expect(screen.getByRole('radiogroup').textContent).toMatch(/Deletes, renames and risky commands ask first/);
  fireEvent.click(screen.getByRole('radio',{name:'Full access'}));
  await waitFor(()=>expect(onInfo).toHaveBeenCalledWith({autonomy:'full_access'}));
  expect(request).toHaveBeenCalledWith('setAgentAutonomy','full_access');
 });
 it('says what full access still keeps off-limits',()=>{
  render(<AgentPermissionChoice info={{autonomy:'full_access'}} onInfo={()=>{}} request={vi.fn()}/>);
  expect(screen.getByRole('radio',{name:'Full access'}).getAttribute('aria-checked')).toBe('true');
  expect(screen.getByRole('radiogroup').textContent).toMatch(/System commands and Offline Studio's own folders stay off-limits/);
 });
 it('cannot change while a task runs, and reports a refusal',async()=>{
  const {rerender}=render(<AgentPermissionChoice info={{autonomy:'risky_only',active:true}} onInfo={()=>{}} request={vi.fn()}/>);
  expect(screen.getByRole('radio',{name:'Full access'}).disabled).toBe(true);
  const onError=vi.fn();
  rerender(<AgentPermissionChoice info={{autonomy:'risky_only'}} onInfo={()=>{}} request={async()=>({ok:false,error:'Finish or cancel the active task first.'})} onError={onError}/>);
  fireEvent.click(screen.getByRole('radio',{name:'Full access'}));
  await waitFor(()=>expect(onError).toHaveBeenCalledWith('Finish or cancel the active task first.'));
 });
});
