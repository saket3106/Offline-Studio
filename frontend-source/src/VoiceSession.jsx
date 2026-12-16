import {OPEN_LAYER} from "./presence.js";
import React,{useEffect,useRef,useState} from 'react';
import {CircleX,Mic,MicOff,Pause,Play,Square,X,RotateCcw} from 'lucide-react';
import {playVoiceCue} from './voiceCues.js';

// How long the voice view stays after the session ends, so the orb can shrink away instead of vanishing.
export const VOICE_EXIT_MS = 380;
const prefersStill=()=>typeof document!=='undefined'&&(document.documentElement.dataset.motion==='reduced'||!!window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches);

/** Start and end of a Live Voice session: a rising tone once the microphone is really listening,
 *  a falling tone when it ends, and `closing` true for VOICE_EXIT_MS after the end so the view can animate out. */
export function useVoiceSessionCues(voiceMode,state,{cue=playVoiceCue}={}){
 const [closing,setClosing]=useState(false);
 const was=useRef(voiceMode), ready=useRef(false);
 useEffect(()=>{
  if(voiceMode){was.current=true;setClosing(false);return undefined;}
  if(!was.current)return undefined;
  was.current=false;
  if(ready.current)cue('end');
  ready.current=false;
  const still=prefersStill();
  setClosing(!still);
  if(still)return undefined;
  const id=setTimeout(()=>setClosing(false),VOICE_EXIT_MS);
  return()=>clearTimeout(id);
 },[voiceMode,cue]);
 useEffect(()=>{
  if(!voiceMode)return;
  if(!ready.current&&(state==='listening'||state==='speech_detected')){ready.current=true;cue('start');}
 },[voiceMode,state,cue]);
 // The render that first sees the end must already show the exit view (no one-frame flash of the composer).
 return closing||(!voiceMode&&was.current&&!prefersStill());
}

// Plain-language labels for the single voice state machine
// (idle → listening → transcribing → thinking → speaking → listening, + error).
export function voicePresentation(session={}) {
 const state=session.state;
 const statuses={starting:session.prepared?'Listening':'Preparing voice…',listening:session.captureReady?'Listening':'Starting microphone…',speech_detected:'Listening',transcribing:'Transcribing…',thinking:'Thinking…',speaking:'Speaking — talk to interrupt',interrupting:'Stopping…',recovering:'Reconnecting…',paused:'Microphone muted',ended:'Voice ended',error:session.error||'Voice needs attention'};
 const details={starting:session.prepared?'Opening the microphone':'Loading local speech models',listening:session.captureReady?(session.notice==='media'?'Sound is playing · start with "Hey Studio"':'Speak naturally · pause to send'):'Opening the microphone',speech_detected:'Pause to send',transcribing:'Local Whisper',thinking:'Local model',speaking:'Local Kokoro voice',paused:'Session kept · unmute to continue',error:'Retry, or end and check Settings › Voice'};
 return {title:(state==='speaking' && session.duplex==='half' ? 'Speaking' : statuses[state])||'Closing…',detail:details[state]||''};
}

// The meter updates its own DOM from measured PCM; it never rerenders the chat.
export function VoiceInputMeter({active}) {
 const meter=useRef(null);
 useEffect(()=>{
  const update=event=>{if(meter.current)meter.current.value=active?Math.min(1,Math.max(0,event.detail||0)*5):0;};
  window.addEventListener('offline-voice-level',update);
  if(meter.current)meter.current.value=0;
  return()=>window.removeEventListener('offline-voice-level',update);
 },[active]);
 return <meter ref={meter} className="voice-input-meter" min="0" max="1" defaultValue="0" aria-label="Measured microphone level"/>;
}

/** The sound of the last seconds as a row of bars, right to left, while dictating. */
export function DictationWave() {
 const canvas=useRef(null);
 useEffect(()=>{
  const c=canvas.current,g=c?.getContext?.('2d');
  if(!g)return;
  const bars=[];let peak=0,raf=0,last=0;
  const onLevel=event=>{peak=Math.max(peak,Math.min(1,Math.max(0,Number(event.detail)||0)*5));};
  window.addEventListener('offline-voice-level',onLevel);
  const draw=now=>{
   raf=requestAnimationFrame(draw);
   if(document.hidden||now-last<45)return;
   last=now;
   const dpr=Math.min(2,window.devicePixelRatio||1),w=Math.round(c.clientWidth*dpr),h=Math.round(c.clientHeight*dpr);
   if(!w||!h)return;
   if(c.width!==w||c.height!==h){c.width=w;c.height=h;}
   const step=4*dpr,most=Math.ceil(w/step);
   bars.push(peak);peak*=.35;
   while(bars.length>most)bars.shift();
   g.clearRect(0,0,w,h);g.fillStyle=getComputedStyle(c).color;
   for(let i=0;i<most;i++){
    const level=bars[bars.length-1-i]||0,tall=Math.max(2*dpr,Math.sqrt(level)*h*.92);
    g.globalAlpha=level>.02?.9:.35;g.fillRect(w-(i+1)*step+dpr,(h-tall)/2,2*dpr,tall);
   }
  };
  raf=requestAnimationFrame(draw);
  return()=>{cancelAnimationFrame(raf);window.removeEventListener('offline-voice-level',onLevel);};
 },[]);
 return <canvas ref={canvas} className="dictation-wave" role="img" aria-label="Microphone sound"/>;
}

// Level sources for the orb. The page's speech output registers its playback level here (0..1 RMS, or null
// when speech plays through Qt); the microphone level arrives as the `offline-voice-level` event.
export const voiceLevels={speech:()=>0};

// Orb behaviour per state: what drives its size and how fast the liquid moves.
export function orbMode(state,muted){
 if(muted||state==='paused')return 'muted';
 if(state==='listening'||state==='speech_detected')return 'listening';
 if(state==='transcribing'||state==='thinking'||state==='interrupting')return 'thinking';
 if(state==='speaking')return 'speaking';
 if(state==='error')return 'error';
 return 'starting';
}

/** A small monochrome liquid sphere above the message box. It follows the microphone while
 *  listening, the spoken answer while speaking, and breathes while thinking. Drawing stops when
 *  the window is hidden; with reduced motion the liquid stands still and only the size follows the voice. */
export function VoiceOrb({state='idle',muted=false,size=72,closing=false}) {
 const canvas=useRef(null), modeRef=useRef('starting'), closingRef=useRef(closing), prevMode=useRef(null);
 const [ripple,setRipple]=useState(0);
 modeRef.current=orbMode(state,muted);
 closingRef.current=closing;
 const shownMode=closing?'ended':orbMode(state,muted);
 // One soft ripple the first moment the microphone is really listening: "go ahead, I hear you".
 useEffect(()=>{
  if((prevMode.current===null||prevMode.current==='starting')&&shownMode==='listening')setRipple(n=>n+1);
  prevMode.current=shownMode;
 },[shownMode]);
 useEffect(()=>{
  const c=canvas.current, g=c?.getContext?.('2d');
  let mic=0;
  const onLevel=event=>{mic=Math.min(1,Math.max(0,(Number(event.detail)||0)*5));};
  window.addEventListener('offline-voice-level',onLevel);
  if(!g)return()=>window.removeEventListener('offline-voice-level',onLevel);
  const dpr=Math.min(2,window.devicePixelRatio||1), W=Math.round(size*dpr);
  c.width=W;c.height=W;
  const reduced=()=>document.documentElement.dataset.motion==='reduced'||!!window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
  // `enter` grows the orb from a point when the session opens and shrinks it away when it ends.
  let raf=0,last=performance.now(),t=Math.random()*10,level=0,scale=.94,alpha=1,enter=reduced()?1:0;
  const frame=now=>{
   raf=requestAnimationFrame(frame);
   const dt=Math.min(.064,(now-last)/1000);last=now;
   if(document.hidden)return;
   const mode=modeRef.current;
   let target=0;
   if(mode==='listening')target=mic;
   else if(mode==='speaking')target=Math.min(1,Math.max(0,Number(voiceLevels.speech())||0)*6);
   mic*=Math.pow(.05,dt); // the meter stops sending when the microphone closes
   level+=(target-level)*Math.min(1,dt*(target>level?16:5));
   const still=reduced();
   t+=dt*(still?0:(mode==='muted'||mode==='error'?.08:.4+level*2.4+(mode==='thinking'?1.1:0)));
   const breathe=mode==='thinking'&&!still?Math.sin(now/380)*.03:mode==='starting'&&!still?Math.sin(now/600)*.02:0;
   scale+=(.9+level*.2+breathe-scale)*Math.min(1,dt*14);
   alpha+=((mode==='muted'||mode==='error'?.42:1)-alpha)*Math.min(1,dt*8);
   const enterTarget=closingRef.current?0:1;
   enter=still?enterTarget:enter+(enterTarget-enter)*Math.min(1,dt*(enterTarget?7:11));
   const grow=1-Math.pow(1-enter,3);
   const dark=document.documentElement.dataset.theme!=='light';
   const r=Math.max(.5,W/2*.98*Math.min(1.02,scale)*(.18+.82*grow)), m=W/2;
   g.clearRect(0,0,W,W);
   if(enter<.01)return;
   g.save();g.globalAlpha=alpha*Math.min(1,enter*1.6);
   g.beginPath();g.arc(m,m,r,0,Math.PI*2);g.clip();
   g.fillStyle=dark?'#EDEDED':'#141414';g.fillRect(0,0,W,W);
   const blobs=dark?['#6B6B70','#D8D8DC','#3E3E42','#A5A5AA','#FFFFFF']:['#8A8A8F','#2E2E30','#C4C4C8','#4A4A4D','#000000'];
   g.filter=`blur(${Math.round(r*.17)}px)`;
   blobs.forEach((color,i)=>{
    const a=t*(.7+i*.23)*(i%2?-1:1)+i*1.9, b=t*(.53+i*.17)+i*.7;
    g.beginPath();g.fillStyle=color;
    g.arc(m+Math.cos(a)*r*.55,m+Math.sin(b)*r*.55,r*(.3+.07*Math.sin(t*.9+i)+level*.1),0,Math.PI*2);g.fill();
   });
   g.filter='none';
   const shine=g.createRadialGradient(m-r*.35,m-r*.45,r*.05,m-r*.2,m-r*.3,r*.9);
   shine.addColorStop(0,dark?'rgba(255,255,255,.55)':'rgba(255,255,255,.22)');shine.addColorStop(1,'rgba(255,255,255,0)');
   g.fillStyle=shine;g.fillRect(0,0,W,W);
   const rim=g.createRadialGradient(m,m,r*.62,m,m,r);
   rim.addColorStop(0,'rgba(0,0,0,0)');rim.addColorStop(1,dark?'rgba(0,0,0,.22)':'rgba(255,255,255,.14)');
   g.fillStyle=rim;g.fillRect(0,0,W,W);
   g.restore();
  };
  raf=requestAnimationFrame(frame);
  return()=>{cancelAnimationFrame(raf);window.removeEventListener('offline-voice-level',onLevel);};
 },[size]);
 return <div className="voice-orb-stage" data-mode={shownMode} aria-hidden="true">
  <span className="voice-orb-frame" style={{width:size,height:size}}>
   <canvas ref={canvas} className="voice-orb" style={{width:size,height:size}}/>
   {shownMode==='starting'&&<span className="voice-orb-connecting"/>}
   {ripple>0&&<span key={ripple} className="voice-orb-ripple"/>}
  </span>
 </div>;
}

/** The PC task at work, as the voice bar says it: "Opening Spotify · 2 of 3". */
export function taskLine(task){
 if(!task)return '';
 const step=task.steps>1&&task.step?` · ${task.step} of ${task.steps}`:'';
 const doing=task.doing||'Working';
 return task.state==='paused'?`Paused · ${doing}${step}`:task.state==='awaiting'?`${doing}${step} · waiting for your answer`:`${doing}${step}`;
}

/** Live Voice lives in the composer itself: one slim bar, never a card over the chat. */
export function VoiceBar({session={state:'idle'},transcript='',partial=false,task=null,onControl,onTaskControl}) {
 const state=session.state;
 const busyAnswer=['thinking','speaking'].includes(state);
 const view=voicePresentation(session);
 useEffect(()=>{
  const key=event=>{
   if(event.key!=='Escape'||event.defaultPrevented||event.shiftKey||event.ctrlKey||event.metaKey||event.altKey||
      document.querySelector(OPEN_LAYER+', [role="listbox"]'))return;
   event.preventDefault();
   onControl?.('exit');
  };
  window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key);
 },[onControl]);
 const ended=state==='ended';
 return <section className="voice-bar" aria-label="Live voice" data-state={state}>
  <div className="voice-bar-text">
   <span className="voice-bar-state" role="status" aria-live="polite">{view.title}</span>
   {!ended && (task && !partial ? <span className="voice-bar-task" role="status" aria-live="polite">{taskLine(task)}</span> : transcript ? <span className={`voice-bar-transcript${partial?' is-partial':''}`} aria-live={partial?'off':'polite'} title={partial?'Still listening; the final words replace this':undefined}>{transcript}</span> : <span className="voice-bar-detail">{view.detail}</span>)}
  </div>
  {!ended && <div className="voice-bar-actions">
   {task && <span className="voice-bar-task-actions">
    {(task.state==='paused'||task.steps>1) && task.state!=='awaiting' && <button type="button" className="icon-button" onClick={()=>onTaskControl?.(task.state==='paused'?'resume':'pause')} aria-label={task.state==='paused'?'Continue the task':'Pause the task'} title={task.state==='paused'?'Continue the task':'Pause before the next step'}>{task.state==='paused'?<Play size={15}/>:<Pause size={15}/>}</button>}
    <button type="button" className="icon-button" onClick={()=>onTaskControl?.('cancel')} aria-label="Cancel the task" title="Cancel the task"><CircleX size={16}/></button>
   </span>}
   {state==='error' && <button type="button" className="icon-button" onClick={()=>onControl?.('retry')} aria-label="Retry live voice" title="Retry"><RotateCcw size={16}/></button>}
   <button type="button" className="icon-button" onClick={()=>onControl?.(session.muted?'unmute':'mute')} aria-pressed={!!session.muted} aria-label={session.muted?'Unmute microphone':'Mute microphone'} title={session.muted?'Unmute':'Mute'}>{session.muted?<MicOff size={16}/>:<Mic size={16}/>}</button>
   <button type="button" className="icon-button" onClick={()=>onControl?.('interrupt')} disabled={!busyAnswer} aria-label="Stop speaking" title="Stop speaking"><Square size={14}/></button>
   <button type="button" className="voice-bar-end" onClick={()=>onControl?.('exit')} aria-label="End live voice" title="End voice (Esc)"><X size={15}/><span>End</span></button>
  </div>}
 </section>;
}
