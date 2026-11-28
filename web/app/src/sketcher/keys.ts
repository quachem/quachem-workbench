// The keys of the 2D sketcher, shown beside it and in the ? help. The first three and the last are
// Ketcher's own bindings, read from ketcher-react 3.21 (dist/index.js: toolActions hand,
// select-rectangle and erase, and the undo and redo actions); the workbench does not change them.
// The middle mouse button is the workbench's addition (src/sketcher/main.tsx).
export interface SketcherKey { keys: string; description: string }

export const SKETCHER_KEYS: readonly SketcherKey[] = [
  { keys: "Escape or Shift+Tab", description: "select tool" },
  { keys: "Delete or Backspace", description: "erase" },
  { keys: "Ctrl+Alt+H", description: "hand tool (pan)" },
  { keys: "Middle mouse button", description: "pan without changing tool" },
  { keys: "Ctrl+Z and Ctrl+Y", description: "undo and redo" },
];
