// A5: the status popover lists each resident model with its memory and its own Unload.
import React from 'react';
import {describe,it,expect,afterEach,vi} from 'vitest';
import {render,screen,cleanup,fireEvent,waitFor} from '@testing-library/react';
import {StatusChip,residentMemoryLine} from './shell.jsx';
afterEach(cleanup);

const GB = 1024 ** 3;
const health = {modelName:'Qwen3.5-9B-Q4_K_M', loaded:true, freeRamBytes:6*GB, freeGpuBytes:1.5*GB, residentModels:[
  {id:'chat',kind:'chat',name:'Qwen3.5-9B-Q4_K_M',ramBytes:1.4*GB,vramBytes:5.9*GB,vramEstimated:true,unloadable:true},
  {id:'image',kind:'image',name:'FLUX.2 Klein',ramBytes:3*GB,vramBytes:null,vramEstimated:false,unloadable:false},
]};

describe('resident model rows',()=>{
  it('formats measured RAM and estimated graphics memory',()=>{
    expect(residentMemoryLine(health.residentModels[0])).toBe('1.4 GB RAM · ≈5.9 GB graphics');
    expect(residentMemoryLine({})).toBe('Running');
  });
  it('shows one row per model and unloads only that model',async()=>{
    const one = vi.fn(async()=>{}), all = vi.fn();
    render(<StatusChip modelHealth={health} onUnload={all} onUnloadModel={one}/>);
    fireEvent.click(screen.getByLabelText(/Local runtime/));
    const list = await screen.findByLabelText('Loaded models');
    expect(list.querySelectorAll('li').length).toBe(2);
    expect(list.textContent).toMatch(/Image generation/);
    expect(list.querySelectorAll('button').length).toBe(1);  // a running FLUX job cannot be unloaded from here
    fireEvent.click(screen.getByLabelText(/^Unload Qwen/));
    await waitFor(()=>expect(one).toHaveBeenCalledWith('chat'));
    expect(all).not.toHaveBeenCalled();
  });
});
