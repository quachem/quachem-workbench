// Keyboard shortcuts for the whole window. Two-key sequences start with "g" (go to), as in
// many desktop and web tools; single keys act at once. Shortcuts never fire while the
// researcher types in a field.

export interface Shortcut {
  keys: string; // "g j", "n", "?", "/"
  description: string;
  to?: string; // a route to open
  action?: "help" | "search";
}

export const SHORTCUTS: Shortcut[] = [
  { keys: "g p", description: "Go to projects", to: "/projects" },
  { keys: "g j", description: "Go to jobs", to: "/jobs" },
  { keys: "g a", description: "Go to approvals", to: "/approvals" },
  { keys: "g t", description: "Go to targets and queues", to: "/targets" },
  { keys: "g s", description: "Go to settings", to: "/settings" },
  { keys: "n", description: "New job", to: "/submit" },
  { keys: "/", description: "Search the job list", action: "search" },
  { keys: "?", description: "Show the keyboard shortcuts", action: "help" },
];

export const TABLE_KEYS = [
  { keys: "Up, Down", description: "Move between rows of a table" },
  { keys: "Home, End", description: "First or last row" },
  { keys: "Enter", description: "Open the selected row" },
  { keys: "Click a row", description: "Open it" },
  { keys: "Alt+Up, Alt+Down", description: "Move a queued job up or down its queue" },
  { keys: "Escape", description: "Close a dialog or cancel" },
];

export { SKETCHER_KEYS } from "../sketcher/keys";

function typing(target: EventTarget | null): boolean {
  const el = target as HTMLElement | null;
  return !!el && (el.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(el.tagName));
}

/** Returns a keydown handler that runs `run` for each completed shortcut. */
export function shortcutHandler(run: (s: Shortcut) => void, timeoutMs = 1200) {
  let pending: string | null = null;
  let since = 0;
  return (event: KeyboardEvent) => {
    if (event.ctrlKey || event.metaKey || event.altKey || typing(event.target)) return;
    const key = event.key;
    const now = Date.now();
    const sequence = pending !== null && now - since < timeoutMs ? `${pending} ${key}` : key;
    const match = SHORTCUTS.find((s) => s.keys === sequence);
    if (match) {
      event.preventDefault();
      pending = null;
      run(match);
      return;
    }
    if (SHORTCUTS.some((s) => s.keys.startsWith(`${key} `))) {
      pending = key;
      since = now;
    } else {
      pending = null;
    }
  };
}
