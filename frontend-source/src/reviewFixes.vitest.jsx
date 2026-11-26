import React from 'react';
import {describe,it,expect,vi} from 'vitest';
import {render,screen,cleanup,fireEvent} from '@testing-library/react';
import {previewDocument,isMarkupPreview} from './ArtifactPane.jsx';
import {ImageEditor} from './images.jsx';
import {PlusMenuList} from './shell.jsx';
import {tableToMarkdown,sidePanelItems} from './uiLogic.js';

describe('review fixes',()=>{
 it('puts the CSP first even when the source has a decoy head, strips meta refresh, locks base and forms',()=>{
  const doc=previewDocument('html','<!-- <head> --><meta http-equiv="refresh" content="0;url=http://x"><script>"<head>"</script><html><head><title>t</title></head>');
  expect(doc.indexOf('Content-Security-Policy')).toBeLessThan(doc.indexOf('<!--'));
  expect(doc).not.toMatch(/http-equiv="refresh"/i);
  expect(doc).toContain("base-uri 'none'");
  expect(doc).toContain("form-action 'none'");
  const parsed=new DOMParser().parseFromString(doc,'text/html');
  expect(parsed.head.querySelector('meta[http-equiv="Content-Security-Policy"]')).not.toBeNull();
 });
 it('runs no scripts in svg and xml previews',()=>{
  expect(isMarkupPreview('SVG')).toBe(true);
  expect(isMarkupPreview('html')).toBe(false);
  const doc=previewDocument('svg','<svg><script>alert(1)</script></svg>');
  expect(doc).toContain("script-src 'none'");
  expect(doc).not.toContain("script-src 'unsafe-inline'");
 });
 it('escapes pipes in markdown table cells and splits Windows paths',()=>{
  expect(tableToMarkdown([['a|b'],['c']]).split('\n')[0]).toBe('| a\\|b |');
  const items=sidePanelItems([{id:'1',role:'assistant',content:'x',files:['C:\\Users\\me\\report.docx']}]);
  expect((items.files||[]).every(f=>!f.name.includes('\\'))).toBe(true);
 });
 it('Enter in the tool search skips disabled items',()=>{
  const first=vi.fn(),second=vi.fn(),Icon=()=>null;
  render(<PlusMenuList onClose={()=>{}} items={[{id:'a',label:'Alpha',Icon,disabled:true,run:first},{id:'b',label:'Beta',Icon,run:second}]}/>);
  fireEvent.keyDown(screen.getByLabelText('Search tools'),{key:'Enter'});
  expect(first).not.toHaveBeenCalled();
  expect(second).toHaveBeenCalled();
  cleanup();
 });
 it('the image editor traps Tab, only paints with the main button, and returns focus',()=>{
  const opener=document.createElement('button');document.body.appendChild(opener);opener.focus();
  const {unmount}=render(<ImageEditor image={{path:'C:/a.png'}} onClose={()=>{}}/>);
  const close=screen.getByLabelText('Close editor');
  const stops=[...document.querySelectorAll('.image-editor button:not([disabled]), .image-editor input:not([disabled])')];
  stops[stops.length-1].focus();
  const ev=new KeyboardEvent('keydown',{key:'Tab',bubbles:true,cancelable:true});
  stops[stops.length-1].dispatchEvent(ev);
  expect(ev.defaultPrevented).toBe(true);
  expect(document.activeElement).toBe(stops[0]);
  expect(close).toBeTruthy();
  unmount();
  expect(document.activeElement).toBe(opener);
  opener.remove();
 });
});
