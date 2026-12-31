import { act, render, screen, waitFor, within } from "@testing-library/react";
import { StrictMode, type ReactElement } from "react";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { EditorStateOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { editedOrigin, EditorDialog, logCommands } from "./EditorDialog";

const LOG = "# qcw editor log 1\n# start sha256:" + "0".repeat(64) + "\nelement O, 1  # typed\ndistance 1, 2, 1.0  # typed\n# end sha256:" + "1".repeat(64) + "\n";
const OXYGEN = { schema_version: 1 as const, name: "water", elements: ["O"], coordinates_angstrom: [[0, 0, 0]] as [number, number, number][],
  charge: 0, multiplicity: 1, bonds: [] as [number, number, number][], parent_hash: null };
const START = { start: OXYGEN, start_charge: 0 };
const state = (session_id: string): EditorStateOut => ({ session_id, revision: 0, structures: [], active: 0, selection: [],
  can_undo: false, can_redo: false, log_lines: 0 });

function send(source: Window | null, data: unknown, origin = location.origin) {
  act(() => { window.dispatchEvent(new MessageEvent("message", { origin, source, data })); });
}

function pagehide(persisted: boolean) {
  const event = new Event("pagehide");
  Object.defineProperty(event, "persisted", { value: persisted });
  act(() => { window.dispatchEvent(event); });
}

/** Renders with a mock API whose editor sessions are opened by `opening`, by default at once.
 *  With `strict`, the whole tree renders in React's StrictMode, as the development server does. */
function withApi(ui: ReactElement, opening?: () => Promise<EditorStateOut>, strict = false) {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-28T09:00:00Z") } });
  const closed = vi.spyOn(api, "closeEditorSession");
  const opened = vi.spyOn(api, "openEditorSession").mockImplementation(opening ?? (async () => state("editor-session-1")));
  const tree = <ApiProvider api={api}>{ui}</ApiProvider>;
  return { api, closed, opened, ...render(strict ? <StrictMode>{tree}</StrictMode> : tree) };
}

/** Shows a session in the frame and chooses Use this structure, as the researcher does before
 *  the editor answers with the structure. */
function chooseUse(frame: HTMLIFrameElement) {
  send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
  act(() => { (screen.getByRole("button", { name: "Use this structure" }) as HTMLButtonElement).click(); });
}

/** Lets the mock's session answer arrive. */
const settle = () => act(async () => { await Promise.resolve(); });

describe("the 3D editor dialog", () => {
  it("hands a ligand sketched from the dialog to the editor frame", () => {
    withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    const sketch = screen.getByRole("button", { name: "Sketch a ligand" }) as HTMLButtonElement;
    expect(sketch.disabled).toBe(true);
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    act(() => { sketch.click(); });
    const sketcher = screen.getByTitle("2D sketcher") as HTMLIFrameElement;
    send(sketcher.contentWindow, { type: "qcw:ready" });
    const dialog = sketcher.closest("dialog")!;
    act(() => { within(dialog as HTMLElement).getByRole("button", { name: "Use this structure" }).click(); });
    const molfile = "\n  Ketcher\n\n  1  0  0  0  0  0  0  0  0  0999 V2000\n    0.0000    0.0000    0.0000 C   0  0\nM  END\n";
    send(sketcher.contentWindow, { type: "qcw:molfile", molfile }, "null");
    expect(post.mock.calls.at(-1)).toEqual([{ type: "qcw:editor-ligand", molfile }, location.origin]);
    expect(screen.queryByTitle("2D sketcher")).toBeNull();
  });

  it("offers Use all structures for a scene of several and hands every structure to the form", () => {
    const onUseAll = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onUseAll={onUseAll} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    expect(screen.queryByRole("button", { name: /Use all/ })).toBeNull();
    send(frame.contentWindow, { type: "qcw:editor-scene", count: 2 });
    act(() => { (screen.getByRole("button", { name: "Use all 2 structures" }) as HTMLButtonElement).click(); });
    expect(post.mock.calls.at(-1)).toEqual([{ type: "qcw:editor-export", all: true }, location.origin]);
    const structures = [{ xyz: "1\n\nO 0 0 0\n", name: "a", charge: 0 }, { xyz: "1\n\nO 0 0 1\n", name: null, charge: -1 }];
    send(frame.contentWindow, { type: "qcw:editor-use-all", structures });
    expect(onUseAll).toHaveBeenCalledWith(structures);
  });

  it("asks the frame for the QM/MM setup of a protein system and hands it to the form, or shows why there is none", () => {
    const onUseSetup = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUseSetup={onUseSetup} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    expect(screen.queryByRole("button", { name: "Use this structure" })).toBeNull();
    const use = screen.getByRole("button", { name: "Use this quantum region" }) as HTMLButtonElement;
    act(() => { use.click(); });
    expect(post.mock.calls.at(-1)).toEqual([{ type: "qcw:editor-export", qmmm: true }, location.origin]);
    const none = "The quantum region cannot be used: the structure has no quantum region; select one with qmregion";
    send(frame.contentWindow, { type: "qcw:editor-error", message: none });
    expect(screen.getByRole("alert").textContent).toBe(none);
    act(() => { use.click(); });
    send(frame.contentWindow, { type: "qcw:editor-use-qmmm", setup: "{\"schema_version\": 1}" });
    expect(onUseSetup).toHaveBeenCalledWith("{\"schema_version\": 1}");
  });

  it("hands the edited structure, its log and its starting structure to the form when the editor says use", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    chooseUse(frame);
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: 0 }, xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null, ...START });
    expect(onUse).toHaveBeenCalledWith({ xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null, charge: 0,
      start: { record: OXYGEN, charge: 0 } });
  });

  it("hands the structure over as a transition-state guess when the researcher chooses that", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    act(() => { screen.getByRole("button", { name: "Use as transition-state guess" }).click(); });
    expect(post.mock.calls.at(-1)).toEqual([{ type: "qcw:editor-export", purpose: "ts-guess" }, location.origin]);
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: 0 }, xyz: "1\n\nO 0 0 0\n", log: "", name: null, ...START, purpose: "ts-guess" });
    expect(onUse.mock.calls[0]![0].purpose).toEqual({ task: "ts" });
  });

  it("offers a scan only while a coordinate is marked, and hands the coordinate to the form", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    const scan = screen.getByRole("button", { name: "Scan this coordinate" }) as HTMLButtonElement;
    expect(scan.disabled).toBe(true);
    const coordinate = { kind: "distance", atoms: [1, 3], value: 1.065 };
    send(frame.contentWindow, { type: "qcw:editor-coordinate", coordinate });
    expect(screen.getByText("Marked reaction coordinate: distance 1-3, 1.065 Å.")).toBeTruthy();
    act(() => { scan.click(); });
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: 0 }, xyz: "1\n\nO 0 0 0\n", log: "", name: null, ...START, purpose: "scan", coordinate });
    expect(onUse.mock.calls[0]![0].purpose).toEqual({ task: "scan", coordinate });
    send(frame.contentWindow, { type: "qcw:editor-coordinate", coordinate: null });
    expect(scan.disabled).toBe(true);
  });

  it("hands the charge the researcher set in the editor to the form", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    chooseUse(frame);
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: -1 }, xyz: "2\n\nO 0 0 0\nH 0 0 0.97\n", log: "charge -1\n", name: "hydroxide", ...START });
    expect(onUse).toHaveBeenCalledWith({ xyz: "2\n\nO 0 0 0\nH 0 0 0.97\n", log: "charge -1\n", name: "hydroxide", charge: -1,
      start: { record: OXYGEN, charge: 0 } });
  });

  it("keeps Use this structure disabled until the editor shows a session, then asks the frame to export it", async () => {
    withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    const use = screen.getByRole("button", { name: "Use this structure" }) as HTMLButtonElement;
    const before = use.disabled;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    act(() => { use.click(); });
    expect([before, post.mock.calls.at(-1), use.disabled]).toEqual([true, [{ type: "qcw:editor-export" }, location.origin], true]);
  });

  it("shows the editor's reason and offers Use this structure again when the export fails", () => {
    withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    const use = screen.getByRole("button", { name: "Use this structure" }) as HTMLButtonElement;
    act(() => { use.click(); });
    send(frame.contentWindow, { type: "qcw:editor-error", message: "The workbench cannot use this structure in a job: the structure has no atoms." });
    expect([screen.getByRole("alert").textContent, use.disabled])
      .toEqual(["The workbench cannot use this structure in a job: the structure has no atoms.", false]);
  });

  it("offers Use this structure again with a plain message when the editor does not answer the export within 8 seconds", () => {
    vi.useFakeTimers();
    try {
      withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
      const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
      send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
      const use = screen.getByRole("button", { name: "Use this structure" }) as HTMLButtonElement;
      act(() => { use.click(); });
      act(() => { vi.advanceTimersByTime(7_999); });
      const waiting = use.disabled;
      act(() => { vi.advanceTimersByTime(1); });
      expect([waiting, use.disabled, screen.getByRole("alert").textContent]).toEqual([true, false,
        "The 3D editor did not hand the structure over within 8 seconds, so the workbench has not used it. Choose Use this " +
        "structure again, or reload the page and open the editor again."]);
    } finally {
      vi.useRealTimers();
    }
  });

  it("ignores the editor's structure when it arrives after the 8-second timeout, so later edits are kept", () => {
    vi.useFakeTimers();
    try {
      const onUse = vi.fn();
      withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
      const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
      chooseUse(frame);
      act(() => { vi.advanceTimersByTime(8_000); });
      send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: 0 }, xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null, ...START });
      expect(onUse).not.toHaveBeenCalled();
    } finally {
      vi.useRealTimers();
    }
  });

  it("ignores the editor's structure when the researcher has not chosen Use this structure", () => {
    const onUse = vi.fn();
    withApi(<EditorDialog open={{ structures: [] }} onUse={onUse} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-use", molecule: { charge: 0 }, xyz: "1\n\nO 0 0 0\n", log: "element O\n", name: null, ...START });
    expect(onUse).not.toHaveBeenCalled();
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

  it("opens the service session on the structures and sends its ID once the editor says it is ready", async () => {
    const water = { schema_version: 1 as const, elements: ["O"], coordinates_angstrom: [[0, 0, 0]] as [number, number, number][], charge: 0, multiplicity: 1, name_chosen: false };
    const { opened } = withApi(<EditorDialog open={{ structures: [water] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    await settle();
    send(frame.contentWindow, { type: "qcw:editor-ready" });
    expect(opened.mock.calls).toEqual([[{ structures: [water] }]]);
    expect(post).toHaveBeenCalledWith({ type: "qcw:editor-open", session_id: "editor-session-1" }, location.origin);
    expect(screen.queryByText("Loading the 3D editor...")).toBeNull();
  });

  it("opens one session when the host renders the dialog again with a new object of the same structures", async () => {
    const { api, opened, rerender } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    await settle();
    rerender(<ApiProvider api={api}><EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} /></ApiProvider>);
    await settle();
    expect(opened).toHaveBeenCalledTimes(1);
  });

  it("shows the service's reason when it cannot open the structure", async () => {
    withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />,
      () => Promise.reject(new Error("the file holds no structure")));
    await waitFor(() => expect(screen.getByRole("alert").textContent).toBe(
      "The workbench service could not open the structure in the 3D editor: the file holds no structure"));
  });

  it("shows the editor's reason when it cannot hand the structure over", () => {
    withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-error", message: "The workbench cannot use this structure in a job: the structure has no atoms." });
    expect(screen.getByRole("alert").textContent).toBe("The workbench cannot use this structure in a job: the structure has no atoms.");
  });
});

describe("the editor's service session", () => {
  it("closes the session it opened when the dialog closes", async () => {
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    await settle();
    unmount();
    expect(closed.mock.calls).toEqual([["editor-session-1", { keepalive: false }]]);
  });

  it("closes a session the service opens after the researcher closed the dialog, once it arrives", async () => {
    let answer: (s: EditorStateOut) => void = () => {};
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />,
      () => new Promise((resolve) => { answer = resolve; }));
    unmount();
    expect(closed).not.toHaveBeenCalled();
    await act(async () => { answer(state("editor-session-late")); await Promise.resolve(); });
    expect(closed.mock.calls).toEqual([["editor-session-late"]]);
  });

  it("closes the sessions with a keepalive request when the page is discarded", async () => {
    const { closed } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    await settle();
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-8" });
    pagehide(false);
    expect(closed.mock.calls).toEqual([["editor-session-1", { keepalive: true }], ["editor-session-8", { keepalive: true }]]);
  });

  it("keeps the sessions open when the browser keeps the page in its back-forward cache", async () => {
    const { closed } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    await settle();
    pagehide(true);
    expect(closed).not.toHaveBeenCalled();
  });

  it("closes each session once", async () => {
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    await settle();
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "editor-session-1" });
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "s2" });
    send(frame.contentWindow, { type: "qcw:editor-session", session_id: "s2" });
    unmount();
    expect(closed.mock.calls).toEqual([["editor-session-1", { keepalive: false }], ["s2", { keepalive: false }]]);
  });

  it("opens one session and keeps it open under React's StrictMode", async () => {
    const { closed, opened } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />, undefined, true);
    const frame = screen.getByTitle("3D editor") as HTMLIFrameElement;
    const post = vi.spyOn(frame.contentWindow!, "postMessage");
    await settle();
    send(frame.contentWindow, { type: "qcw:editor-ready" });
    expect(opened).toHaveBeenCalledTimes(1);
    expect(closed).not.toHaveBeenCalled();
    expect(post).toHaveBeenCalledWith({ type: "qcw:editor-open", session_id: "editor-session-1" }, location.origin);
  });

  it("closes the session it opened under React's StrictMode when the dialog closes", async () => {
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />, undefined, true);
    await settle();
    unmount();
    expect(closed.mock.calls).toEqual([["editor-session-1", { keepalive: false }]]);
  });

  it("closes no session that another window names", async () => {
    const { closed, unmount } = withApi(<EditorDialog open={{ structures: [] }} onUse={() => {}} onClose={() => {}} />);
    await settle();
    send(window, { type: "qcw:editor-session", session_id: "someone-elses" });
    unmount();
    expect(closed.mock.calls).toEqual([["editor-session-1", { keepalive: false }]]);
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
