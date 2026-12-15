// E1: the new-chat home screen.
import {pageSource} from './pageSource.testutil.js';
import {readFileSync} from 'node:fs';
import {describe,it,expect} from 'vitest';
import {homeGreeting} from './product.jsx';

const main = pageSource(), css = readFileSync('src/home.css','utf8');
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
  it('never traps the fixed-position composer menus (no transform on the slot, no held animation)',()=>{
    const slot=css.slice(css.indexOf('.chat-workspace.is-empty .chat-composer-slot {'));
    expect(slot.slice(0,slot.indexOf('}'))).toMatch(/transform: none(?: !important)?;/);
    const entrance=css.split(String.fromCharCode(10)).find(line=>line.startsWith('.chat-workspace.is-empty .composer-wrap {'));
    expect(entrance).toContain('backwards');
    expect(entrance).not.toMatch(/(both|forwards)/);
  });
  it('keeps the temporary-chat note below the composer instead of pulling it up into it',()=>{
    const rules=css.split(String.fromCharCode(10)).filter(line=>line.includes('.chat-editorial-subtitle {'));
    expect(rules.length).toBeGreaterThan(0);
    for(const rule of rules)expect(rule).not.toMatch(/margin[^;]*: *-/);
  });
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
    expect(css).toMatch(/min-height: 56px(?: !important)?; border-radius: 28px(?: !important)?; padding: 10px 10px 10px 18px(?: !important)?;/);
    expect(css).toMatch(/width: min\(720px, calc\(100% - 32px\)\)(?: !important)?; max-width: 720px/);
    expect(css).toMatch(/font-size: 28px(?: !important)?; font-weight: 600(?: !important)?;/);
    expect(css).toMatch(/home-rise 140ms[^;]*40ms backwards/);
  });
});
