// Hotkeys. Each binding maps a key chord to a command line, so a hotkey sends the service the
// same command as typing it. Lines that start with ":" are actions of the window itself.
// Defaults follow common desktop conventions (docs/decisions.md, "Hotkeys"): Ctrl+Z undo,
// Ctrl+Y and Ctrl+Shift+Z redo, Ctrl+A select all, Delete deletes the selection, Escape cancels.
// The service checks a chord typed in `bind` (editor/builtin/interface.py, normalise_chord), and
// chordOf() writes chords in the same form.

export const DEFAULT_BINDINGS: Readonly<Record<string, string>> = {
  "ctrl+z": "undo",
  "ctrl+y": "redo",
  "ctrl+shift+z": "redo",
  "ctrl+a": "select all",
  "ctrl+shift+a": "select none",
  delete: "delete sele",
  escape: ":cancel",
  "?": ":keys",
  "/": ":focus-command-line",
};

export interface KeyLike {
  readonly key: string;
  readonly ctrlKey: boolean;
  readonly metaKey: boolean;
  readonly altKey: boolean;
  readonly shiftKey: boolean;
}

const NAMED: Record<string, string> = {
  " ": "space",
  ArrowUp: "up",
  ArrowDown: "down",
  ArrowLeft: "left",
  ArrowRight: "right",
  Delete: "delete",
  Backspace: "backspace",
  Escape: "escape",
  Enter: "enter",
  Tab: "tab",
};

/**
 * The chord for a key event, for example "ctrl+shift+z". Command (macOS) counts as Ctrl. Shift
 * is named only for letters and named keys, because for symbols it is part of the key ("?").
 */
export function chordOf(event: KeyLike): string {
  const named = NAMED[event.key];
  const key = named ?? event.key.toLowerCase();
  const shiftCounts = named !== undefined || /^[a-z]$/.test(key) || key.length > 1;
  const parts: string[] = [];
  if (event.ctrlKey || event.metaKey) parts.push("ctrl");
  if (event.altKey) parts.push("alt");
  if (event.shiftKey && shiftCounts) parts.push("shift");
  parts.push(key);
  return parts.join("+");
}

export class Keymap {
  private readonly bindings = new Map<string, string>();

  constructor(overrides: Readonly<Record<string, string | null>> = {}) {
    for (const [chord, line] of Object.entries(DEFAULT_BINDINGS)) this.bindings.set(chord, line);
    for (const [chord, line] of Object.entries(overrides)) this.bind(chord, line);
  }

  lookup(chord: string): string | undefined {
    return this.bindings.get(chord);
  }

  /** Binds a chord the service has checked; null removes the binding. */
  bind(chord: string, line: string | null): void {
    if (line === null) this.bindings.delete(chord);
    else this.bindings.set(chord, line);
  }

  entries(): [string, string][] {
    return [...this.bindings.entries()].sort(([a], [b]) => a.localeCompare(b));
  }

  /** The changes from the defaults, which an embedding application can store. */
  overrides(): Record<string, string | null> {
    const out: Record<string, string | null> = {};
    for (const [chord, line] of this.bindings) if (DEFAULT_BINDINGS[chord] !== line) out[chord] = line;
    for (const chord of Object.keys(DEFAULT_BINDINGS)) if (!this.bindings.has(chord)) out[chord] = null;
    return out;
  }
}
