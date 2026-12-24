import { describe, expect, it } from "vitest";
import { isEditorExportMessage, isEditorMessage, isEditorOpenMessage } from "./protocol";

const START = { elements: ["O"], coordinates_angstrom: [[0, 0, 0]], bonds: [] };

describe("isEditorMessage", () => {
  it.each([
    [{ type: "qcw:editor-ready" }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start: START, start_charge: 0 }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: "ether", start: START, start_charge: -1 }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null }, false],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start: START, start_charge: 0.5 }, false],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start: "1\n\nO 0 0 0\n", start_charge: 0 }, false],
    [{ type: "qcw:editor-use", xyz: 3 }, false],
    [{ type: "qcw:editor-use", molecule: null, xyz: "3\n\n", log: "", name: null, start: START, start_charge: 0 }, false],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start: START, start_charge: 0, purpose: "ts-guess" }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start: START, start_charge: 0, purpose: "delete-everything" }, false],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start: START, start_charge: 0, purpose: "scan",
      coordinate: { kind: "distance", atoms: [1, 3], value: 1.065 } }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start: START, start_charge: 0, purpose: "scan" }, false],
    [{ type: "qcw:editor-coordinate", coordinate: null }, true],
    [{ type: "qcw:editor-coordinate", coordinate: { kind: "dihedral", atoms: [1, 2, 3, 4], value: -60 } }, true],
    [{ type: "qcw:editor-coordinate", coordinate: { kind: "angle", atoms: [1, 3], value: 90 } }, false],
    [{ type: "qcw:editor-coordinate", coordinate: { kind: "distance", atoms: [0, 3], value: 1 } }, false],
    [{ type: "qcw:editor-coordinate", coordinate: { kind: "constructor", atoms: [1], value: 1 } }, false],
    [{ type: "qcw:editor-session", session_id: "a1b2-c3" }, true],
    [{ type: "qcw:editor-session", session_id: "../sessions" }, false],
    [{ type: "qcw:editor-session" }, false],
    [{ type: "qcw:editor-error", message: "the structure has no atoms" }, true],
    [{ type: "qcw:editor-error" }, false],
    [{ type: "qcw:editor-use-qmmm", setup: "{}" }, true],
    [{ type: "qcw:editor-use-qmmm" }, false],
    [{ type: "qcw:other" }, false],
    [null, false],
    ["qcw:editor-ready", false],
  ])("reads %j as an editor message: %s", (data, ok) => {
    expect(isEditorMessage(data)).toBe(ok);
  });
});

describe("isEditorOpenMessage", () => {
  it.each([
    [{ type: "qcw:editor-open", session_id: "editor-session-1" }, true],
    [{ type: "qcw:editor-open", session_id: "../sessions" }, false],
    [{ type: "qcw:editor-open", structures: [] }, false],
    [{ type: "qcw:editor-open" }, false],
    [{ type: "qcw:editor-ready" }, false],
  ])("reads %j as a request to show a session: %s", (data, ok) => {
    expect(isEditorOpenMessage(data)).toBe(ok);
  });
});

describe("isEditorExportMessage", () => {
  it.each([
    [{ type: "qcw:editor-export" }, true],
    [{ type: "qcw:editor-open", session_id: "editor-session-1" }, false],
    [null, false],
    ["qcw:editor-export", false],
  ])("reads %j as a request to export the structure: %s", (data, ok) => {
    expect(isEditorExportMessage(data)).toBe(ok);
  });
});

describe("scene messages", () => {
  it("accepts a scene count and a list of structures, and refuses a structure without its text", async () => {
    const { isEditorMessage } = await import("./protocol");
    expect(isEditorMessage({ type: "qcw:editor-scene", count: 3 })).toBe(true);
    expect(isEditorMessage({ type: "qcw:editor-scene", count: -1 })).toBe(false);
    expect(isEditorMessage({ type: "qcw:editor-use-all", structures: [{ xyz: "1\n\nO 0 0 0\n", name: null, charge: 0 }] })).toBe(true);
    expect(isEditorMessage({ type: "qcw:editor-use-all", structures: [{ name: "x", charge: 0 }] })).toBe(false);
  });
});


describe("ligand messages", () => {
  it("accepts a sketched ligand's MOL block and refuses an empty one", async () => {
    const { isEditorLigandMessage } = await import("./protocol");
    expect(isEditorLigandMessage({ type: "qcw:editor-ligand", molfile: "x\nM  END\n" })).toBe(true);
    expect(isEditorLigandMessage({ type: "qcw:editor-ligand", molfile: "" })).toBe(false);
    expect(isEditorLigandMessage({ type: "qcw:editor-ligand" })).toBe(false);
  });
});
