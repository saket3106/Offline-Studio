import React from 'react';
import {describe,it,expect,vi} from 'vitest';
import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react';
import {IntelligenceBar,ResearchPanel,KnowledgeWorkspace,SearchSettings,searchStatus,missingValuesPrompt} from './Intelligence.jsx';
import {afterEach} from 'vitest';
afterEach(cleanup);
function bridge(){
 const listeners=new Set();const state={settings:{intelligence_mode:'offline',research_provider:'none',research_permission:'ask'},providerConfigured:false,providerHealth:'NOT_CONFIGURED',semantic:'NOT_CONFIGURED_LEXICAL_ACTIVE'};
 const b={event:{connect:f=>listeners.add(f),disconnect:f=>listeners.delete(f)},getIntelligenceState:cb=>cb(JSON.stringify({ok:true,value:state})),setIntelligenceSettings:vi.fn((raw,cb)=>{Object.assign(state.settings,JSON.parse(raw));cb(JSON.stringify({ok:true,value:state}))}),openIntelligenceSource:vi.fn((run,id,cb)=>cb('{"ok":true}'))};
 b.workspaceRequest=(action,raw,cb)=>{const a=JSON.parse(raw),id=Math.random().toString();cb(JSON.stringify({ok:true,requestId:id}));queueMicrotask(()=>{const value=action==='projectsList'?{projects:[]}:a.operation==='list'?{documents:[],chunks:0}:a.operation==='runs'?{runs:[]}:a.operation==='memories'?{memories:[]}:{};listeners.forEach(f=>f(JSON.stringify({type:'workspaceResult',requestId:id,ok:true,value})))})};return b;
}
describe('Intelligence integration',()=>{
 it('changes mode only through acknowledged native persistence',async()=>{const b=bridge();render(<IntelligenceBar bridge={b} busy={false} chatId="a"/>);const web=await screen.findByRole('button',{name:'Web'});fireEvent.click(web);await waitFor(()=>expect(web.getAttribute('aria-pressed')).toBe('true'));expect(JSON.parse(b.setIntelligenceSettings.mock.calls[0][0]).intelligence_mode).toBe('web');});
 it('keeps controls disabled while a request owns the runtime',async()=>{render(<IntelligenceBar bridge={bridge()} busy chatId="a"/>);expect((await screen.findByRole('button',{name:'Web'})).disabled).toBe(true)});
 it('search settings save by themselves and describe the engine in words',async()=>{
  const b=bridge();render(<SearchSettings bridge={b} busy={false}/>);
  const pages=await screen.findByLabelText('Pages per answer');
  expect(screen.queryByText(/NOT_CONFIGURED|^Save/)).toBeNull();
  fireEvent.change(pages,{target:{value:'99'}});expect(b.setIntelligenceSettings).not.toHaveBeenCalled();
  fireEvent.blur(pages);await waitFor(()=>expect(JSON.parse(b.setIntelligenceSettings.mock.calls[0][0])).toEqual({research_max_pages:8}));
  fireEvent.click(screen.getByRole('switch',{name:'Source numbers in answers'}));
  await waitFor(()=>expect(JSON.parse(b.setIntelligenceSettings.mock.calls[1][0])).toEqual({research_citations:false}));
  expect(searchStatus({providerConfigured:true,providerHealth:'CONFIGURED_NOT_PROBED'})).toBe('Ready. Not checked yet.');
  expect(searchStatus({providerProbe:{status:'AVAILABLE',resultsCount:8,latencyMs:1240}})).toBe('Working. 8 results in 1.2 seconds at the last check.');
  expect(searchStatus({})).toBe('Not set up.');});
 it('Knowledge keeps Sources and Research; Memory and setup moved to Settings, References removed',()=>{render(<KnowledgeWorkspace bridge={bridge()} busy={false}/>);expect(screen.getAllByRole('tab').map(t=>t.textContent)).toEqual(['Sources','Research']);});
 it('opens only recorded source identifiers through the native bridge',()=>{const b=bridge();render(<ResearchPanel bridge={b} packet={{id:'run-real',state:'PARTIAL',counts:{fetched:1,cited:0},sources:[{id:'K0123456789abcdef',title:'Recorded source',fetchStatus:'FETCHED',excerpt:'Actual evidence fixture'}]}}/>);fireEvent.click(screen.getByRole('button',{name:'Recorded source'}));expect(b.openIntelligenceSource.mock.calls[0].slice(0,2)).toEqual(['run-real','K0123456789abcdef']);expect(screen.getByText(/Page read in full/)).toBeTruthy()});
 it('offers one follow-up search for the comparison values no page gave',()=>{const prefill=vi.fn();const packet={id:'r',state:'COMPLETED',counts:{fetched:2},sources:[{id:'Ka',title:'Volta page',fetchStatus:'FETCHED'}],factTable:{items:['Volta EV','Zeta EV'],missing:[{item:'Volta EV',attribute:'Warranty'},{item:'Zeta EV',attribute:'Warranty'},{item:'Zeta EV',attribute:'Safety rating'}]}};
  expect(missingValuesPrompt(packet)).toBe('Search the web and compare Volta EV and Zeta EV: warranty and safety rating.');
  render(<ResearchPanel bridge={bridge()} packet={packet} onPrefill={prefill}/>);expect(screen.getByText('3 table values were not found in the pages read.')).toBeTruthy();
  fireEvent.click(screen.getByRole('button',{name:'Search again for them'}));expect(prefill).toHaveBeenCalledWith('Search the web and compare Volta EV and Zeta EV: warranty and safety rating.');
  expect(missingValuesPrompt({factTable:{items:['A','B'],missing:[]}})).toBe('');
  expect(missingValuesPrompt({factTable:{...packet.factTable,placed:false}})).toBe('');});
});
