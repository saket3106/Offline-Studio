import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,fireEvent,waitFor,cleanup} from '@testing-library/react';
import {DesktopPreferences} from './product.jsx';

afterEach(cleanup);

function bridge(initial){
  let prefs={summon_shortcut:true,start_at_login:false,update_check:false,tray_icon:true,phone_access:true,
    phone_url:'http://192.168.1.5:47615/',phone_code:'123456',phone_save_chats:true,...initial};
  return {
    getDesktopPreferences:vi.fn(done=>done(JSON.stringify({ok:true,preferences:prefs}))),
    saveDesktopPreferences:vi.fn((raw,done)=>{prefs={...prefs,...JSON.parse(raw)};done(JSON.stringify({ok:true,preferences:prefs}));}),
  };
}

describe('Keep phone chats on this PC',()=>{
  it('is on by default while phone access is on, and saves the change',async()=>{
    const b=bridge({});
    render(<DesktopPreferences bridge={b}/>);
    const keep=await screen.findByRole('switch',{name:'Keep phone chats on this PC'});
    expect(keep.getAttribute('aria-checked')).toBe('true');
    fireEvent.click(keep);
    await waitFor(()=>expect(b.saveDesktopPreferences).toHaveBeenCalledWith(JSON.stringify({phone_save_chats:false}),expect.any(Function)));
    await waitFor(()=>expect(screen.getByRole('switch',{name:'Keep phone chats on this PC'}).getAttribute('aria-checked')).toBe('false'));
  });
  it('is hidden while phone access is off',async()=>{
    render(<DesktopPreferences bridge={bridge({phone_access:false,phone_url:''})}/>);
    await screen.findByRole('switch',{name:'Use from my phone on this Wi-Fi'});
    expect(screen.queryByRole('switch',{name:'Keep phone chats on this PC'})).toBeNull();
  });
});
