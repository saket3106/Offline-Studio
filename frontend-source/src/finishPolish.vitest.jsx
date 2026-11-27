// Finished-product polish (2026-11-28): grouped shortcuts, sectioned command palette, About, empty states.
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {ShortcutsDialog,KEYBOARD_SHORTCUTS,SHORTCUT_GROUPS,CommandPalette,commandIcon} from './product.jsx';
import {AboutDialog} from './upgrade.jsx';
afterEach(cleanup);

describe('keyboard shortcuts sheet',()=>{
  it('puts every shortcut in exactly one group',()=>{
    const grouped=SHORTCUT_GROUPS.flatMap(([,labels])=>labels);
    expect(new Set(grouped).size).toBe(grouped.length);
    expect([...grouped].sort()).toEqual(KEYBOARD_SHORTCUTS.map(([label])=>label).sort());
  });
  it('renders the group headings',()=>{
    render(<ShortcutsDialog open onClose={()=>{}}/>);
    for (const [group] of SHORTCUT_GROUPS) expect(screen.getByRole('heading',{name:group})).toBeTruthy();
  });
});

describe('command palette',()=>{
  it('shows a Chats section with the chat title alone and opens it',()=>{
    const open=vi.fn();
    render(<CommandPalette open onOpenChange={()=>{}} actions={[{label:'Settings',run:()=>{}},{id:'chat-1',label:'Open chat: Trip plan',run:open}]}/>);
    expect(screen.getByText('Go to')).toBeTruthy();
    expect(screen.getByText('Chats')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Trip plan'}));
    expect(open).toHaveBeenCalled();
  });
  it('gives known actions their own icon and unknown ones a neutral one',()=>{
    expect(commandIcon({label:'Settings'})).not.toBe(commandIcon({label:'Something new'}));
    expect(commandIcon({id:'chat-9',label:'Open chat: x'})).toBe(commandIcon({id:'chat-2',label:'Open chat: y'}));
  });
});

describe('about',()=>{
  it('describes the app and keeps the licence list',()=>{
    render(<AboutDialog open onClose={()=>{}}/>);
    expect(screen.getByText(/Everything runs on this PC/)).toBeTruthy();
    expect(screen.getByText('Open-source licences')).toBeTruthy();
    expect(screen.getByRole('button',{name:'Done'})).toBeTruthy();
  });
});
