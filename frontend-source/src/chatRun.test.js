import {test} from 'node:test';
import assert from 'node:assert/strict';
import {chatRunReply,chatRenderStart,CHAT_RENDER_WINDOW,canQueueMessage,followsEnd} from './uiLogic.js';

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

test('long chats render a recent window that can grow to the whole chat', () => {
  const chat = n => Array.from({length: n}, (_, i) => ({role: i % 2 ? 'assistant' : 'user'}));
  assert.equal(chatRenderStart(chat(10)), 0);
  assert.equal(chatRenderStart(chat(CHAT_RENDER_WINDOW)), 0);
  assert.equal(chatRenderStart(chat(600)), 600 - CHAT_RENDER_WINDOW);
  assert.equal(chatRenderStart(chat(601)), 600 - CHAT_RENDER_WINDOW);  // never opens on a reply without its question
  assert.equal(chatRenderStart(chat(600), 600 + 80), 0);
  assert.equal(chatRenderStart(chat(600), Infinity), 0);
  assert.equal(chatRenderStart([]), 0);
});

test('a message typed during an answer is queued only when it is plain text', () => {
  const base = {busy: true, busyElsewhere: false, value: 'next question'};
  assert.equal(canQueueMessage(base), true);
  assert.equal(canQueueMessage({...base, busy: false}), false);  // not busy: send now
  assert.equal(canQueueMessage({...base, busyElsewhere: true}), false);
  assert.equal(canQueueMessage({...base, value: '   '}), false);
  assert.equal(canQueueMessage({...base, attachments: 1}), false);
  assert.equal(canQueueMessage({...base, tool: 'image'}), false);
  assert.equal(canQueueMessage({...base, queued: {value: 'first'}}), false);  // one at a time
});

test('a chat keeps following its end when content grows below, not when the person scrolls up', () => {
  assert.equal(followsEnd(true, 316, 5727, 5727), true);    // a diagram finished drawing under the view
  assert.equal(followsEnd(true, 400, 5300, 5727), false);   // scrolled up
  assert.equal(followsEnd(false, 316, 5727, 5727), false);  // was reading older messages; growth keeps it there
  assert.equal(followsEnd(false, 40, 9000, 8000), true);    // scrolled back down to the end
});
