// POLISH 1.5: the theme control reads Black / Paper / System and switching cross-fades over 200 ms.
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {ThemeSegment,fadeTheme} from './upgrade.jsx';
afterEach(()=>{cleanup();delete document.startViewTransition;document.documentElement.className='';vi.useRealTimers();});

describe('theme control',()=>{
  it('names the themes Black, Paper and System',()=>{
    render(<ThemeSegment/>);
    expect(screen.getAllByRole('radio').map(b=>b.textContent)).toEqual(['Black','Paper','System']);
  });
  it('uses a view transition when available',()=>{
    const apply=vi.fn(); let resolve; const finished=new Promise(r=>{resolve=r;});
    document.startViewTransition=vi.fn(fn=>{fn();return {finished};});
    fadeTheme(apply);
    expect(apply).toHaveBeenCalledTimes(1);
    expect(document.documentElement.classList.contains('theme-view-fade')).toBe(true);
  });
  it('falls back to a 200 ms colour transition',()=>{
    vi.useFakeTimers(); const apply=vi.fn();
    fadeTheme(apply);
    expect(apply).toHaveBeenCalledTimes(1);
    expect(document.documentElement.classList.contains('theme-fading')).toBe(true);
    vi.advanceTimersByTime(230);
    expect(document.documentElement.classList.contains('theme-fading')).toBe(false);
  });
  it('clicking Paper applies through the fade',()=>{
    render(<ThemeSegment/>);
    fireEvent.click(screen.getByRole('radio',{name:'Paper'}));
    expect(screen.getByRole('radio',{name:'Paper'}).getAttribute('aria-checked')).toBe('true');
  });
  it('css sets 200 ms for both paths',()=>{
    const css=readFileSync('src/parity.css','utf8');
    expect(css).toMatch(/view-transition-new\(root\)[^}]*animation-duration: 200ms/);
    expect(css).toMatch(/theme-fading[^}]*background-color 200ms/);
  });
});
