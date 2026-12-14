import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,cleanup,act} from '@testing-library/react';
import {DesktopPreferences,updateStatusText} from './product.jsx';

// Settings ▸ Desktop & startup ▸ Updates (owner 2026-12-15): only the changed files are downloaded, then
// "Install and restart" hands over to the updater (app_update.py).
afterEach(cleanup);

const LATEST={ok:true,newer:true,latest:'1.5.0',url:'https://github.com/saket3106/Offline-Studio/releases/tag/v1.5.0',checked:1765800000};
function makeBridge(status,{last=LATEST,never=false}={}){
  const calls=[];
  return {calls,
    getDesktopPreferences:vi.fn(done=>done(JSON.stringify({ok:true,preferences:{app_version:'1.4.0',update_last:last,internet_never:never,update_check:true}}))),
    updateRequest:vi.fn((raw,done)=>{
      const req=JSON.parse(raw);calls.push(req.op);
      const next=req.op==='download'?{state:'checking',installable:true,done:0,total:0}
        :req.op==='install'?{state:'verifying',installable:true,version:'1.5.0'}:status;
      done(JSON.stringify({ok:true,status:next}));
    })};
}
const progress=detail=>act(()=>{window.dispatchEvent(new CustomEvent('studio:update-progress',{detail}));});

describe('Settings ▸ Updates',()=>{
  it('downloads only the changed files, shows the progress, then installs and restarts',async()=>{
    const b=makeBridge({state:'idle',installable:true});
    render(<DesktopPreferences bridge={b}/>);
    fireEvent.click(await screen.findByRole('button',{name:'Update to 1.5.0'}));
    expect(b.calls).toEqual(['status','download']);
    await screen.findByRole('button',{name:'Cancel'});
    progress({state:'checking',installable:true,version:'1.5.0',done:1,total:4});
    screen.getByText('Checking which files changed… 25%');
    progress({state:'downloading',installable:true,version:'1.5.0',done:12e6,total:41e6,files:103});
    screen.getByText('Downloading 103 changed files: 12 MB of 41 MB');
    expect(screen.getByRole('progressbar',{name:'Downloading the update'}).getAttribute('aria-valuenow')).toBe('29');
    fireEvent.click(screen.getByRole('button',{name:'Cancel'}));
    expect(b.calls.at(-1)).toBe('cancel');
    progress({state:'ready',installable:true,version:'1.5.0',total:41e6,files:103,mode:'patch'});
    screen.getByText('Offline Studio 1.5.0 is ready: 103 changed files, 41 MB. The app closes, updates and opens again.');
    expect(screen.queryByRole('progressbar')).toBeNull();
    fireEvent.click(screen.getByRole('button',{name:'Install and restart'}));
    expect(b.calls.at(-1)).toBe('install');
    await screen.findByRole('button',{name:'Installing…'});
    expect(screen.getByRole('button',{name:'Installing…'}).disabled).toBe(true);
  });

  it('shows why a download stopped and offers it again',async()=>{
    render(<DesktopPreferences bridge={makeBridge({state:'failed',installable:true,error:'A downloaded file did not match its published checksum, so it was deleted.'})}/>);
    expect((await screen.findByRole('alert')).textContent).toBe('A downloaded file did not match its published checksum, so it was deleted.');
    screen.getByRole('button',{name:'Update to 1.5.0'});
  });

  it('a copy that cannot update itself keeps the release page link and says why',async()=>{
    render(<DesktopPreferences bridge={makeBridge({state:'idle',installable:false,reason:"This copy's folders were rearranged, so it cannot update itself."})}/>);
    const link=await screen.findByRole('link',{name:'Download 1.5.0'});
    expect(link.getAttribute('href')).toBe(LATEST.url);
    screen.getByText("This copy's folders were rearranged, so it cannot update itself.");
    expect(screen.queryByRole('button',{name:/Update to/})).toBeNull();
  });

  it('offers no download while Internet access is Never, and says when the update worked',async()=>{
    render(<DesktopPreferences bridge={makeBridge({state:'updated',installable:true,version:'1.5.0'},{last:{ok:true,newer:false,latest:'1.5.0',checked:1765800000},never:true})}/>);
    await screen.findByText('Updated to 1.5.0.');
    expect(screen.queryByRole('button',{name:/Update to/})).toBeNull();
    expect(screen.getByRole('button',{name:'Check now'}).disabled).toBe(true);
  });

  it('describes each state in plain words',()=>{
    expect(updateStatusText({state:'downloading',done:500e3,total:1.3e9,files:0})).toBe('Downloading the installer: 0.5 MB of 1300 MB');
    expect(updateStatusText({state:'checking',total:0})).toBe('Looking for the new version…');
    expect(updateStatusText({state:'installing',version:'1.6.0'})).toBe('Installing 1.6.0. Offline Studio opens again in a moment.');
    expect(updateStatusText({state:'cancelled'})).toBe('The download was stopped. Files already downloaded are kept for next time.');
    expect(updateStatusText({state:'idle'})).toBe('');
    expect(updateStatusText(null)).toBe('');
  });
});
