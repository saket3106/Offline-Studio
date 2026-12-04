import {test} from 'node:test';
import assert from 'node:assert/strict';
import {stabilizeStreamingMarkdown, readableMath} from './uiLogic.js';

test('an open code fence is closed while streaming', () => {
  assert.equal(stabilizeStreamingMarkdown('Here:\n```python\ndef f():\n    return 1'), 'Here:\n```python\ndef f():\n    return 1\n```');
  assert.equal(stabilizeStreamingMarkdown('a\n```js\nx\n```\ndone'), 'a\n```js\nx\n```\ndone');
});

test('a table waits for its separator row and a half-written row is held back', () => {
  assert.equal(stabilizeStreamingMarkdown('Intro\n| Planet | Fact |'), 'Intro');
  assert.equal(stabilizeStreamingMarkdown('Intro\n| Planet | Fact |\n|---|---|\n| Mercury | Hot |\n| Venus | Th'), 'Intro\n| Planet | Fact |\n|---|---|\n| Mercury | Hot |');
  assert.equal(stabilizeStreamingMarkdown('Plain text that ends mid-sent'), 'Plain text that ends mid-sent');
});

test('simple LaTeX becomes readable text outside code', () => {
  assert.equal(readableMath('So \\( 37 \\times 48 = 1776 \\).'), 'So 37 × 48 = 1776.');
  assert.equal(readableMath('Area is $\\pi r^2$ here'), 'Area is π r² here');
  assert.equal(readableMath('Half: \\(\\frac{1}{2}\\)'), 'Half: 1/2');
  assert.equal(readableMath('$$\\frac{a+b}{2}$$'), '\n\n**(a+b)/2**\n\n');
  assert.equal(readableMath('It costs $5 and $10 today'), 'It costs $5 and $10 today');
  assert.equal(readableMath('```tex\n\\frac{1}{2}\n```'), '```tex\n\\frac{1}{2}\n```');
  assert.equal(readableMath('`$x^2$`'), '`$x^2$`');
});

test('streaming hides raw citation IDs, holds the row being written, and closes open bold', () => {
  assert.equal(stabilizeStreamingMarkdown('Longer battery [K07625f7f45b45b480af] vs [Kc97b80a785b7f91a]. Next [K0762'), 'Longer battery. Next');
  assert.equal(stabilizeStreamingMarkdown('Longer battery [K07625f7f45b45b480, Kc97b80a785b7f91a, 2]. Next [K07625f7f45b45b48, Kc9'), 'Longer battery. Next');
  assert.equal(stabilizeStreamingMarkdown('| A | B |\n|---|---|\n| Display | 6.2 in |\n| Battery |'), '| A | B |\n|---|---|\n| Display | 6.2 in |');
  assert.equal(stabilizeStreamingMarkdown('| A | B |\n|---|---|\n| Display | 6.2 in |'), '| A | B |\n|---|---|');
  assert.equal(stabilizeStreamingMarkdown('Choose the **OnePlus 13'), 'Choose the **OnePlus 13**');
  assert.equal(stabilizeStreamingMarkdown('Choose the **'), 'Choose the');
});
