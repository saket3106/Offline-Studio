// A picture in a message. The desktop side gives a right-sized copy of large photos (chat_pictures.py), so a chat full
// of phone photos does not fill the graphics memory; a picture that is gone from the disk says so.
import React, { useEffect, useState } from "react";
import { ImageOff } from "lucide-react";
import { call, fileUrl } from "./appCore.jsx";

const known = new Map();
const KEEP = 400, TALLEST = 420;
const remember = (path, value) => { known.delete(path); known.set(path, value); if (known.size > KEEP) known.delete(known.keys().next().value); };
const read = (raw) => { try { return typeof raw === "string" ? JSON.parse(raw) : raw; } catch { return null; } };

/** {state: "looking"|"making"|"ready"|"missing", src, width, height} for a picture on this PC. */
export function useChatPicture(path, bridge) {
  const plain = !path || /^(data|blob|https?):/i.test(path) || typeof bridge?.chatPicture !== "function";
  const [found, setFound] = useState(() => (plain ? null : known.get(path)) || null);
  useEffect(() => {
    if (plain) return undefined;
    let live = true, settled = false;
    // The finished picture may arrive before the answer "still making it": that late answer must not hide it again.
    const take = (value) => { if (!live || !value || value.path !== path || (settled && value.state === "making")) return; settled = value.state !== "making"; if (value.state === "ready") remember(path, value); if (value.state !== "making" || !known.has(path)) setFound(value); };
    const onEvent = (raw) => { const event = read(raw); if (event?.type === "chatPicture") take(event.picture); };
    bridge.event?.connect?.(onEvent);
    setFound(known.get(path) || null);
    const answer = (raw) => { const value = read(raw); take(value?.state ? value : { path, state: "ready", src: path }); };
    call(bridge, "chatPicture", path).then(answer, () => answer(null));
    return () => { live = false; try { bridge.event?.disconnect?.(onEvent); } catch { /* the page is closing */ } };
  }, [path, bridge, plain]);
  if (plain) return { state: path ? "ready" : "missing", src: path || "" };
  return found || { state: "looking", src: "" };
}

export function MessagePicture({ file, bridge }) {
  const picture = useChatPicture(file.path, bridge);
  // Kept per address, not reset by an effect: a picture from the cache loads before the effect runs and stayed invisible.
  const [brokenSrc, setBrokenSrc] = useState("");
  const [shownSrc, setShownSrc] = useState("");
  const broken = !!picture.src && brokenSrc === picture.src, shown = !!picture.src && shownSrc === picture.src;
  if (picture.state === "missing" || broken) return <div className="message-image-missing" role="note"><ImageOff size={18} aria-hidden="true" /><span><strong>{file.name}</strong><small>This picture is no longer on this PC</small></span></div>;
  const shape = picture.width && picture.height ? picture.width / picture.height : 0;
  // The space is right before the picture arrives, so nothing below it jumps.
  const ratio = shape ? { aspectRatio: String(shape), width: Math.round(Math.min(TALLEST, Math.max(96, TALLEST * shape))) } : undefined;
  return <button type="button" className={"message-image-attachment" + (shown ? " is-shown" : "")} style={ratio} onClick={() => bridge?.openImage?.(file.path)} title={`Open ${file.name}`}>
    {picture.src && <img loading="lazy" decoding="async" src={fileUrl(picture.src)} alt={file.name || "Attached image"} ref={node => { if (node?.complete && node.naturalWidth) setShownSrc(picture.src); }} onLoad={() => setShownSrc(picture.src)} onError={() => setBrokenSrc(picture.src)} />}
  </button>;
}
