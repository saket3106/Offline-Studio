// E1: the new-chat home screen.
import {readFileSync} from 'node:fs';
import {describe,it,expect} from 'vitest';
import {homeGreeting} from './product.jsx';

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
  it('has no shortcut cards or chips; Analyze a file stays in the + menu',()=>{
    expect(main).not.toContain('QuickActions');
    expect(css).not.toContain('home-quick');
    expect(main).toContain('if (next === "file") { chooseFile("all"); return; }');
  });
  it('placeholder, no model dot, nothing under the shortcuts',()=>{
    expect(main).toContain(': "Ask anything")}');
    expect(main).not.toContain('home-footer');
    expect(main).not.toContain('RecentChats');
    expect(main).not.toContain('model-indicator state-');
  });
  it('minimal home: one-line composer (owner request 2026-11-26)',()=>{
    expect(css).toMatch(/min-height: 56px !important; border-radius: 28px !important; padding: 10px 10px 10px 18px !important;/);
    expect(css).toMatch(/width: min\(720px, calc\(100% - 32px\)\) !important; max-width: 720px/);
    expect(css).toMatch(/font-size: 28px !important; font-weight: 600 !important;/);
    expect(css).toMatch(/home-rise 140ms[^;]*40ms both/);
  });
});
