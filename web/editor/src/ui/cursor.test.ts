import { describe, expect, it } from "vitest";
import { viewerCursor, type CursorInput } from "./cursor";

const idle: CursorInput = { tool: "select", over: "empty", modifier: false, valuePrompt: false, drag: null };

describe("the pointer over the 3D view", () => {
  it("shows a hand over empty space, where a drag turns the view", () => {
    expect(viewerCursor(idle)).toBe("grab");
  });

  it("shows the move arrows over an atom, which a drag moves", () => {
    expect(viewerCursor({ ...idle, over: "atom" })).toBe("move");
  });

  it("shows the add cursor over an atom while Shift or Ctrl is held", () => {
    expect(viewerCursor({ ...idle, over: "atom", modifier: true })).toBe("copy");
  });

  it("shows a closed hand while the left button turns the view", () => {
    expect(viewerCursor({ ...idle, drag: { kind: "view", button: 0 } })).toBe("grabbing");
  });

  it("shows the zoom cursor while the middle button zooms", () => {
    expect(viewerCursor({ ...idle, drag: { kind: "view", button: 1 } })).toBe("zoom-in");
  });

  it("shows the pan cursor while the right button pans", () => {
    expect(viewerCursor({ ...idle, drag: { kind: "view", button: 2 } })).toBe("all-scroll");
  });

  it("shows a closed hand while atoms are dragged", () => {
    expect(viewerCursor({ ...idle, over: "atom", drag: { kind: "atoms" } })).toBe("grabbing");
  });

  it("shows the vertical-resize cursor where a drag sets a prompt's value", () => {
    expect(viewerCursor({ ...idle, valuePrompt: true })).toBe("ns-resize");
    expect(viewerCursor({ ...idle, drag: { kind: "value" } })).toBe("ns-resize");
  });

  it("shows crosshairs in empty space and a pointer over atoms in the Draw tool", () => {
    expect(viewerCursor({ ...idle, tool: "draw" })).toBe("crosshair");
    expect(viewerCursor({ ...idle, tool: "draw", over: "atom" })).toBe("pointer");
  });
});
