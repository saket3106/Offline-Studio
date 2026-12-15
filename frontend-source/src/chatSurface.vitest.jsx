// E2: the chat surface (image card, lightbox, thought row, tables, jump to latest).
import {pageSource} from './pageSource.testutil.js';
import {readFileSync} from 'node:fs';
import {describe,it,expect} from 'vitest';
import {humanImageTitle,imageMetaLine} from './presentation.js';

const main = pageSource(), css = readFileSync('src/chat-surface.css','utf8');

describe('image naming and meta line',()=>{
  it('gives a human title from the request',()=>{
    expect(humanImageTitle('Create an acrylic painting of a forest at dawn')).toBe('Acrylic forest dawn');
    expect(humanImageTitle('Generate an image of a red fox sitting in snow')).toBe('Red fox sitting');
    expect(humanImageTitle('')).toBe('');
  });
  it('formats size, tier, resolution and time',()=>{
    expect(imageMetaLine({dims:'3840 x 2160',tier:'ultra',seconds:58})).toBe('3840 × 2160 · Ultra · 4K · 58 s');
    expect(imageMetaLine({dims:'2048 × 1152',tier:'quality',seconds:120})).toBe('2048 × 1152 · Quality · 2K · 2 min 0 s');
    expect(imageMetaLine({dims:'1024 x 1024'})).toBe('1024 × 1024 · 1K');
  });
});

describe('image card and lightbox',()=>{
  it('one labeled overlay replaces the unlabeled icons',()=>{
    expect(main).not.toMatch(/className="image-result-toolbar"/);
    expect(main).not.toMatch(/className="image-result-header"/);
    for (const label of ['Open','Edit','Variations','Upscale','Download']) expect(main).toMatch(new RegExp(`aria-hidden="true" />${label}</button>`));
    expect(main).toMatch(/aria-label="More image actions"/);
    expect(main).toMatch(/className="image-result-meta"/);
    expect(css).toMatch(/image-preview-wrapper \{ border-radius: 14px/);
  });
  it('lightbox shows a human title and keeps the filename in Details',()=>{
    expect(main).toMatch(/humanImageTitle\(prompt\) \|\| fileName/);
    for (const label of ['Edit','Variations','Upscale','Details']) expect(main).toMatch(new RegExp(`<span>${label}</span>`));
    expect(main).toMatch(/className="lightbox-details"/);
  });
});

describe('thought row, tables, actions, jump',()=>{
  it('thought row animates height into an inset panel',()=>{
    expect(main).toMatch(/thought-for-toggle/);
    expect(css).toMatch(/grid-template-rows: 0fr/);
    expect(css).toMatch(/\.thought-for\.is-open \.thought-for-body \{ grid-template-rows: 1fr/);
  });
  it('tables have a sticky header, 12 px cells and a hover toolbar',()=>{
    expect(css).toMatch(/\.table-scroll th \{ position: sticky; top: 0/);
    expect(css).toMatch(/padding: 12px(?: !important)?/);
    expect(css).toMatch(/\.table-block:hover \.table-toolbar/);
  });
  it('action row fades in over 120 ms',()=>{ expect(css).toMatch(/msg-actions-in 120ms/); });
  it('jump to latest remains available when reading far above the newest message',()=>{
    expect(main).toMatch(/setShowScrollBottom\(dist > 200\)/);
  });
});
