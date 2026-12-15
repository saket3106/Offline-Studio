// Settings clean-up 2026-12-13 (owner: "apply all my suggestions", Email kept): 15 sections became 11, settings that
// repeated another control or changed little are gone, and every old section id still opens the right page.
import {pageSource} from './pageSource.testutil.js';
import {describe,it,expect} from 'vitest';
import {readFileSync} from 'node:fs';
import {keepLoadedOptions,keepLoadedValue} from './settingsLogic.js';

const main=pageSource();
const product=readFileSync('src/product.jsx','utf8');
const groups=main.slice(main.indexOf('const SETTINGS_GROUPS'),main.indexOf('const SETTINGS_OPTIONS'));

describe('Settings sections',()=>{
  it('lists 12 sections (This PC added 2026-12-13) and keeps Email',()=>{
    const ids=[...groups.matchAll(/\[\s*"[^"]+",\s*\[([^\]]*)\]\s*\]/g)].flatMap(m=>[...m[1].matchAll(/"([^"]+)"/g)].map(x=>x[1]));
    expect(ids).toEqual(['Chat','Model Manager','Voice Input','Memory','Image Generation','Email','Internet','Appearance','Desktop','This PC','Data','Backup & Diagnostics']);
  });
  it('old section ids open the page that holds their settings now',()=>{
    for(const [from,to] of [['Compute & RAM','Image Generation'],['Enhancement','Image Generation'],['Read Aloud','Voice Input'],['Diagnostics','Backup & Diagnostics']])
      expect(main).toContain(`"${from}": "${to}"`);
  });
  it('removed controls are gone and moved ones are in their new place',()=>{
    for(const label of ['Performance profile','Default thinking effort','Speech detection sensitivity','Transcription mode','Detail level','Default width','Whisper model file'])
      expect(main).not.toContain(`field("${label}"`);
    expect(main).toMatch(/SettingsDisclosure title="Image compute \(advanced\)"/);
    expect(main).toContain('field("Speech recognition model", "voice_model_path"');
    expect(main).toContain('<DiagnosticsPreferences bridge={bridge} /></>}');
    expect(main).toContain('<SearchSettings bridge={bridge} busy={busy}/>');
    expect(main).toContain('<KnowledgeWorkspace bridge={bridge} busy={busy} only="memory"/>');
    for(const label of ['"Zoom"','"Density"','"Interface font"','"Code text size"','"Message width"','"Response statistics"','"Developer details"'])
      expect(product).not.toContain(`label=${label}`);
  });
});

describe('Unload after idle carries the old Performance profile',()=>{
  it('offers After each answer first, then the idle times',()=>{
    expect(keepLoadedOptions(90).map(o=>o[0])).toEqual(['low_ram',0,90,600,1800,3600]);
  });
  it('shows low memory as After each answer, fast as Never, and balanced as its idle time',()=>{
    expect(keepLoadedValue({model_lifecycle_mode:'low_ram',model_keepalive_seconds:600})).toBe('low_ram');
    expect(keepLoadedValue({model_lifecycle_mode:'fast',model_keepalive_seconds:600})).toBe(0);
    expect(keepLoadedValue({model_lifecycle_mode:'balanced',model_keepalive_seconds:600})).toBe(600);
    expect(keepLoadedValue({})).toBe(90);
  });
});
