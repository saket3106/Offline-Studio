// Keeps a conditionally rendered menu mounted for a short exit animation after it closes.
// While `closing` the element gets .is-closing (parity.css plays parity-menu-out) and is inert, so a click during the
// fade can't hit a closing item. Under reduced motion the element unmounts at once.
import { useEffect, useState } from "react";

export const EXIT_MS = 160;

const reduced = () => (typeof document !== "undefined" && document.documentElement?.dataset?.motion === "reduced")
  || (typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches);

export function usePresence(open, ms = EXIT_MS) {
  const [shown, setShown] = useState(open);
  useEffect(() => {
    if (open) { setShown(true); return undefined; }
    if (reduced()) { setShown(false); return undefined; }
    const timer = setTimeout(() => setShown(false), ms);
    return () => clearTimeout(timer);
  }, [open, ms]);
  const closing = !open && shown;
  // inert alone: it already hides the menu from assistive technology, and moves focus out instead of the
  // browser refusing aria-hidden over a focused item (diagnostics warning, 2026-12-13).
  return { mounted: open || shown, closing, props: closing ? { inert: true } : {} };
}

// A dialog or menu that is open now. One that is only animating out (.is-closing here, data-closed from the dialog
// library) no longer owns the keyboard, so a shortcut pressed right after closing it is not lost.
const CLOSING = ':not(.is-closing, .is-closing *, [data-closed], [data-closed] *)';
export const OPEN_LAYER = `[role="dialog"]${CLOSING}, [role="menu"]${CLOSING}`;
