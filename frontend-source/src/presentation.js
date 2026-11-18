// Presentation helpers only. Resource values are never estimated or simulated.
export function boundedNumber(value, fallback, min, max) {
  const n = Number(value);
  return Number.isFinite(n) && n > 0 ? Math.min(max, Math.max(min, n)) : fallback;
}

// A name for an image a person can read: never a data: URL or a raw path.
// E2: a human title for a generated image ("Acrylic forest") from its request; the real filename stays in Details.
const TITLE_DROP = new Set("a an the of with and in on at for to from by into my me please image images picture pictures photo photos painting illustration render artwork art style styled create make generate draw paint design show give imagine i want would like can you some very".split(" "));
export function humanImageTitle(prompt = "") {
  const words = String(prompt || "").replace(/^[^:]{0,24}:\s*/, "").replace(/[^\p{L}\p{N}\s'-]/gu, " ").split(/\s+/).filter(Boolean);
  const kept = words.filter(w => !TITLE_DROP.has(w.toLowerCase())).slice(0, 3);
  if (!kept.length) return "";
  const text = kept.join(" ").toLowerCase();
  return text.charAt(0).toUpperCase() + text.slice(1);
}

/** "3840 × 2160 · Ultra · 4K · 58 s" for an image result. */
export function imageMetaLine({ dims = "", tier = "", seconds = 0 } = {}) {
  const m = /^(\d+)\s*[×x]\s*(\d+)/.exec(String(dims || ""));
  const long = m ? Math.max(Number(m[1]), Number(m[2])) : 0;
  const res = long >= 3400 ? "4K" : long >= 1800 ? "2K" : long ? "1K" : "";
  const tierName = { fast: "Fast", quality: "Quality", ultra: "Ultra" }[String(tier || "").toLowerCase()] || "";
  const time = Number(seconds) >= 1 ? (Number(seconds) >= 90 ? `${Math.floor(seconds / 60)} min ${Math.round(seconds % 60)} s` : `${Math.round(seconds)} s`) : "";
  return [m ? `${m[1]} × ${m[2]}` : "", tierName, res, time].filter(Boolean).join(" · ");
}

export function imageDisplayName(path, title = "") {
  const t = String(title || "").trim();
  if (t) return t;
  const p = String(path || "");
  if (!p || /^data:|^blob:/i.test(p)) return "Untitled image";
  let name = p.split(/[\\/]/).pop() || "";
  try { name = decodeURIComponent(name); } catch {}
  name = name.replace(/[?#].*$/, "");
  return name || "Untitled image";
}

export function measuredGiB(value) {
  if (value === null || value === undefined || value === '') return null;
  const n = Number(value);
  return Number.isFinite(n) && n >= 0 ? `${(n / 1024 ** 3).toFixed(1)} GB` : null;
}

export function settingsMatches(row, query) {
  return [row[0], row[1], row[3]].join(' ').toLowerCase().includes(query.trim().toLowerCase());
}

export function recentStudioImages(images) {
  const seen = new Set();
  return images.filter(image => {
    const path = image.path || image.image_path;
    if (!path || image.deleted || image.hidden || image.deletedAt || image.deleted_at) return false;
    const key = path.replace(/\\/g, '/').toLowerCase();
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  }).slice(0, 12);
}
