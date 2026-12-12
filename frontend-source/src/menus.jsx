import React, { useEffect, useRef, useState } from "react";
import { onDismiss } from "./dialogDismiss.js";
import { Menubar } from "@base-ui/react/menubar";
import { Menu } from "@base-ui/react/menu";
import { Dialog } from "@base-ui/react/dialog";
import { Check, ChevronRight, X } from "lucide-react";

// §13 window menus: File / Edit / View / Help. The bar stays out of the way and appears when Alt is pressed and
// released on its own (as in Windows apps without a visible menu bar), or from the topbar Menu button.

// Pure model of the menus so it can be tested without rendering. `cmd` names a command the shell provides.
export function menuModel({ theme = "dark" } = {}) {
  return [
    ["File", [
      ["New chat", "newChat", "Ctrl+N"],
      ["New temporary chat", "newTemporary", "Ctrl+Shift+N"],
      ["New project…", "newProject", "Ctrl+Shift+P"],
      ["New image", "newImage", "Ctrl+Shift+I"],
      "-",
      ["Open folder…", "openFolder"],
      ["Import…", "importData"],
      ["Export conversation", "exportConversation", "Ctrl+E"],
      "-",
      ["Close", "closeChat", "Ctrl+W"],
      ["Quit", "quit", "Ctrl+Q"],
    ]],
    ["Edit", [
      ["Undo", "undo", "Ctrl+Z"],
      ["Redo", "redo", "Ctrl+Y"],
      "-",
      ["Cut", "cut", "Ctrl+X"],
      ["Copy", "copy", "Ctrl+C"],
      ["Paste", "paste", "Ctrl+V"],
      ["Delete", "delete", "Del"],
      ["Select all", "selectAll", "Ctrl+A"],
      "-",
      ["Find…", "find", "Ctrl+F"],
      ["Settings…", "settings", "Ctrl+,"],
    ]],
    ["View", [
      ["Toggle sidebar", "toggleSidebar", "Ctrl+B"],
      ["Toggle side panel", "toggleSidePanel", "Ctrl+Shift+B"],
      ["Toggle status bar", "toggleStatusBar"],
      ["Command palette", "commandPalette", "Ctrl+K"],
      "-",
      ["Back", "back", "Alt+←"],
      ["Forward", "forward", "Alt+→"],
      ["Previous chat", "previousChat", "Ctrl+Shift+["],
      ["Next chat", "nextChat", "Ctrl+Shift+]"],
      "-",
      ["Zoom in", "zoomIn", "Ctrl+="],
      ["Zoom out", "zoomOut", "Ctrl+-"],
      ["Actual size", "zoomReset", "Ctrl+0"],
      ["Toggle full screen", "fullScreen", "F11"],
      "-",
      ["Theme", [
        ["Black", "themeDark", "", theme === "dark"],
        ["Paper", "themeLight", "", theme === "light"],
        "-",
        ["Switch theme", "toggleTheme", "Ctrl+Shift+T"],
      ]],
    ]],
    ["Help", [
      ["Documentation", "helpDocs"],
      ["Keyboard shortcuts", "shortcuts", "Ctrl+/"],
      ["Welcome tour", "welcome"],
      ["What’s new", "helpNew"],
      ["Troubleshooting", "helpTroubleshoot"],
      ["System status", "systemStatus"],
      "-",
      ["Send feedback", "helpFeedback"],
      ["Check for updates", "helpUpdates"],
      ["About Offline Studio", "about"],
    ]],
  ];
}

const isMenuKeyAlone = (e) => e.key === "Alt" && !e.ctrlKey && !e.shiftKey && !e.metaKey;

function Items({ items, run }) {
  return items.map((item, i) => {
    if (item === "-") return <Menu.Separator key={"sep" + i} className="menu-separator" />;
    const [label, cmd, hint, checked] = item;
    if (Array.isArray(cmd)) return <Menu.SubmenuRoot key={label}>
      <Menu.SubmenuTrigger className="submenu-trigger app-menu-item"><span className="app-menu-label">{label}</span><ChevronRight size={14} className="submenu-chevron" aria-hidden="true" /></Menu.SubmenuTrigger>
      <Menu.Portal><Menu.Positioner side="right" align="start" sideOffset={4} collisionPadding={8} className="action-menu-positioner app-menu-positioner"><Menu.Popup className="action-menu-popup app-menu-popup" aria-label={label}>
        <Items items={cmd} run={run} />
      </Menu.Popup></Menu.Positioner></Menu.Portal>
    </Menu.SubmenuRoot>;
    const body = <>
      <span className="app-menu-check" aria-hidden="true">{checked ? <Check size={13} /> : null}</span>
      <span className="app-menu-label">{label}</span>{hint && <kbd className="app-menu-hint">{hint}</kbd>}
    </>;
    if (checked === undefined) return <Menu.Item key={label} className="app-menu-item" onClick={() => run(cmd)}>{body}</Menu.Item>;
    return <Menu.CheckboxItem key={label} className="app-menu-item" checked={!!checked} closeOnClick onClick={() => run(cmd)}>{body}</Menu.CheckboxItem>;
  });
}

export function AppMenuBar({ commands, theme }) {
  const [shown, setShown] = useState(false);
  const bar = useRef(null);
  const altAlone = useRef(false);
  useEffect(() => {
    const down = (e) => { altAlone.current = isMenuKeyAlone(e) && !e.repeat ? true : (e.key === "Alt" ? altAlone.current : false); };
    const up = (e) => {
      if (e.key !== "Alt" || !altAlone.current) return;
      altAlone.current = false;
      if (document.querySelector('[role="dialog"]')) return;
      e.preventDefault();
      setShown(open => {
        const next = !open;
        if (next) requestAnimationFrame(() => bar.current?.querySelector("[role=menuitem], button")?.focus());
        return next;
      });
    };
    const open = () => { setShown(true); requestAnimationFrame(() => bar.current?.querySelector("button")?.click()); };
    window.addEventListener("keydown", down, true);
    window.addEventListener("keyup", up, true);
    window.addEventListener("studio:app-menu", open);
    return () => { window.removeEventListener("keydown", down, true); window.removeEventListener("keyup", up, true); window.removeEventListener("studio:app-menu", open); };
  }, []);
  const run = (cmd) => { setShown(false); requestAnimationFrame(() => commands?.[cmd]?.()); };
  if (!shown) return null;
  return <div className="app-menubar-wrap" ref={bar}
    onKeyDown={(e) => { if (e.key === "Escape" && !document.querySelector(".app-menu-popup")) { e.preventDefault(); setShown(false); } }}
    onBlur={(e) => { if (!e.currentTarget.contains(e.relatedTarget) && !e.relatedTarget?.closest?.(".app-menu-popup")) setTimeout(() => { if (!document.querySelector(".app-menu-popup")) setShown(false); }, 0); }}>
    <Menubar className="app-menubar" aria-label="Application menu" loopFocus>
      {menuModel({ theme }).map(([name, items]) => <Menu.Root key={name}>
        <Menu.Trigger className="app-menubar-trigger">{name}</Menu.Trigger>
        <Menu.Portal><Menu.Positioner side="bottom" align="start" sideOffset={4} collisionPadding={8} className="action-menu-positioner app-menu-positioner"><Menu.Popup className="action-menu-popup app-menu-popup" aria-label={name}>
          <Items items={items} run={run} />
        </Menu.Popup></Menu.Positioner></Menu.Portal>
      </Menu.Root>)}
    </Menubar>
    <button type="button" className="app-menubar-close" onClick={() => setShown(false)} aria-label="Hide menu bar" title="Hide menu bar (Alt)"><X size={14} /></button>
  </div>;
}

// Help topics shown inside the app: nothing here reaches the internet.
export const HELP_TOPICS = {
  docs: ["Documentation", [
    ["Chats", "Every conversation stays in a local database on this computer. Edit any message you sent to try a different version; ‹ › switches between versions."],
    ["Attachments", "Drop files anywhere on the window, pick them with +, or paste a picture. Pastes over 2,000 characters become a Pasted text attachment."],
    ["Projects", "Group chats, documents and instructions in a project from the sidebar or File › New project…."],
    ["Side panel", "Ctrl+Shift+B shows this chat’s code, sources and files beside the conversation."],
    ["Privacy", "Answers come from models on this computer. The web is used only when a question needs current facts and Internet access allows it, and every source is listed."],
  ]],
  new: ["What’s new", [
    ["Message versions", "Edit and resend any message, or regenerate, and keep every version."],
    ["Regenerate menu", "Try again, use a different local model, or ask for a shorter or longer answer."],
    ["Code, tables and math", "Code blocks with line numbers and Download, table copy as Markdown or CSV, and offline math typesetting."],
    ["Composer", "Window-wide drop target, attachment chips with size and progress, and ↑ to edit your last message."],
    ["Menus", "File, Edit, View and Help menus — press Alt."],
  ]],
  troubleshoot: ["Troubleshooting", [
    ["An answer is slow or stops", "Open Help › System status to see the loaded model and free memory. Smaller models answer faster on this computer."],
    ["A model will not load", "Settings › Models shows each model file and why it cannot be selected."],
    ["Web answers are missing", "Check Internet access in the + menu. With Never, the app does not connect to the internet at all."],
    ["Something looks wrong", "Actual size (Ctrl+0) resets zoom; Ctrl+Shift+T switches between Black and Paper."],
  ]],
  feedback: ["Send feedback", [
    ["Stays on this computer", "Offline Studio has no account and sends nothing. Use 👍 / 👎 under an answer: ratings are saved locally and kept across restarts."],
  ]],
  updates: ["Check for updates", [
    ["Only when you ask", "Settings ▸ Desktop & startup ▸ Check now asks GitHub whether a newer version is out. Turn on Check automatically for a daily check; it is off by default, so nothing goes online unless you choose."],
    ["Installing", "Download the new installer from the release page and run it. Your chats, settings and models are kept."],
  ]],
};

export function HelpDialog({ topic, onClose, onAction }) {
  const entry = topic ? HELP_TOPICS[topic] : null;
  return <Dialog.Root open={!!entry} onOpenChange={onDismiss(() => onClose())}>
    <Dialog.Portal>
      <Dialog.Backdrop className="dialog-overlay" />
      <Dialog.Popup className="command-dialog help-dialog">
        <header><Dialog.Title>{entry?.[0]}</Dialog.Title><Dialog.Close className="icon-button" aria-label="Close"><X size={18} /></Dialog.Close></header>
        <dl className="help-list">{entry?.[1].map(([term, text]) => <div key={term}><dt>{term}</dt><dd>{text}</dd></div>)}</dl>
        {topic === "troubleshoot" && <div className="help-actions"><button type="button" className="secondary-button" onClick={() => { onClose(); onAction?.("systemStatus"); }}>Open system status</button></div>}
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}
