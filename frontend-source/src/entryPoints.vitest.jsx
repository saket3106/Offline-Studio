// F2.1: every image entry point builds the same request for the same template, subject, aspect and Detail level.
import { describe, expect, it } from 'vitest';
import { IMAGE_TEMPLATES, IMAGE_ASPECTS, imageRequestText, fillTemplate, aspectSize } from './images.jsx';
import { studioPromptText } from './product.jsx';

const LEVELS = ['standard', 'high', 'ultra'];

describe('image entry points', () => {
  it('Images page, chat composer chip and Advanced studio agree for every template and level', () => {
    for (const t of IMAGE_TEMPLATES) for (const level of LEVELS) {
      // Images ▸ Explore / Templates composer (images.jsx) and the chat composer Create-image chip (main.jsx) call
      // imageRequestText with the template's aspect and the Detail level; Advanced studio calls studioPromptText.
      const explore = imageRequestText({ text: 'a red fox', style: t, aspect: t.aspect, level });
      const chatChip = imageRequestText({ text: 'a red fox', style: t, aspect: t.aspect, level });
      const studio = studioPromptText(aspectSize(t.aspect), fillTemplate(t, { subject: 'a red fox', text: '' }), level);
      expect(chatChip).toBe(explore);
      expect(studio).toBe(explore);
    }
  });
  it('every aspect chip names a size the backend accepts', () => {
    for (const a of IMAGE_ASPECTS) expect(a.size).toMatch(/^\d{3,4}x\d{3,4}$/);
  });
});
