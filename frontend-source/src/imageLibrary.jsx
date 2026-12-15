// The Library page and the details view of one picture.
import React, { useEffect, useState, useRef, useCallback, useLayoutEffect, useMemo } from "react";
import { Check, Copy, Download, FolderOpen, MessageSquare, SlidersHorizontal, Trash2, X, Eye, FileImage, ImagePlus, LoaderCircle, Maximize2, MoreHorizontal, Plus, Search, Upload } from "lucide-react";
import { showToast, WorkspaceMenu } from "./product.jsx";
import { confirmDialog, promptDialog } from "./appDialogs.jsx";
import { LocalImageTools } from "./lazyParts.jsx";
import { onDismiss } from "./dialogDismiss.js";
import { useVirtualGrid } from "./uiState.js";
import { Dialog } from "@base-ui/react/dialog";
import { libraryTitle, libraryMetaLine } from "./presentation.js";
import { groupVersionFamilies, libraryViewState } from "./libraryView.js";
import { SelectField, MenuButton } from "./controls.jsx";
import { workspaceCall } from "./workspaceCore.jsx";
import { call, copyLocalText, fileUrl, formatDuration, parse } from "./appCore.jsx";

function ImageDetailsViewer({ image, onClose, bridge, onSelectChat, onPrefillPrompt, onOpenLightbox, onDeleted, onVariationStarted }) {

  const [copiedImage, setCopiedImage] = useState(false);

  const [copiedPrompt, setCopiedPrompt] = useState(false);

  const [deleting, setDeleting] = useState(false);

  useEffect(() => {

    const handleKeyDown = (e) => {

      if (e.key === "Escape") onClose();

    };

    window.addEventListener("keydown", handleKeyDown);

    return () => window.removeEventListener("keydown", handleKeyDown);

  }, [onClose]);

  if (!image) return null;

  const imagePath = image.path || image.image_path || "";

  const filename = imagePath.split(/[\\/]/).pop() || "image.png";

  const userPromptText = image.userPrompt || image.user_prompt || "";

  const plannedPromptText = image.prompt || image.planned_prompt || "";

  const dims = image.finalDimensions || image.dimensions || "";

  const nativeDims = image.nativeDimensions || image.native_dimensions || "";

  const isUpscaled = !!(image.upscaled || (nativeDims && dims && nativeDims !== dims));

  const honestDims = isUpscaled && nativeDims ? `${dims} (Native ${nativeDims} · ${image.generationSettings?.upscalingMethod || "Upscaler unavailable"})` : dims;

  const dateStr = image.created ? new Date(image.created * 1000).toLocaleString() : "";

  const fileSizeStr = image.fileSize ? `${(image.fileSize / (1024 * 1024)).toFixed(2)} MB` : "";

  const handleCopyImage = async () => {

    if (!imagePath) return;

    try {

      const raw = await call(bridge, "copyImage", imagePath);

      const res = parse(raw, {});

      if (res?.ok) {

        setCopiedImage(true);

        window.setTimeout(() => setCopiedImage(false), 1500);

      }

    } catch {}

  };

  const handleCopyPrompt = async () => {

    const text = plannedPromptText || userPromptText;

    if (!text) return;

    try {

      if (await copyLocalText(bridge, text)) {

        setCopiedPrompt(true);

        window.setTimeout(() => setCopiedPrompt(false), 1500);

      }

    } catch {}

  };

  const handleSave = () => {

    if (imagePath) bridge?.saveImage?.(imagePath);

  };

  const handleReveal = () => {

    if (imagePath) bridge?.revealFile?.(imagePath);

  };

  const handleVariation = () => {

    const p = userPromptText || plannedPromptText;

    onPrefillPrompt?.(`Create a variation of this image with varied composition and lighting: ${p}`, imagePath);

    onClose();

  };

  const handleOpenChat = () => {

    const cid = image.chatId || image.chat_id;

    if (cid) {

      onSelectChat?.(cid);

      onClose();

    }

  };

  const handleDelete = async (deleteFile = false) => {

    const promptMsg = deleteFile

      ? "Move this image file to Windows Recycle Bin? Shared files are protected."

      : "Move this image to Library Trash? Original files and version metadata will remain recoverable.";

    if (!(await confirmDialog(promptMsg, { title: deleteFile ? "Move to Recycle Bin?" : "Move to Trash?", confirmLabel: deleteFile ? "Move to Recycle Bin" : "Move to Trash", danger: true }))) return;

    setDeleting(true);

    try {

      const result=parse(await call(bridge, "deleteLibraryImage", image.id, deleteFile),{});

      if(!result.ok) throw new Error(result.error||"The Library item could not be removed; its record was retained.");

      onDeleted?.(image.id);

      onClose();

    } catch (e) {

      showToast(e.message || "The image could not be moved.");

    } finally {

      setDeleting(false);

    }

  };

  return (

    <div className="image-details-modal" onClick={onClose} role="dialog" aria-label="Image details">

      <div className="image-details-main" onClick={(e) => e.stopPropagation()}>

        <div className="image-details-topbar">

          <span style={{ fontSize: 13, fontWeight: 600, color: "rgb(var(--foreground))" }}>{filename}</span>

          <button type="button" className="details-btn" onClick={onClose} title="Close (Esc)"><X size={16} /></button>

        </div>

        <div className="image-details-viewport" onClick={() => onOpenLightbox?.(imagePath, dims)} style={{ cursor: "zoom-in" }}>

          <img src={fileUrl(imagePath)} alt={filename} />

        </div>

      </div>

      <div className="image-details-sidebar" onClick={(e) => e.stopPropagation()}>

        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>

          <h3>Image specifications</h3>

          <button type="button" className="details-btn" style={{ padding: "4px 8px" }} onClick={onClose}><X size={15} /></button>

        </div>

        {userPromptText && (

          <div>

            <div className="details-section-title">Your request</div>

            <div className="details-text-box">{userPromptText}</div>

          </div>

        )}

        {plannedPromptText && (

          <div>

            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 6 }}>

              <div className="details-section-title" style={{ margin: 0 }}>Prompt style</div>

              <button type="button" className="details-btn" style={{ padding: "2px 8px", fontSize: 11 }} onClick={handleCopyPrompt}>

                {copiedPrompt ? <Check size={12} className="text-success" /> : <Copy size={12} />}

                <span>{copiedPrompt ? "Copied" : "Copy"}</span>

              </button>

            </div>

            <div className="details-text-box">{plannedPromptText}</div>

          </div>

        )}

        <div>

          <div className="details-section-title">How it was made</div>

          <div className="details-meta-grid">

            <div className="details-meta-item"><span>Prompt mode</span><strong>{{original:"Original prompt",smart_enhance:"Smart enhance",creative_direction:"Creative direction",creative:"Creative direction",creative_director:"Creative direction"}[image.promptMode] || "Not recorded"}</strong></div>

            <div className="details-meta-item"><span>Quality preset</span><strong>{{fast:"Fast",balanced:"Balanced",quality:"Quality"}[image.qualityPreset] || "Not recorded"}</strong></div>

            {Number.isFinite(image.generationDurationSeconds) && <div className="details-meta-item"><span>Generation duration</span><strong>{formatDuration(image.generationDurationSeconds)}</strong></div>}

            <div className="details-meta-item">

              <span>Resolution</span>

              <strong>{honestDims || "Standard"}</strong>

            </div>

            <div className="details-meta-item">

              <span>Model engine</span>

              <strong>{image.model || "Unavailable"}</strong>

            </div>

            {isUpscaled && (

              <div className="details-meta-item">

                <span>Upscaler</span>

                <strong>{image.generationSettings?.upscalingMethod || "Unavailable"}</strong>

              </div>

            )}

            {image.seed != null && image.seed !== "" && image.seed !== -1 && (

              <div className="details-meta-item">

                <span>Seed</span>

                <strong>{image.seed}</strong>

              </div>

            )}

            {image.steps && (

              <div className="details-meta-item">

                <span>Steps</span>

                <strong>{image.steps}</strong>

              </div>

            )}

            {fileSizeStr && (

              <div className="details-meta-item">

                <span>File size</span>

                <strong>{fileSizeStr}</strong>

              </div>

            )}

            {dateStr && (

              <div className="details-meta-item" style={{ gridColumn: "span 2" }}>

                <span>Created</span>

                <strong>{dateStr}</strong>

              </div>

            )}

          </div>

        </div>

        <LocalImageTools key={(image.id||image.path)+':'+(image.maskPath||'')} bridge={bridge} image={image} onUpdated={()=>bridge?.refreshLibrary?.(false)} onVariationStarted={()=>{onClose();onVariationStarted?.();}}/>

        <div className="details-action-buttons">

          <button type="button" className="details-btn primary" onClick={handleCopyImage}>

            {copiedImage ? <Check size={14} /> : <Copy size={14} />}

            <span>{copiedImage ? "Copied" : "Copy image"}</span>

          </button>

          <button type="button" className="details-btn" onClick={handleSave}>

            <Download size={14} />

            <span>Save as…</span>

          </button>

          <button type="button" className="details-btn" onClick={handleReveal}>

            <FolderOpen size={14} />

            <span>Show in Windows Folder</span>

          </button>

          <button type="button" className="details-btn" onClick={handleVariation}>

            <SlidersHorizontal size={14} />

            <span>Create variation</span>

          </button>

          {(image.chatId || image.chat_id) && (

            <button type="button" className="details-btn" onClick={handleOpenChat}>

              <MessageSquare size={14} />

              <span>Open in Chat Conversation</span>

            </button>

          )}

          <button type="button" className="details-btn danger" onClick={() => handleDelete(false)} disabled={deleting}>

            <Trash2 size={14} />

            <span>Move to Trash</span>

          </button>

        </div>

      </div>

    </div>

  );

}

function LibraryImageMenu({menu,onClose,onAction}) {

  const ref=useRef(null);

  useEffect(()=>{

    ref.current?.querySelector('button')?.focus();

    const dismiss=event=>{if(!ref.current?.contains(event.target))onClose();};

    window.addEventListener('pointerdown',dismiss);window.addEventListener('resize',onClose);

    return()=>{window.removeEventListener('pointerdown',dismiss);window.removeEventListener('resize',onClose);menu.trigger?.focus();};

  },[]);

  const actions=menu.image.hidden?['Open','Show details','Compare versions','Download','Rename','Restore','Delete permanently']:['Open','Edit','Rename','Download','Show details','Compare versions','Delete'];

  return <div ref={ref} role="menu" aria-label="Image actions" className="library-context-menu" style={{left:Math.max(8,Math.min(menu.x,window.innerWidth-230)),top:Math.max(8,Math.min(menu.y,window.innerHeight-330))}} onClick={e=>e.stopPropagation()} onKeyDown={event=>{

    const items=[...ref.current.querySelectorAll('button:not(:disabled)')],index=items.indexOf(document.activeElement);

    if(event.key==='Escape'||event.key==='Tab'){event.preventDefault();onClose();}

    if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){event.preventDefault();items[event.key==='Home'?0:event.key==='End'?items.length-1:(index+(event.key==='ArrowDown'?1:-1)+items.length)%items.length]?.focus();}

  }}>{actions.map(action=><button key={action} role="menuitem" disabled={menu.busy||(menu.image.fileExists===false&&['Open','Edit','Download'].includes(action))} onClick={()=>{onClose();onAction(action,menu.image);}}>{action}</button>)}</div>;

}

export function ImageLibrary({ images = [], loading = false, onRefresh, bridge, onSelectChat, onPrefillPrompt, onOpenLightbox, onVariationStarted, requestedImage, onRequestedConsumed, onNewImage, onEditPhoto }) {

  const [searchQuery, setSearchQuery] = useState(()=>libraryViewState.searchQuery);

  const [kindFilter,setKindFilter]=useState(()=>libraryViewState.kindFilter);

  const [menu,setMenu]=useState(null);

  const [comparison,setComparison]=useState(null);

  const [sortBy, setSortBy] = useState(()=>libraryViewState.sortBy);

  const [selectedImage, setSelectedImage] = useState(null);

  useEffect(()=>{if(requestedImage){setSelectedImage(requestedImage);onRequestedConsumed?.();}},[requestedImage]);

  const [localImages, setLocalImages] = useState(images);

  const [selectionMode,setSelectionMode]=useState(false);

  const [selectedIds,setSelectedIds]=useState([]);

  const [bulkJob,setBulkJob]=useState("");

  const [bulkMessage,setBulkMessage]=useState("");

  const [visibility,setVisibility]=useState(()=>libraryViewState.visibility);

  const [viewLoading,setViewLoading]=useState(false);

  const [recovery,setRecovery]=useState({operations:[],pendingCount:0});

  const [showRecovery,setShowRecovery]=useState(false);
  const gridScroll=useRef(null);
  const lastFilters=useRef([searchQuery,sortBy,kindFilter,visibility].join('\0'));
  useEffect(()=>{const next=[searchQuery,sortBy,kindFilter,visibility].join('\0');if(lastFilters.current!==next){lastFilters.current=next;libraryViewState.scrollTop=0;if(gridScroll.current)gridScroll.current.scrollTop=0;}},[searchQuery,sortBy,kindFilter,visibility]);
  useEffect(()=>{Object.assign(libraryViewState,{searchQuery,sortBy,kindFilter,visibility});},[searchQuery,sortBy,kindFilter,visibility]);
  useLayoutEffect(()=>{if(gridScroll.current)gridScroll.current.scrollTop=libraryViewState.scrollTop;},[localImages]);

  const viewRequest=useRef(0);
  // Real app 13zj: depending on `images` reloaded the whole 427 KB view again whenever the app-wide list arrived.
  const imagesRef=useRef(images);imagesRef.current=images;

  const loadCurrentView=useCallback(async()=>{

    const ticket=++viewRequest.current;

    if(!bridge?.getLibraryView){setLocalImages(imagesRef.current);return;}

    setViewLoading(true);

    try{

      const result=parse(await call(bridge,'getLibraryView',visibility),{});

      if(ticket!==viewRequest.current)return;

      if(!result.ok)throw new Error(result.error||'Library view could not load.');

      setLocalImages(result.images||[]);setRecovery(result.recovery||{operations:[],pendingCount:0});

      setSelectedIds(ids=>ids.filter(id=>(result.images||[]).some(image=>image.id===id)));

    }catch(error){if(ticket===viewRequest.current)setBulkMessage(error.message);}

    finally{if(ticket===viewRequest.current)setViewLoading(false);}

  },[bridge,visibility]);

  useEffect(() => {

    loadCurrentView();

    return()=>{viewRequest.current++;};

  }, [loadCurrentView]);
  // E5: the library refreshes itself when the window regains focus (no Refresh button), at most every 5 s.
  useEffect(() => {
    let last = 0;
    const onFocus = () => { if (Date.now() - last < 5000 || document.hidden) return; last = Date.now(); loadCurrentView(); };
    window.addEventListener('focus', onFocus);
    document.addEventListener('visibilitychange', onFocus);
    return () => { window.removeEventListener('focus', onFocus); document.removeEventListener('visibilitychange', onFocus); };
  }, [loadCurrentView]);

  const filteredImages = useMemo(() => {

    let result = [...localImages];

    const q = searchQuery.trim().toLowerCase();

    if (q) {

      result = result.filter((img) =>

        (img.userPrompt || img.user_prompt || "").toLowerCase().includes(q) ||

        (img.prompt || img.planned_prompt || "").toLowerCase().includes(q) ||

        (img.path || img.image_path || "").toLowerCase().includes(q) ||

        [img.displayName,img.model,img.finalDimensions,img.seed,img.operation,JSON.stringify(img.generationSettings||{})].join(" ").toLowerCase().includes(q)

      );

    }

    if(kindFilter!=="all") result=result.filter(img=>kindFilter==="edited"?!!img.parentId||!!img.operation&&!/generate/i.test(img.operation):!img.parentId&&(!img.operation||/generate/i.test(img.operation)));

    if(sortBy==="name") result.sort((a,b)=>(a.displayName||a.path?.split(/[\\/]/).pop()||"").localeCompare(b.displayName||b.path?.split(/[\\/]/).pop()||""));

    else if(sortBy==="size") result.sort((a,b)=>(b.fileSize||0)-(a.fileSize||0));

    else if (sortBy === "newest") {

      result.sort((a, b) => (b.created || 0) - (a.created || 0));

    } else if (sortBy === "oldest") {

      result.sort((a, b) => (a.created || 0) - (b.created || 0));

    } else if (sortBy === "resolution") {

      const getPixels = (s) => {

        const m = String(s || "").match(/(\d+)\s*[×x]\s*(\d+)/);

        return m ? Number(m[1]) * Number(m[2]) : 0;

      };

      result.sort((a, b) => getPixels(b.finalDimensions || b.dimensions) - getPixels(a.finalDimensions || a.dimensions));

    }

    return kindFilter==="all"?groupVersionFamilies(result):result;

  }, [localImages, searchQuery, sortBy,kindFilter]);
  const virtualGrid=useVirtualGrid(filteredImages.length,gridScroll);

  const handleDeleted = (id) => {

    setLocalImages((prev) => prev.filter((img) => img.id !== id));

  };

  const toggleSelection=id=>setSelectedIds(ids=>ids.includes(id)?ids.filter(i=>i!==id):ids.length<500?[...ids,id]:ids);

  const manageSelected=async(action,ids=selectedIds)=>{

    if(!ids.length||bulkJob)return;

    if(action==='hide'&&!(await confirmDialog(`Move ${ids.length} selected image${ids.length===1?'':'s'} to Library Trash? Files, conversations and version metadata remain recoverable.`,{title:'Move to Trash?',confirmLabel:'Move to Trash',danger:true})))return;

    setBulkMessage("");setBulkJob("starting");

    try {

      const {value}=await workspaceCall(bridge,'libraryManage',{ids,action},setBulkJob);

      const completed=new Set(value.completedIds||[]);

      setLocalImages(items=>items.filter(item=>!completed.has(item.id)));

      setSelectedIds(ids=>ids.filter(id=>!completed.has(id)));

      const errors=(value.results||[]).filter(result=>result.status!=='completed');

      // A purged entry whose file a conversation still shows leaves Trash; the file stays for that conversation.
      const inUse=action==='purge'?(value.results||[]).filter(result=>result.status==='completed'&&result.fileKept&&!/missing/i.test(result.fileKept)).length:0;
      const summary=action==='purge'?`${value.completed} deleted for good${inUse?` · ${inUse} file${inUse===1?'':'s'} kept because a chat still shows ${inUse===1?'it':'them'}`:''}`:`${value.completed}/${value.expected} completed`;
      setBulkMessage(`${summary}${value.cancelled?' · Cancelled before remaining items':''}${errors.length?' · '+errors[0].error:''}.`);

      await loadCurrentView();onRefresh?.();

    } catch(error){setBulkMessage(error.message);}

    finally{setBulkJob("");}

  };

  const exportImages=async(ids=selectedIds)=>{

    if(!ids.length||bulkJob)return;

    const path=await call(bridge,'pickLibraryExportFile');if(!path)return;

    setBulkJob('starting');

    try{const {value}=await workspaceCall(bridge,'libraryExport',{ids,path},setBulkJob);setBulkMessage(`${value.count} images exported with original metadata to ${value.path}`);}

    catch(error){setBulkMessage(error.message);}finally{setBulkJob('');}

  };

  const imageAction=async(action,image)=>{

    if(action==='Delete'||action==='Restore'||action==='Delete permanently'){await manageSelected(action==='Delete'?'hide':action==='Restore'?'restore':'purge',[image.id]);return;}

    if(action==='Open'){bridge?.openFile?.(image.path);return;}

    if(action==='Download'){bridge?.saveImage?.(image.path);return;}

    if(action==='Rename'){

      const name=await promptDialog('The original filename and references are preserved.',image.displayName||image.path.split(/[\\/]/).pop(),{title:'Rename image'});

      if(name==null)return;setBulkJob('starting');

      try{await workspaceCall(bridge,'libraryRename',{id:image.id,name},setBulkJob);setBulkMessage('Image renamed. Original file unchanged.');await loadCurrentView();onRefresh?.();}

      catch(error){setBulkMessage(error.message);}finally{setBulkJob('');}return;

    }

    if(action==='Compare versions'){

      const result=parse(await call(bridge,'getLibraryVersions',image.id),{});

      if(!result.ok){setBulkMessage(result.error||'Versions unavailable.');return;}

      const family=result.images||[],parent=family.find(i=>i.id===image.parentId),child=family.find(i=>i.parentId===image.id);

      setComparison({images:family,before:parent?.id||image.id,after:parent?image.id:child?.id||image.id});return;

    }

    setSelectedImage(image);

    if(action==='Edit')requestAnimationFrame(()=>setTimeout(()=>document.querySelector('.local-image-tools')?.scrollIntoView({block:'center',behavior:'smooth'}),60));

  };

  const openMenu=(event,image)=>{event.preventDefault();event.stopPropagation();const rect=event.currentTarget.getBoundingClientRect();setMenu({image,x:event.type==='contextmenu'?event.clientX:rect.right-210,y:event.type==='contextmenu'?event.clientY:rect.bottom,trigger:event.currentTarget,busy:!!bulkJob});};

  const reviewOperation=async(operation,decision)=>{

    const question=decision==='leave'?'Close this review with outcome UNKNOWN while leaving every file and Library reference unchanged? The original journal evidence will be retained.':decision==='keep'

      ? 'Have you reviewed the current file? Its bytes will be checked against the original fingerprint when one was recorded. Older operations have no original fingerprint: accepting that file is your decision, not proof that recycling succeeded.'

      : 'Hide this Library reference and close this review with the recycle outcome UNKNOWN? No file will be moved, deleted or restored.';

    if(bulkJob||!(await confirmDialog(question,{title:'Close this review?',confirmLabel:decision==='keep'?'Keep file':decision==='leave'?'Leave unchanged':'Hide reference'})))return;

    setBulkJob('starting');setBulkMessage('');

    try{

      const {value}=await workspaceCall(bridge,'libraryReview',{id:operation.id,decision,confirmed:true},setBulkJob);

      setBulkMessage(decision==='leave'?'Review closed with outcome unknown. Files and Library references are unchanged.':decision==='hide'?'Reference hidden. Recycle outcome remains unknown; no files changed.':`Reference restored. ${value.identity}. No filesystem operation performed.`);

      await loadCurrentView();onRefresh?.();

    }catch(error){setBulkMessage(error.message);}

    finally{setBulkJob('');}

  };

  return (

    <div className="library-view">

      <div className="library-workbench"><aside className="library-header">

        <div className="library-title-area">

          <h1 className="library-title sr-only">Images</h1>

          <span className="library-count-badge">

            {localImages.length} {visibility!=='active'?'in Trash':localImages.length === 1 ? "image" : "images"}

          </span>

        </div>

        <div className="library-controls">

          <SelectField aria-label="Library visibility" className="library-sort-select" value={visibility} disabled={!!bulkJob} onChange={event=>{setVisibility(event.target.value);setSelectedIds([]);setSelectionMode(false);setSelectedImage(null);setBulkMessage('');}}><option value="active">In library</option><option value="hidden">Trash</option></SelectField>

          {visibility==='hidden'&&localImages.length>0&&<button type="button" className="details-btn library-empty-trash" disabled={!!bulkJob} onClick={()=>manageSelected('purge',localImages.slice(0,500).map(image=>image.id))}>Empty Trash</button>}
          <WorkspaceMenu label="Image management" items={[
            {id:"image-recovery",label:`Recovery (${recovery.pendingCount||0})`,run:()=>setShowRecovery(v=>!v)},
            {id:"image-select",label:selectionMode?"Done selecting":"Select images",disabled:!!bulkJob,run:()=>{setSelectionMode(v=>!v);setSelectedIds([]);setBulkMessage("")}}
          ]}/>

          <div className="library-search-wrap">

            <Search size={14} />

            <input

              type="text"

              className="library-search-input"

              placeholder="Search images…" aria-label="Search prompts, file names and details" title="Searches prompts, file names and details"

              value={searchQuery}

              onChange={(e) => setSearchQuery(e.target.value)}

            />

          </div>

          <SelectField value={sortBy} onChange={(e) => setSortBy(e.target.value)} className="library-sort-select">

            <option value="newest">Newest first</option>

            <option value="oldest">Oldest first</option>

            <option value="resolution">Highest resolution</option><option value="name">Name</option><option value="size">Largest file</option>

          </SelectField>

          <SelectField aria-label="Image type" className="library-sort-select" value={kindFilter} onChange={e=>setKindFilter(e.target.value)}><option value="all">All types</option><option value="generated">Generated</option><option value="edited">Edited</option></SelectField>

          {(loading||viewLoading)&&<LoaderCircle size={14} className="spin library-autorefresh" aria-label="Updating the library"/>}
          <MenuButton primary className="library-new" label="New" icon={<Plus size={15} aria-hidden="true"/>} items={[
            {id:"new-image",label:"Create an image",Icon:ImagePlus,run:()=>onNewImage?.()},
            {id:"edit-photo",label:"Edit a photo",Icon:Upload,run:()=>onEditPhoto?.("")}
          ]}/>

        </div>

      </aside><section className="library-results">      {selectionMode&&<div className="library-bulk-toolbar" aria-label="Selected Library images">

        <strong aria-live="polite">{selectedIds.length} selected</strong>

        <button className="details-btn" disabled={!!bulkJob||!filteredImages.length} onClick={()=>setSelectedIds(filteredImages.slice(0,500).map(image=>image.id))}>Select visible ({Math.min(500,filteredImages.length)})</button>

        <button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>setSelectedIds([])}>Clear selection</button>

        {visibility==='hidden'?<button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>manageSelected('restore')}>Restore selected</button>:<button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>manageSelected('hide')}>Move to Trash</button>}

        {visibility==='hidden'&&<button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>manageSelected('purge')}>Permanently delete…</button>}

        <button className="details-btn" disabled={!!bulkJob||!selectedIds.length} onClick={()=>exportImages()}>Export selected ZIP…</button>

        {bulkJob&&<button className="details-btn" onClick={()=>bridge?.cancelWorkspace?.(bulkJob)}>Cancel remaining</button>}

        <small>Shared chat files and unselected versions are protected. Removing references keeps files on disk.</small>

      </div>}

      {bulkMessage&&<p className="library-bulk-message" role="status">{bulkMessage}</p>}

      {visibility==='hidden'&&<p className="library-bulk-message">Images in Trash can be restored. Empty Trash or Permanently delete removes them for good; a file that a chat still shows stays for that chat.</p>}

      {showRecovery&&<section className="library-recovery" aria-label="Library recovery operations">

        <h2>Interrupted operations</h2><p>File absence alone does not prove recycling succeeded. Recovery choices below change Library metadata only. Journal evidence is retained.</p>

        <button className="details-btn" onClick={async()=>{const result=parse(await call(bridge,'openRecycleBin'),{});if(!result.ok)setBulkMessage(result.error||'Open Windows Recycle Bin manually.');}}>Open Windows Recycle Bin</button>

        {!recovery.operations?.length&&<p>No interrupted operations are recorded.</p>}

        {recovery.truncated&&<p>Showing the first 100 operations. Resolve pending reviews and refresh to see more.</p>}

        {(recovery.operations||[]).map(operation=>{

          const pending=operation.state==='needs_review';

          return <article className="library-recovery-item" key={operation.id}>

            <strong>{operation.title}</strong><p>{operation.state} · {operation.action} · Outcome: {operation.outcome}</p>

            <p className="library-recovery-path">{operation.path}</p><p>{operation.fileExists?'A file is present; presence does not establish original identity.':'Original path is missing; recycle success is not inferred.'}</p>

            {operation.error&&<p>{operation.error}</p>}{operation.identityError&&<p role="alert">{operation.identityError}</p>}

            {pending&&<><p>{operation.hasOriginalIdentity?'Original-byte fingerprint available for verification.':'Older operation: original identity was not recorded; manually verify any restored file.'}</p>

              <button className="details-btn" disabled={!!bulkJob||!operation.fileExists||!operation.ownerMatches||!!operation.identityError} onClick={()=>reviewOperation(operation,'keep')}>Keep reviewed file & show reference</button>

              <button className="details-btn" disabled={!!bulkJob||!operation.ownerMatches} onClick={()=>reviewOperation(operation,'hide')}>Hide reference · leave outcome unknown</button>

              <button className="details-btn" disabled={!!bulkJob} onClick={()=>reviewOperation(operation,'leave')}>Close review · keep references unchanged</button>

              {operation.fileExists&&<button className="details-btn" onClick={()=>bridge?.revealFile?.(operation.path)}>Inspect current file</button>}

              {!operation.ownerMatches&&<p role="alert">Library ownership changed. Preserve this journal record for investigation; no recovery action will be applied to a different image.</p>}

            </>}

          </article>;

        })}

      </section>}

      <div className="library-range-summary sr-only" role="status">{filteredImages.length.toLocaleString()} images shown</div>
      <div className="library-grid-scroll" ref={gridScroll} onScroll={event=>{libraryViewState.scrollTop=event.currentTarget.scrollTop;}} tabIndex={0} aria-label="Image gallery" onKeyDown={event=>{if(event.target!==event.currentTarget)return;if(event.key==='Home'){event.preventDefault();event.currentTarget.scrollTop=0;}if(event.key==='End'){event.preventDefault();event.currentTarget.scrollTop=event.currentTarget.scrollHeight;}}}>

        {filteredImages.length === 0 && (loading || viewLoading) && !searchQuery ? (
          <div className="library-skeleton" aria-busy="true" aria-label="Loading images">{Array.from({length:12},(_,i)=><span key={i} className="skeleton-tile"/>)}</div>
        ) : filteredImages.length === 0 ? (
          <div className="library-empty">

            <FileImage size={42} style={{ opacity: 0.4 }} />

            <p>{searchQuery ? "No images match your search query." : visibility==='hidden'?'Trash is empty.':'Images you create appear here.'}</p>{!searchQuery && visibility!=='hidden' && onPrefillPrompt && <button type="button" className="empty-cta" onClick={()=>onPrefillPrompt("")}>Create an image</button>}

          </div>

        ) : (

          <div className="library-grid virtual-grid" style={{height:virtualGrid.height}} role="list" aria-label="Library images">

            {filteredImages.slice(virtualGrid.start,virtualGrid.end).map((img,visibleIndex) => {
 const gridIndex=virtualGrid.start+visibleIndex;

              const imagePath = img.path || img.image_path || "";

              const thumbSrc = fileUrl(img.thumbnailUnavailable?'':(img.thumbnail || img.thumbnail_path || imagePath));

              const promptDisplay = img.displayName || img.userPrompt || img.user_prompt || img.prompt || img.planned_prompt || imagePath.split(/[\\/]/).pop();

              const dims = img.finalDimensions || img.dimensions || "";

              const nativeDims = img.nativeDimensions || img.native_dimensions || "";

              const isUpscaled = img.upscaled || (nativeDims && dims && nativeDims !== dims);

              return (

                <div

                  key={img.id || imagePath}

                  style={{left:`calc(${gridIndex%virtualGrid.columns} * (100% + 16px) / ${virtualGrid.columns})`,top:Math.floor(gridIndex/virtualGrid.columns)*virtualGrid.rowHeight,width:`calc((100% - ${(virtualGrid.columns-1)*16}px) / ${virtualGrid.columns})`}} className="library-card" data-alias-count={img.aliasCount||1} data-version-count={img.versionCount||1} role="listitem" aria-setsize={filteredImages.length} aria-posinset={gridIndex+1} tabIndex={0} aria-label={promptDisplay} onContextMenu={event=>openMenu(event,img)} onKeyDown={event=>{if(event.target!==event.currentTarget)return;if(event.key==='Enter'||event.key===' '){event.preventDefault();selectionMode?toggleSelection(img.id):setSelectedImage(img);}if(event.key==='ContextMenu'||event.key==='F10'&&event.shiftKey)openMenu(event,img);}}

                  onClick={() => selectionMode&&!bulkJob?toggleSelection(img.id):!selectionMode&&setSelectedImage(img)}

                >

                  {img.versionCount>1&&<span className="library-version-count">{img.versionCount} versions</span>}
                  <div className="library-thumb-wrap">

                    <button type="button" className="library-menu-trigger" title="Image actions" aria-label={`Actions for ${promptDisplay}`} aria-haspopup="menu" disabled={!!bulkJob} onClick={event=>openMenu(event,img)}><MoreHorizontal size={18}/></button>

                    {selectionMode&&<label className="library-selection" onClick={event=>event.stopPropagation()}><input type="checkbox" aria-label={`Select ${promptDisplay}`} checked={selectedIds.includes(img.id)} disabled={!!bulkJob} onChange={()=>toggleSelection(img.id)}/></label>}

                    {!thumbSrc?<FileImage size={42} aria-label={img.fileExists===false?"Original file missing":"Thumbnail unavailable; open full resolution"}/>:<img

                      src={thumbSrc}

                      alt={promptDisplay}

                      loading="lazy"
                      decoding="async"

                      className="library-thumb"

                    />}

                    <div className="library-thumb-overlay">

                      <button

                        type="button"

                        className="library-overlay-action"

                        title="View details & metadata"

                        onClick={(e) => {

                          e.stopPropagation();

                          setSelectedImage(img);

                        }}

                      >

                        <Eye size={16} />

                      </button>

                      <button

                        type="button"

                        className="library-overlay-action"

                        title="Inspect full resolution"

                        onClick={(e) => {

                          e.stopPropagation();

                          onOpenLightbox?.(imagePath, dims);

                        }}

                      >

                        <Maximize2 size={16} />

                      </button>

                    </div>

                  </div>

                  <div className="library-card-info">

                    <p className="library-card-prompt" title={promptDisplay}>
                      {libraryTitle(img)}
                    </p>
                    <div className="library-card-meta">
                      {img.hidden&&<span>{img.fileExists===false?'File missing':'In trash'}</span>}
                      <span>{libraryMetaLine({...img, upscaled: isUpscaled})}</span>
                    </div>

                  </div>

                </div>

              );

            })}

          </div>

        )}

      </div>

      </section></div>
      {menu&&<LibraryImageMenu menu={menu} onClose={()=>setMenu(null)} onAction={imageAction}/>}

      {comparison&&<Dialog.Root open onOpenChange={onDismiss(()=>setComparison(null))}><Dialog.Portal><Dialog.Backdrop className="library-compare-backdrop"/><Dialog.Popup className="library-compare-dialog"><Dialog.Title>Compare image versions</Dialog.Title><Dialog.Description>Original and edited files are shown independently. Missing files remain identified.</Dialog.Description><div className="image-compare">{['before','after'].map(side=>{const image=comparison.images.find(i=>i.id===comparison[side]);return <figure key={side}><label>{side==='before'?'Before':'After'}<SelectField aria-label={`${side} version`} value={comparison[side]} onChange={e=>setComparison(old=>({...old,[side]:e.target.value}))}>{comparison.images.map(i=><option key={i.id} value={i.id}>{i.displayName||i.path.split(/[\\/]/).pop()} {i.hidden?'(Trash)':''}</option>)}</SelectField></label>{image?.fileExists===false?<p>Original file missing</p>:<img src={fileUrl(image?.path)} alt={`${side} version`}/>}<figcaption>{image?.operation||'Original'} · {image?.finalDimensions}</figcaption></figure>;})}</div><Dialog.Close className="details-btn">Close comparison</Dialog.Close></Dialog.Popup></Dialog.Portal></Dialog.Root>}

      {selectedImage && (

        <ImageDetailsViewer

          image={selectedImage}

          onClose={() => setSelectedImage(null)}

          bridge={bridge}

          onSelectChat={onSelectChat}

          onPrefillPrompt={onPrefillPrompt}

          onOpenLightbox={onOpenLightbox}

          onDeleted={handleDeleted}

          onVariationStarted={onVariationStarted}

        />

      )}

    </div>

  );

}
