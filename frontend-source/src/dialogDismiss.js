// Base UI closes a dialog when focus leaves it (switching to another window: alt-tab, a notification, another app
// starting) and on a press outside it. Switching windows is never a choice, so no dialog acts on it; a dialog that
// decides something or holds typed input also stays open on a stray click outside (1.3.0 download test, 2026-12-12:
// the first-run welcome saved "done" before anyone saw it; an agent approval would have been denied the same way).
const SWITCHED_AWAY = new Set(["focus-out"]);
const SWITCHED_AWAY_OR_OUTSIDE = new Set(["focus-out", "outside-press"]);

/** onOpenChange for a Dialog.Root: `close(details)` runs only for a real dismissal (Escape, a close button, …).
 *  outside: false also keeps the dialog open on a press outside it. */
export function onDismiss(close, { outside = true } = {}) {
  const ignored = outside ? SWITCHED_AWAY : SWITCHED_AWAY_OR_OUTSIDE;
  return (open, details) => {
    if (open) return;
    if (ignored.has(details?.reason)) {
      details?.cancel?.();
      return;
    }
    close(details);
  };
}

/** True when a close request only came from switching windows (for handlers that also receive open: true). */
export const switchedAway = (details) => SWITCHED_AWAY.has(details?.reason);
