// The pointer's shape over the 3D view, so the researcher sees what a drag or click will do
// before doing it: turn the view, zoom, pan, move atoms, add to the selection, draw, or set a
// prompt's value. The mouse buttons follow three.js's TrackballControls: the left button turns
// the view, the middle one zooms and the right one pans.

export type Cursor = "grab" | "grabbing" | "move" | "copy" | "pointer" | "crosshair" | "ns-resize" | "zoom-in" | "all-scroll";

export interface CursorInput {
  tool: "select" | "draw";
  /** What the pointer is over. */
  over: "atom" | "bond" | "empty";
  /** Shift or Ctrl (Cmd) is held, which adds to or toggles the selection on a click. */
  modifier: boolean;
  /** A prompt waits for a distance, angle or dihedral, which a vertical drag in empty space sets. */
  valuePrompt: boolean;
  /** The drag under way, if any. */
  drag: null | { kind: "view"; button: number } | { kind: "atoms" } | { kind: "bond" } | { kind: "value" };
}

export function viewerCursor({ tool, over, modifier, valuePrompt, drag }: CursorInput): Cursor {
  if (drag) {
    switch (drag.kind) {
      case "atoms": return "grabbing";
      case "bond": return "crosshair";
      case "value": return "ns-resize";
      case "view": return drag.button === 1 ? "zoom-in" : drag.button === 2 ? "all-scroll" : "grabbing";
    }
  }
  if (tool === "draw") return over === "empty" ? "crosshair" : "pointer";
  if (over === "atom") return modifier ? "copy" : "move";
  if (valuePrompt) return "ns-resize";
  return "grab";
}
