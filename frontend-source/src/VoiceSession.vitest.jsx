import React from 'react';
import {describe,it,expect,vi} from 'vitest';
import {render,screen,cleanup,fireEvent,act} from '@testing-library/react';
import {VoiceBar,taskLine,VoiceInputMeter,VoiceOrb,orbMode,voicePresentation,useVoiceSessionCues,VOICE_EXIT_MS} from './VoiceSession.jsx';
describe('voice readiness and measured input',()=>{
 it('never says ready or listening before audio frames',()=>{
  expect(voicePresentation({state:'starting'}).title).toContain('Preparing');
  expect(voicePresentation({state:'listening',captureReady:false}).title).toContain('Starting');
  expect(voicePresentation({state:'listening',captureReady:true}).title).toBe('Listening');
 });
 it('uses plain state labels and never mentions a permission wait',()=>{
  for(const state of ['starting','listening','transcribing','thinking','speaking','paused','error']){
   const view=voicePresentation({state,prepared:true,captureReady:true});
   expect(view.title+' '+view.detail).not.toMatch(/permission|audio frames/i);
  }
  expect(voicePresentation({state:'thinking'}).title).toBe('Thinking…');
  expect(voicePresentation({state:'speaking'}).title).toBe('Speaking — talk to interrupt');
 });
 it('responds to measured PCM, resets on mute and disconnects cleanly',()=>{
  const view=render(<VoiceInputMeter active/>);window.dispatchEvent(new CustomEvent('offline-voice-level',{detail:.08}));
  expect(screen.getByRole('meter').value).toBeCloseTo(.4);
  view.rerender(<VoiceInputMeter active={false}/>);expect(screen.getByRole('meter').value).toBe(0);
  window.dispatchEvent(new CustomEvent('offline-voice-level',{detail:.1}));expect(screen.getByRole('meter').value).toBe(0);cleanup();
 });
});
describe('composer voice bar',()=>{
 it('renders state from the session, interrupts only while answering and ends on Escape',()=>{
  const control=vi.fn();
  const view=render(<VoiceBar session={{state:'listening',captureReady:true}} transcript="what is machine" onControl={control}/>);
  expect(screen.getByRole('status').textContent).toBe('Listening');
  expect(screen.getByText('what is machine')).toBeTruthy();
  expect(screen.getByRole('button',{name:'Stop speaking'}).disabled).toBe(true);
  view.rerender(<VoiceBar session={{state:'speaking',captureReady:true}} onControl={control}/>);
  fireEvent.click(screen.getByRole('button',{name:'Stop speaking'}));expect(control).toHaveBeenLastCalledWith('interrupt');
  fireEvent.click(screen.getByRole('button',{name:'Mute microphone'}));expect(control).toHaveBeenLastCalledWith('mute');
  fireEvent.keyDown(window,{key:'Escape'});expect(control).toHaveBeenLastCalledWith('exit');
  expect(document.querySelector('.voice-orb')).toBeNull();cleanup();
 });
});
describe('the PC task in the voice bar',()=>{
 const task={id:'t',voice:true,state:'running',doing:'Opening Spotify',step:2,steps:3};
 it('says the step in plain words',()=>{
  expect(taskLine(task)).toBe('Opening Spotify · 2 of 3');
  expect(taskLine({...task,steps:1,step:1})).toBe('Opening Spotify');
  expect(taskLine({...task,state:'paused'})).toBe('Paused · Opening Spotify · 2 of 3');
  expect(taskLine({...task,state:'awaiting',steps:1})).toBe('Opening Spotify · waiting for your answer');
  expect(taskLine({state:'planning',doing:'Planning',step:0,steps:0})).toBe('Planning');
  expect(taskLine(null)).toBe('');
 });
 it('pauses, continues and cancels the task without touching the voice',()=>{
  const voice=vi.fn(),act2=vi.fn();
  const view=render(<VoiceBar session={{state:'listening',captureReady:true}} task={task} transcript="open spotify" onControl={voice} onTaskControl={act2}/>);
  expect(screen.getByText('Opening Spotify · 2 of 3')).toBeTruthy();expect(screen.queryByText('open spotify')).toBeNull();
  fireEvent.click(screen.getByRole('button',{name:'Pause the task'}));expect(act2).toHaveBeenLastCalledWith('pause');
  view.rerender(<VoiceBar session={{state:'listening',captureReady:true}} task={{...task,state:'paused'}} onControl={voice} onTaskControl={act2}/>);
  fireEvent.click(screen.getByRole('button',{name:'Continue the task'}));expect(act2).toHaveBeenLastCalledWith('resume');
  fireEvent.click(screen.getByRole('button',{name:'Cancel the task'}));expect(act2).toHaveBeenLastCalledWith('cancel');
  expect(voice).not.toHaveBeenCalled();
  view.rerender(<VoiceBar session={{state:'listening',captureReady:true}} task={task} transcript="what is" partial onControl={voice}/>);
  expect(screen.getByText('what is')).toBeTruthy();
  view.rerender(<VoiceBar session={{state:'listening',captureReady:true}} task={{...task,steps:1,step:1}} onControl={voice}/>);
  expect(screen.queryByRole('button',{name:'Pause the task'})).toBeNull();
  view.rerender(<VoiceBar session={{state:'listening',captureReady:true}} onControl={voice}/>);
  expect(screen.queryByRole('button',{name:'Cancel the task'})).toBeNull();cleanup();
 });
});
describe('voice orb',()=>{
 it('maps every session state to one look',()=>{
  expect(orbMode('listening',false)).toBe('listening');
  expect(orbMode('speech_detected',false)).toBe('listening');
  expect(orbMode('transcribing',false)).toBe('thinking');
  expect(orbMode('thinking',false)).toBe('thinking');
  expect(orbMode('speaking',false)).toBe('speaking');
  expect(orbMode('listening',true)).toBe('muted');
  expect(orbMode('paused',false)).toBe('muted');
  expect(orbMode('error',false)).toBe('error');
  expect(orbMode('starting',false)).toBe('starting');
 });
 it('is decorative, follows the state and stops listening for levels when removed',()=>{
  const remove=vi.spyOn(window,'removeEventListener');
  const view=render(<VoiceOrb state="listening"/>);
  const stage=document.querySelector('.voice-orb-stage');
  expect(stage.getAttribute('aria-hidden')).toBe('true');
  expect(stage.dataset.mode).toBe('listening');
  view.rerender(<VoiceOrb state="speaking"/>);
  expect(document.querySelector('.voice-orb-stage').dataset.mode).toBe('speaking');
  view.unmount();
  expect(remove).toHaveBeenCalledWith('offline-voice-level',expect.any(Function));
  remove.mockRestore();
 });
});

describe('voice session start and end',()=>{
 function Probe({voiceMode,state,cue}){const closing=useVoiceSessionCues(voiceMode,state,{cue});return <span data-testid="c">{closing?'closing':'open'}</span>;}
 it('plays the start tone once the microphone listens, and the end tone with a short exit',()=>{
  vi.useFakeTimers();
  const cue=vi.fn();
  const view=render(<Probe voiceMode state="starting" cue={cue}/>);
  expect(cue).not.toHaveBeenCalled();
  view.rerender(<Probe voiceMode state="listening" cue={cue}/>);
  view.rerender(<Probe voiceMode state="thinking" cue={cue}/>);
  view.rerender(<Probe voiceMode state="listening" cue={cue}/>);
  expect(cue.mock.calls).toEqual([['start']]);
  view.rerender(<Probe voiceMode={false} state="idle" cue={cue}/>);
  expect(cue.mock.calls).toEqual([['start'],['end']]);
  expect(screen.getByTestId('c').textContent).toBe('closing');
  act(()=>{vi.advanceTimersByTime(VOICE_EXIT_MS+10);});
  expect(screen.getByTestId('c').textContent).toBe('open');
  vi.useRealTimers();cleanup();
 });
 it('a session that never got the microphone ends without an end tone; no tone before any session',()=>{
  const cue=vi.fn();
  const view=render(<Probe voiceMode={false} state="idle" cue={cue}/>);
  view.rerender(<Probe voiceMode state="starting" cue={cue}/>);
  view.rerender(<Probe voiceMode={false} state="idle" cue={cue}/>);
  expect(cue).not.toHaveBeenCalled();
  cleanup();
 });
 it('the ended bar has no controls and says the voice ended',()=>{
  render(<VoiceBar session={{state:'ended'}}/>);
  expect(screen.getByRole('status').textContent).toBe('Voice ended');
  expect(screen.queryByRole('button')).toBeNull();
  cleanup();
 });
 it('the end button is labelled and still ends the session',()=>{
  const onControl=vi.fn();
  render(<VoiceBar session={{state:'listening',captureReady:true}} onControl={onControl}/>);
  const end=screen.getByRole('button',{name:'End live voice'});
  expect(end.textContent).toBe('End');
  fireEvent.click(end);expect(onControl).toHaveBeenCalledWith('exit');
  cleanup();
 });
 it('shows a connecting arc while starting and the orb stays decorative',()=>{
  const {container}=render(<VoiceOrb state="starting"/>);
  expect(container.querySelector('.voice-orb-connecting')).not.toBeNull();
  expect(container.querySelector('.voice-orb-stage').getAttribute('aria-hidden')).toBe('true');
  cleanup();
  const closing=render(<VoiceOrb state="listening" closing/>);
  expect(closing.container.querySelector('.voice-orb-stage').dataset.mode).toBe('ended');
  cleanup();
 });
});
