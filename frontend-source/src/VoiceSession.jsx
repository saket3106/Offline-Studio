import React,{useEffect,useRef} from 'react';
import {Mic,MicOff,Square,X,RotateCcw} from 'lucide-react';

// Plain-language labels for the single voice state machine
// (idle → listening → transcribing → thinking → speaking → listening, + error).
export function voicePresentation(session={}) {
 const state=session.state;
 const statuses={starting:session.prepared?'Starting microphone…':'Preparing voice…',listening:session.captureReady?'Listening':'Starting microphone…',speech_detected:'Listening',transcribing:'Transcribing…',thinking:'Thinking…',speaking:'Speaking — talk to interrupt',interrupting:'Stopping…',recovering:'Reconnecting…',paused:'Microphone muted',error:session.error||'Voice needs attention'};
 const details={starting:'Loading local speech models',listening:session.captureReady?'Speak naturally · pause to send':'Opening the microphone',speech_detected:'Pause to send',transcribing:'Local Whisper',thinking:'Local model',speaking:'Local Kokoro voice',paused:'Session kept · unmute to continue',error:'Retry, or end and check Settings › Voice'};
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
export function VoiceOrb({state='idle',muted=false,size=72}) {
 const canvas=useRef(null), modeRef=useRef('starting');
 modeRef.current=orbMode(state,muted);
 useEffect(()=>{
  const c=canvas.current, g=c?.getContext?.('2d');
  let mic=0;
  const onLevel=event=>{mic=Math.min(1,Math.max(0,(Number(event.detail)||0)*5));};
  window.addEventListener('offline-voice-level',onLevel);
  if(!g)return()=>window.removeEventListener('offline-voice-level',onLevel);
  const dpr=Math.min(2,window.devicePixelRatio||1), W=Math.round(size*dpr);
  c.width=W;c.height=W;
  const reduced=()=>document.documentElement.dataset.motion==='reduced'||!!window.matchMedia?.('(prefers-reduced-motion: reduce)')?.matches;
  let raf=0,last=performance.now(),t=Math.random()*10,level=0,scale=.94,alpha=1;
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
   const dark=document.documentElement.dataset.theme!=='light';
   const r=W/2*.98*Math.min(1.02,scale), m=W/2;
   g.clearRect(0,0,W,W);
   g.save();g.globalAlpha=alpha;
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
 const mode=orbMode(state,muted);
 return <div className="voice-orb-stage" data-mode={mode} aria-hidden="true"><canvas ref={canvas} className="voice-orb" style={{width:size,height:size}}/></div>;
}

/** Live Voice lives in the composer itself: one slim bar, never a card over the chat. */
export function VoiceBar({session={state:'idle'},transcript='',partial=false,onControl}) {
 const state=session.state;
 const busyAnswer=['thinking','speaking'].includes(state);
 const view=voicePresentation(session);
 useEffect(()=>{
  const key=event=>{
   if(event.key!=='Escape'||event.defaultPrevented||event.shiftKey||event.ctrlKey||event.metaKey||event.altKey||
      document.querySelector('[role="dialog"]:not(.is-closing), [role="menu"]:not(.is-closing), [role="listbox"]'))return;
   event.preventDefault();
   onControl?.('exit');
  };
  window.addEventListener('keydown',key);return()=>window.removeEventListener('keydown',key);
 },[onControl]);
 return <section className="voice-bar" aria-label="Live voice" data-state={state}>
  <div className="voice-bar-text">
   <span className="voice-bar-state" role="status" aria-live="polite">{view.title}</span>
   {transcript ? <span className={`voice-bar-transcript${partial?' is-partial':''}`} aria-live={partial?'off':'polite'} title={partial?'Still listening; the final words replace this':undefined}>{transcript}</span> : <span className="voice-bar-detail">{view.detail}</span>}
  </div>
  <div className="voice-bar-actions">
   {state==='error' && <button type="button" className="icon-button" onClick={()=>onControl?.('retry')} aria-label="Retry live voice" title="Retry"><RotateCcw size={16}/></button>}
   <button type="button" className="icon-button" onClick={()=>onControl?.(session.muted?'unmute':'mute')} aria-pressed={!!session.muted} aria-label={session.muted?'Unmute microphone':'Mute microphone'} title={session.muted?'Unmute':'Mute'}>{session.muted?<MicOff size={16}/>:<Mic size={16}/>}</button>
   <button type="button" className="icon-button" onClick={()=>onControl?.('interrupt')} disabled={!busyAnswer} aria-label="Stop speaking" title="Stop speaking"><Square size={14}/></button>
   <button type="button" className="icon-button voice-bar-end" onClick={()=>onControl?.('exit')} aria-label="End live voice" title="End voice (Esc)"><X size={16}/></button>
  </div>
 </section>;
}
