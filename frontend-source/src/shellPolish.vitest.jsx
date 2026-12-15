// PARITY A2 shell polish: rail indicator, effort chevron, Help me write chip, action row, temporary chat, thought row.
import {pageSource} from './pageSource.testutil.js';
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,afterEach} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {Rail,COMPOSER_TOOLS,applyComposerTool,ToolChip,EffortMenu} from './shell.jsx';
afterEach(cleanup);

const main=pageSource();
const css=readFileSync('src/parity.css','utf8');

describe('rail',()=>{
  it('marks the current destination with a filled square and one edge indicator',()=>{
    render(<Rail activeView="library" onNavigate={()=>{}} onHome={()=>{}} sidebarOpen={true} onExpandSidebar={()=>{}} profile={null}/>);
    expect(screen.getByRole('button',{name:'Library'}).getAttribute('aria-current')).toBe('page');
    expect(document.querySelectorAll('.rail-indicator').length).toBe(1);
    expect(document.querySelector('.rail-indicator').className).toContain('is-visible');
    expect(css).toMatch(/\.app-rail \.rail-button\.nav-item\.selected[^{]*\{[^}]*box-shadow: none(?: !important)?/);
    // The sidebar's .side-primary .nav-item height (38px !important) must not stretch the 36x36 rail square.
    expect(css).toMatch(/\.app-rail \.rail-button \{[^}]*height: 36px !important/);
  });
  it('keeps one sidebar toggle: the rail button, with its shortcut',()=>{
    render(<Rail activeView="chat" onNavigate={()=>{}} onHome={()=>{}} sidebarOpen={false} onExpandSidebar={()=>{}} profile={null}/>);
    expect(screen.getByRole('button',{name:'Open sidebar'}).title).toBe('Open sidebar · Ctrl+B');
    expect(main).not.toContain('<IconButton title="Expand sidebar"');
    expect(main).not.toContain('aria-label="Expand sidebar"');
  });
});

describe('home highlight',()=>{
  it('marks Home current only for a fresh chat, not while a conversation is open',()=>{
    const {rerender}=render(<Rail activeView="chat" onNavigate={()=>{}} onHome={()=>{}} sidebarOpen={false} onExpandSidebar={()=>{}} profile={null}/>);
    expect(screen.getByRole('button',{name:'Home'}).getAttribute('aria-current')).toBe('page');
    rerender(<Rail activeView="chat" inConversation onNavigate={()=>{}} onHome={()=>{}} sidebarOpen={false} onExpandSidebar={()=>{}} profile={null}/>);
    expect(screen.getByRole('button',{name:'Home'}).getAttribute('aria-current')).toBe(null);
  });
});

describe('open sidebar navigation',()=>{
  it('lists labelled destinations without the rail, indicator or a second New chat entry',()=>{
    const seen=[];
    render(<Rail expanded activeView="library" onNavigate={view=>seen.push(view)} sidebarOpen={true}/>);
    expect(document.querySelector('.app-rail')).toBeNull();
    expect(document.querySelector('.rail-indicator')).toBeNull();
    expect(screen.queryByRole('button',{name:'Home'})).toBeNull();
    expect(screen.getByRole('button',{name:'Library'}).getAttribute('aria-current')).toBe('page');
    expect(screen.queryByRole('button',{name:'Assistant'})).toBeNull(); // merged into chat and Live Voice 2026-12-13
    fireEvent.click(screen.getByRole('button',{name:'Knowledge'}));
    expect(seen).toEqual(['knowledge']);
  });
  it('keeps the brand to its name, with no logo mark',()=>{
    expect(main).toContain('<span className="brand-name">Offline Studio</span>');
    expect(main).not.toContain('brand-glyph');
  });
});

describe('composer chips',()=>{
  it('composer tools are Web search and Create image; Write or edit is gone (2026-12-13)',()=>{
    expect(Object.keys(COMPOSER_TOOLS)).toEqual(['web','image']);
    expect(applyComposerTool('write','a note')).toBe('a note');
    let removed=false;
    render(<ToolChip tool="web" onRemove={()=>{removed=true;}}/>);
    fireEvent.click(screen.getByRole('button',{name:'Remove Web search'}));
    expect(removed).toBe(true);
  });
  it('the effort chip uses a down chevron and opens upward',()=>{
    render(<EffortMenu value="auto" onChange={()=>{}}/>);
    const chip=screen.getByRole('button',{name:'Thinking effort: Auto'});
    expect(chip.querySelector('.lucide-chevron-down')).not.toBeNull();
    expect(chip.querySelector('.lucide-chevron-right')).toBeNull();
  });
});

describe('message actions and states',()=>{
  it('keeps Copy, ratings, Read aloud, Regenerate and More visible; Bookmark and details move into More',()=>{
    const row=main.slice(main.indexOf('<div className="message-actions">'),main.indexOf('<div className="message-meta-info">'));
    const order=['Copy response','Good response','Bad response','Read aloud offline','<RegenerateMenu','aria-label="More actions"'].map(s=>row.indexOf(s));
    expect(order.every(i=>i>=0)).toBe(true);
    expect([...order].sort((a,b)=>a-b)).toEqual(order);
    expect(row).toContain('"Remove bookmark":"Bookmark"');
    expect(row).toContain('Response details</ActionMenu.Item>');
    expect(row).not.toContain('aria-label="Search the web for this"');
    expect(main).toContain('Try again with web search');
    expect(main).toMatch(/\(performanceMode \|\| detailedPresentation\) && message\.duration != null/);
  });
  it('Response details shows stage timings to everyone; identity hashes stay developer-only',()=>{
    const upgrade=readFileSync('src/upgrade.css','utf8');
    expect(upgrade).toContain('dl > div:nth-child(n + 4):not(.detail-stage)');
    for(const row of ['Total time','Model load','Retrieval','Prompt prefill','First answer visible']) expect(main).toMatch(new RegExp('DETAIL_STAGE_ROWS = new Set\\([^)]*"'+row+'"'));
    expect(main).toContain('className={DETAIL_STAGE_ROWS.has(k)?"detail-stage":undefined}');
  });
  it('temporary chat shows a pressed button and a dashed composer; the thought row has one chevron',()=>{
    expect(main).toContain('className={"main-panel"+(temporary?" is-temporary":"")}');
    expect(css).toContain('.main-panel.is-temporary .composer-shell { border-style: dashed');
    expect(css).toContain('.thought-for > summary::before { content: none !important');
    expect(css).toContain('.task-tray-button.is-empty { display: none; }');
  });
});
