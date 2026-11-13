import {test} from 'node:test';
import assert from 'node:assert/strict';
import {chatRunReply} from './uiLogic.js';

test('a finished PC command is answered in chat', () => {
  const r = chatRunReply({status: 'done', reply: '', steps: [{tool: 'volume', status: 'done', message: 'Volume set to about 30%.'}]});
  assert.deepEqual(r, {content: 'Volume set to about 30%.', final: true});
});

test('found files are listed by name', () => {
  const r = chatRunReply({status: 'done', reply: 'Found 2 file(s).', steps: [{tool: 'find_files', status: 'done', message: 'Found 2 file(s).', files: [{name: 'resume.pdf', path: 'C:\\x\\resume.pdf'}, {path: 'C:\\y\\cv.docx'}]}]});
  assert.equal(r.content, 'Found 2 file(s).\n\n- resume.pdf\n- cv.docx');
});

test('waiting, running, errors and skips read naturally', () => {
  assert.equal(chatRunReply({status: 'running', steps: []}).final, false);
  const wait = chatRunReply({status: 'awaiting', steps: [{tool: 'lock_pc', status: 'awaiting'}]});
  assert.equal(wait.final, false);
  assert.match(wait.content, /lock pc/);
  assert.match(chatRunReply({status: 'error', error: 'No access'}).content, /No access/);
  assert.match(chatRunReply({status: 'done', reply: 'Done.', steps: [{tool: 'sleep_pc', status: 'skipped'}]}).content, /Skipped: sleep pc/);
  assert.equal(chatRunReply({status: 'cancelled'}).final, true);
});
