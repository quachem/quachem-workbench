import { act, render, screen } from "@testing-library/react";
import type { ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { editedOrigin, EditorDialog, logCommands } from "./EditorDialog";

const LOG = "# qcw editor log 1\n# start sha256:" + "0".repeat(64) + "\nelement O, 1  # typed\ndistance 1, 2, 1.0  # typed\n# end sha256:" + "1".repeat(64) + "\n";
const START = { start_xyz: "1\nwater\nO 0.0 0.0 0.0\n", start_charge: 0 };

function send(source: Window | null, data: unknown, origin = location.origin) {
  act(() => { window.dispatchEvent(new MessageEvent("message", { origin, source, data })); });
}

function withApi(ui: ReactElement) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-28T09:00:00Z") } });
  const closed = vi.spyOn(api, "closeEditorSession");
  return { closed, ...render(<ApiProvider api={api}>{ui}</ApiProvider>) };
}

describe("the 3D editor dialog", () => {
  it("hands the edited structure, its log and its starting structure to the form when the editor says use", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: 0 }, xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null, ...START });
    expect(onUse).toHaveBeenCalledWith({ xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null, charge: 0,
      start: { xyz: "1\nwater\nO 0.0 0.0 0.0\n", charge: 0 } });
  });

  it("hands the charge the researcher set in the editor to the form", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: -1 }, xyz: "2\n\nO 0 0 0\nH 0 0 0.97\n", log: "charge -1\n", name: "hydroxide", ...START });
    expect(onUse).toHaveBeenCalledWith({ xyz: "2\n\nO 0 0 0\nH 0 0 0.97\n", log: "charge -1\n", name: "hydroxide", charge: -1,
      start: { xyz: "1\nwater\nO 0.0 0.0 0.0\n", charge: 0 } });
  });

  it("ignores a message from another window", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    send(window, { type: "qcw:editor-use", molecule: {}, xyz: "x", log: "", name: null, ...START });
    expect(onUse).not.toHaveBeenCalled();
  });

  it("ignores a message from the frame with another origin", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: {}, xyz: "x", log: "", name: null, ...START }, "https://elsewhere.example");
    expect(onUse).not.toHaveBeenCalled();
  });

  it("sends the structures to open once the editor says it is ready", () => {
    const water = { schema_version: 1 as const, elements: ["O"], coordinates_angstrom: [[0, 0, 0]] as [number, number, number][], charge: 0, multiplicity: 1, name_chosen: false };
    withApi(<EditorDialog open={{ structures: [water] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    send(frame.contentWindow, { type: "qcw:editor-ready" });
    expect(post).toHaveBeenCalledWith({ type: "qcw:editor-open", structures: [water] }, location.origin);
    expect(screen.queryByText("Loading the 3D editor...")).toBeNull();
  });

  it("shows the editor's reason when it cannot hand the structure over", () => {
    withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-error", message: "The workbench cannot use this structure in a job: the structure has no atoms." });
    expect(screen.getByRole("alert").textContent).toBe("The workbench cannot use this structure in a job: the structure has no atoms.");
  });
});

describe("the editor's service session", () => {
  it("closes the session the editor opened when the dialog closes", () => {
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-7" });
    unmount();
    expect(closed.mock.calls).toEqual([["editor-session-7", { keepalive: false }]]);
  });

  it("closes the session with a keepalive request when the page unloads", () => {
    const { closed } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-8" });
    act(() => { window.dispatchEvent(new Event("pagehide")); });
    expect(closed.mock.calls).toEqual([["editor-session-8", { keepalive: true }]]);
  });

  it("closes each session the editor opened once", () => {
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "s1" });
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "s2" });
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "s1" });
    unmount();
    expect(closed.mock.calls).toEqual([["s1", { keepalive: false }], ["s2", { keepalive: false }]]);
  });

  it("closes no session that another window names", () => {
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    send(window, { type: "qcw:editor-session", session_id: "someone-elses" });
    unmount();
    expect(closed).not.toHaveBeenCalled();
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
