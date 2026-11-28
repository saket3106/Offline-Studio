// Data controls 2026-11-28: storage sizes, archived chats, whole-history actions.
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent,waitFor} from '@testing-library/react';
import {DataControls,formatBytes} from './dataControls.jsx';
import {createMockAdapter} from './mockAdapter.js';
afterEach(cleanup);

describe('formatBytes',()=>{
  it('reads like a file manager',()=>{
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(1536)).toBe('1.5 KB');
    expect(formatBytes(3865470566)).toBe('3.6 GB');
    expect(formatBytes(142606336)).toBe('136 MB');
  });
});

describe('Data controls page',()=>{
  it('shows every storage place with its size and clears the voice cache',async()=>{
    const bridge=createMockAdapter();
    render(<DataControls bridge={bridge} busy={false}/>);
    await screen.findByText('Voice cache');
    expect(screen.getByText('Models')).toBeTruthy();
    expect(screen.getByText('30.0 MB')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Clear'}));
    await waitFor(()=>expect(screen.getByRole('button',{name:'Clear'}).disabled).toBe(true));
  });
  it('lists archived chats, opens one and restores it to Recents',async()=>{
    const bridge=createMockAdapter();
    const chats=await new Promise(r=>bridge.getChats(v=>r(JSON.parse(v))));
    const target=chats.find(c=>!c.empty);
    await new Promise(r=>bridge.archiveChats(JSON.stringify([target.id]),true,r));
    const open=vi.fn();
    render(<DataControls bridge={bridge} busy={false} onOpenChat={open}/>);
    fireEvent.click(await screen.findByRole('button',{name:target.title}));
    expect(open).toHaveBeenCalledWith(target.id);
    fireEvent.click(screen.getByRole('button',{name:`Restore ${target.title} to Recents`}));
    await screen.findByText(/No archived chats/);
    const after=await new Promise(r=>bridge.getChats(v=>r(JSON.parse(v))));
    expect(after.find(c=>c.id===target.id).archived).toBe(false);
  });
  it('disables erasing when Recently deleted is empty and while a task runs',async()=>{
    const bridge=createMockAdapter();
    render(<DataControls bridge={bridge} busy={true}/>);
    await screen.findByText('Nothing waiting to be erased.');
    expect(screen.getByRole('button',{name:'Empty'}).disabled).toBe(true);
    expect(screen.getByRole('button',{name:'Delete all'}).disabled).toBe(true);
  });
});
