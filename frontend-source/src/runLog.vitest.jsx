import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {RunCard} from './assistantWorkspace.jsx';
afterEach(cleanup);

const handlers=()=>({onDecide:vi.fn(),onCancel:vi.fn(),onOpenFile:vi.fn()});

describe('assistant run card',()=>{
 it('asks before a confirm-tier step and sends the decision',()=>{
  const h=handlers();
  render(<RunCard run={{id:'r1',request:'turn on gaming mode',status:'awaiting',route:'rules',steps:[{tool:'power_mode',args:{mode:'performance'},risk:'confirm',status:'awaiting'}]}} {...h}/>);
  const card=screen.getByRole('group',{name:'Confirm Power mode'});
  expect(screen.getByRole('status').textContent).toBe('Needs your OK');expect(card.textContent).toContain('performance');expect(card.textContent).toContain('Changes something on this PC');
  expect(screen.getByRole('button',{name:'Allow'})).toBeTruthy();
  expect(screen.getByRole('button',{name:'Skip'})).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Allow'}));expect(h.onDecide).toHaveBeenCalledWith('r1',0,true);
  fireEvent.click(screen.getByRole('button',{name:'Skip'}));expect(h.onDecide).toHaveBeenCalledWith('r1',0,false);
 });
 it('a finished run shows plain results, no raw log or millisecond timings (owner 2026-11-13)',()=>{
  const run={id:'r2',request:'open spotify and set volume to 30',status:'done',route:'model',planMs:840,totalMs:1320,
   steps:[{tool:'open_app',args:{name:'spotify'},risk:'low',status:'done',message:'Opened Spotify.',ms:310},{tool:'volume',args:{level:30},risk:'low',status:'error',message:'No audio device.'}]};
  const {container}=render(<RunCard run={run} {...handlers()}/>);
  expect(screen.getByText('Opened Spotify.')).toBeTruthy();expect(screen.getByText('No audio device.')).toBeTruthy();
  expect(container.textContent).not.toMatch(/Execution log|\d+ ms|\d\.\d s/);
 });
});

