// Global keyboard shortcuts: Ctrl/Cmd+K (command palette), ? (this list), g then a key (go to a page).
// Single keys are ignored while typing in a field or the code editor; Ctrl/Cmd+K works everywhere.
import { useEffect } from "react";

export type ShortcutHandlers = {
  palette: () => void;
  help: () => void;
  go: (key: string) => boolean;
};

const CHORD_MS = 1200;

export function isTyping(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable || target.closest(".cm-editor")) return true;
  return ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName);
}

export function useShortcuts(handlers: ShortcutHandlers) {
  useEffect(() => {
    let chordUntil = 0;
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "k") {
        e.preventDefault();
        e.stopPropagation(); // not the code editor's own Ctrl+K
        handlers.palette();
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || e.defaultPrevented || isTyping(e.target)) return;
      if (document.querySelector("[aria-modal='true']")) return; // a dialog handles its own keys
      if (Date.now() < chordUntil) {
        chordUntil = 0;
        if (handlers.go(e.key.toLowerCase())) e.preventDefault();
        return;
      }
      if (e.key === "g") chordUntil = Date.now() + CHORD_MS;
      else if (e.key === "?") {
        e.preventDefault();
        handlers.help();
      }
    };
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, [handlers]);
}
