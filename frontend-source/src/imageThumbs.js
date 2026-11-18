// Template card art rendered locally by tools/make_template_thumbs.py (D4), shipped as files beside the app (never
// fetched from the network). C4: each card has 512, 1024 and 2048 px WebP; the <img> srcset lets the browser pick the
// one that matches the card's size and the screen's DPR. A template without the new set falls back to its old
// single 320 px thumbnail.
const sets = import.meta.glob("./data/image_templates/thumbs/*-{512,1024,2048}.webp", { eager: true, query: "?url", import: "default" });
const legacy = import.meta.glob("./data/image_templates/thumbs/*.webp", { eager: true, query: "?url", import: "default" });
const thumbs = {};
for (const [path, url] of Object.entries(sets)) {
  const m = path.match(/([\w-]+)-(512|1024|2048)\.webp$/);
  if (!m) continue;
  (thumbs[m[1]] ||= { widths: {} }).widths[m[2]] = url;
}
for (const t of Object.values(thumbs)) {
  t.src = t.widths[512] || t.widths[1024] || t.widths[2048];
  t.srcSet = Object.entries(t.widths).map(([w, url]) => `${url} ${w}w`).join(", ");
}
for (const [path, url] of Object.entries(legacy)) {
  const id = path.split("/").pop().replace(/\.webp$/, "");
  if (/-(512|1024|2048)$/.test(id) || thumbs[id]) continue;
  thumbs[id] = { src: url, srcSet: "" };
}
export default thumbs;
