import test from 'node:test';
import assert from 'node:assert/strict';
import { imageDisplayName } from './presentation.js';

test('image names never show data: or blob: URLs', () => {
  assert.equal(imageDisplayName('data:image/png;base64,AAAA'), 'Untitled image');
  assert.equal(imageDisplayName('blob:http://x/1'), 'Untitled image');
  assert.equal(imageDisplayName(''), 'Untitled image');
});

test('image names prefer the title, then the decoded filename', () => {
  assert.equal(imageDisplayName(String.raw`C:\a\b\cat.png`, 'A cat'), 'A cat');
  assert.equal(imageDisplayName(String.raw`C:\a\b\my%20cat.png`), 'my cat.png');
  assert.equal(imageDisplayName('/x/y/dog.jpg?v=2'), 'dog.jpg');
});
