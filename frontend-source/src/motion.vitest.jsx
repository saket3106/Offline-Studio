// PARITY D3 motion: undo toast, Send/Stop morph, per-chat scroll restore, chat cross-fade, menu spring.
import {pageSource} from './pageSource.testutil.js';
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent,act} from '@testing-library/react';
import {ToastHost,showToast,pushToast,toastBottom} from './product.jsx';
afterEach(cleanup);

const main=pageSource();
const css=readFileSync('src/parity.css','utf8');

describe('undo toast',()=>{
  it('shows the action and runs it once when clicked',()=>{
    render(<ToastHost/>);
    const run=vi.fn();
    act(()=>showToast('Moved to Recently deleted',{label:'Undo',run}));
    fireEvent.click(screen.getByRole('button',{name:'Undo'}));
    expect(run).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole('button',{name:'Undo'})).toBeNull();
  });
  it('a second toast keeps the first one and its Undo',()=>{
    render(<ToastHost/>);
    const first=vi.fn(),second=vi.fn();
    act(()=>showToast('Moved to Recently deleted',{label:'Undo',run:first}));
    act(()=>showToast('Archived',{label:'Undo',run:second}));
    const buttons=screen.getAllByRole('button',{name:'Undo'});
    expect(buttons).toHaveLength(2);
    fireEvent.click(buttons[0]);
    expect(first).toHaveBeenCalledTimes(1);
    expect(second).not.toHaveBeenCalled();
    expect(screen.getAllByRole('button',{name:'Undo'})).toHaveLength(1);
    expect(screen.getByText('Archived')).toBeTruthy();
  });
  it('shows at most three, and a repeated plain toast refreshes instead of stacking',()=>{
    expect(pushToast([{text:'a',id:1},{text:'b',id:2},{text:'c',id:3}],{text:'d',id:4}).map(t=>t.text)).toEqual(['b','c','d']);
    expect(pushToast([{text:'Saved',id:1}],{text:'Saved',id:2})).toEqual([{text:'Saved',id:2}]);
    const undo={label:'Undo',run(){}};
    expect(pushToast([{text:'Saved',id:1,action:undo}],{text:'Saved',id:2,action:undo})).toHaveLength(2);
  });
  it('each toast leaves on its own timer',()=>{
    vi.useFakeTimers();
    try{
      render(<ToastHost/>);
      act(()=>showToast('Saved'));
      act(()=>{vi.advanceTimersByTime(1500);});
      act(()=>showToast('Copied'));
      act(()=>{vi.advanceTimersByTime(1000);});
      expect(screen.queryByText('Saved')).toBeNull();
      expect(screen.getByText('Copied')).toBeTruthy();
      act(()=>{vi.advanceTimersByTime(1500);});
      expect(screen.queryByText('Copied')).toBeNull();
    }finally{vi.useRealTimers();}
  });
  it('sits above a message box at the bottom of the window, and at the edge otherwise',()=>{
    expect(toastBottom([{top:813,bottom:869,height:56}],900)).toBe(99);
    expect(toastBottom([{top:420,bottom:480,height:60}],900)).toBe(28);
    expect(toastBottom([{top:0,bottom:0,height:0}],900)).toBe(28);
    expect(toastBottom([],900)).toBe(28);
  });
  it('a question carries no tick',()=>{
    const {container}=render(<ToastHost/>);
    act(()=>showToast('Remember “I live in Pune”?',{label:'Remember',run:()=>{}}));
    expect(container.querySelector('.studio-toast svg')).toBeNull();
  });
  it('a plain toast has no button',()=>{
    render(<ToastHost/>);
    act(()=>showToast('Saved'));
    expect(screen.getByText('Saved')).toBeTruthy();
    expect(screen.queryByRole('button')).toBeNull();
  });
  it('chat delete offers Undo that restores through manageChats',()=>{
    expect(main).toMatch(/showToast\("Moved to Recently deleted", \{ label: "Undo"/);
    expect(main).toMatch(/call\(bridge, "manageChats", JSON\.stringify\(\[chat\.id\]\), true\)/);
  });
});

describe('motion wiring',()=>{
  it('send and stop icons remount so they morph',()=>{
    expect(main).toMatch(/key=\{busy && !busyElsewhere \? "stop" : "send"\} className="send-icon-morph"/);
    expect(css).toMatch(/\.send-button \.send-icon-morph \{[^}]*animation: parity-icon-morph/);
  });
  it('scroll position is kept per chat and restored on chatChanged',()=>{
    expect(main).toMatch(/chatScrollPositions\.get\(event\.id\)/);
    expect(main).toMatch(/pendingScrollRestore\.current != null/);
  });
  it('chat switch cross-fades over 120 ms and menus spring from their trigger',()=>{
    expect(main).toMatch(/inner\.animate\(\[\{ opacity: 0 \}, \{ opacity: 1 \}\], \{ duration: 120/);
    expect(css).toMatch(/\.plus-menu-panel \{ transform-origin: bottom left; animation: parity-menu-in 180ms var\(--ease-spring\)/);
    expect(css).toMatch(/parity-check-draw 160ms/);
    expect(css).toMatch(/prefers-reduced-motion: reduce\) \{\r?\n  \.plus-menu-panel/);
  });
});

describe('sidebar rows and skeletons',()=>{
  it('rows new since the first load slide in and a deleted row collapses before the delete call',()=>{
    expect(main).toMatch(/seenChatIds\.current && !seenChatIds\.current\.has\(chat\.id\) \? "is-new "/);
    expect(main).toMatch(/setRemovingChatId\(chat\.id\); await new Promise\(r => setTimeout\(r, 160\)\); \}\s*const raw = await call\(bridge, "deleteChat"/);
    expect(css).toMatch(/\.sidebar \.history-row\.is-new \{[^}]*parity-row-in/);
  });
  it('lists show skeletons while loading',()=>{
    expect(main).toMatch(/empty=\{!chatsLoaded\?<div className="list-skeleton"/);
    expect(main).toMatch(/className="library-skeleton" aria-busy="true"/);
  });
});

describe('POLISH 1.2 route and overlay motion',()=>{
  // The overlay token and the panel's opening scale were merged into the base rules in styles.css (2026-12-14).
  const css2=readFileSync('src/styles.css','utf8')+readFileSync('src/parity.css','utf8');
  it('views cross-fade over 120 ms on switch',()=>{
    expect(main).toMatch(/\}, \[activeView\]\);/);
    expect(main).toMatch(/el\.animate\?\.\(\[\{ opacity: 0 \}, \{ opacity: 1 \}\], \{ duration: 120/);
  });
  it('settings scrim fades and the panel scales from .98',()=>{
    expect(css2).toMatch(/--motion-overlay: 180ms/);
    expect(css2).toMatch(/\.dialog-overlay \{ transition: opacity var\(--motion-overlay\)/);
    expect(css2).toMatch(/\.settings-dialog\[data-starting-style\],\s*\.settings-dialog\[data-ending-style\] \{ opacity: 0; scale: \.98/);
  });
});

describe('navigation while answering',()=>{
  it('chats stay openable while a reply is written, except in Live Voice or out of a temporary chat',()=>{
    expect(main).toContain('<button type="button" disabled={busy && voiceMode} className="history-item"');
    expect(main).toContain('if (nativeBusy.current && tempChatRef.current && tempChatRef.current !== id)');
    expect(main).not.toContain('if (!id || nativeBusy.current) return false;');
  });
  it('the answering chat is marked and other chats cannot send or stop it',()=>{
    expect(main).toContain('busyChatId === chat.id && <span className="history-answering-dot" role="status" aria-label="Answering"');
    expect(main).toContain('busyElsewhere: !!(busy && busyChatId && chatId && busyChatId !== chatId)');
    expect(main).toMatch(/if \(busyElsewhere\) return;\r?\n {4}if \(busy\) \{ bridge\?\.stop\?\.\(\); return; \}/);
    expect(main).toMatch(/aria-label=\{busyElsewhere \? "Answering in another chat"/);
  });
  it('a task that ends elsewhere toasts with Open and leaves this chat alone',()=>{
    expect(main).toMatch(/if \(elsewhere\) \{ const owner = event\.chatId; showToast\([^;]*\{ label: "Open", run: \(\) => loadChat\(owner\) \}\); \}\s*else setMessages/);
    expect(main).toContain('if ((event.type === "image" || event.type === "error") && event.chatId && currentChatRef.current && event.chatId !== currentChatRef.current) return;');
  });
});

describe('sidebar row keys',()=>{
  it('right-click opens the row menu and F2 renames, both off while busy',()=>{
    expect(main).toContain('onKeyDown={(e) => { if (e.key === "F2" && !busy) { e.preventDefault(); startRename(e, chat); } }}');
    expect(main).toContain('onContextMenu={(e) => { e.preventDefault(); if (!busy) e.currentTarget.parentElement?.querySelector(".history-menu-trigger")?.click(); }}');
  });
});
