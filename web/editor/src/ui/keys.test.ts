import { describe, expect, it } from "vitest";
import { DrawKeys, TWO_LETTER_WINDOW_MS } from "./drawkeys";
import { chordOf, DEFAULT_BINDINGS, Keymap } from "./keymap";

const key = (k: string, mods: Partial<Record<"ctrlKey" | "metaKey" | "altKey" | "shiftKey", boolean>> = {}) => ({
  key: k, ctrlKey: false, metaKey: false, altKey: false, shiftKey: false, ...mods,
});

describe("chordOf", () => {
  it("names Ctrl and Shift with a letter as ctrl+shift+z", () => {
    expect(chordOf(key("Z", { ctrlKey: true, shiftKey: true }))).toBe("ctrl+shift+z");
  });
  it("counts Command on macOS as Ctrl", () => {
    expect(chordOf(key("a", { metaKey: true }))).toBe("ctrl+a");
  });
  it("leaves Shift out of a symbol, because it is part of the key", () => {
    expect(chordOf(key("?", { shiftKey: true }))).toBe("?");
  });
  it("names the arrow keys and Delete", () => {
    expect([chordOf(key("ArrowUp")), chordOf(key("Delete")), chordOf(key("Escape"))]).toEqual(["up", "delete", "escape"]);
  });
});

describe("Keymap", () => {
  it("binds Ctrl+Z to undo and Ctrl+Y to redo by default", () => {
    const keymap = new Keymap();
    expect([keymap.lookup("ctrl+z"), keymap.lookup("ctrl+y"), keymap.lookup("ctrl+shift+z")]).toEqual(["undo", "redo", "redo"]);
  });
  it("reports a new binding and a removed default as its overrides", () => {
    const keymap = new Keymap({ "ctrl+k": "dihedral" });
    keymap.bind("delete", null);
    expect(keymap.overrides()).toEqual({ "ctrl+k": "dihedral", delete: null });
    expect(keymap.lookup("delete")).toBeUndefined();
    expect(keymap.entries().length).toBe(Object.keys(DEFAULT_BINDINGS).length);
  });
});

describe("DrawKeys", () => {
  const elements = new Set(["C", "Cl", "N", "O", "H"]);

  it("starts with carbon and single bonds", () => {
    expect(new DrawKeys(elements).current).toEqual({ element: "C", bondOrder: 1 });
  });
  it("makes Cl from C then l typed within a second", () => {
    let now = 0;
    const keys = new DrawKeys(elements, () => now);
    keys.key("c");
    now = TWO_LETTER_WINDOW_MS - 1;
    expect(keys.key("l")).toBe(true);
    expect(keys.current.element).toBe("Cl");
  });
  it("keeps carbon when l comes more than a second after C, since L is no element", () => {
    let now = 0;
    const keys = new DrawKeys(elements, () => now);
    keys.key("C");
    now = TWO_LETTER_WINDOW_MS + 1;
    expect(keys.key("l")).toBe(false);
    expect(keys.current.element).toBe("C");
  });
  it("sets the bond order with 1, 2 or 3", () => {
    const keys = new DrawKeys(elements);
    keys.key("N");
    keys.key("2");
    expect(keys.current).toEqual({ element: "N", bondOrder: 2 });
  });
});
