import React,{useEffect,useRef,useState} from 'react';
import {FolderOpen,X} from 'lucide-react';
import {InlineError} from './workspaceCore.jsx';

/** A request that needs the user's own files while no folder is chosen. Choosing a folder is not yet permission: the
 *  exact path is shown and "Allow and start" gives it. "Answer here" sends the same words as an ordinary chat message. */
export function FolderOffer({text,request,onStart,onAnswer,onClose}){
  const [folder,setFolder]=useState(''),[error,setError]=useState(''),[busy,setBusy]=useState(false),first=useRef(null);
  useEffect(()=>{first.current?.focus()},[folder]);
  const run=async work=>{setBusy(true);setError('');try{await work()}catch(e){setError(String(e?.message||e))}finally{setBusy(false)}};
  const choose=()=>run(async()=>{const result=await request('pickAgentWorkspace');if(result?.selectedWorkspace)setFolder(result.selectedWorkspace);else if(!result?.cancelled)setError(result?.error||'The folder could not be opened.')});
  const allow=()=>run(async()=>{const result=await request('authorizeAgentWorkspace',folder);if(result?.ok)onStart(result.workspace||folder);else setError(result?.error||'This folder could not be used.')});
  return <section className="folder-offer" role="group" aria-label="This needs a folder" onKeyDown={event=>{if(event.key==='Escape'&&!busy){event.stopPropagation();onClose()}}}>
    <FolderOpen size={18} aria-hidden="true"/>
    <div><strong>{folder?'Work in this folder?':'This needs a folder'}</strong>
      {folder?<><code title={folder}>{folder}</code><p>Files in it can be read and edited. Deleting, renaming and risky commands follow your Agent permission setting.</p></>:<p>Choose the folder with the files for “{text.length>90?text.slice(0,90)+'…':text}”, or get an answer without them.</p>}
      <InlineError message={error}/>
      <div className="folder-offer-actions">{folder?<button ref={first} type="button" className="primary-button" disabled={busy} onClick={allow}>Allow and start</button>:<button ref={first} type="button" className="primary-button" disabled={busy} onClick={choose}>Choose folder</button>}
        {folder&&<button type="button" className="secondary-button" disabled={busy} onClick={choose}>Another folder</button>}
        <button type="button" className="secondary-button" disabled={busy} onClick={onAnswer}>Answer here</button></div></div>
    <button type="button" className="folder-offer-close" aria-label="Close and keep my message" title="Close and keep my message" disabled={busy} onClick={onClose}><X size={15}/></button>
  </section>;
}
