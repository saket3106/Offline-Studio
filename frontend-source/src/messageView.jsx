// One chat message: markdown, code, tables, formulas, activity, versions and its buttons.
import React, { useMemo, useEffect, useState, useRef, useLayoutEffect } from "react";
import { readableMath, tableToMarkdown, tableToCsv, codeFileName, thoughtSeconds, protectDunders, MATH_MARK, formatModelName, contextFitNote, markdownToPlainText, spokenPrefix, errorRecovery, linkCitations, answerWithSources, shouldShowSources, usedMemorySources, memorySourceLabel, stabilizeStreamingMarkdown, markMath } from "./uiLogic.js";
import { showToast, PresentationContext } from "./product.jsx";
import { Check, Copy, Download, ExternalLink, Eye, LoaderCircle, ShieldCheck, WrapText, ChevronRight, Maximize2, Minimize2, RotateCcw, Cpu, Globe, WifiOff, ArrowUpRight, FileText, Info, Layers, MoreHorizontal, Pencil, Square, Volume2, Play, Pause, Bookmark, BookmarkCheck, ThumbsUp, ThumbsDown, X } from "lucide-react";
import { cachedTokens, highlightTokens, shikiLanguage } from "./highlight.js";
import { openArtifact, canPreview, openPdfEditor } from "./ArtifactPane.jsx";
import { workspaceCall } from "./workspaceCore.jsx";
import { DiagramBlock, AgentExecutionTraceView, ContextInspector } from "./lazyParts.jsx";
import remarkGfm from "remark-gfm";
import ReactMarkdown from "react-markdown";
import { rehypePlugins, safeUrl } from "./markdownSafety.js";
import { Menu as ActionMenu } from "@base-ui/react/menu";
import { ResponseDrawer, DiagnosticValue, SourceChip } from "./upgrade.jsx";
import { ErrorCard } from "./errorCard.jsx";
import { explainFeedback, forgetFeedback, useFeedback, writeFeedback } from "./shell.jsx";
import { SelectField } from "./controls.jsx";
import { ResearchPanel } from "./research.jsx";
import { DocumentScope } from "./documentScope.jsx";
import { ActivityIndicator, FilePill, IconButton, call, copyLocalText, fileUrl, formatDuration, parse, stripUiControlArtifacts, unwrapOuterPromptEnvelope } from "./appCore.jsx";
import { ImageGenerationProgress, ImageResultCard } from "./imageViews.jsx";
import { MessagePicture } from "./chatPicture.jsx";

function MessageAttachment({ value, bridge }) {

  if (!value || value === "{}" || value === "[]" || (typeof value === "object" && Object.keys(value).length === 0)) return null;

  const file = typeof value === "string" ? { path: value, name: value.split(/[\\/]/).pop() } : value;

  if (!file || !file.name || !file.name.trim() || file.name === "{}" || file.name === "[]") return null;

  if (/\.(png|jpe?g|webp|bmp)$/i.test(file.path || file.name || "")) return <MessagePicture file={file} bridge={bridge} />;

  return <FilePill file={{ ...file, kind: file.kind || "Attached file" }} />;

}

function markdownAstText(node) {

  if (typeof node?.value === "string") return node.value;

  return Array.isArray(node?.children) ? node.children.map(markdownAstText).join("") : "";

}

function reactText(children) {

  if (typeof children === "string" || typeof children === "number") return String(children);

  if (Array.isArray(children)) return children.map(reactText).join("");

  if (React.isValidElement(children)) return reactText(children.props.children);

  return "";

}

function renderInlineFormatting(text) {

  if (!text || typeof text !== "string") return text;

  const parts = [];

  const inlineRegex = /(`[^`\n]+`|\*\*[^*\n]+\*\*|\*[^*\n]+\*)/g;

  let lastIndex = 0;

  let match;

  let key = 0;

  while ((match = inlineRegex.exec(text)) !== null) {

    if (match.index > lastIndex) {

      parts.push(text.substring(lastIndex, match.index));

    }

    const token = match[0];

    if (token.startsWith("`") && token.endsWith("`")) {

      parts.push(<code key={key++} className="user-inline-code">{token.slice(1, -1)}</code>);

    } else if (token.startsWith("**") && token.endsWith("**")) {

      parts.push(<strong key={key++}>{token.slice(2, -2)}</strong>);

    } else if (token.startsWith("*") && token.endsWith("*")) {

      parts.push(<em key={key++}>{token.slice(1, -1)}</em>);

    }

    lastIndex = match.index + token.length;

  }

  if (lastIndex < text.length) {

    parts.push(text.substring(lastIndex));

  }

  return parts.length > 0 ? parts : text;

}

function parseUserMessageSegments(rawContent) {

  if (!rawContent || typeof rawContent !== "string") return [];

  const text = unwrapOuterPromptEnvelope(rawContent);

  const lines = text.split("\n");

  const segments = [];

  let currentText = [];

  let inFence = false;

  let fenceMarker = "";

  let fenceLang = "";

  let fenceCode = [];

  for (let i = 0; i < lines.length; i++) {

    const line = lines[i];

    const fenceStartMatch = !inFence && line.match(/^[ \t]*(`{3,}|~{3,})([a-zA-Z0-9_-]*)\s*$/);

    if (fenceStartMatch) {

      inFence = true;

      fenceMarker = fenceStartMatch[1];

      fenceLang = fenceStartMatch[2];

      fenceCode = [];

      if (currentText.length > 0) {

        segments.push({ type: "text", content: currentText.join("\n") });

        currentText = [];

      }

      continue;

    }

    if (inFence) {

      const fenceEndMatch = line.match(/^[ \t]*(`{3,}|~{3,})\s*$/);

      if (fenceEndMatch && fenceEndMatch[1][0] === fenceMarker[0] && fenceEndMatch[1].length >= fenceMarker.length) {

        inFence = false;

        segments.push({

          type: "code",

          language: fenceLang,

          content: fenceCode.join("\n")

        });

        fenceMarker = "";

        fenceLang = "";

        fenceCode = [];

        continue;

      }

      fenceCode.push(line);

      continue;

    }

    currentText.push(line);

  }

  if (inFence) {

    segments.push({

      type: "code",

      language: fenceLang,

      content: fenceCode.join("\n")

    });

  } else if (currentText.length > 0) {

    segments.push({ type: "text", content: currentText.join("\n") });

  }

  return segments;

}

function UserMessageRenderer({ content, bridge }) {

  const segments = useMemo(() => parseUserMessageSegments(content), [content]);

  return (

    <div className="user-message-body">

      {segments.map((seg, idx) => {

        if (seg.type === "code") {

          return (

            <CodeBlock key={idx} bridge={bridge}>

              <code className={seg.language ? `language-${seg.language}` : ""}>{seg.content}</code>

            </CodeBlock>

          );

        }

        return (

          <div key={idx} className="user-text-segment">

            {renderInlineFormatting(seg.content)}

          </div>

        );

      })}

    </div>

  );

}

// KaTeX ships with the app (src/vendor/katex, MIT) and loads on first use, so math renders offline.
let katexModule = null;
const loadKatex = () => katexModule || (katexModule = Promise.all([import("./vendor/katex/katex.mjs"), import("./vendor/katex/katex.min.css")]).then(([m]) => m.default || m));
function MathView({ tex, display = false }) {
  const [html, setHtml] = useState("");
  useEffect(() => {
    let alive = true;
    loadKatex().then(katex => { if (alive) setHtml(katex.renderToString(String(tex), { displayMode: display, throwOnError: false, strict: "ignore", trust: false, output: "htmlAndMathml" })); }).catch(() => { if (alive) setHtml(""); });
    return () => { alive = false; };
  }, [tex, display]);
  const Tag = display ? "div" : "span";
  if (!html) return <Tag className={display ? "math-display math-pending" : "math-inline math-pending"}>{readableMath(display ? `$$${tex}$$` : `\\(${tex}\\)`).replace(/\*\*/g, "").trim()}</Tag>;
  return <Tag className={display ? "math-display" : "math-inline"} dangerouslySetInnerHTML={{ __html: html }} />;
}

// Save text through the app (a Save dialog) or, in a plain browser, as a download.
async function saveText(bridge, name, text) {
  if (bridge?.saveTextFile) { const r = parse(await call(bridge, "saveTextFile", name, text), {}); if (r.ok) showToast("Saved " + String(r.path || name).split(/[\\/]/).pop()); else if (!r.cancelled) showToast(r.error || "The file could not be saved."); return; }
  const url = URL.createObjectURL(new Blob([text], { type: "text/plain;charset=utf-8" }));
  const a = document.createElement("a"); a.href = url; a.download = name; a.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Rows of cell text from a rendered Markdown table (hast), header first.
function hastTableRows(node) {
  const rows = [];
  const walk = (n) => { if (n?.tagName === "tr") rows.push((n.children || []).filter(c => c.tagName === "th" || c.tagName === "td").map(c => markdownAstText(c).trim())); else (n?.children || []).forEach(walk); };
  walk(node);
  return rows;
}

function TableBlock({ node, bridge, ...props }) {
  const [copied, setCopied] = useState("");
  const rows = () => hastTableRows(node);
  const copyAs = async (kind) => {
    const text = kind === "csv" ? tableToCsv(rows()) : tableToMarkdown(rows());
    if (await copyLocalText(bridge, text)) { setCopied(kind); window.setTimeout(() => setCopied(""), 1400); }
    else showToast("The clipboard is unavailable.");
  };
  return <div className="table-block">
    <div className="table-toolbar" role="toolbar" aria-label="Table actions">
      <button type="button" onClick={() => copyAs("md")} title="Copy as Markdown">{copied === "md" ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}<span>{copied === "md" ? "Copied" : "Markdown"}</span></button>
      <button type="button" onClick={() => copyAs("csv")} title="Copy as CSV">{copied === "csv" ? <Check size={13} aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}<span>{copied === "csv" ? "Copied" : "CSV"}</span></button>
      <button type="button" onClick={() => saveText(bridge, "table.csv", tableToCsv(rows()))} title="Download CSV" aria-label="Download CSV"><Download size={13} aria-hidden="true" /></button>
    </div>
    <div className="table-scroll" tabIndex={0} aria-label="Scrollable table"><table {...props} /></div>
  </div>;
}

// Length of the Markdown still being streamed (0 once the answer is complete).
const StreamingTailContext = React.createContext(0);

function CodeBlock({ node, children, bridge, ...props }) {

  const streamingTail = React.useContext(StreamingTailContext);

  const [copied, setCopied] = useState(false);

  const codePreference=React.useContext(PresentationContext).ui_code_wrap;
  const [wrapped, setWrapped] = useState(!!codePreference);
  useEffect(()=>setWrapped(!!codePreference),[codePreference]);

  const [copyError, setCopyError] = useState(false);

  const [checkingCode, setCheckingCode] = useState(false);

  const [codeCheck,setCodeCheck]=useState(null);

  // Use the Markdown AST's text nodes, not React element stringification.

  // Highlight.js wraps tokens in nested spans; coercing those elements loses

  // indentation and can put UI labels into the clipboard. The toolbar remains

  // a sibling of <pre>, so it is never part of the code or message content.

  const source = markdownAstText(node) || reactText(children);

  const copy = async () => {

    setCopyError(false);

    try {

      if (await copyLocalText(bridge, source)) {

        setCopied(true);

        window.setTimeout(() => setCopied(false), 1400);

      } else setCopyError(true);

    } catch { setCopyError(true); }

  };

  let lang = "";

  if (React.isValidElement(children) && children.props?.className) {

    const m = String(children.props.className).match(/language-([a-zA-Z0-9_-]+)/);

    if (m) lang = m[1];

  } else if (props.className) {

    const m = String(props.className).match(/language-([a-zA-Z0-9_-]+)/);

    if (m) lang = m[1];

  } else if (node?.children?.[0]?.properties?.className) {

    const classes = node.children[0].properties.className;

    const classStr = Array.isArray(classes) ? classes.join(" ") : String(classes);

    const m = classStr.match(/language-([a-zA-Z0-9_-]+)/);

    if (m) lang = m[1];

  }

  // A block is complete once streaming has moved past it; only complete blocks are highlighted (once, cached).
  const complete = !streamingTail || (node?.position?.end?.offset ?? 0) < streamingTail - 4;
  const highlightable = complete && !!shikiLanguage(lang);
  const [tokens, setTokens] = useState(() => (highlightable ? cachedTokens(lang, source.replace(/\n$/, "")) : null));
  useEffect(() => {
    if (!highlightable) { setTokens(null); return undefined; }
    let alive = true;
    const code = source.replace(/\n$/, "");
    const hit = cachedTokens(lang, code);
    if (hit) { setTokens(hit); return undefined; }
    highlightTokens(lang, code).then((t) => { if (alive) setTokens(t); }).catch(() => { if (alive) setTokens(null); });
    return () => { alive = false; };
  }, [highlightable, lang, source]);

  if (lang.toLowerCase() === "math") return <MathView tex={source.replace(/\n$/, "")} display />;
  // A diagram still being written shows a placeholder; finished ones are drawn offline (diagram.js).
  if (lang.toLowerCase() === "mermaid") return <DiagramBlock source={source.replace(/\n$/, "")} streaming={!!streamingTail && (node?.position?.end?.offset ?? 0) >= streamingTail - 4} onCopy={(text) => copyLocalText(bridge, text)} onSave={(name, text) => saveText(bridge, name, text)} />;
  const langLabel = lang ? lang.toUpperCase() : "CODE";
  const lineCount = source.replace(/\n$/, "").split("\n").length;
  const numbered = lineCount > 15 && !wrapped;
  props.tabIndex = 0;

  props["aria-label"] = `${langLabel} code${wrapped ? ", wrapped lines" : ", scroll horizontally for long lines"}`;

  return (

    <div className={`code-block ${wrapped ? "code-wrapped" : ""} ${numbered ? "code-numbered" : ""}`}>

      <div className="code-block-header">

        <span className="code-lang-tag">{langLabel}</span>

        <div className="code-toolbar-actions">
        {source.trim() && <button type="button" className="code-copy-btn" onClick={() => openArtifact({ lang, source })} aria-label={canPreview(lang, source) ? "Preview code" : "Open code in side pane"} title={canPreview(lang, source) ? "Preview beside the chat (sandboxed)" : "Open in side pane"}>{canPreview(lang, source) ? <Eye size={14} aria-hidden="true"/> : <ExternalLink size={14} aria-hidden="true"/>}</button>}

        <button type="button" className="code-copy-btn" aria-pressed={wrapped} onClick={() => setWrapped(value => !value)} aria-label="Wrap long lines" title={wrapped ? "Unwrap lines" : "Wrap long lines"}><WrapText size={14} aria-hidden="true"/></button>

        {['python','py'].includes(lang.toLowerCase()) && <button type="button" className="code-copy-btn" disabled={checkingCode} onClick={async()=>{setCheckingCode(true);try{const r=await workspaceCall(bridge,'codeCheck',{code:source});setCodeCheck(r.value)}catch(e){setCodeCheck({error:e.message})}finally{setCheckingCode(false)}}} aria-label="Check syntax" title={checkingCode ? "Checking…" : "Check syntax (does not run the code)"}>{checkingCode ? <LoaderCircle size={14} className="spin" aria-hidden="true"/> : <ShieldCheck size={14} aria-hidden="true"/>}</button>}

        <button

          type="button"

          className="code-copy-btn"

          onClick={copy}

          aria-label={copied ? "Code copied" : "Copy code"}

          title={copied ? "Code copied" : "Copy code"}

        >

          {copied ? <Check size={13} className="text-success copy-morph" aria-hidden="true" /> : <Copy size={13} aria-hidden="true" />}

          <span>{copied ? "Copied" : "Copy"}</span>

        </button>

        {source.trim() && <button type="button" className="code-copy-btn" onClick={() => saveText(bridge, codeFileName(lang), source)} aria-label="Download code" title={"Download " + codeFileName(lang)}><Download size={14} aria-hidden="true"/></button>}

        </div>

      </div>

      {copyError && <div role="alert" className="code-check-result">The clipboard is unavailable. Select the code and copy it manually.</div>}

      {codeCheck&&<div className="code-check-result" role="status">{codeCheck.valid?'Syntax passed · not executed':codeCheck.error}{codeCheck.warnings?.map(w=><p key={w}>{w}</p>)}</div>}

      {(() => {
        // Shiki tokens carry both theme colours as CSS variables; untouched text keeps the plain block until then.
        const body = tokens ? <code className={`language-${lang} shiki-code`}>{tokens.map((line, i) => <React.Fragment key={i}>{i > 0 && "\n"}{line.map((t, j) => <span key={j} style={t.style}>{t.content}</span>)}</React.Fragment>)}</code> : children;
        return numbered ? <div className="code-body"><div className="code-gutter" aria-hidden="true">{Array.from({ length: lineCount }, (_, i) => i + 1).join("\n")}</div><pre {...props}>{body}</pre></div> : <pre {...props}>{body}</pre>;
      })()}

    </div>

  );

}

// "Thought for N s": the local model reasoned before its first visible word. The runtime keeps no reasoning text
// (only its length and timing), so the summary says what is known instead of inventing a transcript.
// Response details rows everyone sees (PARITY A1 stage timings); identity hashes and PIDs stay developer-only.
const DETAIL_STAGE_ROWS = new Set(["Route", "Effort", "Total time", "Model load", "Retrieval", "Prompt tokens", "Cached prompt tokens", "Prompt prefill", "First answer visible", "Decode speed"]);
// A1/A2: why this answer took the path it did ("Direct chat · knowledge, writing or explanation") and the effort chosen
// ("Auto → Low"); a capped thought says so.
const ROUTE_NAMES = { chat: "Direct chat", tools: "Tools", agent: "Agent", image: "Image" };
export function detailRouteRows(metrics) {
  const route = metrics?.route_decision;
  const effort = metrics?.effort_label ? `${metrics.effort_label}${metrics.reasoning_capped ? " · thinking capped, answer reserved" : ""}` : null;
  return [["Route", route?.route ? `${ROUTE_NAMES[route.route] || route.route} · ${route.reason || ""}`.replace(/ · $/, "") : null], ["Effort", effort]];
}
function ThoughtFor({ metrics }) {
  const mode = React.useContext(PresentationContext).ui_reasoning_summary || "collapsed";
  const seconds = thoughtSeconds(metrics);
  const [open, setOpen] = useState(mode === "expanded");
  if (mode === "hidden" || !seconds) return null;
  const effort = metrics?.reasoning_effort, tokens = Number(metrics?.reasoning_tokens) || 0;
  // E2: a quiet label that opens with a smooth height animation into an inset panel.
  return <div className={"thought-for" + (open ? " is-open" : "")}>
    <button type="button" className="thought-for-toggle" aria-expanded={open} onClick={() => setOpen(v => !v)}>Thought for {seconds} s<ChevronRight size={13} aria-hidden="true" /></button>
    <div className="thought-for-body" aria-hidden={!open}><div><p>The model reasoned on this computer before answering{effort ? ` (${effort} effort${tokens ? `, ${tokens.toLocaleString()} reasoning tokens` : ""})` : ""}. Its private reasoning is not stored.</p></div></div>
  </div>;
}

function AssistantActivity({ status, activity, elapsedSeconds }) {

  const count = activity?.expectedIds?.length || 0;

  const completed = activity?.completedIds?.length || 0;

  const active = activity?.activeId;

  const processing = active != null && !activity?.completedIds?.includes(active) ? 1 : 0;

  const remaining = Math.max(0, count - completed - processing);

  // PARITY A1: real model-load progress from the runtime ("Loading Qwen3.5 9B… 62%") is shown as is.
  const loadProgress = /^Loading .+?\d{1,2}%$/.test(status || "") ? status : null;
  // Prompt prefill ("Reading 845 local prompt tokens…") is thinking, not a file search (PARITY A1 recording).
  // "Generating answer from research" matched "search" and showed "Reading context" while the answer streamed.
  const phase = activity?.phase === "Generating answer" || /generating|writing (?:the )?answer/i.test(status || "") ? "Responding" : /load|starting|engine/i.test(status || "") ? "Loading model" : /^(?!Reading [\d,]+ local prompt tokens).*\b(?:reading|retriev|search)/i.test(status || "") ? "Searching your files" : /stop/i.test(status || "") ? "Stopping" : activity?.phase === "Generating answer" ? "Responding" : "Thinking";

  return <div className="assistant-activity" role="status">

    <div className="activity-heading"><ActivityIndicator /><span className="shimmer-text">{loadProgress || `${phase}…`}</span><time>{formatDuration(elapsedSeconds)}</time></div>

    <details className="activity-details"><summary>Activity details</summary><p>{status}</p>

      {activity?.multiTask && count > 1 && <div className="activity-counts"><span>{completed} completed</span><span>{processing} processing{active != null ? ` · Task ${active}` : ""}</span><span>{remaining} remaining</span></div>}

    </details>

  </div>;

}

const markdownPlugins = [remarkGfm];

// Defence in depth: react-markdown never renders raw HTML, and the HTML tree is still sanitised (GitHub's schema,
// plus the app's own offlinegpt:// links to past chats). Code highlighting happens per block in CodeBlock (Shiki).

const AssistantMarkdown = React.memo(function AssistantMarkdown({ content, bridge, streaming = false }) {

  const markdown = protectDunders(content);
  // While streaming, a code block that reaches the end of the text may be unfinished (a half-written diagram).
  const streamingTail = streaming ? markdown.length : 0;
  const components = useMemo(() => ({

    pre: (props) => <CodeBlock {...props} bridge={bridge} />,

    a: ({node,href,children,...props}) => href?.startsWith('offlinegpt://chat/') ? <button className="citation-link" onClick={()=>{try{const u=new URL(href);bridge?.navigateMemorySource?.(u.pathname.replace(/^\//,''),Number(u.searchParams.get('message')))}catch{}}}>{children}</button> : /^\[\d{1,2}\]$/.test(String(Array.isArray(children)?children.join(''):children)) ? <a href={href} {...props} className={'citation-chip'+(String(props.title||'').match(/^(?:Support not verified|Partly supported|Search summary only)/)?' unverified':'')} aria-label={`Source ${String(Array.isArray(children)?children.join(''):children).replace(/\D/g,'')}${props.title?': '+props.title:''}`}>{String(Array.isArray(children)?children.join(''):children).replace(/[\[\]]/g,'')}</a> : <a href={href} {...props}>{children}</a>,

    table: ({ node, ...props }) => <TableBlock node={node} bridge={bridge} {...props} />,

    code: ({ node, children, ...props }) => { const text = Array.isArray(children) ? children.join("") : children; return typeof text === "string" && text.startsWith(MATH_MARK) ? <MathView tex={text.slice(MATH_MARK.length)} /> : <code {...props}>{children}</code>; },

  }), [bridge]);

  return <StreamingTailContext.Provider value={streamingTail}><ReactMarkdown urlTransform={safeUrl} remarkPlugins={markdownPlugins} rehypePlugins={rehypePlugins} components={components}>{markdown}</ReactMarkdown></StreamingTailContext.Provider>;

});

// The answer went to the web (queries or fetched pages), not only to saved Knowledge.
const searchedWeb = (packet) => Boolean(packet && (packet.counts?.queries || packet.counts?.fetched));

// ‹ n / m › for an edited message: each version keeps its own answers and everything after it.
function BranchNav({ branch, onSwitch }) {
  const { forkIndex, slot, count } = branch;
  return <div className="response-versions branch-versions" aria-label="Message versions">
    <button type="button" aria-label="Previous version" disabled={!onSwitch || slot <= 0} onClick={() => onSwitch?.(forkIndex, slot - 1)}><ChevronRight size={13} style={{ transform: "rotate(180deg)" }} /></button>
    <span>{slot + 1} / {count}</span>
    <button type="button" aria-label="Next version" disabled={!onSwitch || slot >= count - 1} onClick={() => onSwitch?.(forkIndex, slot + 1)}><ChevronRight size={13} /></button>
  </div>;
}

// Regenerate menu: Try again / Use a different model › / Shorter / Longer. Each makes a new version of the latest
// reply (‹ n / m › on the answer); a different model also becomes this chat's model, as the model menu would.
function RegenerateMenu({ bridge, onRegenerate, onRedo = null, usedWeb = false }) {
  const [models, setModels] = useState(null);
  const [webAllowed, setWebAllowed] = useState(false);
  const loadPolicy = async () => {
    if (!onRedo || usedWeb || !bridge?.getIntelligenceState) return;
    const state = parse(await call(bridge, "getIntelligenceState"), {});
    setWebAllowed((state?.value?.settings?.intelligence_mode || "offline") !== "offline");
  };
  const loadModels = async () => {
    if (!bridge?.listLocalModels) { setModels([]); return; }
    const res = parse(await call(bridge, "listLocalModels"), {});
    setModels(Array.isArray(res.models) ? res.models.filter(m => m.selectable !== false && (m.fileState || "present") === "present") : []);
  };
  return <ActionMenu.Root onOpenChange={open => { if (open) { loadModels(); loadPolicy(); } }}>
    <ActionMenu.Trigger className="regenerate-trigger" title="Regenerate" aria-label="Regenerate response"><RotateCcw size={14} /></ActionMenu.Trigger>
    <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="start" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup regenerate-menu" aria-label="Regenerate">
      <ActionMenu.Item onClick={() => onRegenerate("retry")}><RotateCcw size={15} />Try again</ActionMenu.Item>
      <ActionMenu.SubmenuRoot>
        <ActionMenu.SubmenuTrigger className="submenu-trigger"><Cpu size={15} />Use a different model<ChevronRight size={14} className="submenu-chevron" aria-hidden="true" /></ActionMenu.SubmenuTrigger>
        <ActionMenu.Portal><ActionMenu.Positioner side="right" align="start" sideOffset={4} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup" aria-label="Models">
          {models === null && <div className="menu-note">Reading local models…</div>}
          {models?.length === 0 && <div className="menu-note">No other local models are ready.</div>}
          {models?.map(m => <ActionMenu.Item key={m.id || m.path} onClick={() => onRegenerate("model", m.path || m.id, m.name)}><span className="menu-model-name">{formatModelName(m.name).name || m.name}</span>{m.quantizationLabel && !String(formatModelName(m.name).name || m.name).includes(m.quantizationLabel) && <small>{m.quantizationLabel}</small>}</ActionMenu.Item>)}
        </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
      </ActionMenu.SubmenuRoot>
      <ActionMenu.Separator className="menu-separator" />
      <ActionMenu.Item onClick={() => onRegenerate("shorter")}><Minimize2 size={15} />Shorter</ActionMenu.Item>
      <ActionMenu.Item onClick={() => onRegenerate("longer")}><Maximize2 size={15} />Longer</ActionMenu.Item>
      {onRedo && (usedWeb || webAllowed) && <ActionMenu.Separator className="menu-separator" />}
      {onRedo && usedWeb && <ActionMenu.Item onClick={() => onRedo(false)}><WifiOff size={15} />Try again without web search</ActionMenu.Item>}
      {onRedo && !usedWeb && webAllowed && <ActionMenu.Item onClick={() => onRedo(true)}><Globe size={15} />Try again with web search</ActionMenu.Item>}
    </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
  </ActionMenu.Root>;
}

// Live Voice (owner 2026-11-29: "word by word like a real conversation"): the reply's words appear as the voice
// says them. The engine reports the spoken position every 250 ms; between reports it advances at speaking pace.
// Speech reports the streaming id; a finished reply is re-keyed to chat:row but keeps it as requestId.
let lastSpeechPlayback = {};
// A voice reply stays hidden until its own voice starts (live test 2026-11-29: "Good morning." showed whole,
// then jumped back to "Good" when speech began). Keyed by both ids so the re-keyed finished row still knows.
// Infinity = speaking; a number = when it was last streaming (shown anyway 6 s later if no voice comes).
const voicePending = new Map();
const VOICE_REVEAL_FALLBACK_MS = 6000;
function speechOwnedBy(playback, message) {
  const id = playback?.messageId; if (id == null || id === "") return false;
  return [message?.id, message?.requestId].some(value => value != null && String(value) === String(id));
}
function useSpokenPosition(playback, active) {
  const [, setTick] = useState(0);
  const anchor = useRef({ pos: 0, at: 0, max: 0, id: "" });
  const a = anchor.current, id = String(playback?.messageId ?? "");
  if (a.id !== id) { a.id = id; a.max = 0; a.pos = 0; a.at = performance.now(); }
  if ((playback?.position || 0) !== a.pos) { a.pos = playback?.position || 0; a.at = performance.now(); }
  useEffect(() => { if (!active) return undefined; const timer = setInterval(() => setTick(t => t + 1), 70); return () => clearInterval(timer); }, [active]);
  if (!active) return 0;
  const ahead = playback?.state === "speaking" ? Math.min(14, Math.max(0, (performance.now() - a.at) / 1000 * 15 * (playback?.rate || 1))) : 0;
  a.max = Math.max(a.max, Math.min(playback?.length || 0, a.pos + ahead));
  return a.max;
}

export const Message = React.memo(function Message({ message: sourceMessage, bridge, voiceMode = false, onOpenLightbox, elapsedSeconds, renderClock, canRegenerate, onPrefillPrompt, onRedo = null, onEdit = null, onSwitchBranch = null, editRequest = 0, onRegenerate = null }) {

  const [responseVersion, setResponseVersion] = useState(-1);

  const versions=sourceMessage.responseVersions || [];

  const versionIndex=responseVersion<0 ? versions.length-1 : Math.min(responseVersion,versions.length-1);

  const message=responseVersion>=0 && versions[versionIndex] ? {...sourceMessage,...versions[versionIndex],id:sourceMessage.id} : sourceMessage;

  const [copied, setCopied] = useState(false);

  const [bookmarked,setBookmarked]=useState(!!sourceMessage.bookmarked);

  const [bookmarkError,setBookmarkError]=useState("");

  useEffect(()=>setBookmarked(!!sourceMessage.bookmarked),[sourceMessage.bookmarked]);

  const [showRaw, setShowRaw] = useState(false);

  const [editing, setEditing] = useState(false);
  const [editText, setEditText] = useState("");
  useEffect(() => { if (!onEdit) setEditing(false); }, [onEdit]);
  useEffect(() => { if (editRequest && onEdit) { setEditText(String(message.content || "")); setEditing(true); } }, [editRequest]);
  const submitEdit = () => { const value = editText.trim(); if (!value || value === String(message.content || "").trim()) { setEditing(false); return; } setEditing(false); onEdit?.(value, sourceMessage); };

  const [userCopied, setUserCopied] = useState(false);
  const [userExpanded, setUserExpanded] = useState(false);
  // Good / bad marks stay on this computer (no telemetry); they show which answers were useful.
  const feedbackId = String(sourceMessage?.sourceMessageId ?? sourceMessage?.id ?? "");
  const savedFeedback = useFeedback(feedbackId);
  const [unsavedFeedback, setUnsavedFeedback] = useState("");
  const feedback = feedbackId ? savedFeedback : unsavedFeedback;
  const rate = (value) => { const next = feedback === value ? "" : value; if (feedbackId) writeFeedback(feedbackId, next); else setUnsavedFeedback(next); if (next) showToast(next === "up" ? "Thanks, the next answers keep to this." : "The next answers in this chat take this into account."); setAskWhy(next === "down" && Boolean(feedbackId)); };
  const [askWhy, setAskWhy] = useState(false);
  const answerLighter = async () => {
    const result = parse(await call(bridge, "retryLastMessageLighter"), {});
    if (result.ok) setResponseVersion(-1); else showToast(result.error || "That did not work. Try again.");
  };
  const ratedVersions = useRef(null), versionCount = versions.length;
  useEffect(() => { if (ratedVersions.current !== null && versionCount > ratedVersions.current) { forgetFeedback(feedbackId); setAskWhy(false); } ratedVersions.current = versionCount; }, [versionCount, feedbackId]);

  const [exportingPdf, setExportingPdf] = useState(false);

  const [showDetails, setShowDetails] = useState(false);
  const [showShaped, setShowShaped] = useState(false);

  const [speechPlayback, setSpeechPlayback] = useState(() => speechOwnedBy(lastSpeechPlayback, sourceMessage) ? lastSpeechPlayback : {});

  const [speechError, setSpeechError] = useState("");

  const speechActiveRef=useRef(false);

  useEffect(() => {

    if (!bridge?.event) return;

    // The app writes the type first; a search through a whole chat's event, once per message on screen, is felt.
    const receive=raw=>{if(typeof raw==="string"&&!raw.slice(0,64).includes("speechPlayback"))return;const event=parse(raw,{});if(event.type!=="speechPlayback")return;

      lastSpeechPlayback=event.playback || {};
      const own=speechOwnedBy(event.playback, sourceMessage);

      if(own || speechActiveRef.current){setSpeechPlayback(event.playback || {});if(own && event.playback?.error)setSpeechError(event.playback.error);}

      speechActiveRef.current=own;};

    bridge.event.connect(receive);

    return ()=>bridge.event.disconnect(receive);

  },[bridge,sourceMessage.id]);

  const readAloud = async () => {

    const state=parse(await call(bridge,"getSpeechStatus"),{});setSpeechPlayback(state);

    const result=parse(await call(bridge,"speakResponse",String(message.id),isImage ? `${message.imageAction==="edit_image" ? "Edited image" : message.imageAction==="enhance_image" ? "Enhanced image" : "Generated image"}. ${message.dimensions || ""}. ${message.notice || ""}` : stripUiControlArtifacts(message.content)),{});

    setSpeechError(result.ok ? "" : result.error || "Offline speech is unavailable.");

  };

  const detailedPresentation=React.useContext(PresentationContext).ui_message_details==="detailed";
  const [performanceMode, setPerformanceMode] = useState(() => {try{return localStorage.getItem("offline-gpt-performance")==="true";}catch{return false;}});

  const [localAttachment, setLocalAttachment] = useState("");

  const user = message.role === "user";

  const assistant = message.role === "assistant";

  const responseText = assistant ? stripUiControlArtifacts(message.content) : message.content;
  const spokenActive = voiceMode && assistant && speechOwnedBy(speechPlayback, sourceMessage) && ["loading", "synthesizing", "speaking", "paused"].includes(speechPlayback.state);
  const spokenPosition = useSpokenPosition(speechPlayback, spokenActive);
  // Before the voice starts, a streaming Live Voice reply stays hidden instead of racing ahead of the speech.
  const voiceIds = assistant ? [sourceMessage?.id, sourceMessage?.requestId].filter(v => v != null && v !== "").map(String) : [];
  if (voiceMode && message.streaming) voiceIds.forEach(id => { if (voicePending.get(id) !== Infinity) voicePending.set(id, performance.now()); });
  if (spokenActive) voiceIds.forEach(id => voicePending.set(id, Infinity));
  const pendingSince = voiceIds.reduce((most, id) => Math.max(most, voicePending.get(id) ?? -Infinity), -Infinity);
  if (!spokenActive && (pendingSince === Infinity || !voiceMode)) voiceIds.forEach(id => voicePending.delete(id));
  const awaitingVoice = voiceMode && !spokenActive && Number.isFinite(pendingSince) && performance.now() - pendingSince < VOICE_REVEAL_FALLBACK_MS;
  const [, revealTick] = useState(0);
  useEffect(() => { if (!awaitingVoice) return undefined; const timer = setTimeout(() => revealTick(t => t + 1), VOICE_REVEAL_FALLBACK_MS); return () => clearTimeout(timer); }, [awaitingVoice]);
  // While speech is still loading it reports length 0: show nothing yet (it showed the whole reply, then snapped
  // back to the first word). A voice that never reports positions (Windows voice) shows the text while speaking.
  const shownText = spokenActive ? (speechPlayback.length > 0 ? spokenPrefix(responseText, spokenPosition, speechPlayback.length) : (["speaking", "paused"].includes(speechPlayback.state) ? responseText : "")) :(awaitingVoice || (voiceMode && assistant && message.streaming) ? "" : responseText);

  const isImage = message.type === "image" || !!message.images?.length || (assistant && message.attachment && /\.(png|jpe?g|webp|bmp)$/i.test(message.attachment));

  const isImageGenerating = assistant && !!message.status && (message.taskType === "image" || message.activeKind === "image" || message.activeKind === "image_prompt" || /Generating image|Improving the image prompt|Preparing the local image engine|Upscaling/i.test(message.status || ""));

  const effectiveAttachment = localAttachment || (assistant && message.outputMode === "CHAT" ? "" : message.attachment);

  const attachedFiles = user ? (message.attachments || (effectiveAttachment ? [effectiveAttachment] : [])) : (effectiveAttachment ? [effectiveAttachment] : []);

  const documentAttachment = assistant && effectiveAttachment && /\.(pdf|docx|pptx|xlsx|txt|md|rtf)$/i.test(effectiveAttachment) ? effectiveAttachment : "";

  const isFailure = assistant && (message.error || /^(?:Error:|Image engine error:|Vision error:|Document error:|(?:GPT-OSS|Local model) prompt planning error:|Routing error:)/i.test(message.content || ""));

  useLayoutEffect(() => {

    if (!assistant || !responseText || !renderClock?.started || !bridge?.recordRendering) return;

    const first = !renderClock.firstAnswerReported && !renderClock.firstAnswerPending;

    const final = !message.streaming && !message.status && !renderClock.finalAnswerReported && !renderClock.finalAnswerPending;

    if (!first && !final) return;

    if (first) renderClock.firstAnswerPending = true;

    if (final) renderClock.finalAnswerPending = true;

    const commit = performance.now();

    let secondFrame;

    const frame = requestAnimationFrame(() => {

      secondFrame = requestAnimationFrame(() => {

        if (first) { renderClock.firstAnswerReported = true; renderClock.firstAnswerPending = false; }

        if (final) { renderClock.finalAnswerReported = true; renderClock.finalAnswerPending = false; }

        bridge.recordRendering(JSON.stringify({requestId: message.requestId || message.id,

          ...(first ? {firstAnswerVisibleMs: performance.now() - renderClock.started, firstBridgeToPaintMs: renderClock.firstContentReceived ? performance.now()-renderClock.firstContentReceived : null} : {}),

          ...(final ? {finalAnswerVisibleMs: performance.now() - renderClock.started} : {}),

          renderCommitMs: performance.now() - commit}));

      });

    });

    // Do not cancel a first-paint measurement on the next token commit.

    // This finite callback owns the immutable operation clock and request ID.

  }, [responseText, message.streaming, message.status, assistant, bridge, renderClock, message.id]);

  useLayoutEffect(() => {

    if (!assistant || !message.status || !renderClock?.started || renderClock.progressReported || renderClock.progressPending) return;

    renderClock.progressPending = true;

    let secondFrame;

    const frame = requestAnimationFrame(() => { secondFrame = requestAnimationFrame(() => {

      renderClock.progressReported = true; renderClock.progressPending = false;

      bridge?.recordRendering?.(JSON.stringify({requestId:message.requestId || message.id, firstProgressVisibleMs:performance.now()-renderClock.started}));

    }); });

  }, [assistant, message.status, bridge, renderClock, message.id]);

  const handleCopy = async () => {

    if (!responseText) return;

    try {

      if (!await copyLocalText(bridge, answerWithSources(responseText, message))) { showToast("The response could not be copied."); return; }

      setCopied(true);

      window.setTimeout(() => setCopied(false), 1500);

    } catch {}

  };

  const handlePlainCopy = async () => {
    if (!await copyLocalText(bridge, markdownToPlainText(responseText))) showToast("The response could not be copied.");
    else showToast("Copied as plain text.");
  };

  const handleUserCopy = async () => {

    if (!message.content) return;

    try {

      if (await copyLocalText(bridge, message.content)) {

        setUserCopied(true);

        window.setTimeout(() => setUserCopied(false), 1500);

      } else showToast("The message could not be copied.");

    } catch {}

  };

  const handleExportPdf = async () => {

    if (!responseText || exportingPdf) return;

    setExportingPdf(true);

    try {

      const raw = await call(bridge, "exportResponsePdf", answerWithSources(responseText, message));

      const res = parse(raw, {});

      if (res?.ok && res.path) {

        setLocalAttachment(res.path);
        showToast("Saved as PDF. The file is attached below the answer.");

      } else showToast(res?.error || "The PDF could not be created.");

    } catch { showToast("The PDF could not be created."); }

    finally {

      setExportingPdf(false);

    }

  };

  const tokenCount = Number(message.tokenCount || message.tokens) || (responseText ? Math.round(responseText.length / 4) : 0);

  const speedText = message.speed ? (typeof message.speed === "number" ? `${message.speed.toFixed(1)} tok/s` : String(message.speed).includes("tok/s") ? message.speed : `${message.speed} tok/s`) : null;

  return <article data-source-message={message.sourceMessageId} className={"message-row " + (message.enterAnimate ? "message-enter " : "") + (user ? "user-message" : "assistant-message")}>

    <div className="message-content">
      {assistant&&(message.intelligence||message.metrics?.intelligence)&&<ResearchPanel packet={message.intelligence||message.metrics?.intelligence} bridge={bridge} onPrefill={onPrefillPrompt}/>}

      {user && editing && <div className="message-edit">
        <textarea aria-label="Edit message" autoFocus value={editText} rows={Math.min(10, Math.max(2, editText.split("\n").length))} onChange={(e) => setEditText(e.target.value)} onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); setEditing(false); } else if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) { e.preventDefault(); submitEdit(); } }} />
        <div className="message-edit-actions"><span>Sends as a new version. The earlier conversation stays one click away (‹ ›).</span><button type="button" className="secondary-button" onClick={() => setEditing(false)}>Cancel</button><button type="button" className="primary-button" disabled={!editText.trim()} onClick={submitEdit}>Send</button></div>
      </div>}
      {user && !editing && (() => {
        // A very long message you sent folds to a few lines; the full text is one click away.
        const text = String(message.content || ""), long = text.length > 1400 || text.split("\n").length > 18;
        return <div className={"message-bubble user-bubble" + (long && !userExpanded ? " is-clamped" : "")}>
          {message.content && (long ? <div className="user-bubble-text"><UserMessageRenderer content={message.content} bridge={bridge} /></div> : <UserMessageRenderer content={message.content} bridge={bridge} />)}
          {attachedFiles.map((path) => <MessageAttachment key={path.path || path} value={path} bridge={bridge} />)}
          {long && <button type="button" className="user-bubble-toggle" aria-expanded={userExpanded} onClick={() => setUserExpanded((v) => !v)}>{userExpanded ? "Show less" : "Show more"}</button>}
        </div>;
      })()}

      {user && message.content && !editing && <div className="message-actions user-message-actions">

        <button onClick={handleUserCopy} title={userCopied ? "Copied!" : "Copy message"}>

          {userCopied ? <Check size={14} /> : <Copy size={14} />}

        </button>

        {onEdit && <button type="button" onClick={() => { setEditText(String(message.content || "")); setEditing(true); }} title="Edit message" aria-label="Edit message"><Pencil size={14} /></button>}

        {message.branch?.count > 1 && <BranchNav branch={message.branch} onSwitch={onSwitchBranch} />}

      </div>}

      {assistant && isImageGenerating && <ImageGenerationProgress status={message.status} prompt={message.prompt} userPrompt={message.userPrompt} promptPrepared={message.promptPrepared} imageAction={message.imageAction} dimensions={message.targetDimensions || message.dimensions} progress={message.imageProgress} bridge={bridge} elapsedSeconds={elapsedSeconds} />}

      {assistant && message.status && !isImageGenerating && !(message.streaming && responseText && !message.activity?.multiTask) && <AssistantActivity status={message.status} activity={message.activity} elapsedSeconds={elapsedSeconds} />}

      {assistant && !message.streaming && !message.status && responseText && <ThoughtFor metrics={message.metrics} />}

      {assistant && isFailure && <ErrorCard text={message.content} onRetry={canRegenerate ? () => {setResponseVersion(-1);bridge?.retryLastMessage?.();} : null} extra={errorRecovery(message.content) && (canRegenerate || !errorRecovery(message.content).lighter) && <button type="button" className="error-card-button" onClick={() => errorRecovery(message.content).lighter ? answerLighter() : window.dispatchEvent(new CustomEvent("studio:open-settings", { detail: errorRecovery(message.content).section }))}>{errorRecovery(message.content).label}</button>} />}

      {/* Codex-style: what the Agent read, edited and ran comes before its answer. */}
      {assistant && message.metrics?.agent_traces?.length > 0 && (
        <AgentExecutionTraceView traces={message.metrics.agent_traces} />
      )}

      {assistant && !isFailure && responseText && (!isImage || documentAttachment) && (showRaw

        ? <pre className="raw-response-text">{stripUiControlArtifacts(message.raw_content || responseText)}</pre>

        : <div className={`markdown assistant-markdown ${message.streaming ? "streaming-active" : ""}`}><AssistantMarkdown streaming={message.streaming || spokenActive} content={linkCitations(markMath(message.streaming || spokenActive?stabilizeStreamingMarkdown(shownText):shownText),(message.intelligence||message.metrics?.intelligence)?.sources,usedMemorySources(message),message.streaming||spokenActive?null:message.intelligence||message.metrics?.intelligence)} bridge={bridge} /></div>)}

      {assistant && !message.streaming && !message.status && <DocumentScope metrics={message.metrics} onSearch={onPrefillPrompt} />}
      {assistant && !message.streaming && !message.status && message.metrics?.response_truncated_by_length && <p className="response-footnote" role="status">Stopped at the length limit. <button type="button" className="text-action" onClick={() => onPrefillPrompt?.("Continue from where you stopped.")}>Continue</button></p>}
      {assistant && !message.streaming && !message.status && message.metrics?.stopped_by_user && <div className="stopped-badge" role="status"><span className="stopped-dot" aria-hidden="true"/>{message.metrics?.recovered_after_exit ? "The app closed before this answer was finished" : "Response stopped"}<button type="button" className="text-action" onClick={() => onPrefillPrompt?.("Continue from where you stopped.")}>Continue generation</button><button type="button" className="text-action" onClick={() => window.dispatchEvent(new CustomEvent("studio:branch-from", { detail: { messageId: sourceMessage.sourceMessageId } }))}>Branch from here</button></div>}
      {assistant && !message.streaming && !message.status && contextFitNote(message.metrics) && <p className="response-footnote context-fit-note" role="status" title="Start a new chat for a long new topic; your earlier chats stay searchable">{contextFitNote(message.metrics)}</p>}
      {assistant && !message.streaming && !message.status && message.metrics?.validation_status==="partial" && !message.metrics?.response_truncated_by_length && !message.metrics?.memory_plain_answer && <p className="response-footnote" role="status" title="Open the ⋯ menu for response details">Some requested details may not be fully met.</p>}
      {assistant && isImage && <ImageResultCard message={message} bridge={bridge} onOpenLightbox={onOpenLightbox} canRegenerate={canRegenerate} onPrefillPrompt={onPrefillPrompt} />}

      {documentAttachment && <div className="document-result"><FileText size={18} /><div><strong>{documentAttachment.split(/[\\/]/).pop()}</strong><small>Saved locally · original attachments stay unchanged</small></div>{/\.pdf$/i.test(documentAttachment) && <button className="text-action" onClick={() => openPdfEditor(documentAttachment)} title="Edit this PDF beside the chat: click text to change it, add pictures, manage pages">Edit</button>}<button className="text-action" onClick={() => bridge?.openFile?.(documentAttachment)}>Open <ArrowUpRight size={14} /></button></div>}

      {assistant && !isImage && responseText && !message.streaming && <div className="message-actions">

        <button onClick={handleCopy} title={copied ? "Copied!" : "Copy response"}>

          {copied ? <Check size={14} /> : <Copy size={14} />}

        </button>

        <button type="button" className={"feedback-button"+(feedback==="up"?" is-on":"")} title={feedback==="up"?"Marked as a good response":"Good response"} aria-label="Good response" aria-pressed={feedback==="up"} onClick={()=>rate("up")}><ThumbsUp size={14}/></button>
        <button type="button" className={"feedback-button"+(feedback==="down"?" is-on":"")} title={feedback==="down"?"Marked as a bad response":"Bad response"} aria-label="Bad response" aria-pressed={feedback==="down"} onClick={()=>rate("down")}><ThumbsDown size={14}/></button>

        <button type="button" title="Read aloud · offline" aria-label="Read aloud offline" onClick={readAloud}><Volume2 size={15}/></button>

        {canRegenerate && (onRegenerate
          ? <RegenerateMenu bridge={bridge} onRedo={onRedo} usedWeb={searchedWeb(message.intelligence || message.metrics?.intelligence)} onRegenerate={(kind, model, name) => { setResponseVersion(-1); onRegenerate(kind, model, name); }} />
          : <button type="button" title="Regenerate latest response" aria-label="Regenerate latest response" onClick={() => {setResponseVersion(-1);bridge?.retryLastMessage?.();}}><RotateCcw size={14}/></button>)}
        {!canRegenerate && onRedo && (searchedWeb(message.intelligence || message.metrics?.intelligence)
          ? <button type="button" className="redo-route" title="Answer again from what the model knows, without the web" aria-label="Redo without web" onClick={() => onRedo(false)}><WifiOff size={14}/></button>
          : null)}

        <ActionMenu.Root>
          <ActionMenu.Trigger className="message-more-trigger" title="More" aria-label="More actions"><MoreHorizontal size={15}/></ActionMenu.Trigger>
          <ActionMenu.Portal><ActionMenu.Positioner side="bottom" align="start" sideOffset={6} collisionPadding={8} className="action-menu-positioner"><ActionMenu.Popup className="action-menu-popup" aria-label="More actions">
            {sourceMessage.sourceMessageId!=null&&<ActionMenu.Item onClick={async()=>{const result=parse(await call(bridge,'bookmarkMessage',String(sourceMessage.sourceMessageId),!bookmarked),{});if(result.ok){setBookmarked(result.bookmarked);setBookmarkError('');}else setBookmarkError(result.error||'Bookmark could not be saved.');}}>{bookmarked?<BookmarkCheck size={15}/>:<Bookmark size={15}/>}{bookmarked?"Remove bookmark":"Bookmark"}</ActionMenu.Item>}
            {sourceMessage.sourceMessageId!=null&&<ActionMenu.Item onClick={()=>window.dispatchEvent(new CustomEvent("studio:branch-from",{detail:{messageId:sourceMessage.sourceMessageId}}))}><Layers size={15}/>Branch from here</ActionMenu.Item>}
            <ActionMenu.Item onClick={handlePlainCopy}><WrapText size={15}/>Copy as plain text</ActionMenu.Item>
            <ActionMenu.Item disabled={exportingPdf} onClick={handleExportPdf}><Download size={15}/>{exportingPdf?"Saving PDF…":"Save as PDF"}</ActionMenu.Item>
            {message.metrics?.shaped && <ActionMenu.Item onClick={() => setShowShaped(true)}><Layers size={15}/>What shaped this answer</ActionMenu.Item>}
            <ActionMenu.Item onClick={() => setShowDetails(true)}><Info size={15}/>Response details</ActionMenu.Item>
          </ActionMenu.Popup></ActionMenu.Positioner></ActionMenu.Portal>
        </ActionMenu.Root>

        {bookmarkError&&<span role="alert">{bookmarkError}</span>}

        {versions.length > 1 && <div className="response-versions" aria-label="Response versions"><button aria-label="Previous response version" disabled={versionIndex<=0} onClick={()=>setResponseVersion(versionIndex-1)}><ChevronRight size={13} style={{transform:"rotate(180deg)"}}/></button><span>{versionIndex+1} / {versions.length}</span><button aria-label="Next response version" disabled={versionIndex>=versions.length-1} onClick={()=>setResponseVersion(versionIndex+1)}><ChevronRight size={13}/></button></div>}

        <div className="message-meta-info">

          {(performanceMode || detailedPresentation) && tokenCount > 0 && <span className="meta-chip">~{tokenCount} visible tokens</span>}

          {(performanceMode || detailedPresentation) && speedText && <span className="meta-chip">{speedText} decode</span>}

          {(performanceMode || detailedPresentation) && message.duration != null && Number.isFinite(Number(message.duration)) && Number(message.duration) >= 2 ? <span className="message-duration" title="Time to finish this answer">{formatDuration(Number(message.duration))}</span> : null}

        </div>

      </div>}

      {assistant && askWhy && feedback === "down" && <div className="feedback-why" role="group" aria-label="What was wrong with this answer?"><span>What was wrong?</span>
        {[["long", "Too long"], ["short", "Too short"], ["complicated", "Too complicated"], ["wrong", "Not correct"], ["offtopic", "Not what I asked"]].map(([reason, label]) =>
          <button key={reason} type="button" onClick={() => { explainFeedback(feedbackId, reason); setAskWhy(false); showToast("Noted for the next answers."); }}>{label}</button>)}
        <button type="button" className="feedback-why-close" aria-label="Close" onClick={() => setAskWhy(false)}><X size={13}/></button></div>}

      {assistant && shouldShowSources(message) && <SourceChip count={usedMemorySources(message).length}><small>{message.metrics.memory_coverage?.coverageComplete?'From your past chats':'From your past chats (some may not be shown)'}</small>{usedMemorySources(message).slice(0,30).map((source,index)=><button key={`${source.id}-${source.chatId}`} title="Open this message" onClick={()=>bridge?.navigateMemorySource?.(source.chatId,source.messageId)}><span className="source-index">{index+1}</span>{memorySourceLabel(source)}</button>)}</SourceChip>}

      {assistant && speechError && <p className="speech-error" role="alert">{speechError}</p>}

      {assistant && !voiceMode && !isFailure && String(speechPlayback.messageId) === String(message.id) && ["loading","speaking","paused","error"].includes(speechPlayback.state) && <section className="speech-player" aria-label="Offline voice playback">

        <div className="speech-player-status">

          <Volume2 size={14}/>

          <span role="status" aria-live="polite">{speechPlayback.state==="loading" ? "Preparing voice…" : speechPlayback.state==="error" ? "Playback error" : speechPlayback.state==="paused" ? "Paused" : "Reading aloud"}</span>

        </div>

        <div className="speech-player-controls">

          {speechPlayback.pauseAvailable && <IconButton title={speechPlayback.state === "paused" ? "Resume speech" : "Pause speech"} onClick={() => bridge?.controlSpeech?.(speechPlayback.state === "paused" ? "resume" : "pause")} >{speechPlayback.state === "paused" ? <Play size={14}/> : <Pause size={14}/>}</IconButton>}

          <IconButton title="Replay speech" onClick={()=>bridge?.controlSpeech?.("replay")}><RotateCcw size={14}/></IconButton>

          <IconButton title="Stop speech" onClick={() => bridge?.controlSpeech?.("stop")}><Square size={13}/></IconButton>

          {speechPlayback.progressAvailable && <progress aria-label="Spoken text progress" value={speechPlayback.position || 0} max={speechPlayback.length || 1}/>}

        </div>

        <div className="speech-player-settings">

          <SelectField aria-label="Offline voice" value={speechPlayback.voice || ""} onChange={e=>bridge?.speechSettings?.(JSON.stringify({voice:e.target.value}))}>{(speechPlayback.voiceOptions || []).map(v=><option key={v.id} value={v.id}>{v.label}</option>)}</SelectField>

          <label>Speed <SelectField aria-label="Speaking speed" value={String(speechPlayback.speed || 1)} onChange={e=>bridge?.speechSettings?.(JSON.stringify({speed:Number(e.target.value)}))}>{[.75,1,1.25,1.5,1.75,2].map(v=><option key={v} value={String(v)}>{v}×</option>)}</SelectField></label>

        </div>

      </section>}

      {showShaped && <ContextInspector bridge={bridge} shaped={message.metrics?.shaped} coverage={message.metrics?.document_coverage} check={message.metrics?.document_check} onClose={() => setShowShaped(false)} />}

      {assistant && !isImage && <ResponseDrawer open={showDetails} onClose={()=>setShowDetails(false)}>

        <div className="details-actions"><button type="button" onClick={() => setShowRaw(!showRaw)}>{showRaw ? "Formatted output" : "Raw output"}</button><button type="button" onClick={handleExportPdf} disabled={exportingPdf}>{exportingPdf ? "Exporting…" : "Export PDF"}</button>

        <label><input type="checkbox" checked={performanceMode} onChange={e => {setPerformanceMode(e.target.checked);try{localStorage.setItem("offline-gpt-performance",String(e.target.checked));}catch{}}}/> Performance mode</label></div>

        <dl>{[["Output source",message.metrics?.model_identity?.outputSource || (message.metrics?.model_calls===0?"Application / deterministic tools":"Not recorded")],["Executing model",message.metrics?.model_identity?.modelName],["Selected model",message.metrics?.model_identity?.selectedModel],["Architecture",message.metrics?.model_identity?.architecture],["Native session",message.metrics?.model_identity?.sessionId],["Native readiness",message.metrics?.model_identity?.nativeReady===true?"Verified ready":null],["Model identity scope",message.metrics?.model_identity?.identityScope],["Model header SHA-256",message.metrics?.model_identity?.headerMetadataSha256],["Completion reason",message.metrics?.model_identity?.completionReason],["PDF parse",message.metrics?.pdf_parse_ms != null ? `${message.metrics.pdf_parse_ms} ms` : null],["PDF index",message.metrics?.pdf_index_ms != null ? `${message.metrics.pdf_index_ms} ms` : null],["Retrieval",message.metrics?.retrieval_ms != null ? `${message.metrics.retrieval_ms} ms` : null],["Retrieval decision",message.metrics?.retrieval_decision ? `${message.metrics.retrieval_decision.retrieve ? "Searched" : "Skipped"} · ${message.metrics.retrieval_decision.reason}` : null],["Total time",message.duration != null ? `${Number(message.duration).toFixed(2)} s` : null],["Model PID",message.metrics?.backend_pid],["Resident model reused",message.metrics?.model_reused == null ? null : message.metrics.model_reused ? "Yes" : "No"],["Reload reason",message.metrics?.reload_reason],["Bridge to paint",message.metrics?.frontend?.firstBridgeToPaintMs == null ? null : `${Number(message.metrics.frontend.firstBridgeToPaintMs).toFixed(1)} ms`],["Model load",message.metrics?.model_load_ms != null ? `${message.metrics.model_load_ms} ms` : message.model_load_ms != null ? `${message.model_load_ms} ms` : null],["Prompt tokens",message.metrics?.prompt_tokens ?? message.prompt_tokens],["Prompt prefill",message.metrics?.prefill_ms != null ? `${message.metrics.prefill_ms} ms` : null],["Decode speed",speedText ? `${speedText} (includes reasoning)` : null],["Decoded tokens",message.metrics?.runtime_generated_tokens],["Decode time",message.metrics?.decode_ms != null ? `${message.metrics.decode_ms} ms` : null],["Cached prompt tokens",message.metrics?.cached_tokens],["First answer visible",message.metrics?.frontend?.firstAnswerVisibleMs != null ? `${Number(message.metrics.frontend.firstAnswerVisibleMs).toFixed(1)} ms` : null],["Render commit",message.metrics?.frontend?.renderCommitMs != null ? `${Number(message.metrics.frontend.renderCommitMs).toFixed(1)} ms` : null],["Tool calls",message.metrics?.tool_calls],["Model calls",message.metrics?.model_calls ?? message.model_calls],["Retries",message.metrics?.retries ?? message.retries]].concat(detailRouteRows(message.metrics)).filter(([,v])=>v!=null).map(([k,v])=><div key={k} className={DETAIL_STAGE_ROWS.has(k)?"detail-stage":undefined}><dt>{k}</dt><DiagnosticValue value={v}/></div>)}</dl>

      </ResponseDrawer>}

    </div>

  </article>;

});
