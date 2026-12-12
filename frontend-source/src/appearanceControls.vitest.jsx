// Appearance 2026-11-28, simplified 2026-12-13: three accents, one chat font, text size steps, theme tiles.
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {AccentSwatches,chatFontOptions,textSizeStep,applyPresentationToDOM,PRESENTATION_DEFAULTS} from './product.jsx';
import {ThemeSegment} from './upgrade.jsx';
afterEach(cleanup);

describe('accent swatches',()=>{
  it('offers three accents and reports a click',()=>{
    const pick=vi.fn();
    render(<AccentSwatches value="neutral" onChange={pick}/>);
    expect(screen.getAllByRole('radio').map(r=>r.getAttribute('aria-label'))).toEqual(['Default','Blue','Green']);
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
    expect(pick).toHaveBeenCalledWith('neutral');
  });
  it('keeps a colour saved before the clean-up listed until another is picked',()=>{
    render(<AccentSwatches value="purple" onChange={()=>{}}/>);
    expect(screen.getAllByRole('radio')).toHaveLength(4);
    expect(screen.getByRole('radio',{name:'Purple'}).getAttribute('aria-checked')).toBe('true');
  });
});

describe('chat font and text size',()=>{
  it('offers Default, System and Easy to read, and keeps a font saved from the old full list',()=>{
    expect(chatFontOptions('').map(o=>o[1])).toEqual(['Default','System','Easy to read']);
    expect(chatFontOptions('Georgia').map(o=>o[0])).toEqual(['','Segoe UI','Verdana','Georgia']);
  });
  it('shows an old slider size as the nearest step',()=>{
    expect([13,14,15,16,17,20,undefined].map(textSizeStep)).toEqual([14,14,15,15,17,17,15]);
  });
});

describe('presentation variables',()=>{
  it('applies the chat font and accent; old interface font, code size, width and density no longer apply',()=>{
    const root=document.documentElement;
    applyPresentationToDOM({...PRESENTATION_DEFAULTS,ui_font:'Segoe UI',ui_chat_font:'Georgia',ui_code_font_size:18,ui_content_width:1100,ui_density:'compact',ui_chat_font_size:17,ui_accent:'purple'});
    expect(root.style.getPropertyValue('--font-sans')).toBe('');
    expect(root.style.getPropertyValue('--font-chat')).toContain('"Georgia"');
    expect(root.style.getPropertyValue('--code-size')).toBe('15px');
    expect(root.style.getPropertyValue('--content-width')).toBe('860px');
    expect(root.dataset.density).toBe('comfortable');
    expect(root.dataset.accent).toBe('purple');
    applyPresentationToDOM(PRESENTATION_DEFAULTS);
    expect(root.style.getPropertyValue('--font-sans')).toBe('');
    expect(root.style.getPropertyValue('--font-chat')).toBe('');
    expect(root.style.getPropertyValue('--code-size')).toBe('13px');
  });
  it('strips characters that could break out of the CSS string',()=>{
    applyPresentationToDOM({...PRESENTATION_DEFAULTS,ui_chat_font:'Bad"; color: red'});
    expect(document.documentElement.style.getPropertyValue('--font-chat')).not.toContain(';');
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
