// F2.1: every image entry point builds the same request for the same template, subject, aspect and Detail level.
import { describe, expect, it } from 'vitest';
import { IMAGE_TEMPLATES, IMAGE_ASPECTS, imageRequestText, fillTemplate, aspectSize } from './images.jsx';
import { studioPromptText } from './product.jsx';
import { readFileSync } from 'node:fs';
import path from 'node:path';

const LEVELS = ['standard', 'high', 'ultra'];

describe('image entry points', () => {
  it('Images page, chat composer chip and Advanced studio agree for every template and level', () => {
    for (const t of IMAGE_TEMPLATES) for (const level of LEVELS) {
      // Images ▸ Explore / Templates (images.jsx) calls imageRequestText; Advanced studio calls studioPromptText.
      const explore = imageRequestText({ text: 'a red fox', style: t, aspect: t.aspect, level });
      const studio = studioPromptText(aspectSize(t.aspect), fillTemplate(t, { subject: 'a red fox', text: '' }), level);
      expect(studio).toBe(explore);
    }
  });
  it('the chat composer Create-image chip passes the chosen Detail level (source contract for main.jsx)', () => {
    // The Composer is not exported, so this pins the one call it makes: it must pass level from the chip's Detail control.
    const src = readFileSync(path.resolve(process.cwd(), 'src/main.jsx'), 'utf8');
    const calls = [...src.matchAll(/imageRequestText\(\{([^}]*)\}\)/g)].map((m) => m[1]);
    expect(calls.length).toBeGreaterThan(0);
    for (const args of calls) expect(args).toMatch(/level:\s*imageLevel/);
    expect(src).toMatch(/function Composer\(\{[^)]*imageLevel = "standard"/);
    expect(src).toMatch(/imageLevel:\s*imageDetail\?\.level/);
  });
  it('every aspect chip names a size the backend accepts', () => {
    for (const a of IMAGE_ASPECTS) expect(a.size).toMatch(/^\d{3,4}x\d{3,4}$/);
  });
});
