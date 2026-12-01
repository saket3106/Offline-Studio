import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react';
import {NetworkActivity,networkHeadline} from './Intelligence.jsx';

afterEach(cleanup);

const now=Math.floor(Date.now()/1000);
function bridge(entries){
  let rows=entries;
  return {
    getNetworkActivity:vi.fn(done=>done(JSON.stringify({ok:true,watching:true,days:7,entries:rows,connections:rows.reduce((n,e)=>n+e.count,0),hosts:new Set(rows.map(e=>e.host)).size}))),
    clearNetworkActivity:vi.fn(done=>{rows=[];done(JSON.stringify({ok:true}));}),
  };
}

describe('Network activity',()=>{
  it('says plainly when nothing left this PC',()=>{
    expect(networkHeadline({watching:true,days:7,connections:0,hosts:0})).toBe('Nothing has left this PC in the last 7 days.');
    expect(networkHeadline({watching:true,days:7,connections:3,hosts:2})).toBe('3 trips off this PC in the last 7 days, to 2 places.');
    expect(networkHeadline({watching:true,days:7,connections:1,hosts:1})).toBe('1 trip off this PC in the last 7 days, to 1 place.');
    expect(networkHeadline({watching:false})).toMatch(/not being recorded/);
  });
  it('lists each place with its reason and clears on request',async()=>{
    const b=bridge([{host:'html.duckduckgo.com',purpose:'Web search',process:'Offline Studio',count:3,last:now},
                    {host:'140.82.112.6',purpose:'',process:'QtWebEngineProcess.exe',count:1,last:now}]);
    render(<NetworkActivity bridge={b}/>);
    await screen.findByText('4 trips off this PC in the last 7 days, to 2 places.');
    fireEvent.click(screen.getByRole('button',{name:'Show details'}));
    expect(screen.getByText('html.duckduckgo.com')).toBeTruthy();
    expect(screen.getByText('Web search · 3 times')).toBeTruthy();
    expect(screen.getByText('QtWebEngineProcess.exe')).toBeTruthy();  // a helper's connection names the helper
    fireEvent.click(screen.getByRole('button',{name:'Clear'}));
    await screen.findByText('Nothing has left this PC in the last 7 days.');
    expect(b.clearNetworkActivity).toHaveBeenCalledTimes(1);
  });
});
