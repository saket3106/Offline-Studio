// The message box: text, attachments, tools, dictation and the context meter.
import React, { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { contextMeterTitle, compactTokens, contextEstimate, attachmentOnlyPrompt, isLongPaste, canQueueMessage } from "./uiLogic.js";
import { usePresence } from "./presence.js";
import { AudioLines, ArrowUp, Mic, Plus, ShieldCheck, Square, X, Volume2 } from "lucide-react";
import { quoteForComposer } from "./askSelection.jsx";
import { ImageTemplateStrip, PhotoStyleStrip, StyleChip, imageBriefOptions } from "./images.jsx";
import { showToast } from "./product.jsx";
import { DictationWave, VoiceBar, VoiceOrb, useVoiceSessionCues } from "./VoiceSession.jsx";
import { ToolChip, COMPOSER_TOOLS, applyComposerTool, PlusMenuList, PLUS_ICONS, EffortMenu } from "./shell.jsx";
import { FilePill, IconButton, call, parse, unwrapOuterPromptEnvelope, useDismissiblePanel } from "./appCore.jsx";

// Live context use beside the send button: conversation plus the message being typed, against the model's window.
function ContextMeter({ estimate }) {
  if (!estimate || estimate.used <= 0) return null;
  const percent = Math.round(estimate.share * 100);
  return <span className={`composer-context is-${estimate.level}`} title={contextMeterTitle(estimate)} aria-label={`Context about ${percent} percent used`} role="img">
    <span className="context-ring" style={{ "--share": estimate.share }} aria-hidden="true" />
    <span className="composer-context-text" aria-hidden="true">{compactTokens(estimate.used)} / {compactTokens(estimate.context)}</span>
  </span>;
}

function convertHtmlToMarkdown(html, fallbackText = "") {

  if (!html || typeof html !== "string") return fallbackText;

  try {

    const parser = new DOMParser();

    const doc = parser.parseFromString(html, "text/html");

    if (!doc?.body) return fallbackText;

    const renderNode = (node, listContext = null) => {

      if (!node) return "";

      if (node.nodeType === Node.TEXT_NODE) return node.nodeValue || "";

      if (node.nodeType !== Node.ELEMENT_NODE) return "";

      const tag = node.tagName.toLowerCase();

      // Handle Code Blocks (<pre>)

      if (tag === "pre") {

        const codeElem = node.querySelector("code");

        const rawCodeText = (codeElem || node).textContent || "";

        const normalized = rawCodeText.replace(/\r\n/g, "\n").replace(/\r/g, "\n").replace(/\n+$/, "");

        const langMatch = (codeElem?.className || "").match(/language-([a-zA-Z0-9_-]+)/);

        const lang = (langMatch ? langMatch[1] : "").toLowerCase();

        // If this <pre> is actually an outer container holding markdown or multi-task text

        const hasInnerFences = /(`{3,}|~{3,})/.test(normalized);

        const hasNumberedTasks = /(?:^|\n)\s*(?:Task|Question|Part)?\s*\d+[.)]/i.test(normalized);

        const isDocLang = !lang || ["markdown", "md", "text", "txt"].includes(lang);

        if ((hasInnerFences || hasNumberedTasks) && isDocLang) {

          return `\n${normalized}\n\n`;

        }

        return `\n\`\`\`${lang}\n${normalized}\n\`\`\`\n\n`;

      }

      // Handle Inline Code (<code> outside <pre>)

      if (tag === "code") {

        const text = node.textContent || "";

        return `\`${text}\``;

      }

      // Handle Lists (<ol>, <ul>)

      if (tag === "ol" || tag === "ul") {

        const isOrdered = tag === "ol";

        const startAttr = parseInt(node.getAttribute("start"), 10);

        let counter = !isNaN(startAttr) ? startAttr : 1;

        const depth = listContext ? listContext.depth + 1 : 0;

        const indent = "   ".repeat(depth);

        let listText = "";

        const children = Array.from(node.childNodes);

        for (const child of children) {

          if (child.nodeType === Node.ELEMENT_NODE && child.tagName.toLowerCase() === "li") {

            const childContent = renderNode(child, { isOrdered, counter, depth, indent });

            listText += childContent;

            counter += 1;

          } else {

            listText += renderNode(child, listContext);

          }

        }

        return listText ? `\n${listText.trimEnd()}\n\n` : "";

      }

      // Handle List Items (<li>)

      if (tag === "li") {

        const depth = listContext ? listContext.depth : 0;

        const indent = "   ".repeat(depth);

        let prefix = "- ";

        if (listContext?.isOrdered) {

          prefix = `${listContext.counter}. `;

        }

        let itemContent = "";

        for (const child of Array.from(node.childNodes)) {

          itemContent += renderNode(child, listContext);

        }

        itemContent = itemContent.trim();

        if (/^\d+[\.\)]\s+/.test(itemContent) || /^[A-Za-z][\.\)]\s+/.test(itemContent)) {

          prefix = "";

        }

        return `${indent}${prefix}${itemContent}\n`;

      }

      // Handle Headings (<h1> - <h6>)

      if (/^h[1-6]$/.test(tag)) {

        const level = parseInt(tag[1], 10);

        const prefix = "#".repeat(level) + " ";

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return `\n${prefix}${content.trim()}\n\n`;

      }

      // Handle Paragraphs (<p>) and <div>

      if (tag === "p" || tag === "div") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return content.trim() ? `${content.trim()}\n\n` : "\n";

      }

      if (tag === "br") return "\n";

      if (tag === "blockquote") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return content.trim().split("\n").map((line) => `> ${line}`).join("\n") + "\n\n";

      }

      if (tag === "strong" || tag === "b") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return `**${content.trim()}**`;

      }

      if (tag === "em" || tag === "i") {

        let content = "";

        for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

        return `*${content.trim()}*`;

      }

      let content = "";

      for (const child of Array.from(node.childNodes)) content += renderNode(child, listContext);

      return content;

    };

    let result = renderNode(doc.body).trim();

    result = result.replace(/\n{3,}/g, "\n\n");

    return result || fallbackText;

  } catch (e) {

    return fallbackText;

  }

}

const LETTERS = ["fontFamily", "fontSize", "fontWeight", "fontFeatureSettings", "fontVariationSettings", "fontKerning", "lineHeight", "letterSpacing", "wordSpacing", "textRendering", "textAlign", "padding"];
function composerKeyAction(event) {

  if (event.isComposing || event.nativeEvent?.isComposing || event.keyCode === 229) return "native";

  if (event.key === "Enter" && !event.shiftKey) return "send";

  if (event.key === "]" && (event.ctrlKey || event.metaKey) && !event.altKey) return "indent";

  return "native";

}

// Width of the composer text in its own font (null where canvas is unavailable, as in tests).
let composerCanvas=null;
function composerTextWidth(text,style){
  try{
    composerCanvas=composerCanvas||document.createElement('canvas');
    const ctx=composerCanvas.getContext('2d');if(!ctx)return null;
    ctx.font=style.font||`${style.fontWeight} ${style.fontSize} ${style.fontFamily}`;
    return ctx.measureText(String(text||'')).width;
  }catch{return null;}
}

export function Composer({ autoRead = false, onAutoReadChange, bridge, chatId, busy, busyElsewhere = false, onSend, attachment, setAttachment, voiceState, voicePartial, voicePart = 0, voiceEvent, voiceError, clearVoiceError, onVoiceInserted, onVoiceToggle, dragActive = false, className = "", initialText = "", onPrefillConsumed, agentMode = false, agentInfo, onAgentModeChange, voiceMode = false, liveVoiceState = "idle", onLiveVoiceToggle, liveSession = {state:"idle"}, onLiveControl, studioTask = null, onTaskControl, toolbarExtras = null, onEditLast = null, reasoningModel = true, autoSendPrefill = false, showImageStrip = false, imageLevel = "standard", liveScreenOn = false, onLiveScreenToggle = null, contextHistory = 0, contextWindow = 0 }) {
  // Attachments still being read or saved (pasted pictures, long pasted text): shown with progress, never sent.
  const [uploads, setUploads] = useState([]);
  const cancelledUploads = useRef(new Set());
  // Live Voice start tone once the microphone listens; end tone and a short shrink-away when it ends.
  const voiceClosing = useVoiceSessionCues(voiceMode, liveSession?.state);
  const startUpload = (entry) => { const id = "up-" + Math.random().toString(36).slice(2); setUploads(items => [...items, { ...entry, id, path: id, pending: true }]); return id; };
  const updateUpload = (id, patch) => setUploads(items => items.map(item => item.id === id ? { ...item, ...patch } : item));
  const finishUpload = (id, file) => {
    setUploads(items => { const gone = items.find(item => item.id === id); if (gone?.preview) URL.revokeObjectURL(gone.preview); return items.filter(item => item.id !== id); });
    if (cancelledUploads.current.has(id)) { cancelledUploads.current.delete(id); return; }
    if (file?.path) setAttachment(files => files.some(old => old.path === file.path) ? files : [...files, file]);
  };

  const submitting = useRef(false);

  const [text, setText] = useState("");
  const textNow = useRef(text); textNow.current = text;

  const [attachMenuOpen, setAttachMenuOpen] = useState(false);
  const attachPresence = usePresence(attachMenuOpen);

  const attachMenuRef = useRef(null);

  useDismissiblePanel(attachMenuOpen, setAttachMenuOpen, attachMenuRef);

  const draft=useRef({text:"",attachments:attachment});draft.current={text,attachments:attachment};

  const [draftReady,setDraftReady]=useState(false);const draftDirty=useRef(false);

  useEffect(()=>{

    if(!bridge)return;

    let live=true;

    call(bridge,'getPromptDraft',chatId||'').then(raw=>{if(!live)return;const value=parse(raw,{});if(!draftDirty.current&&!initialText){setText(value.text||'');if(!draft.current.attachments?.length)setAttachment(value.attachments||[]);}setDraftReady(true);});

    return()=>{live=false;if(draftDirty.current)bridge?.savePromptDraft?.(chatId||'',JSON.stringify(draft.current));};

  },[bridge,chatId]);

  useEffect(()=>{

    if(!bridge)return;

    const flush=async()=>{try{const value=parse(await call(bridge,'savePromptDraft',chatId||'',JSON.stringify(draft.current)),{});bridge.draftFlushFinished?.(!!value.ok);}catch{bridge.draftFlushFinished?.(false);}};

    window.offlineFlushDraft=flush;

    return()=>{if(window.offlineFlushDraft===flush)delete window.offlineFlushDraft;};

  },[bridge,chatId]);

  useEffect(()=>{if(!draftReady)return;draftDirty.current=true;const timer=setTimeout(()=>bridge?.savePromptDraft?.(chatId||'',JSON.stringify(draft.current)),250);return()=>clearTimeout(timer);},[text,attachment,draftReady,bridge,chatId]);

  // Live Voice dispatches through the backend. Its state changes must never
  // erase a separately typed draft or turn its transcript into a second prompt.

  const [transcriptOptions, setTranscriptOptions] = useState([]);

  const input = useRef(null);
  const [expanded,setExpanded]=useState(false);
  const measureInput=useCallback(()=>{
    const field=input.current;if(!field)return;
    const style=getComputedStyle(field),line=parseFloat(style.lineHeight)||24;
    const padding=parseFloat(style.paddingTop)+parseFloat(style.paddingBottom);
    const cap=Math.max(line*2,Math.min(line*7,innerHeight*.28));
    // One line (tools, text, send) until the text needs more room: a line break, or text wider than the
    // single-line field. Measured against the single-line width in both layouts, so it never flips back and forth.
    const shell=field.parentElement,stacked=shell?.classList.contains('is-expanded');
    const side=stacked?(shell.querySelector('.composer-tools')?.offsetWidth||0)+(shell.querySelector('.composer-actions')?.offsetWidth||0)+8:0;
    const room=field.clientWidth-parseFloat(style.paddingLeft)-parseFloat(style.paddingRight)-side;
    const width=composerTextWidth(field.value,style);
    // POLISH 2 motion: measure with transitions off, then animate from the old height to the new one (120 ms).
    const previous=field.style.height;field.style.transition='none';
    field.style.height='0px';
    const multiline=field.value.includes("\n")||(width===null?field.scrollHeight>line*1.7+padding:width>room-2);
    const height=field.value?Math.min(field.scrollHeight,cap):Math.max(parseFloat(style.minHeight)||40,line+padding);
    if(previous&&previous!==height+'px'){field.style.height=previous;void field.offsetHeight;}
    field.style.transition='';
    field.style.height=height+'px';field.style.overflowY=field.scrollHeight>cap?'auto':'hidden';
    setExpanded(multiline);
  },[]);
  useLayoutEffect(()=>{
    const field=input.current;if(!field)return;
    let width=0;const observer=new ResizeObserver(entries=>{const next=entries[0].contentRect.width;if(next!==width){width=next;measureInput();}});
    observer.observe(field.parentElement);window.addEventListener('resize',measureInput);
    return()=>{observer.disconnect();window.removeEventListener('resize',measureInput);};
  },[measureInput]);

  useLayoutEffect(()=>measureInput(),[text,expanded,measureInput]);

  useEffect(() => {

    if (!attachMenuOpen) return;

    const frame = requestAnimationFrame(() => attachMenuRef.current?.querySelector('.plus-menu-search input, [role="menuitem"]')?.focus());

    return () => cancelAnimationFrame(frame);

  }, [attachMenuOpen]);

  useLayoutEffect(() => {

    if (!attachMenuOpen) return;

    const placeMenu = () => {

      const panel = attachMenuRef.current?.querySelector('#composer-attachment-menu');

      const trigger = attachMenuRef.current?.querySelector('[aria-haspopup]');

      if (!panel || !trigger) return;

      // Measure from the composer box, not the + button, so the menu never touches the composer edge.
      const t = trigger.getBoundingClientRect(), box = trigger.closest(".composer-shell")?.getBoundingClientRect() || t, gap = 8;
      const r = {left: t.left, top: box.top, bottom: box.bottom};

      // Keep the whole menu inside the window and below the app header: open on the side where it fits,
      // otherwise on the roomier side with a scrolling body (full radius and padding are kept).
      const header = document.querySelector(".topbar, .app-topbar, header.topbar")?.getBoundingClientRect().bottom || 0;
      const ceiling = Math.max(gap, header + gap);
      panel.style.maxHeight = "none";
      const natural = panel.scrollHeight;
      const above = r.top - gap - ceiling, below = innerHeight - r.bottom - gap * 2;

      const topSide = above >= natural || (below < natural && above >= below);

      const room = Math.max(120, topSide ? above : below);
      panel.style.maxHeight = `${room}px`;

      panel.style.left = `${Math.max(gap, Math.min(r.left, innerWidth - panel.offsetWidth - gap))}px`;

      panel.style.top = `${topSide ? Math.max(ceiling, r.top - Math.min(natural, room) - gap) : r.bottom + gap}px`;

    };

    placeMenu();

    window.addEventListener("resize", placeMenu);

    window.addEventListener("scroll", placeMenu, true);

    return () => { window.removeEventListener("resize", placeMenu); window.removeEventListener("scroll", placeMenu, true); };

  }, [attachMenuOpen]);

  const voiceRange = useRef(null);
  const sendWhenHeard = useRef(false), sendNow = useRef(null);
  // Dictation: which part of it belongs to the page (a correction by hand starts the next part), where new words go, and the caret to keep.
  const spokenPart = useRef(0), insertAt = useRef(null), caretNext = useRef(null), finalDone = useRef(false);

  const seenVoiceEvent = useRef(0);

  const voiceActive = ["loading", "listening", "transcribing"].includes(voiceState);
  const dictating = !voiceMode && voiceState === "listening";
  // The words not yet confirmed are grey and italic. A text field has one style, so a layer with the same letters lies over it.
  const spoken = !voiceMode && voiceActive && voiceRange.current?.partial && voiceRange.current.end <= text.length ? voiceRange.current : null;
  const ghost = useRef(null);
  useLayoutEffect(() => {
    const field = input.current, layer = ghost.current;
    if (field && caretNext.current) {
      field.setSelectionRange(...caretNext.current);
      if (caretNext.current[1] >= field.value.length) field.scrollTop = field.scrollHeight;  // the newest words stay in view
      caretNext.current = null;
    }
    if (!field || !layer) return;
    const style = getComputedStyle(field);
    // One by one: the "font" shorthand reads back empty here, and the words were then drawn smaller than the real text.
    for (const name of LETTERS) layer.style[name] = style[name];
    Object.assign(layer.style, { left: field.offsetLeft + "px", top: field.offsetTop + "px", width: field.clientWidth + "px", height: field.clientHeight + "px" });
    layer.scrollTop = field.scrollTop;
  });
  useEffect(() => { if (dictating) input.current?.focus(); }, [dictating]);

  useEffect(() => {

    if (!initialText) return;

    if (autoSendPrefill) { onPrefillConsumed?.(); onSend?.(initialText, []); return; }

    setText(initialText);

    onPrefillConsumed?.();

    requestAnimationFrame(() => { if (input.current) { input.current.style.height = "auto"; input.current.style.height = `${Math.min(input.current.scrollHeight, 200)}px`; input.current.focus(); const end = input.current.value.length; input.current.setSelectionRange?.(end, end); } });

  }, [initialText, onPrefillConsumed]);

  // Tools picked from the + menu or the home quick actions sit as a chip at the start of the message box.
  const [tool, setTool] = useState(null);
  // A template picked from the strip under the box while "Create image" is on; removing the chip clears it.
  const [imageStyle, setImageStyle] = useState(null);
  const [stripHidden, setStripHidden] = useState(false);
  useEffect(() => { if (tool !== "image") { setImageStyle(null); setStripHidden(false); } }, [tool]);
  // One attached photo: the styles are right there, in every chat (owner 2026-12-17: he had to copy prompts by hand).
  const photo = attachment.length === 1 && /\.(png|jpe?g|webp|bmp)$/i.test(attachment[0]?.path || "") ? attachment[0].path : "";
  const [stylesHiddenFor, setStylesHiddenFor] = useState("");
  const styledPhoto = useRef("");
  useEffect(() => { if (styledPhoto.current && styledPhoto.current !== photo) { styledPhoto.current = ""; setTool(t => (t === "image" ? null : t)); } }, [photo]);
  const pickPhotoStyle = (style) => {
    const same = tool === "image" && imageStyle?.id === style.id;
    styledPhoto.current = same ? "" : photo;
    setImageStyle(same ? null : style); setTool(same ? null : "image");
    input.current?.focus();
  };
  // Thinking effort is saved per chat (Ctrl+Shift+M); a chat without its own level uses the Settings default.
  const [effort, setEffort] = useState({ level: "auto", own: "", default: "auto" });
  useEffect(() => {
    let alive = true;
    if (!bridge?.getChatEffort) return undefined;
    call(bridge, "getChatEffort", chatId || "").then(raw => { const r = parse(raw, {}); if (alive && r?.ok) setEffort({ level: r.level, own: r.own || "", default: r.default || "auto" }); }).catch(() => {});
    return () => { alive = false; };
  }, [bridge, chatId]);
  const chooseEffort = async (level) => {
    const previous = effort;
    setEffort(e => ({ ...e, level: level === "auto" ? e.default : level, own: level === "auto" ? "" : level }));
    const result = parse(await call(bridge, "setChatEffort", chatId || "", level), {});
    if (!result?.ok) { setEffort(previous); showToast?.(result?.error || "The effort level could not be saved."); }
  };
  useEffect(() => {
    const onTool = (event) => {
      const { tool: next = null, text: prefill = "" } = event.detail || {};
      if (next === "file") { chooseFile("all"); return; }
      if (next && !COMPOSER_TOOLS[next]) return;
      setTool(next);
      if (next === "image") setStripHidden(false);
      if (prefill) setText(value => value || prefill);
      requestAnimationFrame(() => { const field = input.current; if (field) { field.focus(); const end = field.value.length; field.setSelectionRange?.(end, end); } });
    };
    const onEffortKey = () => document.querySelector(".effort-chip")?.click();
    window.addEventListener("studio:composer-tool", onTool);
    const onQuote = (event) => {
      const words = event.detail?.text;
      if (!words) return;
      setText((value) => quoteForComposer(words, value));
      requestAnimationFrame(() => { const field = input.current; if (field) { field.focus(); const end = field.value.length; field.setSelectionRange?.(end, end); } });
    };
    window.addEventListener("studio:composer-quote", onQuote);
    window.addEventListener("studio:effort-menu", onEffortKey);
    return () => { window.removeEventListener("studio:composer-tool", onTool); window.removeEventListener("studio:composer-quote", onQuote); window.removeEventListener("studio:effort-menu", onEffortKey); };
  }, []);

  // Writes the spoken words where the person is dictating. The caret follows them only if it was there; elsewhere it stays.
  const putSpoken = (words, partial) => {
    const el = input.current, range = voiceRange.current, value = textNow.current;
    const at = range ? range.start : Math.min(value.length, insertAt.current ?? el?.selectionEnd ?? value.length), end = range ? range.end : at;
    const before = value.slice(0, at), after = value.slice(end);
    const gap = !range && before && !/\s$/.test(before) ? " " : "", tail = !range && after && !/^[\s.,!?;:)]/.test(after) ? " " : "";
    const start = at + gap.length, stop = start + words.length, next = before + gap + words + tail + after;
    if (el && document.activeElement === el) {
      const from = el.selectionStart, to = el.selectionEnd;
      const moved = (p) => p >= end ? p + next.length - value.length : Math.min(p, stop);
      caretNext.current = to === end && from === to ? [stop, stop] : [moved(from), moved(to)];
    }
    voiceRange.current = { start, end: stop, partial };
    insertAt.current = null; textNow.current = next;
    setText(next);
  };

  useEffect(() => {

    if (voiceMode || typeof voicePartial !== "string" || !voicePartial || voicePart !== spokenPart.current) return;
    putSpoken(voicePartial, true);

  }, [voicePartial, voicePart, voiceMode]);

  // Cancelled while speaking: the words that were only shown so far go again. (After an error they stay: better than nothing.)
  useEffect(() => {
    const range = voiceRange.current;
    if (voiceState === "loading") { spokenPart.current = 0; insertAt.current = null; finalDone.current = false; }
    if (voiceState === "completed" && sendWhenHeard.current) window.setTimeout(() => { if (sendWhenHeard.current) { sendWhenHeard.current = false; sendNow.current?.(); } }, 150);
    if (voiceMode || voiceState !== "idle" || !range?.partial) return;
    voiceRange.current = null; sendWhenHeard.current = false;
    setText(value => value.slice(0, range.start).trimEnd() + value.slice(range.end));
  }, [voiceState, voiceMode]);
  useEffect(() => { if (voiceState === "error") { sendWhenHeard.current = false; voiceRange.current = null; } }, [voiceState]);

  useEffect(() => {

    if (!voiceEvent || voiceEvent.id === seenVoiceEvent.current) return;

    seenVoiceEvent.current = voiceEvent.id;

    if (voiceMode || voiceEvent.liveSessionId) { onVoiceInserted?.(voiceEvent.id); return; }

    if (!finalDone.current && voiceEvent.text) putSpoken(voiceEvent.text, false);
    finalDone.current = false;

    setTranscriptOptions((voiceEvent.alternatives || []).filter((option) => option && option !== voiceEvent.text).slice(0, 4));

    requestAnimationFrame(() => { if (input.current) { input.current.focus(); } });

    const timing=voiceEvent;

    requestAnimationFrame(()=>requestAnimationFrame(()=>bridge?.recordVoiceTiming?.(JSON.stringify({turnId:timing.turnId,stages:{BACKEND_TO_FRONTEND_MS:timing.receivedEpochMs-timing.emittedEpochMs,TEXT_VISIBLE_MS:Date.now()-timing.emittedEpochMs,TOTAL_POST_SPEECH_LATENCY_MS:Date.now()-timing.releasedEpochMs}}))));

    onVoiceInserted?.(voiceEvent.id);
    if (sendWhenHeard.current) { sendWhenHeard.current = false; window.setTimeout(() => sendNow.current?.(), 0); }

  }, [voiceEvent, onVoiceInserted, voiceMode]);

  const chooseTranscript = (option) => {

    const range = voiceRange.current;

    if (!range) return;

    setText((value) => {

      const next = value.slice(0, range.start) + option + value.slice(range.end);

      voiceRange.current = { start: range.start, end: range.start + option.length };

      return next;

    });

    setTranscriptOptions([]);

    requestAnimationFrame(() => { if (input.current) { input.current.style.height = "auto"; input.current.style.height = `${Math.min(input.current.scrollHeight, 200)}px`; } });

  };

  // Enter while an answer is being written queues the message (text only); it is sent when the answer finishes.
  const [queued, setQueued] = useState(null);
  const queuedRef = useRef(null); queuedRef.current = queued;
  useEffect(() => () => {
    if (!queuedRef.current) return;
    // Leaving this chat before the answer ended: keep the waiting message as this chat's draft instead of losing it.
    const rest = String(draft.current.text || "").trim();
    draft.current = { ...draft.current, text: queuedRef.current.value + (rest ? "\n\n" + rest : "") }; draftDirty.current = false;
    bridge?.savePromptDraft?.(chatId || '', JSON.stringify(draft.current));
    showToast("Your waiting message was kept as a draft in that chat.");
  }, [chatId]);
  useEffect(() => {
    if (busy || !queued) return;
    const item = queued; setQueued(null);
    Promise.resolve(onSend(item.value, [], null)).then(ok => { if (ok === false) setText(current => current || item.value); }).catch(() => setText(current => current || item.value));
  }, [busy, queued]);
  const queueMessage = () => {
    const value = text.trim();
    if (!canQueueMessage({ busy, busyElsewhere, value, attachments: attachment.length, uploads: uploads.length, tool, queued })) return;
    setQueued({ value });
    draft.current = { text: "", attachments: [] }; draftDirty.current = false;
    bridge?.savePromptDraft?.(chatId || '', JSON.stringify(draft.current));
    setText("");
  };

  const send = async () => {

    if (busyElsewhere) return;
    if (busy) { bridge?.stop?.(); return; }

    if (submitting.current) return;
    // Sent while still speaking: finish the recording first, so that the last words are in the message too.
    if (!voiceMode && voiceState === "listening") { sendWhenHeard.current = true; onVoiceToggle?.(); return; }
    if (!voiceMode && voiceState === "transcribing") { sendWhenHeard.current = true; return; }
    if (uploads.length) { showToast("Wait for the attachment to finish."); return; }
    // Image requests keep the user's words; the chips and template travel as a structured brief (B2).
    const imageTurn = tool === "image" && !attachment.length;
    // A style template with one attached photo restyles that photo (FLUX edit, no vision model).
    const photoStyle = tool === "image" && !!imageStyle && attachment.length === 1 && /\.(png|jpe?g|webp|bmp)$/i.test(attachment[0]?.path || "");
    const typed = text.trim() || (imageTurn || photoStyle ? "" : attachmentOnlyPrompt(attachment));
    const value = imageTurn ? text.trim() : photoStyle ? (text.trim() || `Restyle this photo as ${imageStyle.title}`) : applyComposerTool(tool, typed);
    const studio = imageTurn ? { brief: imageBriefOptions({ style: imageStyle, level: imageLevel }) } : photoStyle ? { brief: imageBriefOptions({ style: imageStyle }), photo: true } : null;

    if (!value) return;

    submitting.current = true;

    try { if (await onSend(value, attachment, studio) === false) return; }

    finally { submitting.current = false; }

    setTool(null);

    draft.current={text:"",attachments:[]};draftDirty.current=false;

    bridge?.savePromptDraft?.(chatId||'',JSON.stringify(draft.current));

    setText("");

    setAttachment([]);

    voiceRange.current = null;

    setTranscriptOptions([]);

    if (input.current) input.current.style.height = "auto";

  };

  sendNow.current = send;

  // A correction while the words are still coming in: what stands there is the person's now, speech goes on after it.
  const typedWhileSpeaking = (next, caret) => {
    const grew = next.length - text.length, range = voiceRange.current, end = range?.end ?? insertAt.current;
    if (end == null) return;
    if (range && caret - grew <= range.start && caret <= range.start + Math.max(grew, 0)) { voiceRange.current = { ...range, start: range.start + grew, end: range.end + grew }; return; }
    insertAt.current = caret - grew >= end ? caret : Math.max(caret, end + grew);
    if (!voiceRange.current) return;
    voiceRange.current = null;
    if (voiceState === "transcribing") { finalDone.current = true; return; }  // the recording ended: what stands here now is final
    spokenPart.current += 1;
    bridge?.keepDictatedWords?.(spokenPart.current);
  };

  const chooseFile = async (kind = "all") => {

    setAttachMenuOpen(false);

    const raw = await call(bridge, "pickAttachment", kind);

    const selected = typeof raw === "string" ? parse(raw, []) : raw;

    if (Array.isArray(selected)) setAttachment((files) => [...files, ...selected.filter((file) => file?.path && !files.some((old) => old.path === file.path))]);

    else if (selected?.path) setAttachment((files) => [...files, selected]);

  };

  const resize = (event) => { event.target.style.height = "auto"; event.target.style.height = String(Math.min(event.target.scrollHeight, 200)) + "px"; };

  const pasteAlive = useRef(true);
  useEffect(() => { pasteAlive.current = true; return () => { pasteAlive.current = false; }; }, []);
  const handlePaste = (e) => {

    const clipboardData = e.clipboardData || window.clipboardData;

    if (!clipboardData) return;

    // A pasted picture (screenshot, copied image) is attached like a picked file.
    const pictures = [...(clipboardData.items || [])].filter(item => item.kind === "file" && /^image\/(png|jpeg|webp|bmp)$/.test(item.type)).map(item => item.getAsFile()).filter(Boolean);
    if (pictures.length && !clipboardData.getData("text/plain")) {
      e.preventDefault();
      for (const picture of pictures.slice(0, 4)) {
        const id = startUpload({ name: picture.name || "Pasted picture", kind: "PNG", size: picture.size, preview: URL.createObjectURL(picture), progress: 0 });
        const reader = new FileReader();
        reader.onprogress = (ev) => { if (ev.lengthComputable) updateUpload(id, { progress: .8 * ev.loaded / ev.total }); };
        reader.onerror = () => { finishUpload(id, null); showToast("The pasted picture could not be read."); };
        reader.onload = async () => {
          if (!pasteAlive.current) return;
          updateUpload(id, { progress: .9 });
          const result = parse(await call(bridge, "attachPastedImage", String(reader.result || "")), {});
          if (!pasteAlive.current) return;
          finishUpload(id, result?.ok ? result.file : null);
          if (!result?.ok) showToast(result?.error || "The pasted picture could not be attached.");
        };
        reader.readAsDataURL(picture);
      }
      return;
    }

    // A long paste (over 2,000 characters) becomes a "Pasted text" attachment, like a dropped .txt file.
    const longText = clipboardData.getData("text/plain");
    if (isLongPaste(longText) && bridge?.attachPastedText) {
      e.preventDefault();
      const id = startUpload({ name: "Pasted text", kind: "Pasted text", size: new Blob([longText]).size, lines: longText.split("\n").length });
      call(bridge, "attachPastedText", longText).then(raw => {
        const result = parse(raw, {});
        finishUpload(id, result?.ok ? result.file : null);
        if (!result?.ok) { showToast(result?.error || "The pasted text could not be attached."); }
      });
      return;
    }

    const html = clipboardData.getData("text/html");

    const plainText = clipboardData.getData("text/plain");

    let processedText = null;

    if (html && /<(?:ol|ul|li|pre|code|table|h[1-6]|p|blockquote)\b/i.test(html)) {

      try {

        processedText = convertHtmlToMarkdown(html, plainText);

      } catch (err) {

        processedText = plainText;

      }

    }

    let textToInsert = (processedText != null && processedText.trim()) ? processedText : plainText;

    if (textToInsert != null) {

      textToInsert = unwrapOuterPromptEnvelope(textToInsert);
      // Ordinary paste keeps Chromium's native undo/redo and IME editing.
      if (processedText == null && textToInsert === plainText) return;
      e.preventDefault();
      // Rich-text normalization can still participate in the native undo stack.
      if (document.execCommand('insertText', false, textToInsert)) return;

      const textarea = input.current;

      if (textarea) {

        const start = textarea.selectionStart ?? 0;

        const end = textarea.selectionEnd ?? 0;

        const currentVal = textarea.value;

        const nextVal = currentVal.substring(0, start) + textToInsert + currentVal.substring(end);

        setText(nextVal);

        requestAnimationFrame(() => {

          if (textarea) {

            const newPos = start + textToInsert.length;

            textarea.selectionStart = newPos;

            textarea.selectionEnd = newPos;

            resize({ target: textarea });

          }

        });

      } else {

        setText((prev) => prev + textToInsert);

      }

    }

  };

  if (voiceMode || voiceClosing) return <div className={`composer-wrap is-voice${voiceClosing ? " is-ending" : ""} ${className}`}>
    <VoiceOrb state={liveSession?.state} muted={!!liveSession?.muted} closing={voiceClosing}/>
    <VoiceBar session={voiceClosing ? {state:"ended"} : liveSession} transcript={voiceClosing ? "" : (voicePartial || voiceEvent?.text || "")} partial={!voiceClosing && !!voicePartial} task={studioTask} onControl={onLiveControl} onTaskControl={onTaskControl}/>
  </div>;

  return <div className={`composer-wrap ${className}`}>
    {photo && !dictating && photo !== stylesHiddenFor && (!tool || tool === "image") && <PhotoStyleStrip selected={tool === "image" ? imageStyle : null} onPick={pickPhotoStyle} onClose={() => { setStylesHiddenFor(photo); input.current?.focus(); }} />}

    <div className={`composer-shell ${expanded||dictating?"is-expanded":"is-compact"}${dictating?" is-dictating":""}${attachment.length?" has-attachments":""}`}>

      {(attachment.length > 0 || uploads.length > 0) && <div className="attachment-strip">{attachment.map((file) => <FilePill key={file.path} file={file} onRemove={() => setAttachment((files) => files.filter((old) => old.path !== file.path))} />)}{uploads.map((file) => <FilePill key={file.id} file={file} onRemove={() => { if (file.preview) URL.revokeObjectURL(file.preview); cancelledUploads.current.add(file.id); setUploads(items => items.filter(item => item.id !== file.id)); }} />)}</div>}

      {queued && <div className="queued-message" role="status"><span className="queued-message-text">Sends when this answer finishes: {queued.value}</span><button type="button" className="secondary-button" onClick={() => { setText(queued.value); setQueued(null); }}>Edit</button></div>}
      <textarea ref={input} className={spoken ? "is-dictating" : undefined} value={text} onChange={(e) => { clearVoiceError?.(); if (!voiceActive) voiceRange.current = null; else typedWhileSpeaking(e.target.value, e.target.selectionEnd ?? e.target.value.length); setTranscriptOptions([]); draftDirty.current=true;setText(e.target.value); }} onPaste={handlePaste} onScroll={(e) => { if (ghost.current) ghost.current.scrollTop = e.target.scrollTop; }} onKeyDown={(e) => { if (e.key === "Escape" && dictating) { e.preventDefault(); bridge?.cancelVoiceInput?.(); return; } if (e.key === "Escape" && tool === "image" && showImageStrip && !stripHidden) { e.preventDefault(); setStripHidden(true); return; } if (e.key === "Backspace" && tool && !text && !e.ctrlKey) { e.preventDefault(); setTool(null); return; } if (e.key === "ArrowUp" && !text && !attachment.length && !uploads.length && !e.shiftKey && !e.ctrlKey && !e.altKey && !e.metaKey && !e.nativeEvent.isComposing && onEditLast?.()) { e.preventDefault(); return; } const action = composerKeyAction(e); if (action === "send") { e.preventDefault(); if (!busy) send(); else queueMessage(); } else if (action === "indent") { e.preventDefault(); const textarea = input.current; if (textarea) { const start = textarea.selectionStart ?? 0; const end = textarea.selectionEnd ?? 0; const nextVal = text.substring(0, start) + "    " + text.substring(end); setText(nextVal); requestAnimationFrame(() => { textarea.selectionStart = textarea.selectionEnd = start + 4; }); } } }} placeholder={dictating ? "Listening…" : (tool === "image" && imageStyle ? (attachment.length ? "Add a note (optional)…" : "Subject…") : "") || COMPOSER_TOOLS[tool]?.placeholder || (attachment.length ? "Tell Offline Studio what to do with this file…" : "Ask anything")} rows={1} aria-label="Message input" aria-describedby="composer-shortcuts" />
      {spoken && <div ref={ghost} className="dictation-words" aria-hidden="true">{text.slice(0, spoken.start)}<i>{text.slice(spoken.start, spoken.end)}</i>{text.slice(spoken.end) + "\u200b"}</div>}

      <div className="composer-toolbar">

        <div className="composer-tools">

          <div className="attach-menu-wrap" ref={attachMenuRef}>

            <IconButton title="Add files and tools" aria-haspopup="menu" aria-controls="composer-attachment-menu" aria-expanded={attachMenuOpen} onClick={() => setAttachMenuOpen((open) => !open)}><Plus size={19} /></IconButton>

            {attachPresence.mounted && <>{attachMenuOpen && <button className="menu-dismiss" aria-label="Close attachment menu" onClick={() => setAttachMenuOpen(false)} />}<div id="composer-attachment-menu" className={"attach-menu plus-menu-panel" + (attachPresence.closing ? " is-closing" : "")} {...attachPresence.props}>
              <PlusMenuList onClose={() => { setAttachMenuOpen(false); input.current?.focus(); }} items={[
                {id:"files",label:"Add photos & files",description:"Pictures, PDFs and documents",Icon:PLUS_ICONS.Paperclip,run:()=>chooseFile("all")},
                {id:"recording",label:"Transcribe a recording",description:"Meetings, lectures, voice notes, videos",Icon:PLUS_ICONS.AudioLines,run:()=>chooseFile("audio")},
                {id:"image",label:"Create image",description:"Make a picture on this PC",Icon:PLUS_ICONS.ImagePlus,run:()=>{setAttachMenuOpen(false);setTool("image");input.current?.focus();}},
                {id:"web",label:"Web search",description:"Look it up and cite sources",Icon:PLUS_ICONS.Globe,run:()=>{setAttachMenuOpen(false);setTool("web");input.current?.focus();}},
                ...(onAgentModeChange?[{id:"agent",label:"Agent mode",description:agentInfo?.available===true?"Work on files in a folder, with your approval":(agentInfo?.reason||"Not available on this computer"),Icon:PLUS_ICONS.ShieldCheck,checked:agentInfo?.available===true&&agentMode,disabled:voiceMode||busy||agentInfo?.available!==true,run:()=>{setAttachMenuOpen(false);onAgentModeChange(!agentMode);input.current?.focus();}}]:[]),
                ...(onLiveScreenToggle?[{id:"live-screen",label:"Live Screen",description:liveScreenOn?"On: answers can look at your screen. Nothing is saved.":"Let answers look at your screen when you ask",Icon:PLUS_ICONS.ScreenShare,checked:liveScreenOn,run:()=>{setAttachMenuOpen(false);onLiveScreenToggle();}}]:[]),
                {id:"knowledge",label:"Ask your files",description:"Search indexed documents",Icon:PLUS_ICONS.BookOpen,run:()=>{setAttachMenuOpen(false);window.dispatchEvent(new CustomEvent("studio:navigate",{detail:"knowledge"}));}},
                ...(onAutoReadChange?[{id:"read",label:"Read answers aloud",description:"Spoken offline when an answer finishes",Icon:PLUS_ICONS.Volume2,checked:autoRead,run:()=>{setAttachMenuOpen(false);onAutoReadChange(!autoRead);}}]:[])
              ]}/>
            </div></>}

          </div>

          {tool && <ToolChip tool={tool} onRemove={() => { setTool(null); input.current?.focus(); }} />}
          {tool === "image" && <StyleChip style={imageStyle} onRemove={() => { setImageStyle(null); input.current?.focus(); }} />}

          {/* Agent mode lives in the + menu (2026-12-13); while it is on, this chip shows it and turns it off. */}
          {onAgentModeChange && agentInfo?.available === true && agentMode && <span className="composer-tool-chip" data-tool="agent"><ShieldCheck size={14} strokeWidth={2} aria-hidden="true" /><span>Agent</span><button type="button" className="composer-tool-chip-x" aria-label="Turn off Agent mode" title="Turn off Agent mode" disabled={busy} onClick={() => { onAgentModeChange(false); input.current?.focus(); }}><X size={12} /></button></span>}

          {toolbarExtras}

        </div>

        {dictating && <DictationWave/>}
        <div className="composer-actions">
          {!voiceMode && !dictating && <ContextMeter estimate={contextEstimate({ history: contextHistory, draft: text, attachments: attachment, context: contextWindow })} />}
          {!voiceMode && !dictating && reasoningModel && <EffortMenu value={effort.level} own={effort.own} defaultLevel={effort.default} onChange={chooseEffort} disabled={busy} />}
          {!voiceMode && onAutoReadChange && autoRead && <button type="button" className="auto-read-toggle is-on" aria-pressed={true} onClick={() => onAutoReadChange(false)} title="Answers are read aloud — click to stop" aria-label="Read answers aloud automatically"><Volume2 size={17}/></button>}
          {!voiceMode && <IconButton title={voiceState === "transcribing" ? "Transcribing locally…" : voiceState === "loading" ? "Starting the microphone…" : voiceActive ? "Stop and transcribe" : "Dictate locally with Whisper"} className={voiceState === "listening" ? "voice-active" : "voice-button"} disabled={voiceMode || (busy && !voiceActive) || voiceState === "transcribing"} onClick={() => { clearVoiceError?.(); onVoiceToggle?.(); }}><Mic size={18} /></IconButton>}

          {!voiceMode && <button type="button" className="voice-entry" onClick={onLiveVoiceToggle} disabled={busy || voiceActive} title="Start continuous Live Voice" aria-label="Start live voice"><AudioLines size={19} strokeWidth={2.5}/><span className="sr-only">Voice</span></button>}

        <button className={"send-button " + (busy && !busyElsewhere ? "stop-button" : "")} onClick={send} aria-label={busyElsewhere ? "Answering in another chat" : busy ? "Stop generation" : "Send message"} disabled={busyElsewhere || (!busy && !dictating && !text.trim() && !attachment.length)} title={busyElsewhere ? "Answering in another chat. Send when it finishes." : busy ? "Stop current task" : "Send"}>

          <span key={busy && !busyElsewhere ? "stop" : "send"} className="send-icon-morph" aria-hidden="true">{busy && !busyElsewhere ? <Square size={15} fill="currentColor" /> : <ArrowUp size={18} />}</span>

        </button>

        </div>

      </div>

    </div>

    {!voiceMode && voiceActive && !dictating && <div className="voice-hint" aria-live="polite"><span className="listening-mark" /> {voiceState === "loading" ? "Starting the microphone…" : "Transcribing locally…"} <button type="button" onClick={()=>bridge?.cancelVoiceInput?.()}>Cancel</button></div>}

    {!voiceMode && voiceState === "completed" && <div className="voice-hint" aria-live="polite">Transcription added to the message field.</div>}

    {transcriptOptions.length > 0 && <div className="voice-alternatives"><span>Other recognized phrases</span>{transcriptOptions.map((option) => <button key={option} type="button" onClick={() => chooseTranscript(option)}>{option}</button>)}</div>}

    {voiceError && !voiceMode && <div className="voice-error">{voiceError}</div>}

    {tool === "image" && !photo && showImageStrip && !stripHidden && !voiceMode && <ImageTemplateStrip selected={imageStyle} onClose={() => { setStripHidden(true); input.current?.focus(); }} onPick={t => { setImageStyle(s => (s?.id === t.id ? null : t)); input.current?.focus(); }} />}

    <div className="sr-only" id="composer-shortcuts">Press Enter to send, Shift + Enter for a new line.</div>

  </div>;

}
