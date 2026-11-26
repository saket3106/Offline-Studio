import React from 'react';
import {describe,it,expect,vi,afterEach} from 'vitest';
import {render,screen,cleanup} from '@testing-library/react';
import {createSpeechOutput} from './speechOutput.js';
import {startWakeListener} from './wakeWord.js';
import {startBargeInMonitor,BargeInDetector,resetLearnedCoupling} from './bargeIn.js';
import {createDesktopAdapter} from './dataAccess.js';
import {useUIState,readUI} from './uiState.js';
import {AssistantCards,TaskTray} from './assistantCards.jsx';
afterEach(()=>{cleanup();vi.useRealTimers();resetLearnedCoupling();localStorage.clear()});

// No real audio: every context is a fake.
class FakeSource{constructor(){this.playbackRate={value:1}}connect(){}start(){}stop(){}}
class FakeContext{
  static last=null;static all=[];
  constructor(){this.state='running';this.currentTime=0;this.destination={};this.sources=[];FakeContext.last=this;FakeContext.all.push(this)}
  async resume(){this.state='running'}async suspend(){this.state='suspended'}async close(){this.state='closed'}
  async decodeAudioData(){return{duration:10,sampleRate:100,getChannelData:()=>new Float32Array(1000).fill(0.5)}}
  createBufferSource(){const s=new FakeSource();this.sources.push(s);return s}
}
const wav=btoa('RIFF');

describe('speechOutput (BUG-015, BUG-027, BUG-049)',()=>{
  it('keeps the position continuous when the rate changes mid-utterance',async()=>{
    const reports=[];vi.useFakeTimers();const out=createSpeechOutput((...a)=>reports.push(a),FakeContext);
    await out.handle({op:'play',seq:1,data:wav,rate:1});const c=FakeContext.last;
    c.currentTime=4;out.handle({op:'rate',rate:2});c.currentTime=5;
    vi.advanceTimersByTime(250);
    const position=reports.filter(r=>r[1]==='position').at(-1)[2];
    expect(position).toBe(6000); // 4 s at 1x + 1 s at 2x, not 5 s * 2x
    out.close();
  });
  it('a stop without a sequence number halts the current chunk',async()=>{
    const out=createSpeechOutput(()=>{},FakeContext);
    await out.handle({op:'play',seq:5,data:wav});expect(out.playing).toBe(true);
    out.handle({op:'stop'});expect(out.playing).toBe(false);out.close();
  });
  it('a new play or a stop clears a stale backend pause so a barge-in release resumes',async()=>{
    const out=createSpeechOutput(()=>{},FakeContext);
    await out.handle({op:'play',seq:1,data:wav});const c=FakeContext.last;
    out.handle({op:'pause'});out.handle({op:'stop',seq:1});c.state='running';
    await out.handle({op:'play',seq:2,data:wav});
    expect(out.hold()).toBe(true);c.state='suspended';c.resume=vi.fn(async()=>{c.state='running'});
    out.release(true);expect(c.resume).toHaveBeenCalled();out.close();
  });
  it('close() while a chunk is still decoding does not start playback or reopen a context',async()=>{
    FakeContext.all=[];const reports=[];const out=createSpeechOutput((...a)=>reports.push(a),FakeContext);
    await out.handle({op:'play',seq:1,data:wav});const before=FakeContext.all.length;
    const pending=out.handle({op:'play',seq:2,data:wav});out.close();await pending;
    expect(FakeContext.all.length).toBe(before);expect(reports.filter(r=>r[0]===2).length).toBe(0);
  });
});

const track=()=>({stop:vi.fn(),addEventListener(){}});
const graph={connect(){},disconnect(){}};
describe('microphone modules release resources (BUG-027)',()=>{
  it('startWakeListener does not hang when the context never resumes',async()=>{
    vi.useFakeTimers();const t=track();
    class Blocked extends FakeContext{
      constructor(){super();this.state='suspended';this.sampleRate=16000;this.audioWorklet={addModule:async()=>{}}}
      resume(){return new Promise(()=>{})}
      createMediaStreamSource(){return graph}
      createGain(){return{gain:{},connect(){},disconnect(){}}}
    }
    window.AudioContext=Blocked;globalThis.AudioWorkletNode=class{constructor(){this.port={}}connect(){}disconnect(){}};
    URL.createObjectURL=()=>'blob:x';URL.revokeObjectURL=()=>{};
    navigator.mediaDevices={getUserMedia:async()=>({getTracks:()=>[t],getAudioTracks:()=>[t]})};
    const pending=startWakeListener({});await vi.advanceTimersByTimeAsync(900);
    const listener=await pending;expect(typeof listener.stop).toBe('function');listener.stop();
  });
  it('startBargeInMonitor stops its own microphone tracks when the audio graph cannot be built',async()=>{
    const t=track();
    class Broken extends FakeContext{createMediaStreamSource(){throw new Error('no graph')}}
    window.AudioContext=Broken;
    navigator.mediaDevices={getUserMedia:async()=>({getTracks:()=>[t],getAudioTracks:()=>[t]})};
    await expect(startBargeInMonitor({onBargeIn(){}})).rejects.toThrow('no graph');
    expect(t.stop).toHaveBeenCalled();
  });
});

describe('barge-in coupling is per device (BUG-049)',()=>{
  it('a different microphone starts from the initial coupling',async()=>{
    class Ok extends FakeContext{createMediaStreamSource(){return graph}createAnalyser(){return{fftSize:1024,getFloatTimeDomainData(){}}}}
    window.AudioContext=Ok;const stream=d=>({getAudioTracks:()=>[{getSettings:()=>({deviceId:d})}]});
    const stopA=await startBargeInMonitor({stream:stream('a'),detector:new BargeInDetector()});stopA();
    const detector=new BargeInDetector();detector.coupling=3;
    const stopB=await startBargeInMonitor({stream:stream('b'),detector});stopB();
    expect(detector.coupling).toBe(1.5);
  });
});

describe('dataAccess and UI state (BUG-054)',()=>{
  it('keeps every wrapper when one listener is connected twice',()=>{
    const connected=new Set();const native={event:{connect:f=>connected.add(f),disconnect:f=>connected.delete(f)}};
    const adapter=createDesktopAdapter(native);const l=()=>{};
    adapter.event.connect(l);adapter.event.connect(l);expect(connected.size).toBe(2);
    adapter.event.disconnect(l);adapter.event.disconnect(l);expect(connected.size).toBe(0);
  });
  it('useUIState does not write the old value into a new key',()=>{
    localStorage.setItem('offlinegpt-ui-a',JSON.stringify('stored-a'));
    localStorage.setItem('offlinegpt-ui-b',JSON.stringify('stored-b'));
    function Probe({k}){const [v]=useUIState(k,'x');return <p>{v}</p>}
    const {rerender}=render(<Probe k="a"/>);expect(screen.getByText('stored-a')).toBeTruthy();
    rerender(<Probe k="b"/>);
    expect(screen.getByText('stored-b')).toBeTruthy();expect(readUI('b','x')).toBe('stored-b');expect(readUI('a','x')).toBe('stored-a');
  });
});

describe('toasts have one owner (BUG-028)',()=>{
  it('AssistantCards leaves toasts to a mounted TaskTray',()=>{
    const card={id:'t',kind:'launch',status:'running',summary:'Opening'};const noop=()=>{};
    const props={onExecute:noop,onCancel:noop,onDismiss:noop,onSaveEmail:noop};
    const {container}=render(<><AssistantCards cards={[card]} {...props}/><TaskTray cards={[card]} {...props} onHideToast={noop}/></>);
    expect(container.querySelectorAll('.assistant-toasts').length).toBe(1);
    cleanup();
    const alone=render(<AssistantCards cards={[card]} {...props}/>);
    expect(alone.container.querySelectorAll('.assistant-toasts').length).toBe(1);
  });
});
