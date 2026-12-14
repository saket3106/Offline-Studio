// The pieces every workspace panel shares (2026-12-14): the workspace call, the plain-language error banner and the
// slow-wait notice. The panels themselves (workspace.jsx) load on first use; these are needed from the start.
import React,{useState,useEffect} from 'react';
import {ErrorCard} from './errorCard.jsx';

const parse=(v,f={})=>{try{return JSON.parse(v)??f}catch{return f}};

// One styled, plain-language error banner for every workspace panel (never a raw internal string).
export function friendlyError(message){
  const m=String(message||'');
  if(/bridge unavailable/i.test(m))return 'This part of Offline Studio isn’t ready yet. Try again in a moment.';
  if(/read-only UI fixture/i.test(m))return 'Not available in this preview.';
  if(/timed out/i.test(m))return 'That took too long and was stopped. Try again.';
  return m||'Something went wrong.';
}
// A6: workspace and tool panels use the same error card as chat and images.
export function InlineError({message,onRetry,className=''}){
  if(!message)return null;
  return <ErrorCard text={friendlyError(message)} kind="tool" onRetry={onRetry||null} compact className={className}/>;
}

export function workspaceCall(bridge,action,args={},onStart=()=>{}) {

  return new Promise((resolve,reject)=>{

    if(!bridge?.workspaceRequest || !bridge?.event)return reject(new Error('Workspace bridge unavailable.'));

    let requestId=null,early=[],timer;

    const cleanup=()=>{clearTimeout(timer);try{bridge.event.disconnect(receive)}catch{}};

    const receive=raw=>{const e=parse(raw);if(e.type!=='workspaceResult')return;if(!requestId){early.push(e);return}if(e.requestId!==requestId)return;cleanup();e.ok ? resolve(e) : reject(new Error(e.error||'Workspace task failed.'))};

    bridge.event.connect(receive);

    bridge.workspaceRequest(action,JSON.stringify(args),raw=>{const r=parse(raw);if(!r.ok){cleanup();reject(new Error(r.error||'Task could not start.'));return}requestId=r.requestId;onStart(requestId);timer=setTimeout(()=>{bridge.cancelWorkspace?.(requestId);cleanup();reject(new Error('Workspace task timed out.'))},900000);for(const e of early)receive(JSON.stringify(e));early=[]});

  });

}

// F5: a wait that runs past its usual time says so and offers Cancel instead of spinning silently.
export const SLOW_AFTER_MS=20000;
export function useSlow(active,ms=SLOW_AFTER_MS){const [slow,setSlow]=useState(false);useEffect(()=>{setSlow(false);if(!active)return;const t=setTimeout(()=>setSlow(true),ms);return()=>clearTimeout(t)},[active,ms]);return slow}
export function JobStatus({job,label='Working locally…'}){const slow=useSlow(!!job.running);if(!job.running)return null;return <p role="status" className={slow?'job-status is-slow':'job-status'}>{slow?'Taking longer than usual…':label} <button onClick={job.stop}>{slow?'Cancel':'Stop'}</button></p>}
