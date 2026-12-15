import {pageSource} from './pageSource.testutil.js';
import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,waitFor,cleanup,act} from '@testing-library/react';
import {readFileSync} from 'node:fs';
import {ThisPcSettings,OPTIMIZER_EVENT,selfCheckNotice} from './thisPc.jsx';

afterEach(cleanup);

const CHECKS=[
  {id:'models',label:'Models',state:'ok',detail:'4 models present and readable.'},
  {id:'driver',label:'Graphics driver',state:'warn',detail:'NVIDIA driver 537.58 is older than 551.61.',link:'https://www.nvidia.com/en-us/drivers/',linkLabel:'Get the NVIDIA driver'},
  {id:'housekeeping',label:'Logs and previews',state:'warn',detail:'3 image previews are damaged.',repair:{id:'thumbnails',label:'Rebuild previews'}},
  {id:'database',label:'Chat database',state:'fail',detail:'The integrity check found 2 problems.',open:'Backup & Diagnostics',openLabel:'Open backups'},
];
const CARDS=[
  {id:'library:a',severity:'warn',title:'This made the app slower: opening Images',detail:'Up to 1.0 s.',fix:{id:'thumbnails',label:'Rebuild previews'}},
  {id:'low_ram:a',severity:'warn',title:'Memory ran low, so chat memory was lowered',detail:'From 16,384 to 8,192 tokens.',fix:{id:'settings',label:'Lower chat memory'},applied:true,auto:true},
];
function makeBridge(status={}){
  const calls=[];
  const base={optimizedAt:null,changes:[],hardware:[],canUndo:false,checkedAt:'2026-12-13 14:02',checks:CHECKS,cards:CARDS,running:false,...status};
  return {calls,optimizerRequest:vi.fn((raw,done)=>{
    const req=JSON.parse(raw);calls.push(req);
    if(req.op==='status')return done(JSON.stringify({ok:true,status:base}));
    if(req.op==='dismiss')return done(JSON.stringify({ok:true,status:{...base,cards:base.cards.filter(c=>c.id!==req.target)}}));
    done(JSON.stringify({ok:true,started:req.op}));
  })};
}
const send=detail=>act(()=>{window.dispatchEvent(new CustomEvent(OPTIMIZER_EVENT,{detail}));});

describe('Settings ▸ This PC',()=>{
  it('lists every check with its repair, official link or settings shortcut',async()=>{
    const b=makeBridge();
    render(<ThisPcSettings bridge={b}/>);
    await screen.findByText('3 of 4 checks need a look.');
    expect(screen.getByLabelText('Problem')).toBeTruthy();
    const link=screen.getByRole('link',{name:/Get the NVIDIA driver/});
    expect(link.getAttribute('href')).toBe('https://www.nvidia.com/en-us/drivers/');
    expect(link.getAttribute('target')).toBe('_blank');
    fireEvent.click(screen.getAllByRole('button',{name:'Rebuild previews'})[0]);
    await waitFor(()=>expect(b.calls.at(-1)).toEqual({op:'repair',target:'housekeeping'}));
    const opened=vi.fn();window.addEventListener('studio:open-settings',opened);
    fireEvent.click(screen.getByRole('button',{name:'Open backups'}));
    expect(opened.mock.calls[0][0].detail).toBe('Backup & Diagnostics');
    window.removeEventListener('studio:open-settings',opened);
  });

  it('runs Optimize with progress, then shows the before/after summary and Undo',async()=>{
    const b=makeBridge();
    render(<ThisPcSettings bridge={b}/>);
    const button=await screen.findByRole('button',{name:/Optimize$/});
    await waitFor(()=>expect(button.disabled).toBe(false));
    fireEvent.click(button);
    await waitFor(()=>expect(b.calls.at(-1)).toEqual({op:'optimize',target:''}));
    send({type:'optimizer',op:'optimize',state:'progress',message:'Timing the processor',fraction:0.2});
    expect(screen.getByText('Timing the processor')).toBeTruthy();
    expect(screen.getByRole('progressbar').getAttribute('aria-valuenow')).toBe('20');
    expect(screen.getByRole('button',{name:'Cancel'})).toBeTruthy();
    const changes=[{key:'voice_threads',label:'Speech processor threads',before:'4',after:'12',why:'the measured sweet spot'}];
    send({type:'optimizer',op:'optimize',state:'done',value:{changes,hardware:['RTX 4060 · 8 GB'],seconds:6.8,changed:1},
          status:{optimizedAt:'2026-12-13 14:05',changes,hardware:['RTX 4060 · 8 GB'],canUndo:true,checks:CHECKS,cards:[]}});
    expect(screen.getByText('1 setting changed')).toBeTruthy();
    expect(screen.getByText('Speech processor threads')).toBeTruthy();
    expect(screen.getByText('12')).toBeTruthy();
    expect(screen.getByText('RTX 4060 · 8 GB')).toBeTruthy();
    expect(screen.getByText(/Last tuned 2026-12-13 14:05/)).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Undo'}));
    await waitFor(()=>expect(b.calls.at(-1)).toEqual({op:'undo',target:''}));
  });

  it('says so when the settings already fit',async()=>{
    render(<ThisPcSettings bridge={makeBridge({optimizedAt:'2026-12-13 14:05',changes:[]})}/>);
    await screen.findByText('Your settings already fit this PC. Nothing was changed.');
  });

  it('shows suggestions: a fix button, "done automatically" with Undo, and Not now',async()=>{
    const b=makeBridge({canUndo:true});
    render(<ThisPcSettings bridge={b}/>);
    await screen.findByText('This made the app slower: opening Images');
    expect(screen.getByText('Done automatically')).toBeTruthy();
    fireEvent.click(screen.getByRole('button',{name:'Not now'}));
    await waitFor(()=>expect(screen.queryByText('This made the app slower: opening Images')).toBeNull());
    expect(b.calls.at(-1)).toEqual({op:'dismiss',target:'library:a'});
  });

  it('shows a failed job as an alert and re-enables the buttons',async()=>{
    const b=makeBridge();
    render(<ThisPcSettings bridge={b}/>);
    fireEvent.click(await screen.findByRole('button',{name:/Check now/}));
    await screen.findByText('Checking…');
    send({type:'optimizer',op:'check',state:'failed',error:'Finish the running task first.'});
    expect(screen.getByRole('alert').textContent).toBe('Finish the running task first.');
    expect(screen.getByRole('button',{name:/Check now/}).disabled).toBe(false);
  });

  it('works without the desktop app',async()=>{
    render(<ThisPcSettings bridge={{}}/>);
    await screen.findByText('This needs the desktop app.');
  });

  it('only nags at launch when something needs a look',()=>{
    expect(selfCheckNotice({attention:0})).toBe('');
    expect(selfCheckNotice({attention:1})).toBe('Self-check found 1 thing to look at.');
    expect(selfCheckNotice({attention:3})).toBe('Self-check found 3 things to look at.');
  });

  it('is a Settings section and the launch review toast opens it',()=>{
    const main=pageSource();
    expect(main).toContain('["This PC", "This PC", Gauge,');
    expect(main).toContain('["Application & data", ["Appearance", "Desktop", "This PC", "Data", "Backup & Diagnostics"]]');
    expect(main).toContain('event.op === "review" && event.state === "done" ? selfCheckNotice(event.value)');
  });

  it('keeps the black theme and the control-height ladder',()=>{
    const css=readFileSync('src/this-pc.css','utf8');
    const heights=[...css.matchAll(/(?:^|[;{\s])(?:min-)?height:\s*(\d+)px/g)].map(m=>Number(m[1])).filter(h=>h>=20);
    expect(heights.length).toBeGreaterThan(0);
    for(const h of heights)expect([28,32,36,44]).toContain(h);
    expect(css).not.toMatch(/background:\s*(?:#(?:1|2|3)[0-9a-f]{2}\b|rgb\(var\(--panel)/i);
  });
});
