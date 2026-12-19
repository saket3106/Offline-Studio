// Where an answer about an attached file comes from: the file, only partly the file, or not in it. The state is what
// the finished answer says (document_followup.py); the web is asked only when the person sends the search.
import React from "react";
import { FileSearch, FileText, FileX2 } from "lucide-react";

const short = (name) => String(name).length > 48 ? String(name).slice(0, 30) + "…" + String(name).slice(-14) : String(name);

export function scopeText(scope, check) {
  const files = (scope?.files || []).filter(Boolean);
  if (!files.length || !["found", "partly", "not_found"].includes(scope.state)) return "";
  const used = Object.entries(check?.pages || {}).filter(([, pages]) => pages?.length);
  if (scope.state === "found" && used.length) return "From " + used.slice(0, 3).map(([name, pages]) => `${short(name)}, page${pages.length > 1 ? "s" : ""} ${pages.slice(0, 5).join(", ")}${pages.length > 5 ? "…" : ""}`).join(" · ");
  const name = files.length === 1 ? short(files[0]) : `the ${files.length} files`;
  return { found: `From ${name}`, partly: `Only partly in ${name}`, not_found: `Not in ${name}` }[scope.state];
}

export function DocumentScope({ metrics, onSearch }) {
  const scope = metrics?.document_scope, text = scopeText(scope, metrics?.document_check); if (!text) return null;
  const Icon = { found: FileText, partly: FileSearch, not_found: FileX2 }[scope.state];
  return <p className="response-footnote document-scope" role="status"><Icon size={13} aria-hidden="true" /><span>{text}</span>
    {scope.state !== "found" && scope.question && onSearch && <button type="button" className="text-action" onClick={() => onSearch("Search the web: " + scope.question)}>Search the web</button>}</p>;
}
