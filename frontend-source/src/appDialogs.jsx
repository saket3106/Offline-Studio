/* In-app confirm / prompt dialogs (2026-11-28) in place of the browser's grey window.confirm / window.prompt boxes.
   confirmDialog(...) and promptDialog(...) return promises; <AppDialogHost/> (mounted once by the app) shows them.
   Without a mounted host (isolated component tests) they fall back to the browser dialogs. */
import React, { useEffect, useRef, useState } from "react";
import { onDismiss } from "./dialogDismiss.js";
import { Dialog } from "@base-ui/react/dialog";

let host = null;
const queue = [];

function ask(request) {
  if (!host) {
    if (request.kind === "prompt") return Promise.resolve(window.prompt?.(request.message, request.value ?? "") ?? null);
    return Promise.resolve(!!window.confirm?.(request.message));
  }
  return new Promise(resolve => { queue.push({ ...request, resolve }); host(); });
}

/** Ask a yes/no question. Resolves true only when the confirm button is pressed. */
export function confirmDialog(message, { title = "Are you sure?", confirmLabel = "Continue", cancelLabel = "Cancel", danger = false } = {}) {
  return ask({ kind: "confirm", message, title, confirmLabel, cancelLabel, danger });
}

/** Ask for one line of text. Resolves the text, or null when cancelled. */
export function promptDialog(message, value = "", { title = "Rename", confirmLabel = "Save", cancelLabel = "Cancel", maxLength = 120 } = {}) {
  return ask({ kind: "prompt", message, value, title, confirmLabel, cancelLabel, maxLength });
}

export function AppDialogHost() {
  const [current, setCurrent] = useState(null);
  const [text, setText] = useState("");
  const inputRef = useRef(null);
  useEffect(() => {
    const next = () => setCurrent(cur => {
      if (cur) return cur;
      const item = queue.shift() || null;
      if (item?.kind === "prompt") setText(String(item.value ?? ""));
      return item;
    });
    host = next;
    next();
    return () => { if (host === next) host = null; };
  }, []);
  useEffect(() => {
    if (current?.kind === "prompt") requestAnimationFrame(() => { inputRef.current?.focus(); inputRef.current?.select(); });
  }, [current]);

  const settle = (answer) => {
    if (!current) return;
    current.resolve(answer);
    setCurrent(null);
    setTimeout(() => host?.(), 0);
  };
  const accept = () => settle(current?.kind === "prompt" ? (text.trim() ? text.trim() : null) : true);
  const cancel = () => settle(current?.kind === "prompt" ? null : false);

  return <Dialog.Root open={!!current} onOpenChange={onDismiss(() => cancel(), { outside: false })}>
    <Dialog.Portal>
      <Dialog.Backdrop className="dialog-overlay" />
      <Dialog.Popup className="app-confirm-dialog" role={current?.kind === "confirm" ? "alertdialog" : "dialog"}>
        {current && <form onSubmit={e => { e.preventDefault(); accept(); }}>
          <Dialog.Title className="app-confirm-title">{current.title}</Dialog.Title>
          <Dialog.Description className="app-confirm-text">{current.message}</Dialog.Description>
          {current.kind === "prompt" && <input ref={inputRef} className="app-confirm-input" type="text" aria-label={current.title} value={text} maxLength={current.maxLength} onChange={e => setText(e.target.value)} />}
          <div className="app-confirm-actions">
            <button type="button" className="app-confirm-cancel" onClick={cancel}>{current.cancelLabel}</button>
            <button type="submit" className={"app-confirm-ok" + (current.danger ? " is-danger" : "")} disabled={current.kind === "prompt" && !text.trim()} autoFocus={current.kind === "confirm"}>{current.confirmLabel}</button>
          </div>
        </form>}
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
