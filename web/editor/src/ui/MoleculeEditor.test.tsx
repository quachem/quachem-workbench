// The editor component against a fake client. The 3D viewer needs WebGL, which jsdom lacks, so a
// stand-in viewer records what it is asked to draw and answers picks.
import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { StrictMode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { EditorApiError, type EditorClient } from "../api/client";
import type { CommandOut, EditorStateOut, InputOut, PreviewOut } from "../api/types";
import { MoleculeEditor } from "./MoleculeEditor";

// pickAt answers a pick by the pointer's x: x below 100 is empty space, and 100, 200, 300 and
// so on are atoms 1, 2, 3 (0-based 0, 1, 2).
const viewer = vi.hoisted(() => ({
  shown: [] as unknown[],
  previews: [] as unknown[],
  rotation: [] as boolean[],
  calls: [] as unknown[][],
  display: { style: "ball", colours: new Map<number, string>(), labels: false, hydrogens: true, scene: true } as Record<string, unknown>,
  pickAt: (x: number): unknown => (x < 100 ? { kind: "empty", point: [0, 0, 0] } : { kind: "atom", atom: Math.floor(x / 100) - 1 }),
}));

vi.mock("../view/viewer", () => ({
  drawingFrom: () => ({ radius: new Map(), colour: new Map(), palette: {} }),
  hidesWaters: () => false,
  MoleculeViewer: class {
    display = viewer.display;
    fit(...args: unknown[]) {
      viewer.calls.push(["fit", ...args]);
    }
    center(...args: unknown[]) {
      viewer.calls.push(["center", ...args]);
    }
    turn(...args: unknown[]) {
      viewer.calls.push(["turn", ...args]);
    }
    set rotationEnabled(on: boolean) {
      viewer.rotation.push(on);
    }
    show(_state: unknown, highlights: { preview?: unknown }) {
      viewer.shown.push(_state);
      viewer.previews.push(highlights.preview ?? null);
    }
    pick(x: number) {
      return viewer.pickAt(x);
    }
    pointOnViewPlane(x: number) {
      return [x / 100, 0, 0];
    }
    represent(...args: unknown[]) {
      viewer.calls.push(["represent", ...args]);
    }
    colourScheme(...args: unknown[]) {
      viewer.calls.push(["colourScheme", ...args]);
    }
    screenAxis(axis: string) {
      return axis === "y" ? [0, 1, 0] : axis === "x" ? [1, 0, 0] : [0, 0, 1];
    }
    orbit() {}
    zoom() {}
    dispose() {}
  },
}));

const SID = "0123456789abcdef0123456789abcdef";
const H2: EditorStateOut = {
  session_id: SID, revision: 0, active: 0, selection: [], can_undo: false, can_redo: false, log_lines: 0,
  notes: [], entry_ids: ["m1"],
  structures: [{
    schema_version: 1, name: "h2", elements: ["H", "H"], coordinates_angstrom: [[0, 0, 0], [0, 0, 0.74]], charge: 0,
    multiplicity: 1, bonds: [[0, 1, 1]], parent_hash: null, name_chosen: false, content_hash: "sha256:" + "0".repeat(64), electrons: 2, v1_issues: [],
    chemistry_problems: [], chemistry_checked: true, has_metal: false, entry_id: "m1",
  }],
};
const H2_STRUCTURE = H2.structures[0]!;
const STRETCH: PreviewOut = { kind: "distance", current: 0.74, atoms: [1], origin: [0, 0, 0], axis: [0, 0, 1], sign: 1 };
const LENGTH_ARG = { name: "length", kind: "number", prompt: "type a length in Å, or press Enter to measure", optional: true, selection_default: false, choices: [] };
const ATOM_ARG = { name: "atom", kind: "atom", prompt: "pick the first atom or type its index", optional: false, selection_default: false, choices: [] };

const reply = (over: Partial<InputOut>): InputOut => ({
  feedback: [], prompt: "Command", expects: null, command: null, collected: [], preview: null, action: null, state: H2, ...over,
});
const outcome = (over: Partial<CommandOut>): CommandOut => ({
  ok: true, line: "", kind: "edit", message: null, error: null, action: null, state: H2, ...over,
});

// The service's plain words for the default hotkeys' lines (editor/vocabulary.py) and the two
// commands the toolbar and the key list read from the vocabulary.
const KEY_DESCRIPTIONS = { ":keys": "Show the keys", ":focus-command-line": "Go to the command line", ":cancel": "Cancel the current command",
  "delete sele": "Delete the selected atoms" };
const VOCABULARY_COMMANDS = [
  { name: "undo", aliases: ["u"], kind: "history" as const, summary: "Undo the last edit.", usage: "undo", example: "undo", args: [] },
  { name: "fragment", aliases: ["frag"], kind: "edit" as const, summary: "Attach a common group at an atom.", usage: "fragment <group>, <atom>",
    example: "fragment methyl, 5", args: [{ name: "group", kind: "choice", prompt: "type a group", optional: false, selection_default: false,
      choices: ["methyl", "hydroxyl"] }] },
];

function fakeClient() {
  return {
    vocabulary: vi.fn(async () => ({ commands: VOCABULARY_COMMANDS, selection_keywords: [], elements: [{ symbol: "H", covalent_radius_angstrom: 0.32, colour: "#ffffff" }], palette: {},
      key_descriptions: KEY_DESCRIPTIONS })),
    open: vi.fn(async () => H2),
    close: vi.fn(async () => undefined),
    command: vi.fn(async (_s: string, line: string, _source?: string) => outcome({ line })),
    input: vi.fn(async () => reply({})),
    cancel: vi.fn(async () => reply({ feedback: [{ kind: "message", text: "angle cancelled" }] })),
    complete: vi.fn(async () => ({ completions: [] })),
    state: vi.fn(async () => H2),
    addLigand: vi.fn(async () => outcome({ line: "ligand CO", message: "added CO as 6 atoms near the selection, in the group ligand; no close contacts" })),
  };
}

let client: ReturnType<typeof fakeClient>;

// The editor shows the atom count as soon as the session opens, but it creates the viewer only
// after the vocabulary arrives, in an effect that can run later than that render. A pointer
// gesture before then finds no viewer and does nothing, so each test waits for the first drawing.
async function opened(count: string) {
  await screen.findByText(count);
  await waitFor(() => expect(viewer.shown.length).toBeGreaterThan(0));
}

async function mount() {
  render(<MoleculeEditor client={client as unknown as EditorClient} open={{}} />);
  await opened("2 atoms");
}

beforeEach(() => {
  client = fakeClient();
  viewer.shown.length = 0;
  viewer.previews.length = 0;
  viewer.rotation.length = 0;
  viewer.calls.length = 0;
  Object.assign(viewer.display, { style: "ball", labels: false, hydrogens: true, scene: true });
  viewer.display.colours = new Map();
});

async function drawTool() {
  client.input.mockResolvedValueOnce(reply({ action: { name: "tool", args: { tool: "draw" } } }));
  const line = screen.getByTestId("command-input");
  fireEvent.change(line, { target: { value: "tool draw" } });
  fireEvent.keyDown(line, { key: "Enter" });
  await waitFor(() => expect(screen.getByTestId("mode").textContent).toContain("Draw"));
}

async function gesture(from: number, to: number, button = 0) {
  const view = screen.getByTestId("viewer");
  fireEvent.pointerDown(view, { clientX: from, clientY: 100, button });
  if (to !== from) {
    fireEvent.pointerMove(view, { clientX: (from + to) / 2, clientY: 100 });
    fireEvent.pointerMove(view, { clientX: to, clientY: 100 });
  }
  await act(async () => {
    fireEvent.pointerUp(view, { clientX: to, clientY: 100, button });
  });
}

describe("MoleculeEditor", () => {
  it("shows a session the host opened without opening another", async () => {
    render(<MoleculeEditor client={client as unknown as EditorClient} open={{ session_id: SID }} />);
    await opened("2 atoms");
    expect([client.state.mock.calls[0], client.open.mock.calls.length]).toEqual([[SID], 0]);
  });

  it("keeps a session the host opened open under React's StrictMode", async () => {
    render(<StrictMode><MoleculeEditor client={client as unknown as EditorClient} open={{ session_id: SID }} /></StrictMode>);
    await opened("2 atoms");
    await act(async () => { await Promise.resolve(); });
    expect(client.close).not.toHaveBeenCalled();
  });

  it("leaves closing a session the host opened to the host when the editor closes", async () => {
    const { unmount } = render(<MoleculeEditor client={client as unknown as EditorClient} open={{ session_id: SID }} />);
    await opened("2 atoms");
    unmount();
    expect(client.close).not.toHaveBeenCalled();
  });

  it("shows the service's prompt for a command that needs an argument", async () => {
    client.input.mockResolvedValueOnce(reply({ prompt: "distance: pick the first atom or type its index", expects: ATOM_ARG, command: "distance" }));
    await mount();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "distance" } });
    fireEvent.keyDown(line, { key: "Enter" });
    await waitFor(() => expect(screen.getByTestId("prompt").textContent).toBe("distance: pick the first atom or type its index:"));
    expect(client.input).toHaveBeenCalledWith(SID, "distance", "typed");
  });

  it("picks an atom for a prompt from the keyboard with ] and Enter", async () => {
    client.input.mockResolvedValueOnce(reply({ prompt: "distance: pick the first atom or type its index", expects: ATOM_ARG, command: "distance" }));
    await mount();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "distance" } });
    fireEvent.keyDown(line, { key: "Enter" });
    await screen.findByText("distance: pick the first atom or type its index:");
    const view = screen.getByTestId("viewer");
    fireEvent.keyDown(view, { key: "]" });
    fireEvent.keyDown(view, { key: "]" });
    expect(screen.getByTestId("focused-atom").textContent).toBe("atom 2: H");
    fireEvent.keyDown(view, { key: "Enter" });
    await waitFor(() => expect(client.input).toHaveBeenLastCalledWith(SID, "2", "hotkey"));
  });

  it("selects the focused atom with Space as a select command from a hotkey", async () => {
    await mount();
    const view = screen.getByTestId("viewer");
    fireEvent.keyDown(view, { key: "]" });
    fireEvent.keyDown(view, { key: " " });
    await waitFor(() => expect(client.command).toHaveBeenCalledWith(SID, "select sele or index 1", "hotkey"));
  });

  it("shows the service's undid message after Ctrl+Z", async () => {
    client.command.mockResolvedValueOnce(outcome({ line: "undo", kind: "history", message: "undid: delete 3" }));
    await mount();
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "z", ctrlKey: true });
    await screen.findByText("undid: delete 3");
    expect(client.command).toHaveBeenCalledWith(SID, "undo", "hotkey");
    expect(screen.getByTestId("output").textContent).toContain("> undo");
  });

  it("shows a hotkey command's missing argument in the service's words", async () => {
    const missing = "dihedral needs third atom (pick the third atom or type its index); usage: dihedral <atom>, <atom>, <atom>, <atom>[, <degrees>]";
    client.command.mockResolvedValueOnce(outcome({ ok: false, line: "dihedral 1, 2", kind: null, error: missing }));
    render(<MoleculeEditor client={client as unknown as EditorClient} open={{}} keymapOverrides={{ "ctrl+k": "dihedral 1, 2" }} />);
    await opened("2 atoms");
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "k", ctrlKey: true });
    const error = await screen.findByText(missing);
    expect(error.className).toBe("qcw-error");
    expect(client.command).toHaveBeenCalledWith(SID, "dihedral 1, 2", "hotkey");
  });

  it("shows the service's error for a typed answer and keeps its prompt", async () => {
    client.input.mockResolvedValueOnce(reply({ feedback: [{ kind: "error", text: "there is no atom 9; the structure has 2 atoms" }], prompt: "distance: pick the first atom or type its index", expects: ATOM_ARG, command: "distance" }));
    await mount();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "9" } });
    fireEvent.keyDown(line, { key: "Enter" });
    expect((await screen.findByText("there is no atom 9; the structure has 2 atoms")).className).toBe("qcw-error");
    expect(screen.getByTestId("prompt").textContent).toBe("distance: pick the first atom or type its index:");
  });

  it("switches to the Draw tool when the service answers tool draw with an action", async () => {
    client.command.mockResolvedValueOnce(outcome({ line: "tool draw", kind: "interface", action: { name: "tool", args: { tool: "draw" } } }));
    await mount();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "tool draw" } });
    client.input.mockResolvedValueOnce(reply({ action: { name: "tool", args: { tool: "draw" } } }));
    fireEvent.keyDown(line, { key: "Enter" });
    await waitFor(() => expect(screen.getByTestId("mode").textContent).toBe("Draw: keys set the element (C) and bond order (1)"));
  });

  it("previews a value drag in the browser and sends only the released value", async () => {
    client.input.mockResolvedValueOnce(reply({ prompt: "distance: type a length in Å, or press Enter to measure", expects: LENGTH_ARG, command: "distance", collected: ["1", "2"], preview: STRETCH }));
    await mount();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "distance 1, 2" } });
    fireEvent.keyDown(line, { key: "Enter" });
    await screen.findByText("distance: type a length in Å, or press Enter to measure:");
    const calls = client.input.mock.calls.length;
    const view = screen.getByTestId("viewer");
    fireEvent.pointerDown(view, { clientX: 50, clientY: 200, button: 0 });
    fireEvent.pointerMove(view, { clientX: 50, clientY: 150 });
    fireEvent.pointerMove(view, { clientX: 50, clientY: 100 });
    await waitFor(() => expect((line as HTMLInputElement).value).toBe("1.740"));
    expect(viewer.previews.at(-1)).toEqual([[0, 0, 0], [0, 0, 1.74]]);
    expect(client.input.mock.calls.length).toBe(calls);
    await act(async () => {
      fireEvent.pointerUp(view, { clientX: 50, clientY: 100, button: 0 });
    });
    expect(client.input).toHaveBeenLastCalledWith(SID, "1.740", "mouse");
  });

  it("offers to reopen the structure when the service no longer has the session", async () => {
    client.command.mockRejectedValueOnce(new EditorApiError(404, "there is no editor session x; it was closed, it expired, or the service restarted"));
    await mount();
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "z", ctrlKey: true });
    await screen.findByRole("button", { name: "Reopen the structure" });
    fireEvent.click(screen.getByRole("button", { name: "Reopen the structure" }));
    await waitFor(() => expect(client.open).toHaveBeenLastCalledWith({ structures: [expect.objectContaining({ elements: ["H", "H"], bonds: [[0, 1, 1]] })] }));
  });

  it("shows nothing on Escape when the service answers that no command was being collected", async () => {
    client.cancel.mockResolvedValueOnce(reply({}));
    await mount();
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "Escape" });
    await waitFor(() => expect(client.cancel).toHaveBeenCalledWith(SID));
    expect(screen.getByTestId("output").textContent).toBe("");
  });

  it("cancels the command being collected on Escape and shows the service's message", async () => {
    client.input.mockResolvedValueOnce(reply({ prompt: "angle: pick the first atom or type its index", expects: ATOM_ARG, command: "angle" }));
    await mount();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "angle" } });
    fireEvent.keyDown(line, { key: "Enter" });
    await screen.findByText("angle: pick the first atom or type its index:");
    fireEvent.keyDown(line, { key: "Escape" });
    await screen.findByText("angle cancelled");
    expect(screen.getByTestId("prompt").textContent).toBe("Command:");
  });

  it("bonds two atoms when a drag in the Draw tool goes from one to the other, without turning the view", async () => {
    await mount();
    await drawTool();
    await gesture(100, 200);
    expect(client.command).toHaveBeenLastCalledWith(SID, "bond 1, 2, 1", "mouse");
    expect(viewer.rotation).toEqual([false, true]);
  });

  it("changes nothing when a drag in the Draw tool from an atom ends in empty space", async () => {
    await mount();
    await drawTool();
    await gesture(100, 50);
    expect(client.command).not.toHaveBeenCalled();
  });

  it("adds a bonded atom on a click on an atom of the element the Draw tool sets", async () => {
    await mount();
    await drawTool();
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "h" });
    await gesture(100, 100);
    expect(client.command).toHaveBeenLastCalledWith(SID, "add H, 1, 1", "mouse");
  });

  it("changes a clicked atom to the Draw tool's element, and adds an atom on a click in empty space", async () => {
    await mount();
    await drawTool();
    await gesture(200, 200);
    expect(client.command).toHaveBeenLastCalledWith(SID, "element C, index 2", "mouse");
    await gesture(50, 50);
    expect(client.command).toHaveBeenLastCalledWith(SID, "add C, 0 0 0", "mouse");
  });

  it("deletes an atom on a right-click in the Draw tool", async () => {
    await mount();
    await drawTool();
    await gesture(200, 200, 2);
    expect(client.command).toHaveBeenLastCalledWith(SID, "delete index 2", "mouse");
  });

  it("moves a dragged selection of 1000 atoms with a command that names sele", async () => {
    const atoms = Array.from({ length: 1000 }, (_, i) => i);
    const big: EditorStateOut = {
      ...H2, selection: atoms,
      structures: [{ ...H2_STRUCTURE, elements: atoms.map(() => "H"), coordinates_angstrom: atoms.map((i) => [i, 0, 0] as [number, number, number]), bonds: [] }],
    };
    client.open.mockResolvedValueOnce(big);
    render(<MoleculeEditor client={client as unknown as EditorClient} open={{}} />);
    await opened("1000 atoms");
    await gesture(500, 700);
    const [, line, source] = client.command.mock.calls.at(-1)!;
    expect([line, source]).toEqual(["move sele, 2 0 0", "mouse"]);
    expect(line.length).toBeLessThan(4096);
  });

  it("moves a dragged atom outside the selection by its index alone", async () => {
    await mount();
    await gesture(200, 300);
    expect(client.command).toHaveBeenLastCalledWith(SID, "move index 2, 1 0 0", "mouse");
  });

  it("drops the keyboard focus from an atom that a delete removed", async () => {
    const one: EditorStateOut = { ...H2, revision: 1, structures: [{ ...H2_STRUCTURE, elements: ["H"], coordinates_angstrom: [[0, 0, 0]], bonds: [] }] };
    client.command.mockResolvedValueOnce(outcome({ line: "delete 2", message: "1 atom deleted", state: one }));
    await mount();
    const view = screen.getByTestId("viewer");
    fireEvent.keyDown(view, { key: "[" });
    expect(screen.getByTestId("focused-atom").textContent).toBe("atom 2: H");
    fireEvent.keyDown(view, { key: "Delete" });
    await screen.findByText("1 atoms");
    expect(screen.queryByTestId("focused-atom")).toBeNull();
    fireEvent.keyDown(view, { key: "Enter" });
    await act(async () => undefined);
    expect(client.command).toHaveBeenCalledTimes(1);
  });

  it("redraws the view only when what it shows changes, not on typing", async () => {
    await mount();
    const drawn = viewer.shown.length;
    fireEvent.change(screen.getByTestId("command-input"), { target: { value: "dist" } });
    fireEvent.change(screen.getByTestId("command-input"), { target: { value: "distance" } });
    expect(viewer.shown.length).toBe(drawn);
  });

  it("lists the hotkeys with ? and closes the list with Escape", async () => {
    await mount();
    const view = screen.getByTestId("viewer");
    fireEvent.keyDown(view, { key: "?", shiftKey: true });
    expect(screen.getByTestId("keys").textContent).toContain("ctrl+zUndo the last edit");
    fireEvent.keyDown(view, { key: "Escape" });
    await waitFor(() => expect(screen.queryByTestId("keys")).toBeNull());
  });

  const typeLine = async (text: string) => {
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: text } });
    fireEvent.keyDown(line, { key: "Enter" });
    await act(async () => undefined);
  };
  const withAction = (name: string, args: Record<string, unknown>) => client.input.mockResolvedValueOnce(reply({ action: { name, args } }));

  it("carries out the view actions in the viewer", async () => {
    await mount();
    withAction("fit", { atoms: [0] });
    await typeLine("zoom 1");
    withAction("center", { atoms: [1] });
    await typeLine("center 2");
    withAction("turn", { axis: "y", degrees: 90 });
    await typeLine("turn y, 90");
    expect(viewer.calls).toEqual([["fit", [0]], ["center", [1]], ["turn", "y", 90]]);
  });

  it("carries out the display actions and redraws the view for them", async () => {
    await mount();
    const drawn = viewer.shown.length;
    withAction("style", { style: "stick" });
    await typeLine("style stick");
    withAction("colour", { atoms: [0, 1], colour: "#4de1ff" });
    await typeLine("color cyan, all");
    withAction("shown", { what: "labels", shown: true });
    await typeLine("show labels");
    expect([viewer.display.style, viewer.display.labels, [...(viewer.display.colours as Map<number, string>)]]).toEqual(["stick", true, [[0, "#4de1ff"], [1, "#4de1ff"]]]);
    expect(viewer.shown.length).toBeGreaterThan(drawn);
    withAction("colour", { atoms: [0], colour: null });
    await typeLine("color element, 1");
    expect([...(viewer.display.colours as Map<number, string>).keys()]).toEqual([1]);
  });

  it("shows RDKit's chemistry problems as text and never as markup", async () => {
    const bad: EditorStateOut = { ...H2, revision: 1, structures: [{ ...H2_STRUCTURE, chemistry_problems: [{ atoms: [0], message: "atom 1 (H) has a valence of 2 <b>bold</b>" }] }] };
    client.command.mockResolvedValueOnce(outcome({ line: "bond 1, 2", state: bad }));
    await mount();
    expect(screen.queryByTestId("problems")).toBeNull();
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "]" });
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: " " });
    const problems = await screen.findByTestId("problems");
    expect(problems.querySelector("li")!.textContent).toBe("atom 1 (H) has a valence of 2 <b>bold</b>Select the atom");
    expect(problems.querySelector("b")).toBeNull();
  });

  it("selects a problem's atoms and runs the fix it offers from the problem list", async () => {
    const missing: EditorStateOut = { ...H2, revision: 1, structures: [{ ...H2_STRUCTURE, chemistry_problems: [
      { atoms: [0], message: "atom 1 (H) has fewer bonds than its usual valence; add a bond or hydrogens", fix: "addh" },
      { atoms: [1], message: "atom 2 (H) has fewer bonds than its usual valence; add a bond or hydrogens", fix: "addh" },
    ] }] };
    // Selecting changes nothing in the structure, so its problems stay.
    client.command.mockImplementation(async (_s: string, line: string) => outcome({ line, state: missing }));
    await mount();
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "]" });
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: " " });
    const problems = await screen.findByTestId("problems");
    expect(within(problems).getAllByRole("button", { name: "Add hydrogens" })).toHaveLength(1);
    fireEvent.click(within(problems).getAllByRole("button", { name: "Select the atom" })[1]!);
    await waitFor(() => expect(client.command).toHaveBeenLastCalledWith(SID, "select index 2", "mouse"));
    fireEvent.click(within(problems).getByRole("button", { name: "Add hydrogens" }));
    await waitFor(() => expect(client.command).toHaveBeenLastCalledWith(SID, "addh", "mouse"));
  });

  it("closes the key list on a press outside it, and keeps it open on a press inside it", async () => {
    await mount();
    fireEvent.click(screen.getByRole("button", { name: "Keys" }));
    fireEvent.pointerDown(screen.getByTestId("keys"));
    expect(screen.getByTestId("keys")).toBeTruthy();
    fireEvent.pointerDown(document.body);
    await waitFor(() => expect(screen.queryByTestId("keys")).toBeNull());
  });

  it("shows a hand over empty space, the move cursor over an atom and a closed hand while turning", async () => {
    await mount();
    const view = screen.getByTestId("viewer");
    fireEvent.pointerMove(view, { clientX: 50, clientY: 100 });
    expect(view.style.cursor).toBe("grab");
    fireEvent.pointerMove(view, { clientX: 150, clientY: 100 });
    expect(view.style.cursor).toBe("move");
    fireEvent.pointerMove(view, { clientX: 50, clientY: 100 });
    fireEvent.pointerDown(view, { clientX: 50, clientY: 100, button: 0 });
    expect(view.style.cursor).toBe("grabbing");
    await act(async () => { fireEvent.pointerUp(view, { clientX: 50, clientY: 100, button: 0 }); });
    expect(view.style.cursor).toBe("grab");
  });

  it("names the structure of a scene and says plainly which ones are not checked yet", async () => {
    const two = { ...H2_STRUCTURE, name: "second", chemistry_checked: false };
    const scene: EditorStateOut = { ...H2, revision: 1, active: 0, structures: [H2_STRUCTURE, two] };
    client.open.mockResolvedValueOnce(scene);
    await mount();
    expect(screen.getByTestId("status").textContent).toContain("structure 1 of 2");
    expect(screen.getByTestId("unchecked").textContent).toBe("chemistry check pending for structure 2");
  });

  it("asks the service for one follow-up answer by itself while structures are pending, and stops when it makes no progress", async () => {
    const pending = (n: number): EditorStateOut => ({
      ...H2, revision: 1, structures: [H2_STRUCTURE, ...Array.from({ length: n }, () => ({ ...H2_STRUCTURE, chemistry_checked: false }))],
    });
    client.open.mockResolvedValueOnce(pending(2));
    const states = vi.fn()
      .mockResolvedValueOnce(pending(1))
      .mockResolvedValue(pending(1));
    (client as unknown as { state: typeof states }).state = states;
    await mount();
    await waitFor(() => expect(screen.getByTestId("unchecked").textContent).toBe("chemistry check pending for structure 2"));
    await act(async () => undefined);
    // One request for two pending structures, one more for the one left, then no more.
    expect(states).toHaveBeenCalledTimes(2);
    expect(states).toHaveBeenCalledWith(SID);
  });

  it("shows a count instead of a list when more than three structures are pending", async () => {
    const many: EditorStateOut = {
      ...H2, revision: 1, structures: [H2_STRUCTURE, ...Array.from({ length: 5 }, () => ({ ...H2_STRUCTURE, chemistry_checked: false }))],
    };
    client.open.mockResolvedValueOnce(many);
    (client as unknown as { state: unknown }).state = vi.fn(async () => many);
    await mount();
    expect(screen.getByTestId("unchecked").textContent).toBe("chemistry check pending for 5 structures");
  });

  it("keeps each structure's own colours when the scene switches between them", async () => {
    const two: EditorStateOut = { ...H2, revision: 1, structures: [H2_STRUCTURE, { ...H2_STRUCTURE, name: "second" }] };
    const switched: EditorStateOut = { ...two, revision: 2, active: 1 };
    const back: EditorStateOut = { ...two, revision: 3, active: 0 };
    client.open.mockResolvedValueOnce(two);
    await mount();
    withAction("colour", { atoms: [0], colour: "#4de1ff" });
    await typeLine("color cyan, 1");
    client.input.mockResolvedValueOnce(reply({ state: switched }));
    await typeLine("scene switch, 2");
    expect([...(viewer.display.colours as Map<number, string>)]).toEqual([]);
    client.input.mockResolvedValueOnce(reply({ state: back }));
    await typeLine("scene switch, 1");
    expect([...(viewer.display.colours as Map<number, string>)]).toEqual([[0, "#4de1ff"]]);
  });
});

describe("the editor's keys and toolbar", () => {
  const typeLine = async (text: string) => {
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: text } });
    await act(async () => { fireEvent.keyDown(line, { key: "Enter" }); });
  };

  it("shows the key list when ? is typed in an empty command line", async () => {
    await mount();
    const line = screen.getByTestId("command-input") as HTMLInputElement;
    line.focus();
    fireEvent.keyDown(line, { key: "?", shiftKey: true });
    expect(await screen.findByRole("dialog", { name: "Editor keys" })).toBeTruthy();
    expect(line.value).toBe("");
  });

  it("types ? into a command line that already holds text", async () => {
    await mount();
    const line = screen.getByTestId("command-input") as HTMLInputElement;
    fireEvent.change(line, { target: { value: "help" } });
    const typed = fireEvent.keyDown(line, { key: "?", shiftKey: true });
    expect(typed).toBe(true); // not prevented, so the browser types the character
    expect(screen.queryByRole("dialog", { name: "Editor keys" })).toBeNull();
  });

  it("describes each hotkey in plain words from the vocabulary rather than by its command line", async () => {
    await mount();
    fireEvent.keyDown(screen.getByTestId("viewer"), { key: "?", shiftKey: true });
    const rows = within(await screen.findByRole("dialog", { name: "Editor keys" })).getAllByRole("row").map((r) => r.textContent);
    expect(rows).toEqual(expect.arrayContaining(["?Show the keys", "/Go to the command line", "escapeCancel the current command",
      "deleteDelete the selected atoms", "ctrl+zUndo the last edit"]));
    expect(rows.join(" ")).not.toMatch(/:keys|:cancel|:focus-command-line|delete sele/);
  });

  it("accepts a prompt's default with Enter in the 3D view", async () => {
    // distance asks for two atoms, picked here with ] and Enter, and then for a length, whose
    // default is to measure.
    client.input
      .mockResolvedValueOnce(reply({ prompt: "distance: pick the first atom or type its index", expects: ATOM_ARG, command: "distance" }))
      .mockResolvedValueOnce(reply({ prompt: "distance: pick the second atom or type its index", expects: ATOM_ARG, command: "distance", collected: ["1"] }))
      .mockResolvedValueOnce(reply({ prompt: "distance: type a length in Å, or press Enter to measure", expects: LENGTH_ARG, command: "distance",
        collected: ["1", "2"], preview: STRETCH }))
      .mockResolvedValueOnce(reply({ feedback: [{ kind: "echo", text: "distance 1, 2" }, { kind: "message", text: "distance 1-2: 0.7400 Å" }] }));
    await mount();
    await typeLine("distance");
    await screen.findByText("distance: pick the first atom or type its index:");
    const view = screen.getByTestId("viewer");
    fireEvent.keyDown(view, { key: "]" });
    fireEvent.keyDown(view, { key: "Enter" });
    await screen.findByText("distance: pick the second atom or type its index:");
    fireEvent.keyDown(view, { key: "]" });
    fireEvent.keyDown(view, { key: "Enter" });
    await screen.findByText("distance: type a length in Å, or press Enter to measure:");
    fireEvent.keyDown(view, { key: "Enter" });
    expect(await screen.findByText(/^distance 1-2: \d+\.\d{4} Å$/)).toBeTruthy();
    expect(client.input.mock.calls.map((c) => c.slice(1))).toEqual([["distance", "typed"], ["1", "hotkey"], ["2", "hotkey"], ["", "hotkey"]]);
  });

  it("switches tools from the toolbar with the same command the keys and the command line send", async () => {
    client.command.mockResolvedValueOnce(outcome({ line: "tool draw", kind: "interface", action: { name: "tool", args: { tool: "draw" } } }));
    await mount();
    fireEvent.click(screen.getByRole("button", { name: "Draw" }));
    await waitFor(() => expect(screen.getByRole("button", { name: "Draw" }).getAttribute("aria-pressed")).toBe("true"));
    expect(client.command).toHaveBeenCalledWith(SID, "tool draw", "mouse");
  });

  it("lists the vocabulary's groups in the fragment menu and starts the fragment command for the one chosen", async () => {
    client.input.mockResolvedValueOnce(reply({ prompt: "fragment: pick the atom to attach to, or a hydrogen to replace", expects: ATOM_ARG, command: "fragment" }));
    await mount();
    const menu = screen.getByRole("combobox", { name: /Attach a group/ }) as HTMLSelectElement;
    await waitFor(() => expect(menu.disabled).toBe(false));
    expect([...menu.options].map((o) => o.value)).toEqual(["", "methyl", "hydroxyl"]);
    fireEvent.change(menu, { target: { value: "methyl" } });
    await screen.findByText("fragment: pick the atom to attach to, or a hydrogen to replace:");
    expect(client.input).toHaveBeenCalledWith(SID, "fragment methyl", "mouse");
  });

  it("test_editor_shows_the_metal_note_when_a_metal_is_added", async () => {
    const zinc: EditorStateOut = { ...H2, revision: 1, structures: [{ ...H2_STRUCTURE, elements: ["H", "Zn"], has_metal: true }] };
    client.input.mockResolvedValueOnce(reply({ state: zinc, feedback: [{ kind: "echo", text: "element Zn, 2" }] }));
    await mount();
    expect(screen.queryByTestId("metal-note")).toBeNull();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "element Zn, 2" } });
    fireEvent.keyDown(line, { key: "Enter" });
    const note = await screen.findByTestId("metal-note");
    expect(note.textContent).toContain("Metals are unvalidated. Please check your work.");
    fireEvent.click(screen.getByText("Dismiss"));
    expect(screen.queryByTestId("metal-note")).toBeNull();
  });

  it("asks the viewer to show a representation the service answers with", async () => {
    client.input.mockResolvedValueOnce(reply({ action: { name: "represent", args: { representation: "sticks", atoms: [0], shown: true } } }));
    await mount();
    const line = screen.getByTestId("command-input");
    fireEvent.change(line, { target: { value: "show sticks, index 1" } });
    fireEvent.keyDown(line, { key: "Enter" });
    await waitFor(() => expect(viewer.calls).toContainEqual(["represent", "sticks", [0], true]));
  });

  it("shows the file reader's notes once when the session opens", async () => {
    client.open.mockResolvedValueOnce({ ...H2, notes: ["1 alternate location dropped; the editor keeps the location with the highest occupancy"] });
    await mount();
    expect(screen.getByTestId("output").textContent).toContain("1 alternate location dropped");
  });

  it("adds a typed SMILES as a ligand with the ligand command", async () => {
    await mount();
    fireEvent.change(screen.getByTestId("ligand-smiles"), { target: { value: " c1ccccc1O " } });
    fireEvent.click(screen.getByRole("button", { name: "Add" }));
    await waitFor(() => expect(client.command).toHaveBeenCalledWith(SID, "ligand c1ccccc1O", "mouse"));
  });

  it("adds a ligand the host sketched once, and shows the service's answer", async () => {
    const sketch = { molfile: "x\nM  END\n", id: 1 };
    const { rerender } = render(<MoleculeEditor client={client as unknown as EditorClient} open={{}} sketchedLigand={sketch} />);
    await opened("2 atoms");
    await waitFor(() => expect(client.addLigand).toHaveBeenCalledWith(SID, "x\nM  END\n"));
    expect(await screen.findByText(/added CO as 6 atoms near the selection/)).toBeTruthy();
    rerender(<MoleculeEditor client={client as unknown as EditorClient} open={{}} sketchedLigand={sketch} />);
    expect(client.addLigand).toHaveBeenCalledTimes(1);
  });

  it("turns the selection by 15 degrees with Alt and an arrow key, as a pivot command", async () => {
    client.open.mockResolvedValueOnce({ ...H2, selection: [0, 1] });
    client.command.mockImplementation(async (_s: string, line: string) => outcome({ line, state: { ...H2, selection: [0, 1] } }));
    render(<MoleculeEditor client={client as unknown as EditorClient} open={{}} />);
    await opened("2 atoms");
    const view = screen.getByTestId("viewer");
    await act(async () => { fireEvent.keyDown(view, { key: "ArrowRight", altKey: true }); });
    await act(async () => { fireEvent.keyDown(view, { key: "ArrowUp", altKey: true }); });
    expect(client.command.mock.calls.slice(-2).map(([, line, source]) => [line, source])).toEqual([
      ["pivot sele, 0 1 0, 15", "hotkey"], ["pivot sele, 1 0 0, -15", "hotkey"]]);
  });

  it("turns an atom's molecule with an Alt-drag, previewing the turn and sending one pivot", async () => {
    await mount();
    const view = screen.getByTestId("viewer");
    fireEvent.pointerDown(view, { clientX: 100, clientY: 100, button: 0, altKey: true });
    fireEvent.pointerMove(view, { clientX: 160, clientY: 100 });
    expect(viewer.previews.at(-1)).not.toBeNull();
    await act(async () => { fireEvent.pointerUp(view, { clientX: 160, clientY: 100, button: 0 }); });
    const [, line, source] = client.command.mock.calls.at(-1)!;
    expect([line, source]).toEqual(["pivot bm. index 1, 0 60 0, 30.00", "mouse"]);
  });
});
