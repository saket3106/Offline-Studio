import {pageSource} from './pageSource.testutil.js';
import React from 'react';
import {readFileSync} from 'node:fs';
import {describe,it,expect,afterEach} from 'vitest';
import {render,screen,cleanup} from '@testing-library/react';
import {HeaderTelemetry,ShortcutsDialog,KEYBOARD_SHORTCUTS} from './product.jsx';
afterEach(cleanup);

const health={freeRamBytes:2*1024**3,freeGpuBytes:1024**3,runtimeLoaded:true,effectiveContext:4096};
const messages=[{role:'assistant',metrics:{tokens_per_second:31.2,prompt_tokens:1000,generated_tokens:200}}];
const app=pageSource();

describe('UI makeover 2026-11-15',()=>{
 it('chat view shows context, speed and one combined memory pill',()=>{
  render(<HeaderTelemetry modelHealth={health} messages={messages}/>);
  const group=screen.getByRole('group',{name:'Local runtime'});
  expect(group.textContent).toMatch(/29%/);
  expect(group.textContent).toMatch(/31\.2 tok\/s/);
  expect(screen.getAllByRole('button',{name:/^Free memory/}).length).toBe(1);
 });
 it('other pages keep only the busy state and Unload',()=>{
  render(<HeaderTelemetry compact busy status="Generating image" modelHealth={health} messages={messages}/>);
  const group=screen.getByRole('group',{name:'Local runtime'});
  expect(group.textContent).not.toMatch(/tok\/s|RAM|%/);
  expect(screen.getByRole('status').textContent).toMatch(/Generating image/);
  expect(screen.getByRole('button',{name:'Unload models'})).toBeTruthy();
 });
 it('shortcuts dialog lists every key, and each Ctrl key is handled in main.jsx',()=>{
  render(<ShortcutsDialog open onClose={()=>{}}/>);
  expect(screen.getByRole('dialog').textContent).toMatch(/Keyboard shortcuts/);
  for (const [, keys] of KEYBOARD_SHORTCUTS) {
   const m=/^Ctrl (?:Shift )?(.)$/.exec(keys); if (!m) continue;
   expect(app.includes(`key === "${m[1].toLowerCase()}"`),keys).toBe(true);
  }
 });
 it('bookmarks are reachable: the dialog has an opener that reads getBookmarks',()=>{
  expect(app).toMatch(/const openBookmarks = async \(\) => setSavedResponses\(parse\(await call\(bridge, "getBookmarks"\), \[\]\)\);/);
  expect(app).toMatch(/label:"Bookmarked responses",Icon:Bookmark,run:openBookmarks/);
 });
 it('auto-read is a + menu option; the bar shows it only while on',()=>{
  expect(app).toMatch(/label:"Read answers aloud".*checked:autoRead/);
  expect(readFileSync("src/shell.jsx","utf8")).toMatch(/"menuitemcheckbox"/);
  expect(app).toMatch(/onAutoReadChange && autoRead && <button type="button" className="auto-read-toggle is-on"/);
 });
});
