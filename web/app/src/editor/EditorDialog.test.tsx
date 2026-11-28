import { act, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { editedOrigin, EditorDialog, logCommands } from "./EditorDialog";

const LOG = "# qcw editor log 1\n# start sha256:" + "0".repeat(64) + "\nelement O, 1  # typed\ndistance 1, 2, 1.0  # typed\n# end sha256:" + "1".repeat(64) + "\n";

function send(source: Window | null, data: unknown, origin = location.origin) {
  act(() => { window.dispatchEvent(new MessageEvent("message", { origin, source, data })); });
}

describe("the 3D editor dialog", () => {
  it("hands the edited structure and its log to the form when the editor says use", () => {
    const onUse = vi.fn();
    render(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: 0 }, xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null });
    expect(onUse).toHaveBeenCalledWith({ xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null, charge: 0 });
  });

  it("hands the charge the researcher set in the editor to the form", () => {
    const onUse = vi.fn();
    render(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: -1 }, xyz: "2\n\nO 0 0 0\nH 0 0 0.97\n", log: "charge -1\n", name: "hydroxide" });
    expect(onUse).toHaveBeenCalledWith({ xyz: "2\n\nO 0 0 0\nH 0 0 0.97\n", log: "charge -1\n", name: "hydroxide", charge: -1 });
  });

  it("ignores a message from another window", () => {
    const onUse = vi.fn();
    render(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    send(window, { type: "qcw:editor-use", molecule: {}, xyz: "x", log: "", name: null });
    expect(onUse).not.toHaveBeenCalled();
  });

  it("ignores a message from the frame with another origin", () => {
    const onUse = vi.fn();
    render(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: {}, xyz: "x", log: "", name: null }, "https://elsewhere.example");
    expect(onUse).not.toHaveBeenCalled();
  });

  it("sends the structures to open once the editor says it is ready", () => {
    const water = { schema_version: 1 as const, elements: ["O"], coordinates_angstrom: [[0, 0, 0]] as [number, number, number][], charge: 0, multiplicity: 1 };
    render(<EditorDialog open={{ structures: [water] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    send(frame.contentWindow, { type: "qcw:editor-ready" });
    expect(post).toHaveBeenCalledWith({ type: "qcw:editor-open", structures: [water] }, location.origin);
    expect(screen.queryByText("Loading the 3D editor...")).toBeNull();
  });

  it("shows the editor's reason when it cannot hand the structure over", () => {
    render(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-error", message: "The workbench cannot use this structure in a job: the structure has no atoms." });
    expect(screen.getByRole("alert").textContent).toBe("The workbench cannot use this structure in a job: the structure has no atoms.");
  });
});

describe("the origin line of an edited structure", () => {
  it("counts the log's command lines and leaves out its comments", () => {
    expect(logCommands(LOG)).toBe(2);
  });

  it.each([
    [LOG, "Edited in the 3D editor (2 commands)."],
    ["distance 1, 2, 1.0  # typed\n", "Edited in the 3D editor (1 command)."],
    ["# qcw editor log 1\n", "Opened in the 3D editor, with no edits."],
  ])("reads %j as %s", (log, origin) => {
    expect(editedOrigin(log)).toBe(origin);
  });
});
