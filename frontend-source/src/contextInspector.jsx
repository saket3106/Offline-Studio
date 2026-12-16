// "What shaped this answer" (message menu) and the answer styles (Settings > Chat). Everything shown here comes from what
// the app really sent with that answer: the style's lines, the memories (by id, as they are now), the project.
import React, { useCallback, useEffect, useState } from "react";
import { Dialog } from "@base-ui/react/dialog";
import { LoaderCircle, X } from "lucide-react";
import { call, parse } from "./appCore.jsx";
import { SelectField } from "./controls.jsx";
import { confirmDialog } from "./appDialogs.jsx";
import { workspaceCall } from "./workspaceCore.jsx";

const ask = async (bridge, method, args) => parse(await call(bridge, method, JSON.stringify(args)), {}) || {};
const SITUATIONS = { troubleshooting: "Troubleshooting: likely cause first, then one check at a time.", learning: "Learning: one idea at a time, with a small example.", design: "Design question: a recommendation first, then the trade-offs.", casual: "Casual chat: short, like a person." };

function FilesRead({ coverage, check }) {
  return <>
    <h3 className="pref-group">Files</h3>
    {coverage.map((file) => {
      const pages = check?.pages?.[file.source] || [];
      return <p key={file.source}><strong>{file.source}</strong> · {file.complete ? "read whole" : file.pages?.length ? `pages ${file.pages.join(", ")} were read` : `${file.sections} of ${file.of} parts were read`}{pages.length > 0 && ` · the answer rests on page${pages.length > 1 ? "s" : ""} ${pages.join(", ")}`}</p>;
    })}
    {check?.checked > 0 && <p>{check.missing?.length ? `Not found in the file: ${check.missing.join(", ")}.` : "The figures and names checked are in the file."}</p>}
  </>;
}

export function ContextInspector({ bridge, shaped, coverage, check, onClose }) {
  const [items, setItems] = useState(null);
  const [styles, setStyles] = useState(null);
  const [editing, setEditing] = useState(null);
  const [note, setNote] = useState("");
  const receipt = shaped?.memories || [];
  const load = useCallback(async () => {
    setItems(receipt.length ? (await ask(bridge, "memoryAction", { op: "used", items: receipt })).items || [] : []);
    const found = await ask(bridge, "answerStyles", { op: "list", chat: "current" });
    if (found.ok) setStyles(found);
  }, [bridge, JSON.stringify(receipt)]);
  useEffect(() => { load(); }, [load]);
  const act = async (args, said) => {
    const done = await ask(bridge, "memoryAction", args);
    setNote(done.ok ? said : done.error || "That could not be saved.");
    setEditing(null);
    load();
  };
  const forget = async (item) => {
    if (!await confirmDialog("It will no longer be used in any chat.", { title: "Forget this memory?", confirmLabel: "Forget", danger: true })) return;
    await call(bridge, "deleteMemory", item.id);
    setNote("Forgotten.");
    load();
  };
  const profile = shaped?.profile || {};
  return <Dialog.Root open onOpenChange={(open) => { if (!open) onClose(); }}><Dialog.Portal>
    <Dialog.Backdrop className="dialog-overlay" />
    <Dialog.Popup className="response-drawer answer-shape">
      <header><Dialog.Title>What shaped this answer</Dialog.Title><Dialog.Close className="icon-button" aria-label="Close"><X size={18} /></Dialog.Close></header>
      <Dialog.Description>Besides your message and this chat, the model was given this.</Dialog.Description>
      <section className="response-details">
        <h3 className="pref-group">Answer style</h3>
        <p><strong>{profile.name || "Standard"}</strong>{shaped?.situation ? ` · ${SITUATIONS[shaped.situation] || ""}` : ""}</p>
        {(profile.lines || []).length > 0 && <ul>{profile.lines.map((line) => <li key={line}>{line}</li>)}</ul>}
        {styles && <label className="inspector-style">Style for this chat <SelectField aria-label="Style for this chat" value={styles.own || ""} onChange={async (e) => { const done = await ask(bridge, "answerStyles", { op: "choose", chat: "current", id: e.target.value }); if (done.ok) { setStyles(done); setNote("Used from your next message."); } else setNote(done.error); }}>
          <option value="">{`Default (${styles.styles.find((s) => s.id === styles.default)?.name || "Standard"})`}</option>
          {styles.styles.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
        </SelectField></label>}
        {coverage?.length > 0 && <FilesRead coverage={coverage} check={check} />}
        <h3 className="pref-group">Memories</h3>
        {items === null && <p role="status">Reading…</p>}
        {items?.length === 0 && <p>No saved memory was used.</p>}
        {items?.map((item) => <div key={item.id} className="memory-item inspector-memory">
          {item.forgotten ? <div className="memory-text memory-empty">A memory that has since been forgotten.</div> : <>
            {editing?.id === item.id
              ? <input className="memory-input" aria-label="Correct this memory" autoFocus value={editing.text} onChange={(e) => setEditing({ id: item.id, text: e.target.value })} onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); act({ op: "correct", ...editing }, "Corrected for every chat."); } if (e.key === "Escape") { e.stopPropagation(); setEditing(null); } }} />
              : <div className="memory-text">{item.text}{item.corrected && <span className="memory-badge"> · corrected since this answer</span>}{item.hidden && <span className="memory-badge"> · not used in this chat</span>}</div>}
            <div className="inspector-actions">
              <button type="button" className="text-button" onClick={() => act({ op: item.hidden ? "show" : "hide", id: item.id }, item.hidden ? "Used in this chat again." : "Not used in this chat any more.")}>{item.hidden ? "Use here again" : "Not in this chat"}</button>
              <button type="button" className="text-button" onClick={() => setEditing({ id: item.id, text: item.text })}>Correct</button>
              <button type="button" className="text-button" onClick={() => forget(item)}>Forget</button>
            </div></>}
        </div>)}
        {shaped?.project?.name && <><h3 className="pref-group">Project</h3><p>The instructions and notes of “{shaped.project.name}”.</p></>}
        {note && <p role="status">{note}</p>}
      </section>
    </Dialog.Popup>
  </Dialog.Portal></Dialog.Root>;
}

const sentence = (choice) => choice.charAt(0).toUpperCase() + choice.slice(1);

export function AnswerStyles({ bridge }) {
  const [data, setData] = useState(null);
  const [draft, setDraft] = useState(null);
  const [wish, setWish] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const run = useCallback(async (args) => {
    const result = await ask(bridge, "answerStyles", args);
    if (result.ok) { setData(result); setError(""); } else setError(result.error || "The style could not be saved.");
    return result;
  }, [bridge]);
  useEffect(() => { if (bridge?.answerStyles) run({ op: "list" }); }, [bridge, run]);
  if (!data) return null;
  const current = data.styles.find((s) => s.id === data.default) || data.styles[0];
  const describe = async () => {
    setBusy(true); setError("");
    try { const made = (await workspaceCall(bridge, "styleDescribe", { text: wish })).value; setDraft({ id: "", memory: true, ...made }); }
    catch (problem) { setError(problem.message); }
    setBusy(false);
  };
  const set = (field, value) => setDraft((d) => ({ ...d, spec: { ...d.spec, [field]: value } }));
  return <div className="answer-styles">
    <div className="settings-row"><div><span className="field-label">Answer style</span><small>How answers are written in every chat. One chat can have its own: “…” under an answer, then What shaped this answer.</small></div>
      <SelectField aria-label="Answer style" value={data.default} onChange={(e) => { setDraft(null); run({ op: "default", id: e.target.value }); }}>{data.styles.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}</SelectField></div>
    {!draft && <div className="answer-style-tools">
      {current.id !== "standard" && <button type="button" className="text-button" onClick={() => setDraft({ ...current })}>Change “{current.name}”</button>}
      <button type="button" className="text-button" onClick={() => setDraft({ id: "", name: "", memory: true, spec: { ...current.spec } })}>New style</button>
    </div>}
    {draft && <form className="answer-style-form" onSubmit={async (e) => { e.preventDefault(); const saved = await run({ op: "save", ...draft }); if (saved.ok) { await run({ op: "default", id: saved.id }); setDraft(null); setWish(""); } }}>
      {!draft.id && <div className="memory-form"><input className="memory-input" aria-label="Describe the style" value={wish} onChange={(e) => setWish(e.target.value)} placeholder="Describe it: friendly but short, question my assumptions…" />
        <button type="button" className="secondary-button" disabled={busy || !wish.trim()} onClick={describe}>{busy ? <><LoaderCircle size={14} className="spin" /> Reading</> : "Fill in"}</button></div>}
      <label>Name <input className="memory-input" aria-label="Style name" value={draft.name} maxLength={40} onChange={(e) => setDraft({ ...draft, name: e.target.value })} /></label>
      {data.fields.map((f) => <label key={f.id}>{f.label} <SelectField aria-label={f.label} value={draft.spec[f.id]} onChange={(e) => set(f.id, e.target.value)}>{f.choices.map((c) => <option key={c} value={c}>{sentence(c)}</option>)}</SelectField></label>)}
      <label>Anything else <input className="memory-input" aria-label="Anything else" value={draft.spec.extra || ""} maxLength={data.extraLimit} placeholder="Style only, for example: show code before prose" onChange={(e) => set("extra", e.target.value)} /></label>
      <label className="answer-style-memory"><input type="checkbox" checked={draft.memory !== false} onChange={(e) => setDraft({ ...draft, memory: e.target.checked })} /> Use my saved memories with this style</label>
      <div className="answer-style-tools">
        <button type="submit" className="primary-button" disabled={!draft.name.trim()}>Save</button>
        <button type="button" className="text-button" onClick={() => setDraft(null)}>Cancel</button>
        {draft.id && <button type="button" className="text-button" onClick={async () => { await run({ op: "delete", id: draft.id }); setDraft(null); }}>Delete or reset</button>}
      </div>
    </form>}
    {error && <p role="alert">{error}</p>}
  </div>;
}
