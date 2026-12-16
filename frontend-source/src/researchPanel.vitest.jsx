import React from 'react';
import {afterEach,describe,expect,it} from 'vitest';
import {cleanup,fireEvent,render,screen} from '@testing-library/react';
import {ResearchPanel,failureReason,researchSummary,sourceExtent} from './Intelligence.jsx';
afterEach(cleanup);

const packet={
  id:'run-1',state:'COMPLETED',mode:'hybrid',counts:{queries:3,discovered:14,opened:5,analyzed:3,fetched:3,cited:2},duplicates:1,
  sources:[
    {id:'K1',title:'Ministry page',url:'https://www.gov.example/a',kind:'official',fetchStatus:'FETCHED',coverage:{characters:9000,used:2500,extent:'partial'},published:'2026-11-03',retrievedAt:1796300000,excerpt:'Text one'},
    {id:'K2',title:'Forum thread',url:'https://forum.example/b',kind:'user',fetchStatus:'SEARCH_RESULT_SNIPPET',excerpt:'Text two'},
    {id:'K3',title:'Unused page',url:'https://news.example/c',kind:'reference',fetchStatus:'FETCHED',coverage:{extent:'full'},fromCache:true,retrievedAt:1796300000,excerpt:'Text three'},
  ],
  research:{class:'research',parts:[{question:'How high is it?',status:'covered'},{question:'What did it cost?',status:'not found'}],rounds:[{kind:'search',queries:['tower height','tower cost']},{kind:'follow-up',queries:['tower budget report']}],unanswered:['What did it cost?'],seconds:12.4,stopped:'nothing new'},
  potentialConflicts:[{unit:'moons',values:[{value:'274',sourceIds:['K1'],published:'2025-03-11'},{value:'293',sourceIds:['K3']}]}],
  citationValidation:{citedSourceIds:['K1','K2'],marks:[{sources:[1],support:'yes'},{sources:[2],support:'partly'}],unsupported:['It cost nothing at all.'],diagrams:[{unmatched:['Secret step']}]},
  removedInstructions:[{url:'https://news.example/c',count:1}],errors:['https://blocked.example/x: HTTP 403'],
};

describe('research panel',()=>{
  it('says what was searched, read and used, with the numbers of the marks',()=>{
    const {container}=render(<ResearchPanel bridge={{}} packet={packet}/>);
    expect(screen.getByText('Searched the web · read 3 pages · 2 used in the answer')).toBeTruthy();
    for(const text of ['tower height','tower cost','tower budget report','Searched for','Then searched for what was missing'])expect(screen.getByText(text)).toBeTruthy();
    expect(screen.getByText('14 results found · 5 pages opened · 3 read · 1 copy skipped · 3 requests to search services · 12 s')).toBeTruthy();
    const rows=[...container.querySelectorAll('.research-source')].map(row=>row.textContent);
    expect(rows[0]).toMatch(/^1Ministry page.*gov\.example · Official source · Page read, the fitting passages used · dated .*2026 · read /);
    expect(rows[1]).toMatch(/^2Forum thread.*Written by users · Search summary only, page not read/);
    expect(screen.getByText('1 more source found, not used in the answer')).toBeTruthy();
    expect(container.querySelector('.research-other').textContent).toMatch(/3Unused page.*Page read in full · read earlier, /);
  });
  it('names what stayed open, conflicts, failures and removed citations in plain words',()=>{
    const {container}=render(<ResearchPanel bridge={{}} packet={packet}/>);
    const asked=container.querySelector('.research-asked').textContent,notes=container.querySelector('.research-notes').textContent;
    expect(asked).toMatch(/How high is it\?Found/);expect(asked).toMatch(/What did it cost\?Not found in the pages read/);expect(notes).not.toContain('What did it cost?');
    expect(notes).toMatch(/moons: 274 \[1\].*2025.* · 293 \[3\]/);
    expect(notes).toContain('1 statement without a matching page“It cost nothing at all.”');
    expect(notes).toContain('Secret step');
    expect(notes).toContain('blocked.example: does not allow automated reading');
    expect(notes).toContain('It did not reach the model.');
    expect(container.textContent).not.toMatch(/whole internet|entire web/i);
  });
  it('keeps the pages in a project the user picks',async()=>{
    const calls=[],listeners=new Set();
    const bridge={event:{connect:f=>listeners.add(f),disconnect:f=>listeners.delete(f)},workspaceRequest:(action,raw,cb)=>{calls.push([action,JSON.parse(raw)]);const id='r'+calls.length;cb(JSON.stringify({ok:true,requestId:id}));
      setTimeout(()=>listeners.forEach(f=>f(JSON.stringify({type:'workspaceResult',requestId:id,ok:true,value:action==='projectsList'?[{id:'p1',name:'Lease'}]:{saved:true,sources:2}}))),0)}};
    const read={...packet,id:'run-1',sources:packet.sources.map(source=>({...source,fetchStatus:'FETCHED'}))};
    render(<ResearchPanel bridge={bridge} packet={read}/>);fireEvent.click(screen.getByText('Save to project'));
    fireEvent.click(await screen.findByRole('combobox',{name:'Save to project'}));const option=await screen.findByRole('option',{name:'Lease'});fireEvent.pointerDown(option,{pointerType:'mouse'});fireEvent.mouseMove(option);fireEvent.click(option);
    expect(await screen.findByText('Saved to Lease · 2 pages')).toBeTruthy();
    expect(calls[1]).toEqual(['intelligence',{operation:'saveToProject',runId:'run-1',targetProject:'p1'}]);
  });
  it('says plainly that nothing was read when the web could not be used',()=>{
    render(<ResearchPanel bridge={{}} packet={{state:'UNAVAILABLE',reason:'the app is in offline mode',sources:[],counts:{}}}/>);
    expect(screen.getByRole('note').textContent).toBe('No web page was read for this answer: the app is in offline mode.');
  });
  it('never calls a search summary or a saved file a page that was read',()=>{
    expect(sourceExtent({fetchStatus:'SEARCH_RESULT_SNIPPET',coverage:{extent:'full'}})).toBe('Search summary only, page not read');
    expect(sourceExtent({})).toBe('Your saved files');
    expect(researchSummary({mode:'hybrid',counts:{queries:2,analyzed:0,cited:1},sources:[{}]})).toBe('Searched the web · no page could be read · 1 search summary used');
    expect(researchSummary({mode:'offline',counts:{},sources:[{},{}]})).toBe('Used 2 saved sources');
    expect(failureReason('https://www.a.org/x: The read operation timed out')).toEqual({site:'a.org',why:'did not answer in time'});
  });
});
