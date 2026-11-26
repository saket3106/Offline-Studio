// E1: the new-chat home screen.
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,afterEach} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {QuickActions,QUICK_ACTIONS} from './shell.jsx';
import {homeGreeting} from './product.jsx';
import {RecentChats,chatDay} from './shell.jsx';
afterEach(cleanup);

const main = readFileSync('src/main.jsx','utf8'), css = readFileSync('src/home.css','utf8');
const evening = new Date(2026,10,18,19,30);

describe('home greeting',()=>{
  it('greets by time of day and the saved name, then rotates',()=>{
    expect(homeGreeting('Saket',evening,0)).toBe('Good evening, Saket.');
    expect(homeGreeting('',evening,0)).toBe('Good evening.');
    expect(homeGreeting('Saket',evening,1)).toBe('What’s on your mind, Saket?');
    expect(homeGreeting('Saket',evening,3)).toBe('Good evening, Saket.');
    expect(homeGreeting('Saket',new Date(2026,10,18,1),0)).toBe('Up late, Saket?');
  });
  it('the first home of a session shows the time greeting',()=>{
    expect(main).toMatch(/homeGreeting\(userName,new Date\(\),greetingTurnFor\(chatId\)\)/);
    expect(main).toMatch(/greetingTurns = \{ chat: undefined, n: -1 \}/);
  });
});

describe('home layout',()=>{
  it('four suggestions in order, and Analyze a file opens the file picker',()=>{
    expect(QUICK_ACTIONS.map(a=>a.label)).toEqual(['Create an image','Write or edit','Analyze a file','Look something up']);
    const seen=[];const on=e=>seen.push(e.detail.tool);window.addEventListener('studio:composer-tool',on);
    render(<QuickActions/>);
    fireEvent.click(screen.getByRole('button',{name:/Analyze a file/}));
    window.removeEventListener('studio:composer-tool',on);
    expect(seen).toEqual(['file']);
    expect(main).toContain('if (next === "file") { chooseFile("all"); return; }');
  });
  it('placeholder, privacy line, no model dot',()=>{
    expect(main).toContain(': "Ask anything")}');
    expect(main).toContain('<p className="home-footer">Everything stays on this computer.</p>');
    expect(main).not.toContain('model-indicator state-');
  });
  it('two-row composer, card grid and normal-flow column (redesign 2026-11-26)',()=>{
    expect(css).toMatch(/min-height: 104px !important; border-radius: 28px !important/);
    expect(css).toMatch(/width: min\(var\(--home-column, 780px\), calc\(100% - 48px\)\) !important/);
    expect(css).toMatch(/position: static !important/);  // short windows scroll instead of overlapping
    expect(css).toMatch(/grid-template-columns: repeat\(4, minmax\(0, 1fr\)\)/);
    expect(css).toMatch(/home-rise 140ms[^;]*80ms both/);  // 80 ms stagger + 140 ms = 220 ms
  });
});

describe('recent chats on the home screen',()=>{
  const chats=[{id:'a',title:'Older',updated:'2026-11-01T10:00:00'},{id:'b',title:'Newest',updated:'2026-11-20T10:00:00'},
    {id:'c',title:'New chat',updated:'2026-11-21T10:00:00'},{id:'d',title:'Middle',updated:'2026-11-10T10:00:00'},{id:'e',title:'Oldest',updated:'2026-10-01T10:00:00'}];
  it('lists the three latest titled chats, newest first, and opens one',()=>{
    const opened=[];
    render(<RecentChats chats={chats} onOpen={id=>opened.push(id)}/>);
    const rows=screen.getAllByRole('listitem').map(li=>li.querySelector('span').textContent);
    expect(rows).toEqual(['Newest','Middle','Older']);
    fireEvent.click(screen.getByText('Newest'));
    expect(opened).toEqual(['b']);
    cleanup();
  });
  it('renders nothing without history',()=>{
    const {container}=render(<RecentChats chats={[]} onOpen={()=>{}}/>);
    expect(container.innerHTML).toBe('');
    cleanup();
  });
  it('reads epoch seconds from the backend (not January 1970)',()=>{
    const now=new Date(2026,10,26,12), seconds=Math.floor(now.getTime()/1000);
    expect(chatDay(seconds,now)).toBe('Today');
    expect(chatDay(String(seconds-86400)+'.5',now)).toBe('Yesterday');
    render(<RecentChats chats={[{id:'x',title:'Old',updated:seconds-999999},{id:'y',title:'New',updated:seconds}]} onOpen={()=>{}}/>);
    expect(screen.getAllByRole('listitem')[0].textContent).toContain('New');
  });
  it('names today and yesterday',()=>{
    const now=new Date(2026,10,26,12);
    expect(chatDay('2026-11-26T01:00:00',now)).toBe('Today');
    expect(chatDay('2026-11-25T23:00:00',now)).toBe('Yesterday');
    expect(chatDay('',now)).toBe('');
  });
});
