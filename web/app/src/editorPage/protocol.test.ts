import { describe, expect, it } from "vitest";
import { isEditorMessage, isEditorOpenMessage, sessionOf } from "./protocol";

describe("isEditorMessage", () => {
  it.each([
    [{ type: "qcw:editor-ready" }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start_xyz: "3\n\n", start_charge: 0 }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: "ether", start_xyz: "3\n\n", start_charge: -1 }, true],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null }, false],
    [{ type: "qcw:editor-use", molecule: {}, xyz: "3\n\n", log: "", name: null, start_xyz: "3\n\n", start_charge: 0.5 }, false],
    [{ type: "qcw:editor-use", xyz: 3 }, false],
    [{ type: "qcw:editor-use", molecule: null, xyz: "3\n\n", log: "", name: null, start_xyz: "3\n\n", start_charge: 0 }, false],
    [{ type: "qcw:editor-session", session_id: "a1b2-c3" }, true],
    [{ type: "qcw:editor-session", session_id: "../sessions" }, false],
    [{ type: "qcw:editor-session" }, false],
    [{ type: "qcw:editor-error", message: "the structure has no atoms" }, true],
    [{ type: "qcw:editor-error" }, false],
    [{ type: "qcw:other" }, false],
    [null, false],
    ["qcw:editor-ready", false],
  ])("reads %j as an editor message: %s", (data, ok) => {
    expect(isEditorMessage(data)).toBe(ok);
  });
});

describe("isEditorOpenMessage", () => {
  it.each([
    [{ type: "qcw:editor-open", structures: [] }, true],
    [{ type: "qcw:editor-open", file: { name: "w.xyz", text: "1\n\nO 0 0 0\n" } }, true],
    [{ type: "qcw:editor-open", file: { name: "w.xyz" } }, false],
    [{ type: "qcw:editor-open" }, false],
    [{ type: "qcw:editor-ready" }, false],
  ])("reads %j as a request to open: %s", (data, ok) => {
    expect(isEditorOpenMessage(data)).toBe(ok);
  });

  it("opens the file of a request without the message's type", () => {
    expect(sessionOf({ type: "qcw:editor-open", file: { name: "w.xyz", text: "x" } })).toEqual({ file: { name: "w.xyz", text: "x" } });
  });
});
