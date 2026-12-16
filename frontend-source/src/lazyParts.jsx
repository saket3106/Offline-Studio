// Parts that the first screen does not need load on first use (2026-12-14), so the startup bundle the page parses
// before it can draw is smaller: Settings sections, the Knowledge, Models, Projects and Documents pages, the Agent desk,
// the PDF editor, the first-run welcome and the diagram renderer. Their CSS stays in the main stylesheet (imported in
// main.jsx), so the cascade order is unchanged. preloadParts() fetches them one by one while the app is idle after
// startup, so a part is normally ready before it is opened and then renders at once, without a blank frame.
import React, { Suspense, lazy, useState } from "react";

const loaders = [];

function LoadFailed() {
  return <p role="alert" className="settings-feedback is-error">This part of Offline Studio could not load. Restart the app to try again.</p>;
}

function part(load, name, fallback = null) {
  let ready = null;
  const fetch = () => load().then((m) => (ready = m[name]));
  const Lazy = lazy(() => fetch().then((C) => ({ default: C }), () => ({ default: LoadFailed })));
  loaders.push(fetch);
  function Part(props) {
    // Chosen once per mount: switching from the lazy wrapper to the loaded component later would remount it.
    const [Ready] = useState(() => ready);
    const Comp = Ready || Lazy;
    return <Suspense fallback={typeof fallback === "function" ? fallback(props) : fallback}><Comp {...props} /></Suspense>;
  }
  Part.displayName = `Lazy(${name})`;
  return Part;
}

const thisPc = () => import("./thisPc.jsx");
const pdfEditor = () => import("./PdfEditorPane.jsx");
const dataControls = () => import("./dataControls.jsx");
const models = () => import("./models.jsx");
const welcome = () => import("./welcome.jsx");
const diagram = () => import("./diagramView.jsx");
const intelligence = () => import("./Intelligence.jsx");
const workspace = () => import("./workspace.jsx");
const agent = () => import("./agent.jsx");
const inspector = () => import("./contextInspector.jsx");

export const ThisPcSettings = part(thisPc, "ThisPcSettings");
export const PdfEditorPane = part(pdfEditor, "PdfEditorPane");
export const DataControls = part(dataControls, "DataControls");
export const ModelManager = part(models, "ModelManager");
export const WelcomeDialog = part(welcome, "WelcomeDialog");
// While the renderer loads, the diagram's source keeps its place (the same text the copy button gives).
export const DiagramBlock = part(diagram, "DiagramBlock", ({ source }) => <pre className="diagram-loading"><code>{source}</code></pre>);
export const KnowledgeWorkspace = part(intelligence, "KnowledgeWorkspace");
export const SearchSettings = part(intelligence, "SearchSettings");
export const InternetSettings = part(intelligence, "InternetSettings");
export const DocumentWorkspace = part(workspace, "DocumentWorkspace");
export const ProjectWorkspace = part(workspace, "ProjectWorkspace");
export const RecoverySettings = part(workspace, "RecoverySettings");
export const MemoryControls = part(workspace, "MemoryControls");
export const LocalImageTools = part(workspace, "LocalImageTools");
export const ContextInspector = part(inspector, "ContextInspector");
export const AnswerStyles = part(inspector, "AnswerStyles");
export const AgentWorkspacePanel = part(agent, "AgentWorkspacePanel");
export const MCPServersManagerPanel = part(agent, "MCPServersManagerPanel");
export const AgentExecutionTraceView = part(agent, "AgentExecutionTraceView");
export const AgentLiveSteps = part(agent, "AgentLiveSteps");

const idle = () => new Promise((resolve) => {
  if (typeof window !== "undefined" && typeof window.requestIdleCallback === "function") window.requestIdleCallback(() => resolve(), { timeout: 2000 });
  else setTimeout(resolve, 50);
});

/** Loads every part, one per idle period, so none of it competes with the first screen. Returns a cancel function. */
export function preloadParts({ delay = 1500 } = {}) {
  let stopped = false;
  const timer = setTimeout(async () => {
    for (const fetch of loaders) {
      await idle();
      if (stopped) return;
      await fetch().catch(() => {});
    }
  }, delay);
  return () => { stopped = true; clearTimeout(timer); };
}

/** All parts loaded now (unit tests render the app synchronously, as before the split). */
export const loadAllParts = () => Promise.all(loaders.map((fetch) => fetch()));
