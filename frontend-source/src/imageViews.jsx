// Pictures inside the chat: progress while one is drawn, the result card and the full-screen view.
import React, { useEffect, useRef, useState } from "react";
import { Square, Check, Copy, Download, FolderOpen, Info, ImageOff, Maximize2, Pencil, SlidersHorizontal, X, ZoomIn, ZoomOut, RotateCcw, MoreHorizontal } from "lucide-react";
import { onDismiss } from "./dialogDismiss.js";
import { Dialog } from "@base-ui/react/dialog";
import { useChatPicture } from "./chatPicture.jsx";
import { imageDisplayName, humanImageTitle, imageMetaLine } from "./presentation.js";
import { ThemedSelect } from "./controls.jsx";
import { Menu as ActionMenu } from "@base-ui/react/menu";
import { ActivityIndicator, IconButton, call, copyLocalText, fileUrl, formatDuration, parse } from "./appCore.jsx";

function imagePreviewStyle(dimensions = "") {

  const match=String(dimensions).match(/(\d+)\s*[×x]\s*(\d+)/);

  const ratio=match && Number(match[2])>0 ? Number(match[1])/Number(match[2]) : 16/9;

  return {"--image-ratio":ratio, aspectRatio:String(ratio)};

}

function LuminousDotField({ paused = false }) {

  const canvasRef = useRef(null);

  useEffect(() => {

    const canvas = canvasRef.current;

    if (!canvas) return;

    const ctx = canvas.getContext("2d", { alpha: false });

    if (!ctx) return;

    let animId = null;

    let startTime = performance.now();

    const prefersReducedMotion = window.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches;

    const render = (now) => {

      if (paused) return;

      const t = prefersReducedMotion ? 0 : (now - startTime) * 0.001;

      const rect = canvas.getBoundingClientRect();

      const dpr = Math.min(window.devicePixelRatio || 1, 2);

      const w = Math.max(10, Math.floor(rect.width * dpr));

      const h = Math.max(10, Math.floor(rect.height * dpr));

      if (canvas.width !== w || canvas.height !== h) {

        canvas.width = w;

        canvas.height = h;

      }

      // Obsidian background

      ctx.fillStyle = "#07090D";

      ctx.fillRect(0, 0, w, h);

      // Grid dimensions

      const spacing = 12 * dpr;

      const dotRadius = 1.35 * dpr;

      const cols = Math.ceil(w / spacing) + 1;

      const rows = Math.ceil(h / spacing) + 1;

      const startX = (w - (cols - 1) * spacing) / 2;

      const startY = (h - (rows - 1) * spacing) / 2;

      const cx = w * 0.5;

      const cy = h * 0.5;

      const maxDist = Math.hypot(cx, cy) || 1;

      for (let r = 0; r < rows; r++) {

        const y = startY + r * spacing;

        for (let c = 0; c < cols; c++) {

          const x = startX + c * spacing;

          // Diagonal wave 1 (30 deg)

          const p1 = (x * 0.866 + y * 0.5) / (85 * dpr) - t * 2.2;

          const w1 = Math.sin(p1) * 0.5 + 0.5;

          // Diagonal counter-wave 2 (-40 deg)

          const p2 = (x * 0.766 - y * 0.642) / (120 * dpr) + t * 1.5;

          const w2 = Math.cos(p2) * 0.5 + 0.5;

          // Radial expansion wave from center

          const dist = Math.hypot(x - cx, y - cy);

          const p3 = dist / (95 * dpr) - t * 2.6;

          const w3 = Math.cos(p3) * 0.5 + 0.5;

          // Center vignette

          const vignette = 1 - Math.min(1, Math.pow(dist / maxDist, 1.8) * 0.6);

          // Monochrome brightness: soft grey to brilliant white

          const lum = Math.min(0.98, Math.max(0.08, (0.10 + w1 * 0.40 + w2 * 0.30 + w3 * 0.20) * vignette));

          const grey = Math.round(lum * 255);

          ctx.fillStyle = `rgb(${grey}, ${grey}, ${grey})`;

          ctx.beginPath();

          ctx.arc(x, y, dotRadius, 0, Math.PI * 2);

          ctx.fill();

        }

      }

      if (!prefersReducedMotion && !paused) {

        animId = requestAnimationFrame(render);

      }

    };

    animId = requestAnimationFrame(render);

    return () => {

      if (animId) cancelAnimationFrame(animId);

    };

  }, [paused]);

  return <canvas ref={canvasRef} className="luminous-canvas" aria-hidden="true" />;

}

export function ImageGenerationProgress({ status = "", prompt = "", userPrompt = "", dimensions, progress, bridge, elapsedSeconds = 0 }) {

  const surface = useRef(null);

  const [visible, setVisible] = useState(true);

  useEffect(() => {

    let inView = true;

    const update = () => setVisible(inView && !document.hidden);

    const observer = new IntersectionObserver((entries) => {

      inView = entries[0]?.isIntersecting;

      update();

    });

    if (surface.current) observer.observe(surface.current);

    document.addEventListener("visibilitychange", update);

    return () => {

      observer.disconnect();

      document.removeEventListener("visibilitychange", update);

    };

  }, []);

  const states = {

    QUEUED: "Waiting to begin",

    PREPARING: "Preparing your image",

    LOADING_MODEL: "Loading local image engine",

    SAMPLING: "Creating the composition",

    DECODING: "Revealing the details",

    UPSCALING: "Refining the resolution",

    SAVING: "Saving your image",

    COMPLETED: "Your image is ready",

    FAILED: "Generation failed",

    CANCELLED: "Stopped"

  };

  const state = progress?.state || "PREPARING";

  const percent = ["SAMPLING", "UPSCALING"].includes(state) && Number.isFinite(progress?.percent) ? Math.min(99, progress.percent) : null;

  const stepInfo = Number.isFinite(progress?.completedSteps) && progress?.totalSteps ? `Step ${progress.completedSteps} / ${progress.totalSteps}` : null;

  return (

    <div className="image-gen-card" ref={surface} style={imagePreviewStyle(dimensions)} role="status" data-image-state={state} data-motion={visible ? "running" : "paused"}>

      <div className="generation-surface">

        <LuminousDotField paused={!visible} />

        <div className="generation-topline">

          <span>{states[state] || "Preparing your image"}</span>

          <IconButton title="Stop image generation" onClick={() => bridge?.stop?.()}>

            <Square size={13} fill="currentColor" />

          </IconButton>

        </div>

        <div className="generation-bottomline">

          <time>{formatDuration(elapsedSeconds)}</time>

          {stepInfo ? (

            <span className="stage-percentage">{stepInfo}</span>

          ) : percent != null ? (

            <span className="stage-percentage">{percent}% <small>{state === "SAMPLING" ? "sampling" : "upscaling"}</small></span>

          ) : (

            <span className="generation-indeterminate" aria-label="Progress is indeterminate">

              Working <ActivityIndicator />

            </span>

          )}

        </div>

        {percent != null && (

          <div className="image-gen-progress-track">

            <div role="progressbar" aria-label="Current image stage progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow={percent} className="image-gen-progress-fill" style={{ width: `${percent}%` }} />

          </div>

        )}

      </div>

      <details className="generation-details">

        <summary>Generation details</summary>

        <p>{status}</p>

        {dimensions && <p>Output: {dimensions}</p>}

        {prompt && <p>{prompt}</p>}

        {userPrompt && userPrompt !== prompt && <p>Request: {userPrompt}</p>}

      </details>

    </div>

  );

}

export function ImageLightbox({ imagePath, dimensions, title = "", prompt = "", onClose, onSave, onCopy, onReveal, onPrompt }) {
  const [detailsOpen, setDetailsOpen] = useState(false);
  const fileName = imageDisplayName(imagePath);
  const human = title || humanImageTitle(prompt) || fileName;
  const ask = (text) => { onPrompt?.(text, imagePath); onClose(); };

  const [zoom, setZoom] = useState(1);

  const [copied, setCopied] = useState(false);

  const [copyError, setCopyError] = useState("");

  const copyTimer = useRef(0);

  useEffect(() => () => window.clearTimeout(copyTimer.current), []);

  useEffect(() => {

    const handleKeyDown = (e) => {

      if (e.key === "Escape") onClose();

      if (e.key === "+" || e.key === "=") setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)));

      if (e.key === "-") setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)));

      if (e.key === "0") setZoom(1);

    };

    window.addEventListener("keydown", handleKeyDown);

    return () => window.removeEventListener("keydown", handleKeyDown);

  }, [onClose]);

  const handleCopy = async () => {

    setCopied(false); setCopyError("");

    try {

      if (!onCopy) throw new Error("Image clipboard access is unavailable.");

      const result = parse(await onCopy(imagePath), {});

      if (!result?.ok) throw new Error(result?.error || "The image could not be copied.");

      setCopied(true);

      window.clearTimeout(copyTimer.current);

      copyTimer.current = window.setTimeout(() => setCopied(false), 1500);

    } catch (error) { setCopyError(error.message || "The image could not be copied."); }

  };

  return (

    <Dialog.Root open onOpenChange={onDismiss(() => onClose())}><Dialog.Portal>

      <Dialog.Backdrop className="lightbox-backdrop" />

      <Dialog.Popup className="lightbox-dialog">

        <Dialog.Title className="sr-only">Full-resolution image preview</Dialog.Title>

        <Dialog.Description className="sr-only">Inspect the saved image. Use zoom controls, scroll to pan, or press Escape to close.</Dialog.Description>

        {detailsOpen && <dl className="lightbox-details" aria-label="Image details">
          <div><dt>File</dt><dd><code>{fileName}</code></dd></div>
          {dimensions && <div><dt>Size</dt><dd>{dimensions}</dd></div>}
          {prompt && <div><dt>Request</dt><dd>{prompt}</dd></div>}
        </dl>}
        <div className="lightbox-topbar">

          <div className="lightbox-info">

            <span className="lightbox-filename" title={human}>{[human, dimensions].filter(Boolean).join(" · ")}</span>

          </div>

          <div className="lightbox-controls">

            <button type="button" className="lightbox-btn" title="Zoom in (+)" onClick={() => setZoom((z) => Math.min(4, +(z + 0.25).toFixed(2)))}>

              <ZoomIn size={15} />

            </button>

            <span className="lightbox-zoom-indicator">{Math.round(zoom * 100)}%</span>

            <button type="button" className="lightbox-btn" title="Zoom out (-)" onClick={() => setZoom((z) => Math.max(0.5, +(z - 0.25).toFixed(2)))}>

              <ZoomOut size={15} />

            </button>

            <button type="button" className="lightbox-btn" title="Reset zoom (0)" onClick={() => setZoom(1)}>

              1:1

            </button>

            <div className="lightbox-divider" />

            <button type="button" className="lightbox-btn" title="Copy image bitmap" onClick={handleCopy}>

              {copied ? <Check size={15} className="text-success" /> : <Copy size={15} />}

              <span>{copied ? "Copied" : "Copy"}</span>

            </button>

            {onPrompt && <button type="button" className="lightbox-btn" title="Edit this image" onClick={() => ask("Edit this image: ")}><Pencil size={15} /><span>Edit</span></button>}
            {onPrompt && <button type="button" className="lightbox-btn" title="Create variations" onClick={() => ask(`Create a variation of this image with varied composition and lighting: ${prompt || ""}`)}><SlidersHorizontal size={15} /><span>Variations</span></button>}
            {onPrompt && <button type="button" className="lightbox-btn" title="Upscale to 4K" onClick={() => ask("Upscale this image to 4K")}><Maximize2 size={15} /><span>Upscale</span></button>}
            <button type="button" className="lightbox-btn" title="Image details" aria-expanded={detailsOpen} onClick={() => setDetailsOpen(v => !v)}><Info size={15} /><span>Details</span></button>
            <button type="button" className="lightbox-btn" title="Save copy to disk" onClick={() => onSave?.(imagePath)}>

              <Download size={15} />

              <span>Save as…</span>

            </button>

            <button type="button" className="lightbox-btn" title="Show in Windows Explorer" onClick={() => onReveal?.(imagePath)}>

              <FolderOpen size={15} />

              <span>Folder</span>

            </button>

            <button type="button" className="lightbox-btn lightbox-close" title="Close (Esc)" onClick={onClose}>

              <X size={16} />

            </button>

          </div>

        </div>

        {copyError && <p className="image-result-error" role="alert">{copyError}</p>}

        <div className="lightbox-viewport">

          <img

            src={fileUrl(imagePath)}

            alt={imageDisplayName(imagePath, title)}

            style={{ transform: `scale(${zoom})`, transition: "transform 0.15s ease-out" }}

            className="lightbox-image"

          />

        </div>

      </Dialog.Popup>

    </Dialog.Portal></Dialog.Root>

  );

}

function imageSizeFromPixels(width, height) {

  if (!Number.isSafeInteger(width) || !Number.isSafeInteger(height) || width <= 0 || height <= 0) return null;

  return { width, height, label: `${width} × ${height}`, is4K: Math.max(width, height) >= 3840 && Math.min(width, height) >= 2160 };

}

const BRIEF_ASPECTS = ["1:1", "4:3", "3:4", "16:9", "9:16", "21:9"];
const BRIEF_TIERS = [["fast", "Fast · 1K"], ["quality", "Quality · 2K"], ["ultra", "Ultra · 4K"]];
/** B3: how the request was read (shape, size, style), each changeable, then one click to make it again that way. */
function BriefChips({ brief, onRegenerate, disabled }) {
  const [aspect, setAspect] = useState(brief.aspect || "16:9");
  const [tier, setTier] = useState(brief.tier || "fast");
  const changed = aspect !== brief.aspect || tier !== brief.tier;
  const other = (brief.chips || []).filter(c => c.key !== "aspect" && c.key !== "tier");
  return <div className="brief-chips" aria-label="How the request was read">
    <ThemedSelect className="brief-chip" label="Shape" name="brief-aspect" value={aspect} onChange={setAspect} options={BRIEF_ASPECTS.map(a => [a, a])} />
    <ThemedSelect className="brief-chip" label="Size" name="brief-tier" value={tier} onChange={setTier} options={BRIEF_TIERS} />
    {other.map(c => <span key={c.key} className="brief-chip is-static">{c.label}</span>)}
    <button type="button" className="brief-regenerate" disabled={disabled} onClick={() => onRegenerate(aspect, tier)}><RotateCcw size={13} aria-hidden="true" />{changed ? "Regenerate with these settings" : "Regenerate"}</button>
  </div>;
}

function ResultPicture({ path, bridge, onShown, onMissing }) {
  const picture = useChatPicture(path, bridge);
  const missing = picture.state === "missing";
  useEffect(() => { if (missing) onMissing?.(); }, [missing]);
  if (!picture.src || missing) return null;
  return <img loading="lazy" decoding="async" src={fileUrl(picture.src)} alt={path.split(/[\\/]/).pop() || "Generated result"} className="image-preview"
    onLoad={e => onShown?.(e, picture)} onError={() => onMissing?.()} />;
}

export function ImageResultCard({ message, bridge, onOpenLightbox, canRegenerate, onPrefillPrompt }) {

  const imageArrival=useRef(performance.now()),imagePaintReported=useRef(false);

  const paths = message.images?.length ? message.images : [message.attachment || message.path || ""].filter(Boolean);

  const [copiedPath, setCopiedPath] = useState(null);

  const [promptOpen, setPromptOpen] = useState(false);

  const [promptCopied, setPromptCopied] = useState(false);

  const [imageSizes, setImageSizes] = useState({});

  const [gone, setGone] = useState({});

  const [actionError, setActionError] = useState("");

  const feedbackTimers = useRef({});

  useEffect(() => () => Object.values(feedbackTimers.current).forEach(window.clearTimeout), []);

  if (!paths.length) return null;

  const promptText = message.prompt || "";

  const handleCopyImage = async (path, e) => {

    e?.stopPropagation();

    if (!path) return;

    setCopiedPath(null); setActionError("");

    try {

      const raw = await call(bridge, "copyImage", path);

      const res = parse(raw, {});

      if (res?.ok) {

        setActionError("");

        setCopiedPath(path);

        window.clearTimeout(feedbackTimers.current.copy);

        feedbackTimers.current.copy = window.setTimeout(() => setCopiedPath(null), 1500);

      } else setActionError(res?.error || "The image could not be copied. Try Save as instead.");

    } catch { setActionError("The image could not be copied. Try Save as instead."); }

  };

  const handleReveal = (path, e) => {

    e?.stopPropagation();

    bridge?.revealFile?.(path);

  };

  const handleSave = (path, e) => {

    e?.stopPropagation();

    bridge?.saveImage?.(path);

  };

  const handleCopyPrompt = async (e) => {

    e?.stopPropagation();

    if (!promptText) return;

    setPromptCopied(false); setActionError("");

    try {

      if (!await copyLocalText(bridge, promptText)) { setActionError("The prompt could not be copied. Please retry."); return; }

      setActionError("");

      setPromptCopied(true);

      window.clearTimeout(feedbackTimers.current.prompt);

      feedbackTimers.current.prompt = window.setTimeout(() => setPromptCopied(false), 1500);

    } catch {}

  };

  const verifiedSize = imageSizes[paths[0]];

  const dims = verifiedSize?.label || "";

  const imageFormat = /\.(jpe?g)$/i.test(paths[0]) ? "JPEG" : /\.webp$/i.test(paths[0]) ? "WebP" : "PNG";

  return (

    <div className="image-result-card" style={imagePreviewStyle(dims || message.dimensions)}>

      <div className="image-result-gallery">

        {paths.map((path) => (

          gone[path] ? <div className="message-image-missing" role="note" key={path}><ImageOff size={18} aria-hidden="true" /><span><strong>{path.split(/[\\/]/).pop()}</strong><small>This picture is no longer on this PC</small></span></div> :
          <div className="image-result-frame" key={path}>

            <div className="image-preview-wrapper" style={imagePreviewStyle(imageSizes[path]?.label || message.dimensions)} onClick={() => onOpenLightbox?.(path, String(imageSizes[path]?.label || message.dimensions || "").replace(/\s*x\s*/, " × "), message.userPrompt || message.prompt || "")}>

              <div className="image-dot-field image-result-reveal" aria-hidden="true"><span/><i/></div>

              <ResultPicture path={path} bridge={bridge} onMissing={()=>setGone(old=>({...old,[path]:true}))}
                onShown={(e,picture)=>{const size=imageSizeFromPixels(picture.width||e.currentTarget.naturalWidth,picture.height||e.currentTarget.naturalHeight);if(size)setImageSizes(old=>({...old,[path]:size}));e.currentTarget.classList.add("image-loaded");e.currentTarget.parentElement.classList.add("image-revealed");if(!imagePaintReported.current){imagePaintReported.current=true;requestAnimationFrame(()=>requestAnimationFrame(()=>bridge?.recordRendering?.(JSON.stringify({requestId:message.requestId||message.id,imageRenderDelayMs:performance.now()-imageArrival.current}))));}}} />

              <div className="image-hover-overlay image-card-actions" onClick={(e) => e.stopPropagation()}>
                <button type="button" className="overlay-btn" onClick={() => onOpenLightbox?.(path, String(imageSizes[path]?.label || message.dimensions || "").replace(/\s*x\s*/, " × "), message.userPrompt || message.prompt || "")}><Maximize2 size={14} aria-hidden="true" />Open</button>
                <button type="button" className="overlay-btn" onClick={() => onPrefillPrompt?.("Edit this image: ", path)}><Pencil size={14} aria-hidden="true" />Edit</button>
                <button type="button" className="overlay-btn" onClick={() => onPrefillPrompt?.(`Create a variation of this image with varied composition and lighting: ${message.userPrompt || message.prompt || ""}`, path)}><SlidersHorizontal size={14} aria-hidden="true" />Variations</button>
                <button type="button" className="overlay-btn" onClick={() => onPrefillPrompt?.("Upscale this image to 4K", path)}><Maximize2 size={14} aria-hidden="true" />Upscale</button>
                <button type="button" className="overlay-btn" onClick={(e) => handleSave(path, e)}><Download size={14} aria-hidden="true" />Download</button>
                <ActionMenu.Root>
                  <ActionMenu.Trigger className="overlay-btn icon-only" aria-label="More image actions" title="More"><MoreHorizontal size={15} aria-hidden="true" /></ActionMenu.Trigger>
                  <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="end" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup" aria-label="More image actions">
                    <ActionMenu.Item onClick={(e) => handleCopyImage(path, e)}>{copiedPath === path ? <Check size={15} /> : <Copy size={15} />}{copiedPath === path ? "Copied" : "Copy image"}</ActionMenu.Item>
                    <ActionMenu.Item onClick={(e) => handleReveal(path, e)}><FolderOpen size={15} />Show in folder</ActionMenu.Item>
                    {canRegenerate && <ActionMenu.Item onClick={() => bridge?.retryLastMessage?.()}><RotateCcw size={15} />Regenerate</ActionMenu.Item>}
                    {promptText && <ActionMenu.Item onClick={() => setPromptOpen(o => !o)}><Info size={15} />{promptOpen ? "Hide prompt & details" : "Prompt & details"}</ActionMenu.Item>}
                  </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
                </ActionMenu.Root>
              </div>

            </div>

            <p className="image-result-meta">{imageMetaLine({dims: imageSizes[path]?.label || message.dimensions, tier: message.imageBrief?.tier || message.metrics?.image_brief?.tier || message.metrics?.quality_tier, seconds: path === paths[0] ? Number(message.duration) : 0})}</p>

          </div>

        ))}

      </div>

      {actionError && <p className="image-result-error" role="alert">{actionError}</p>}

      {message.notice && <div className="image-result-notice"><Info size={14} /><span>{message.notice}</span></div>}

      {promptText && (

        <div className="image-prompt-accordion">

          {promptOpen && (

            <div className="prompt-accordion-body">{dims && <p className="image-original-request-text">{dims} · {imageFormat}{message.metrics?.upscaled ? " · Upscaled" : ""}</p>}
              {message.userPrompt && <p className="image-original-request-text"><span>Original request</span>{message.userPrompt}</p>}
              {message.imageBrief?.chips?.length > 0 && <BriefChips brief={message.imageBrief} disabled={!canRegenerate}
                onRegenerate={(aspect, tier) => onPrefillPrompt?.(message.userPrompt || "", null, { autoSend: true, brief: { aspect, aspect_changed: true, tier, tier_changed: true } })} />}

              <p className="prompt-text">{promptText}</p>

              <button type="button" className="prompt-copy-btn" onClick={handleCopyPrompt} title="Copy prompt">

                {promptCopied ? <Check size={13} /> : <Copy size={13} />}

                <span>{promptCopied ? "Copied" : "Copy prompt"}</span>

              </button>

            </div>

          )}

        </div>

      )}

    </div>

  );

}
