import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup} from '@testing-library/react';
import {TaskTray} from './assistantCards.jsx';
afterEach(cleanup);

const h=()=>({onExecute:vi.fn(),onCancel:vi.fn(),onDismiss:vi.fn(),onSaveEmail:vi.fn(),onStopRun:vi.fn(),onDismissRun:vi.fn(),onHideToast:vi.fn()});
const email={id:'e1',kind:'email',status:'awaiting',subject:'Tap repair',body:'Dear landlord',to:'',configured:false,summary:'Email to recipient.',request:'Email my landlord'};

describe('task tray (owner: tasks at the top right, not in the middle of the chat)',()=>{
 it('is closed and quiet with no tasks; opens an empty state',()=>{
  render(<TaskTray cards={[]} {...h()}/>);
  expect(screen.queryByRole('dialog')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Tasks'}));
  expect(screen.getByRole('dialog',{name:'Tasks'}).textContent).toMatch(/Nothing yet/);
 });
 it('a new task that needs the user opens the tray on its editable draft',()=>{
  const handlers=h();const {rerender}=render(<TaskTray cards={[]} {...handlers}/>);
  rerender(<TaskTray cards={[email]} {...handlers}/>);
  const dialog=screen.getByRole('dialog',{name:'Tasks'});
  expect(dialog.textContent).toMatch(/Needs you/);
  expect(screen.getByLabelText('Subject').value).toBe('Tap repair');
  fireEvent.click(screen.getByRole('button',{name:'Cancel task'}));
  expect(handlers.onCancel).toHaveBeenCalledWith('e1');
 });
 it('lists PC-assistant runs, stops active ones and clears finished tasks with Clear all completed',()=>{
  const handlers=h();
  render(<TaskTray cards={[{id:'d',kind:'launch',status:'done',summary:'Opened Notepad'}]} runs={[{id:'r',request:'turn on gaming mode',status:'running',startedAt:Date.now()/1000}]}
    renderRun={(run)=><p>run {run.id}</p>} {...handlers}/>);
  fireEvent.click(screen.getByRole('button',{name:'Tasks'}));
  expect(screen.getByText('1 active · 1 finished')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Stop task'}));
  expect(handlers.onStopRun).toHaveBeenCalledWith('r');
  fireEvent.click(screen.getByRole('button',{name:'Clear all completed'}));
  expect(handlers.onDismiss).toHaveBeenCalledWith('d');
 });
 it('individual remove X button dismisses finished or cancels active task immediately',()=>{
  const handlers=h();
  render(<TaskTray cards={[{id:'d1',kind:'launch',status:'done',summary:'Opened Notepad'}]} {...handlers}/>);
  fireEvent.click(screen.getByRole('button',{name:'Tasks'}));
  const removeBtn=screen.getByRole('button',{name:'Remove task'});
  fireEvent.click(removeBtn);
  expect(handlers.onDismiss).toHaveBeenCalledWith('d1');
 });
 it('Escape closes the panel',()=>{
  render(<TaskTray cards={[]} {...h()}/>);
  fireEvent.click(screen.getByRole('button',{name:'Tasks'}));
  fireEvent.keyDown(document,{key:'Escape'});
  expect(screen.queryByRole('dialog')).toBeNull();
 });
});
