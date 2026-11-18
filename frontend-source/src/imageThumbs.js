// Template thumbnails rendered locally by tools/make_template_thumbs.py, inlined as data URLs. The Images page loads
// this module on demand, so it ships as one extra chunk (ui/assets/imageThumbs.js) and never touches the network.
const files = import.meta.glob("./data/image_templates/thumbs/*.webp", { eager: true, query: "?inline", import: "default" });
const thumbs = {};
for (const [path, url] of Object.entries(files)) thumbs[path.split("/").pop().replace(/\.webp$/, "")] = url;
export default thumbs;
