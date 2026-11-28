// Appearance 2026-11-28: accent swatches, font menus, theme tiles, presentation variables.
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {AccentSwatches,ACCENTS,fontOptions,applyPresentationToDOM,PRESENTATION_DEFAULTS} from './product.jsx';
import {ThemeSegment} from './upgrade.jsx';
afterEach(cleanup);

describe('accent swatches',()=>{
  it('lists every accent as a radio and reports a click',()=>{
    const pick=vi.fn();
    render(<AccentSwatches value="neutral" onChange={pick}/>);
    expect(screen.getAllByRole('radio')).toHaveLength(ACCENTS.length);
    expect(screen.getByRole('radio',{name:'Default'}).getAttribute('aria-checked')).toBe('true');
    fireEvent.click(screen.getByRole('radio',{name:'Blue'}));
    expect(pick).toHaveBeenCalledWith('blue');
  });
  it('moves with the arrow keys and shows an old "sage" choice as green',()=>{
    const pick=vi.fn();
    render(<AccentSwatches value="sage" onChange={pick}/>);
    const green=screen.getByRole('radio',{name:'Green'});
    expect(green.getAttribute('aria-checked')).toBe('true');
    fireEvent.keyDown(green,{key:'ArrowRight'});
    expect(pick).toHaveBeenCalledWith('yellow');
  });
});

describe('font menus',()=>{
  it('puts the default first, keeps a saved font that is not installed and hides Inter duplicates',()=>{
    const opts=fontOptions(['Arial','Inter','Arial','Georgia'],'Old Font','Inter (default)');
    expect(opts[0]).toEqual(['','Inter (default)']);
    expect(opts.map(o=>o[0])).toEqual(['','Arial','Georgia','Old Font']);
  });
});

describe('presentation variables',()=>{
  it('applies fonts, code size and accent, and clears the fonts again',()=>{
    const root=document.documentElement;
    applyPresentationToDOM({...PRESENTATION_DEFAULTS,ui_font:'Segoe UI',ui_chat_font:'Georgia',ui_code_font_size:15,ui_accent:'purple'});
    expect(root.style.getPropertyValue('--font-sans')).toContain('"Segoe UI"');
    expect(root.style.getPropertyValue('--font-chat')).toContain('"Georgia"');
    expect(root.style.getPropertyValue('--code-size')).toBe('15px');
    expect(root.dataset.accent).toBe('purple');
    applyPresentationToDOM(PRESENTATION_DEFAULTS);
    expect(root.style.getPropertyValue('--font-sans')).toBe('');
    expect(root.style.getPropertyValue('--font-chat')).toBe('');
    expect(root.style.getPropertyValue('--code-size')).toBe('13px');
  });
  it('strips characters that could break out of the CSS string',()=>{
    applyPresentationToDOM({...PRESENTATION_DEFAULTS,ui_font:'Bad"; color: red'});
    expect(document.documentElement.style.getPropertyValue('--font-sans')).not.toContain(';');
    applyPresentationToDOM(PRESENTATION_DEFAULTS);
  });
});

describe('theme tiles',()=>{
  it('renders three labelled previews',()=>{
    render(<ThemeSegment bare tiles onTheme={()=>{}}/>);
    const radios=screen.getAllByRole('radio');
    expect(radios.map(r=>r.textContent)).toEqual(['Black','Paper','System']);
    expect(document.querySelectorAll('.theme-tile-preview')).toHaveLength(3);
  });
});
