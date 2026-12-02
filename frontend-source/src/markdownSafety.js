// The one Markdown pipeline's safety settings: react-markdown (unified + remark + remark-rehype) never passes raw HTML,
// rehype-sanitize (GitHub's schema) strips anything unsafe that the tree could still carry, and links keep only web,
// mail, in-page and the app's own offlinegpt:// addresses. Everything else becomes an empty, inert link.
import rehypeSanitize, { defaultSchema } from "rehype-sanitize";

export const sanitizeSchema = {
  ...defaultSchema,
  protocols: { ...defaultSchema.protocols, href: [...defaultSchema.protocols.href, "offlinegpt"] },
};
export const rehypePlugins = [[rehypeSanitize, sanitizeSchema]];
export const safeUrl = (url = "") => url.startsWith("offlinegpt://") ? url : /^(https?:|mailto:|#)/i.test(url) ? url : "";
