// The Assistant page merged into chat and Live Voice (owner pick 2026-12-13). What stays: the run card the task
// tray shows for PC actions, the run merge, and the one setting (Settings › Voice).
import {pageSource} from './pageSource.testutil.js';
import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {readFileSync} from 'node:fs';
import {RunCard,mergeRun} from './assistantWorkspace.jsx';
afterEach(cleanup);
const main=pageSource(),shell=readFileSync('src/shell.jsx','utf8');

describe('PC actions after the Assistant page merge',()=>{
 it('a waiting step offers Allow and Skip; found files open on click',()=>{
  const run={id:'r',request:'lock my pc',status:'awaiting',route:'rules',steps:[{tool:'lock_pc',args:{},risk:'confirm',status:'awaiting',message:''},
   {tool:'find_files',args:{query:'resume'},risk:'low',status:'done',message:'Found 1 file(s).',files:['C:\\Users\\me\\Documents\\resume.pdf']}]};
  const onDecide=vi.fn(),onOpenFile=vi.fn();
  render(<RunCard run={run} onDecide={onDecide} onCancel={vi.fn()} onOpenFile={onOpenFile}/>);
  fireEvent.click(screen.getByRole('button',{name:'Allow'}));expect(onDecide).toHaveBeenCalledWith('r',0,true);
  fireEvent.click(screen.getByRole('button',{name:'Skip'}));expect(onDecide).toHaveBeenCalledWith('r',0,false);
  fireEvent.click(screen.getByRole('button',{name:'resume.pdf'}));expect(onOpenFile).toHaveBeenCalledWith('C:\\Users\\me\\Documents\\resume.pdf');
 });
 it('runs merge newest first and ignore stale frames',()=>{
  const merged=mergeRun(mergeRun([], {id:'a',status:'done'}),{id:'b',status:'running'});
  expect(merged.map(r=>r.id)).toEqual(['b','a']);
  expect(mergeRun(merged,{id:'a',status:'error'})[1].status).toBe('error');
  const runs=mergeRun([],{id:'t',revision:4,status:'done'});
  expect(mergeRun(runs,{id:'t',revision:3,status:'running'})).toBe(runs);
 });
 it('a press in another app shows what will happen, not window numbers',()=>{
  render(<RunCard run={{id:'r',status:'awaiting',request:'click delete',steps:[{tool:'click_confirmed',risk:'confirm',status:'awaiting',question:'Press Delete in File Explorer',args:{name:'delete',window:'66123',number:'4',target:'Press Delete in File Explorer'}}]}} onDecide={()=>{}}/>);
  expect(screen.getByRole('group',{name:'Confirm Click'}).textContent).toContain('Press Delete in File Explorer');
  expect(document.body.textContent).not.toContain('66123');
 });
 it('has no Assistant page; Hey Studio opens Live Voice in chat; the auto-run choice is in Settings › Voice',()=>{
  expect(shell).not.toContain('view: "assistant"');
  expect(main).not.toContain('AssistantWorkspace');
  expect(main).not.toContain('"setAssistantVoiceMode"');
  expect(main).toContain('setActiveView("chat"); activeViewRef.current = "chat";');
  expect(main).toContain('<PcActionsSetting bridge={bridge}/>');
  expect(main).toContain('{id:"live-screen",label:"Live Screen"');
  for(const name of ['live_desktop','live_control','live_mouse','live_excluded_apps'])expect(main).toContain(`"${name}"`);
 });
});
