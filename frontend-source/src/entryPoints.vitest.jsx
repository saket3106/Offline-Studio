// F2.1 / B2: every image entry point sends the user's own words and the same structured brief for the same
// template, aspect and Detail level. The backend (imaging/) composes the FLUX prompt; tests/test_image_brief.py pins it.
import {pageSource} from './pageSource.testutil.js';
import { describe, expect, it } from 'vitest';
import { IMAGE_TEMPLATES, IMAGE_ASPECTS, imageBriefOptions } from './images.jsx';
import { readFileSync } from 'node:fs';
import path from 'node:path';

const LEVELS = ['standard', 'high', 'ultra'];
const read = (f) => readFileSync(path.resolve(process.cwd(), 'src', f), 'utf8');

describe('image entry points', () => {
  it('every template and level gives a brief that carries the template style and the level', () => {
    for (const t of IMAGE_TEMPLATES) for (const level of LEVELS) {
      const brief = imageBriefOptions({ style: t, aspect: t.aspect, level });
      expect(brief.template.id).toBe(t.id);
      expect(brief.template.style).toBe(t.style);
      expect(brief.template.text_layer).toBe(!!t.text_layer);
      expect(brief.tier).toBe(level);
    }
  });
  it('no entry point rewrites the text the user typed (source contract)', () => {
    const main = pageSource(), images = read('images.jsx'), product = read('product.jsx');
    expect(main).toMatch(/imageBriefOptions\(\{ style: imageStyle, level: imageLevel \}\)/);
    expect(main).toMatch(/const value = imageTurn \? text\.trim\(\)/);
    expect(main).toMatch(/function Composer\(\{[^)]*imageLevel = "standard"/);
    expect(main).toMatch(/imageLevel:\s*imageDetail\?\.level/);
    expect(images).toMatch(/onGenerate\?\.\(text\.trim\(\), options\)/);
    expect(product).toMatch(/onPrompt\(text\.trim\(\), null/);
    for (const src of [main, images, product]) expect(src).not.toMatch(/"Create a " \+|'Create a ' \+/);
  });
  it('every aspect chip names a size the backend accepts', () => {
    for (const a of IMAGE_ASPECTS) expect(a.size).toMatch(/^\d{3,4}x\d{3,4}$/);
  });
});
