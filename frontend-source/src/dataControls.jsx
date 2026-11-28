import React, { useCallback, useEffect, useState } from "react";
import { Archive, ArchiveRestore, FolderOpen, MessageSquare } from "lucide-react";
import { desktopCall } from "./dataAccess.js";
import { confirmDialog } from "./appDialogs.jsx";
import { showToast } from "./product.jsx";

// Settings › Data controls (2026-11-28): real sizes on disk, archived chats, and whole-history actions.
// Every destructive action says what it removes and whether it can be undone before it runs.

const parse = (value, fallback = {}) => { try { return JSON.parse(value) ?? fallback; } catch { return fallback; } };
const call = (bridge, method, ...args) => desktopCall(bridge, method, ...args).catch(() => null);

export function formatBytes(bytes) {
  const n = Number(bytes) || 0;
  if (n < 1024) return `${n} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = n / 1024, unit = 0;
  while (value >= 1024 && unit < units.length - 1) { value /= 1024; unit += 1; }
  return `${value >= 100 ? Math.round(value) : value.toFixed(1)} ${units[unit]}`;
}

const PLACE_HINTS = {
  conversations: "Messages, titles and settings in one local database.",
  images: "Pictures you created or edited.",
  thumbnails: "Small copies for the Library grid.",
  attachments: "Files you added to chats.",
  speech: "Spoken replies kept for instant replay. Safe to clear.",
  editCache: "Working copies for image edits.",
  logs: "Local diagnostics. No chat text.",
  backups: "Backups of your conversations.",
  models: "Model files. Not counted in the total.",
};

function Row({ label, hint, children }) {
  return <div className="pref-row"><div className="pref-text"><span className="pref-label">{label}</span>{hint && <small>{hint}</small>}</div><div className="pref-control">{children}</div></div>;
}

export function StorageUsage({ bridge }) {
  const [usage, setUsage] = useState(null), [working, setWorking] = useState(false);
  const refresh = useCallback(async () => { const r = parse(await call(bridge, "getStorageUsage"), null); setUsage(r?.ok ? r : { ok: false }); }, [bridge]);
  useEffect(() => { refresh(); }, [refresh]);
  const clearSpeech = async () => {
    setWorking(true);
    const r = parse(await call(bridge, "clearSpeechCache"));
    setWorking(false);
    showToast(r.ok ? `Voice cache cleared · ${formatBytes(r.freed)} freed` : (r.error || "The voice cache could not be cleared."));
    refresh();
  };
  const open = async key => { const r = parse(await call(bridge, "openDataFolder", key)); if (!r.ok) showToast(r.error || "The folder could not be opened."); };
  if (!usage) return <div className="storage-usage" aria-busy="true"><p className="field-hint">Measuring local data…</p></div>;
  if (!usage.ok) return <div className="storage-usage"><p className="field-hint">Storage use is unavailable right now.</p><button type="button" className="secondary-button" onClick={refresh}>Try again</button></div>;
  const places = usage.places || [];
  const counted = places.filter(p => p.key !== "models");
  const largest = Math.max(1, ...counted.map(p => p.bytes));
  return <div className="storage-usage">
    <div className="storage-summary">
      <div><span className="storage-total">{formatBytes(usage.total)}</span><small>used by Offline Studio data</small></div>
      {usage.capacity > 0 && <small>{formatBytes(usage.free)} free of {formatBytes(usage.capacity)} on this drive</small>}
    </div>
    <ul className="storage-list" aria-label="Storage by kind">
      {places.map(place => <li key={place.key} className="storage-row">
        <div className="storage-text">
          <span className="pref-label">{place.label}</span>
          <small>{PLACE_HINTS[place.key]}</small>
          {place.key !== "models" && <span className="storage-bar" aria-hidden="true"><i style={{ width: `${Math.max(place.bytes ? 2 : 0, Math.round(place.bytes / largest * 100))}%` }} /></span>}
        </div>
        <span className="storage-size">{formatBytes(place.bytes)}</span>
        <div className="storage-actions">
          {place.key === "speech" && <button type="button" className="secondary-button" disabled={working || !place.bytes} onClick={clearSpeech}>Clear</button>}
          <button type="button" className="icon-button" disabled={!place.exists} onClick={() => open(place.key)} aria-label={`Open the ${place.label.toLowerCase()} folder`} title="Open folder"><FolderOpen size={15} /></button>
        </div>
      </li>)}
    </ul>
  </div>;
}

export function ArchivedChats({ bridge, onOpenChat }) {
  const [chats, setChats] = useState(null);
  const refresh = useCallback(async () => {
    const rows = parse(await call(bridge, "getChats"), []);
    setChats((Array.isArray(rows) ? rows : []).filter(c => c.archived).sort((a, b) => (b.updated || 0) - (a.updated || 0)));
  }, [bridge]);
  useEffect(() => {
    refresh();
    const onHistory = () => refresh();
    bridge?.historyChanged?.connect?.(onHistory);
    return () => bridge?.historyChanged?.disconnect?.(onHistory);
  }, [bridge, refresh]);
  const restore = async ids => {
    const r = parse(await call(bridge, "archiveChats", JSON.stringify(ids), false));
    if (!r.ok) showToast(r.error || "Could not restore."); else showToast(ids.length === 1 ? "Chat restored to Recents" : `${r.count} chats restored to Recents`);
    refresh();
  };
  if (!chats) return <p className="field-hint">Loading archived chats…</p>;
  if (!chats.length) return <div className="archived-empty"><Archive size={16} aria-hidden="true" /><span>No archived chats. Choose Archive from a chat’s menu to tidy Recents without deleting anything.</span></div>;
  return <div className="archived-chats">
    <div className="archived-head"><small>{chats.length} archived {chats.length === 1 ? "chat" : "chats"} · kept in full, hidden from Recents</small>{chats.length > 1 && <button type="button" className="secondary-button" onClick={() => restore(chats.map(c => c.id))}>Restore all</button>}</div>
    <ul className="archived-list" aria-label="Archived chats">
      {chats.map(chat => <li key={chat.id} className="archived-row">
        <MessageSquare size={15} aria-hidden="true" />
        <button type="button" className="archived-title" onClick={() => onOpenChat?.(chat.id)} title="Open this chat">{chat.title || "Untitled chat"}</button>
        <button type="button" className="icon-button" onClick={() => restore([chat.id])} aria-label={`Restore ${chat.title || "chat"} to Recents`} title="Restore to Recents"><ArchiveRestore size={15} /></button>
      </li>)}
    </ul>
  </div>;
}

export function DataActions({ bridge, busy }) {
  const [working, setWorking] = useState("");
  const [counts, setCounts] = useState({ chats: 0, trash: 0 });
  const refresh = useCallback(async () => {
    const chats = parse(await call(bridge, "getChats"), []), trash = parse(await call(bridge, "getTrashedChats"), []);
    setCounts({ chats: (Array.isArray(chats) ? chats : []).filter(c => !c.empty).length, trash: Array.isArray(trash) ? trash.length : 0 });
  }, [bridge]);
  useEffect(() => {
    refresh();
    const onHistory = () => refresh();
    bridge?.historyChanged?.connect?.(onHistory);
    return () => bridge?.historyChanged?.disconnect?.(onHistory);
  }, [bridge, refresh]);
  const run = async (key, task) => { setWorking(key); try { await task(); } finally { setWorking(""); refresh(); } };
  const allIds = async () => (parse(await call(bridge, "getChats"), []) || []).filter(c => !c.empty).map(c => c.id);
  const exportAll = () => run("export", async () => {
    const ids = await allIds();
    if (!ids.length) { showToast("There are no conversations to export."); return; }
    const r = parse(await call(bridge, "exportChats", JSON.stringify(ids)));
    if (r.ok) showToast(`Exported ${ids.length} ${ids.length === 1 ? "conversation" : "conversations"}`);
    else if (r.error && !r.cancelled) showToast(r.error);
  });
  const deleteAll = () => run("delete", async () => {
    const ids = await allIds();
    if (!ids.length) return;
    if (!(await confirmDialog(`All ${ids.length} conversations, including archived ones, move to Recently deleted. You can restore them from there until you empty it. Images and attachment files stay.`, { title: "Delete all conversations?", confirmLabel: "Delete all", danger: true }))) return;
    const r = parse(await call(bridge, "manageChats", JSON.stringify(ids), false));
    showToast(r.ok ? `${r.count} conversations moved to Recently deleted` : (r.error || "Could not delete conversations."));
  });
  const emptyTrash = () => run("empty", async () => {
    if (!counts.trash) return;
    if (!(await confirmDialog(`${counts.trash} ${counts.trash === 1 ? "conversation" : "conversations"} will be erased from this computer. This cannot be undone. Images and attachment files stay.`, { title: "Empty Recently deleted?", confirmLabel: "Erase permanently", danger: true }))) return;
    const r = parse(await call(bridge, "emptyTrash"));
    showToast(r.ok ? `${r.count} ${r.count === 1 ? "conversation" : "conversations"} erased` : (r.error || "Could not empty Recently deleted."));
  });
  return <>
    <Row label="Export all conversations" hint="Save every chat as Markdown, text, JSON, PDF or a ZIP archive.">
      <button type="button" className="secondary-button" disabled={!!working || !counts.chats} onClick={exportAll}>{working === "export" ? "Exporting…" : "Export"}</button>
    </Row>
    <Row label="Delete all conversations" hint="Moves every chat to Recently deleted, where it can be restored.">
      <button type="button" className="secondary-button danger-outline" disabled={busy || !!working || !counts.chats} onClick={deleteAll}>Delete all</button>
    </Row>
    <Row label="Empty Recently deleted" hint={counts.trash ? `${counts.trash} ${counts.trash === 1 ? "conversation" : "conversations"} waiting. Erasing cannot be undone.` : "Nothing waiting to be erased."}>
      <button type="button" className="secondary-button danger-outline" disabled={busy || !!working || !counts.trash} onClick={emptyTrash}>Empty</button>
    </Row>
  </>;
}

export function DataControls({ bridge, busy, onOpenChat }) {
  return <section className="settings-section data-controls">
    <div className="pref-list">
      <h3 className="pref-group">Storage</h3>
      <StorageUsage bridge={bridge} />
      <h3 className="pref-group">Archived chats</h3>
      <ArchivedChats bridge={bridge} onOpenChat={onOpenChat} />
      <h3 className="pref-group">Conversations</h3>
      <DataActions bridge={bridge} busy={busy} />
    </div>
  </section>;
}
