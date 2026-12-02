// Mermaid (bundled, MIT) for the diagram kinds diagram.js does not draw itself: state, class, ER, gantt, timeline,
// pie, journey, quadrant, git graphs and any flowchart the offline engine cannot parse. It loads on first use only,
// runs with securityLevel "strict" and plain SVG labels, and its SVG passes DOMPurify's SVG profile before it is shown.
let loaded = null;
let queue = Promise.resolve();
let seq = 0;

const load = () => loaded || (loaded = Promise.all([import("mermaid"), import("dompurify")]).then(([m, p]) => ({ mermaid: m.default || m, purify: p.default || p })));

export const isDarkTheme = () => typeof document !== "undefined" && document.documentElement.dataset.theme !== "light";

function themeConfig(dark) {
  const css = typeof document !== "undefined" ? getComputedStyle(document.documentElement) : null;
  const font = css?.getPropertyValue("--font-sans").trim() || "Inter, Segoe UI, sans-serif";
  return {
    // "classic" look: flat boxes with no glow or drop shadow, matching the built-in drawings.
    startOnLoad: false, securityLevel: "strict", htmlLabels: false, look: "classic", theme: dark ? "dark" : "neutral", fontFamily: font, fontSize: 14,
    flowchart: { htmlLabels: false, useMaxWidth: true }, sequence: { useMaxWidth: true }, gantt: { useMaxWidth: true },
    // Pure-black canvas in dark mode; boxes raised just above it (Offline Studio AMOLED theme).
    themeVariables: dark
      ? { background: "#000000", primaryColor: "#171717", primaryBorderColor: "#4a4a4a", primaryTextColor: "#ececec", lineColor: "#9c9c9c", secondaryColor: "#1f1f1f", tertiaryColor: "#0d0d0d", fontFamily: font }
      : { background: "#ffffff", primaryColor: "#f4f4f4", primaryBorderColor: "#c9c9c9", primaryTextColor: "#1a1a1a", lineColor: "#6b6b6b", fontFamily: font },
  };
}

// Models often write flowchart edge labels in a state diagram (`A --> |OK| B`); Mermaid then draws "|OK|" as a
// state of its own and the chart falls apart. State transitions carry their label after a colon: `A --> B : OK`.
export function normalizeMermaid(source) {
  const text = String(source);
  if (!/^\s*stateDiagram/m.test(text)) return text;
  return text.replace(/^([ \t]*)(\S[^\n]*?)[ \t]*-->[ \t]*\|([^|\n]+)\|[ \t]*([^\s:][^:\n]*?)[ \t]*$/gm,
    (m, pad, from, label, to) => `${pad}${from} --> ${to} : ${label.trim()}`);
}

// Renders one diagram to sanitized SVG markup; calls are serialised because Mermaid's configuration is global.
export function renderMermaid(source, dark = isDarkTheme()) {
  const job = queue.then(async () => {
    const { mermaid, purify } = await load();
    mermaid.initialize(themeConfig(dark));
    const id = "oss-mermaid-" + ++seq;
    try {
      const { svg } = await mermaid.render(id, normalizeMermaid(source));
      const clean = purify.sanitize(svg, { USE_PROFILES: { svg: true, svgFilters: true }, ADD_TAGS: ["style"] });
      if (!/<svg[\s>]/.test(clean)) throw new Error("The diagram produced no drawing");
      return clean;
    } finally {
      // A failed render can leave its scratch element behind.
      document.getElementById(id)?.remove(); document.getElementById("d" + id)?.remove();
    }
  });
  queue = job.catch(() => {});
  return job;
}
