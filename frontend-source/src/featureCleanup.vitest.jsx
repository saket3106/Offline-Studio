// Feature clean-up 2026-12-13 (owner's picks): no menu bar, no Workspace context panel, a quiet runtime chip,
// a + menu without duplicates, no Write or edit tool, and Agent mode as a + menu item with a chip while on.
import {pageSource} from './pageSource.testutil.js';
import {describe,it,expect} from 'vitest';
import {render,cleanup} from '@testing-library/react';
import {readFileSync,existsSync} from 'node:fs';
import React from 'react';
import {StatusChip,COMPOSER_TOOLS} from './shell.jsx';

const main=pageSource();

describe('runtime chip',()=>{
  it('shows nothing while idle with no model loaded',()=>{
    const {container}=render(<StatusChip modelHealth={{loaded:false}} busy={false}/>);
    expect(container.querySelector('.status-chip')).toBeNull();cleanup();
  });
  it('is only a dot while idle with a model loaded',()=>{
    const {container}=render(<StatusChip modelHealth={{loaded:true,modelName:'m'}} busy={false}/>);
    const chip=container.querySelector('.status-chip');
    expect(chip.classList.contains('is-quiet')).toBe(true);expect(chip.textContent).not.toContain('Ready');cleanup();
  });
  it('says Working while busy and names what needs you',()=>{
    let r=render(<StatusChip modelHealth={{loaded:false}} busy status="Reading"/>);
    expect(r.container.textContent).toContain('Working');cleanup();
    r=render(<StatusChip modelHealth={{loaded:true}} busy={false} attention="Needs your OK"/>);
    expect(r.container.textContent).toContain('Needs your OK');cleanup();
  });
});

describe('removed features stay removed',()=>{
  it('has no menu bar, help dialogs or Workspace context button',()=>{
    expect(existsSync('src/menus.jsx')).toBe(false);
    expect(main).not.toContain('AppMenuBar');expect(main).not.toContain('HelpDialog');
    expect(main).not.toContain('title="Workspace context"');expect(main).not.toContain('toggleStatusBar');
  });
  it('the + menu has no project or image studio duplicates and offers Agent mode',()=>{
    expect(main).not.toContain('label:"Work in a project"');expect(main).not.toContain('{id:"studio",label:"Image studio"');
    expect(main).toContain('{id:"agent",label:"Agent mode"');
    expect(main).not.toContain('className="agent-mode-toggle"');
    expect(main).toContain('aria-label="Turn off Agent mode"');
  });
  it('composer tools are only Web search and Create image',()=>{
    expect(Object.keys(COMPOSER_TOOLS)).toEqual(['web','image']);
  });
});
