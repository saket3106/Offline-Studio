// E1: the new-chat home screen.
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,afterEach} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {QuickActions,QUICK_ACTIONS} from './shell.jsx';
import {homeGreeting} from './product.jsx';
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
  it('composer, greeting and chip numbers from the brief',()=>{
    expect(css).toMatch(/min-height: 56px !important; border-radius: 28px !important; padding: 10px 10px 10px 18px !important;/);
    expect(css).toMatch(/width: min\(768px, calc\(100% - 32px\)\) !important; max-width: 768px/);
    expect(css).toMatch(/top: 38% !important/);
    expect(css).toMatch(/font-size: 32px !important; font-weight: 600 !important;[^}]*letter-spacing: -0.02em/);
    expect(css).toMatch(/height: 36px !important; padding: 0 14px !important;[\s\S]*font: 500 14px\/1/);
    expect(css).toMatch(/home-rise 140ms[^;]*80ms both/);  // 80 ms stagger + 140 ms = 220 ms
  });
});
