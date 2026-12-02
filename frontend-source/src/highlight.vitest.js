import {describe,it,expect} from 'vitest';
import {shikiLanguage,highlightTokens,cachedTokens} from './highlight.js';

describe('Shiki code highlighting',()=>{
  it('maps the usual fence names to a bundled grammar and leaves unknown ones plain',()=>{
    expect(shikiLanguage('py')).toBe('python');
    expect(shikiLanguage('PS1')).toBe('powershell');
    expect(shikiLanguage('c++')).toBe('cpp');
    expect(shikiLanguage('yml')).toBe('yaml');
    expect(shikiLanguage('klingon')).toBe('');
    expect(shikiLanguage('')).toBe('');
  });
  it('colours tokens for both themes at once and caches the result',async()=>{
    const code = 'def add(a, b):\n    return a + b';
    expect(cachedTokens('python', code)).toBeNull();
    const lines = await highlightTokens('py', code);
    expect(lines).toHaveLength(2);
    expect(lines.map(l => l.map(t => t.content).join(''))).toEqual(code.split('\n'));
    const styled = lines.flat().find(t => t.content === 'def');
    expect(styled.style['--shiki-dark']).toMatch(/^#/);
    expect(styled.style['--shiki-light']).toMatch(/^#/);
    expect(cachedTokens('python', code)).toBe(lines);
    expect(await highlightTokens('klingon', code)).toBeNull();
  });
});
