import { useEffect, useRef, useState, type KeyboardEvent, type ReactNode, type RefObject } from "react";

interface Props {
  title: string;
  children: ReactNode;
  confirmLabel: string;
  busy?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
  /** Where focus goes when the dialog closes. Defaults to whatever was focused when it opened —
   * pass this when the opener may have lost focus meanwhile (e.g. it was disabled while loading). */
  returnFocusRef?: RefObject<HTMLElement | null>;
}

const FOCUSABLE = 'a[href], button:not([disabled]), input:not([disabled]), select, textarea, [tabindex]:not([tabindex="-1"])';

/**
 * Modal confirmation for consequential actions.
 * Keyboard: focus starts on Cancel (the safe choice), Tab/Shift+Tab stay inside the dialog,
 * Escape cancels, and focus returns to the element that opened the dialog.
 */
export function ConfirmDialog({ title, children, confirmLabel, busy, onConfirm, onCancel, returnFocusRef }: Props) {
  const dialogRef = useRef<HTMLDivElement>(null);
  const cancelRef = useRef<HTMLButtonElement>(null);
  const latest = useRef({ busy, onCancel });
  latest.current = { busy, onCancel };
  // Captured once, during the first render — before this dialog moves focus anywhere.
  const [opener] = useState(() => returnFocusRef?.current ?? (document.activeElement as HTMLElement | null));
  const restoreTimer = useRef<number | undefined>(undefined);

  useEffect(() => {
    // A pending restore from a previous unmount (React StrictMode remounts effects in dev)
    // must not pull focus out of the dialog that is open now.
    window.clearTimeout(restoreTimer.current);
    cancelRef.current?.focus();
    const onEscape = (e: globalThis.KeyboardEvent) => {
      if (e.key === "Escape" && !latest.current.busy) latest.current.onCancel();
    };
    window.addEventListener("keydown", onEscape);
    return () => {
      window.removeEventListener("keydown", onEscape);
      // Deferred one tick so a button re-enabled in the same update can take focus.
      restoreTimer.current = window.setTimeout(() => opener?.isConnected && opener.focus(), 0);
    };
  }, [opener]);

  const onKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key !== "Tab" || !dialogRef.current) return;
    const items = Array.from(dialogRef.current.querySelectorAll<HTMLElement>(FOCUSABLE));
    if (items.length === 0) return;
    const first = items[0];
    const last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  };

  return (
    <div className="modal-backdrop">
      <div
        ref={dialogRef}
        className="modal"
        role="dialog"
        aria-modal="true"
        aria-labelledby="confirm-title"
        onKeyDown={onKeyDown}
      >
        <h2 id="confirm-title">{title}</h2>
        <div className="modal-body">{children}</div>
        <div className="modal-actions">
          <button ref={cancelRef} className="btn btn-ghost" onClick={onCancel} disabled={busy}>
            Cancel
          </button>
          <button className="btn btn-primary" onClick={onConfirm} disabled={busy}>
            {busy ? "Working…" : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
}
