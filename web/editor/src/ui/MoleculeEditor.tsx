// The embeddable editor: a toolbar, the 3D view, the status line, the command output and the
// docked command line. The toolbar's buttons and its fragment menu send the same commands as the
// keys and the typed commands. The browser draws, picks atoms, previews drags and captures keys; every committed edit,
// typed line and hotkey goes to the workbench service as a command line (api/client.ts), and the
// service's answer carries the new state.
import { useCallback, useEffect, useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { EditorApiError, structureRecord, type EditorClient } from "../api/client";
import type { ActionOut, CommandOut, EditorSessionIn, EditorStateOut, FeedbackOut, InputOut, PreviewOut, Source, StructureOut, VocabularyOut, WriteFormat } from "../api/types";
import { drawingFrom, hidesWaters, MoleculeViewer, type DisplayStyle, type Drawing, type Pick, type Representation, type Vec3 } from "../view/viewer";
import { StructurePanel } from "./StructurePanel";
import { DrawKeys } from "./drawkeys";
import { viewerCursor, type CursorInput } from "./cursor";
import { chordOf, Keymap } from "./keymap";
import { moleculeOf, pivotFromDrag, previewMove, previewPivot, previewValue, valueFromDrag } from "./preview";
import "./editor.css";

export interface MoleculeEditorProps {
  /** The client for the service's editor routes, built on the host's authenticated fetch. */
  readonly client: EditorClient;
  /** What the editor opens: a new session on a file or structure records, or a session the host
   *  already opened, by its ID. A new value shows a new session; the editor closes the session it
   *  showed before, and the one it shows when it unmounts. */
  readonly open: EditorSessionIn | { readonly session_id: string };
  /** Hotkey changes from the defaults, as Keymap.overrides() returns them. */
  readonly keymapOverrides?: Readonly<Record<string, string | null>>;
  /** Called after every answer from the service with the session's state. */
  readonly onChange?: (state: EditorStateOut) => void;
  /** A ligand the host's sketcher drew, as a MOL block; each new `id` adds it once near the
   * selection (the host's Sketch a ligand). */
  readonly sketchedLigand?: { readonly molfile: string; readonly id: number } | null;
}

type Tool = "select" | "draw";
/** What show and hide turn on and off. */
type Shown = "labels" | "hydrogens" | "scene" | "cell";

/** The note the editor shows while the active structure holds a metal (design decision 5). */
export const METAL_NOTE = "Metals are unvalidated. Please check your work.";

/** The formats Save as offers, with their labels; qmmm needs a QM/MM protein system. */
export const SAVE_FORMATS: readonly [WriteFormat, string][] = [
  ["xyz", "XYZ"], ["json", "Structure record (.json)"], ["sdf", "SDF"], ["pdb", "PDB"], ["mmcif", "mmCIF"],
  ["cif", "CIF (crystal, P 1)"], ["poscar", "POSCAR"], ["extxyz", "Extended XYZ"], ["qmmm", "QM/MM setup"],
];

interface Prompting {
  readonly prompt: string;
  readonly expects: InputOut["expects"];
  readonly command: string | null;
  readonly preview: PreviewOut | null;
}

/** Commands whose result is a different structure or a different extent, which the view frames
 * whole afterwards: cell building and conversion. Ordinary edits keep the camera where it is. */
export const REFRAMING_COMMANDS = new Set(["supercell", "slab", "primitive", "conventional", "cell"]);

const IDLE: Prompting = { prompt: "Command", expects: null, command: null, preview: null };
const DRAG_THRESHOLD_PX = 4;

interface DragStart {
  readonly x: number;
  readonly y: number;
  readonly pick: Pick;
  readonly button: number;
  readonly shift: boolean;
  readonly ctrl: boolean;
  moved: boolean;
  /** For an atom drag: the atoms that move, the selection that names them in the move
   * command (`sele` or one index, so the line stays short for any selection), and where the
   * drag started on the view plane. */
  atoms?: number[];
  spec?: string;
  /** For a press on an atom in the Draw tool: the atom a drag bonds from. */
  drawFrom?: number;
  from?: Vec3;
  /** For a value drag: the motion the service sent and the value the drag has reached. */
  motion?: PreviewOut;
  value?: string;
  /** For an Alt-drag on an atom: the atoms that turn as one rigid body and the selection that
   * names them (`sele`, or the atom's molecule), and the turn the drag has reached. */
  pivot?: { atoms: number[]; spec: string; axis?: Vec3; degrees?: number };
}

/** How far one Alt+arrow key press turns the selection, in degrees. */
export const PIVOT_STEP_DEGREES = 15;
const round = (v: number) => Number(v.toFixed(4));

const round4 = (v: number) => Number(v.toFixed(4));

/** The buttons for the commands that fix a chemistry problem, named for what they do. */
const FIX_LABELS: Readonly<Record<string, string>> = { addh: "Add hydrogens" };

/** Each fix command the problems offer, once. */
export function fixes(problems: readonly { fix?: string | null }[]): string[] {
  return [...new Set(problems.flatMap((p) => (p.fix ? [p.fix] : [])))];
}

export function MoleculeEditor({ client, open, keymapOverrides, onChange, sketchedLigand }: MoleculeEditorProps) {
  const [drawing, setDrawing] = useState<Drawing | null>(null);
  const [elements, setElements] = useState<ReadonlySet<string>>(new Set());
  const [vocabulary, setVocabulary] = useState<VocabularyOut | null>(null);
  const [state, setState] = useState<EditorStateOut | null>(null);
  const [lost, setLost] = useState<string | null>(null);
  const [prompting, setPrompting] = useState<Prompting>(IDLE);
  const [output, setOutput] = useState<FeedbackOut[]>([]);
  const [input, setInput] = useState("");
  const [ligandSmiles, setLigandSmiles] = useState("");
  const ligandsAdded = useRef(new Set<number>());
  const [tool, setTool] = useState<Tool>("select");
  const [focusAtom, setFocusAtom] = useState<number | null>(null);
  const [showKeys, setShowKeys] = useState(false);
  const keysPanel = useRef<HTMLDivElement | null>(null);
  const keysButton = useRef<HTMLButtonElement | null>(null);
  // What the pointer is over and the drag under way, which set the pointer's shape.
  const [hover, setHover] = useState<{ over: CursorInput["over"]; modifier: boolean }>({ over: "empty", modifier: false });
  const [dragKind, setDragKind] = useState<CursorInput["drag"]>(null);
  const [preview, setPreview] = useState<Vec3[] | null>(null);
  const [, setDrawTick] = useState(0);
  // Counts display changes (style, colours, shown parts), so the view draws again for them.
  const [displayTick, setDisplayTick] = useState(0);
  // The colours set by the color command for each structure of the scene, by its position; they
  // are by atom index, so deleting atoms shifts them (a documented limit).
  const colours = useRef(new Map<number, Map<number, string>>());
  // The representations set by show and hide for each structure, by position, as for colours.
  const representations = useRef(new Map<number, Map<number, number>>());
  // The structures whose metal note the researcher dismissed, by entry ID.
  const [metalDismissed, setMetalDismissed] = useState<ReadonlySet<string>>(new Set());
  const notesShown = useRef<string | null>(null);
  // Set when a command changed what the view should frame; the next drawing fits the camera.
  const reframe = useRef(false);
  const shownActive = useRef<number | null>(null);
  const followedUp = useRef<string | null>(null);
  const latest = useRef<EditorStateOut | null>(null);
  const history = useRef<string[]>([]);
  const historyIndex = useRef<number | null>(null);
  const viewerHost = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const outputRef = useRef<HTMLDivElement>(null);
  const viewerRef = useRef<MoleculeViewer | null>(null);
  const drag = useRef<DragStart | null>(null);
  const closeReopened = useRef<(() => void) | null>(null);
  const keymap = useMemo(() => new Keymap(keymapOverrides), [keymapOverrides]);
  const drawKeys = useMemo(() => new DrawKeys(elements), [elements]);

  const report = useCallback((feedback: readonly FeedbackOut[]) => setOutput((previous) => [...previous, ...feedback].slice(-200)), []);

  // The host's callback is read through a ref, so a new function on each render of the host does
  // not open a new session.
  const onChangeRef = useRef(onChange);
  onChangeRef.current = onChange;
  const accept = useCallback((next: EditorStateOut) => {
    latest.current = next;
    setState(next);
    onChangeRef.current?.(next);
    // What the file reader left out or changed, once for each session.
    if (next.notes && next.notes.length > 0 && notesShown.current !== next.session_id) {
      notesShown.current = next.session_id;
      setOutput((previous) => [...previous, ...next.notes!.map((text) => ({ kind: "message" as const, text }))].slice(-200));
    }
  }, []);

  const failed = useCallback((error: unknown) => {
    if (error instanceof EditorApiError && error.status === 404) setLost(error.message);
    else report([{ kind: "error", text: error instanceof Error ? error.message : String(error) }]);
  }, [report]);

  useEffect(() => {
    client.vocabulary().then((v) => {
      setVocabulary(v);
      setDrawing(drawingFrom(v));
      setElements(new Set(v.elements.map((e) => e.symbol)));
    }, failed);
  }, [client, failed]);

  // Each value of `open` starts a session on the service, which ends when the editor closes, or
  // shows one the host opened. The host owns a session it opened and closes it itself, so the
  // editor never closes one: React's StrictMode runs this effect's clean-up once in development
  // before running it again, and that clean-up would otherwise close the host's session.
  const openSession = useCallback((body: MoleculeEditorProps["open"]) => {
    const hosts = "session_id" in body;
    let session: string | null = null;
    let current = true;
    const opened = hosts ? client.state(body.session_id) : client.open(body);
    opened.then((s) => {
      session = s.session_id;
      if (current) {
        setLost(null);
        setPrompting(IDLE);
        accept(s);
      } else if (!hosts) void client.close(s.session_id).catch(() => undefined);
    }, failed);
    return () => {
      current = false;
      if (session && !hosts) void client.close(session).catch(() => undefined);
    };
  }, [client, accept, failed]);

  useEffect(() => openSession(open), [open, openSession]);
  useEffect(() => () => closeReopened.current?.(), []);
  // The key list closes on a press anywhere outside it (its own button toggles it).
  useEffect(() => {
    if (!showKeys) return;
    const outside = (event: globalThis.PointerEvent) => {
      const target = event.target as Node | null;
      if (target && !keysPanel.current?.contains(target) && !keysButton.current?.contains(target)) setShowKeys(false);
    };
    document.addEventListener("pointerdown", outside, true);
    return () => document.removeEventListener("pointerdown", outside, true);
  }, [showKeys]);
  // Shift and Ctrl change the pointer over an atom as soon as they are pressed or let go.
  useEffect(() => {
    const keys = (event: globalThis.KeyboardEvent) => {
      const modifier = event.shiftKey || event.ctrlKey || event.metaKey;
      setHover((h) => (h.modifier === modifier ? h : { ...h, modifier }));
    };
    window.addEventListener("keydown", keys);
    window.addEventListener("keyup", keys);
    return () => { window.removeEventListener("keydown", keys); window.removeEventListener("keyup", keys); };
  }, []);

  useEffect(() => {
    if (!drawing || !viewerHost.current) return;
    const viewer = new MoleculeViewer(viewerHost.current, drawing);
    viewerRef.current = viewer;
    return () => viewer.dispose();
  }, [drawing]);

  const active: StructureOut | null = state ? state.structures[state.active] ?? null : null;
  // The focused atom, or null when it no longer exists, for example after a delete.
  const focused = focusAtom !== null && active && focusAtom < active.elements.length ? focusAtom : null;
  useEffect(() => {
    if (focusAtom !== null && focused === null) setFocusAtom(null);
  }, [focusAtom, focused]);

  // The newest lines of the output stay in sight, as in a terminal.
  useEffect(() => {
    const panel = outputRef.current;
    if (panel) panel.scrollTop = panel.scrollHeight;
  }, [output]);

  // The view is redrawn only when what it shows changes.
  useEffect(() => {
    if (state && viewerRef.current) {
      // Each structure of the scene keeps its own colours; a scene that lost structures forgets
      // them, because the positions have shifted.
      if (state.structures.length < colours.current.size) colours.current.clear();
      if (state.structures.length < representations.current.size) representations.current.clear();
      let own = colours.current.get(state.active);
      if (!own) colours.current.set(state.active, (own = new Map()));
      viewerRef.current.display.colours = own;
      let reps = representations.current.get(state.active);
      if (!reps) representations.current.set(state.active, (reps = new Map()));
      viewerRef.current.display.representations = reps;
      shownActive.current = state.active;
      const active = state.structures[state.active];
      // A new session or another structure of the scene is a different structure: the view frames it.
      const key = `${state.session_id}:${active?.entry_id ?? state.active}`;
      viewerRef.current.show({ structures: state.structures, active: state.active, selection: state.selection, key }, { focus: focused, preview,
        coordinate: state.reaction_coordinate?.atoms.map((a) => a - 1) ?? null });
      if (reframe.current) {
        reframe.current = false;
        viewerRef.current.fit();
      }
    }
  }, [state, focused, preview, drawing, displayTick]);

  // While structures are pending a chemistry check, ask once for a follow-up answer, which the
  // service uses to check more of them (api/editor.py, CHECK_BUDGET_ATOMS). The request is made
  // again only when the pending count changed, so a structure the service will not check until
  // it is active does not cause requests without end.
  const pendingCount = state ? state.structures.filter((s) => !s.chemistry_checked).length : 0;
  useEffect(() => {
    if (!state || pendingCount === 0) return;
    const key = `${state.session_id}:${state.revision}:${pendingCount}`;
    if (followedUp.current === key) return;
    followedUp.current = key;
    client.state(state.session_id).then((next) => {
      if (latest.current && latest.current.session_id === next.session_id && latest.current.revision === next.revision) accept(next);
    }, failed);
  }, [client, state, pendingCount, accept, failed]);

  /** Carries out what the service asks the window to do for a window command. */
  const perform = (action: ActionOut | null | undefined) => {
    if (!action) return;
    const args = action.args as Record<string, unknown>;
    const viewer = viewerRef.current;
    switch (action.name) {
      case "tool":
        setTool(args.tool as Tool);
        break;
      case "bind":
        keymap.bind(args.chord as string, args.line as string | null);
        break;
      case "keys":
        setShowKeys(true);
        break;
      case "fit":
        viewer?.fit(args.atoms as number[] | null);
        break;
      case "center":
        viewer?.center(args.atoms as number[]);
        break;
      case "turn":
        viewer?.turn(args.axis as "x" | "y" | "z", args.degrees as number);
        break;
      case "style":
        if (viewer) viewer.display.style = args.style as DisplayStyle;
        setDisplayTick((n) => n + 1);
        break;
      case "colour":
        if (args.scheme) viewer?.colourScheme(args.atoms as number[], args.scheme as "chain" | "ss" | "bfactor");
        else {
          for (const atom of args.atoms as number[]) {
            if (args.colour === null) viewer?.display.colours.delete(atom);
            else viewer?.display.colours.set(atom, args.colour as string);
          }
        }
        setDisplayTick((n) => n + 1);
        break;
      case "represent":
        viewer?.represent(args.representation as Representation, args.atoms as number[] | null, args.shown as boolean);
        setDisplayTick((n) => n + 1);
        break;
      case "images":
        if (viewer) viewer.display.images = args.counts as [number, number, number];
        reframe.current = true;
        setDisplayTick((n) => n + 1);
        break;
      case "shown":
        if (viewer) viewer.display[args.what as Shown] = args.shown as boolean;
        setDisplayTick((n) => n + 1);
        break;
    }
  };

  /** Marks a successful reframing command, before its state is drawn. */
  const noteReframe = (ok: boolean, line: string | null | undefined) => {
    if (ok && line && line.trim() !== "cell" && REFRAMING_COMMANDS.has(line.trim().split(/[\s,]+/)[0] ?? "")) reframe.current = true;
  };

  const finished = (out: CommandOut) => {
    noteReframe(out.ok && out.kind === "edit", out.line);
    accept(out.state);
    const feedback: FeedbackOut[] = [{ kind: "echo", text: out.line }];
    if (!out.ok) feedback.push({ kind: "error", text: out.error ?? "" });
    else if (out.message) feedback.push({ kind: "message", text: out.message });
    report(feedback);
    perform(out.action);
  };

  const answered = (out: InputOut) => {
    // A command entered on the command line ran when its echo arrives without an error after it.
    const echo = out.feedback.find((f) => f.kind === "echo");
    noteReframe(Boolean(echo) && !out.feedback.some((f) => f.kind === "error"), echo?.text);
    accept(out.state);
    setPrompting({ prompt: out.prompt, expects: out.expects, command: out.command, preview: out.preview });
    report(out.feedback);
    perform(out.action);
  };

  /** Sends a whole command line, as a hotkey or the mouse does. */
  const run = async (line: string, source: Source) => {
    if (!state) return;
    try {
      finished(await client.command(state.session_id, line, source));
    } catch (error) {
      failed(error);
    }
  };

  /** Enters a line on the command line: a new command or the answer to the prompt. */
  const enter = async (text: string, source: Source = "typed") => {
    if (!state) return;
    try {
      answered(await client.input(state.session_id, text, source));
    } catch (error) {
      failed(error);
    }
  };

  const cancel = async () => {
    if (!state) return;
    try {
      answered(await client.cancel(state.session_id));
    } catch (error) {
      failed(error);
    }
  };

  /** Answers the current prompt with an atom, as a click or Enter on the focused atom does. */
  const answerWithAtom = async (atom: number, source: Source): Promise<boolean> => {
    const kind = prompting.expects?.kind;
    if (kind !== "atom" && kind !== "atoms" && kind !== "anchor") return false;
    setInput("");
    await enter(`${atom + 1}`, source); // a bare index works wherever a command expects atoms
    return true;
  };

  const selectAtom = (atom: number, mode: "replace" | "add" | "toggle", source: Source) => {
    const selected = state?.selection.includes(atom) ?? false;
    const line =
      mode === "replace" ? `select index ${atom + 1}`
      : mode === "toggle" && selected ? `select sele and not index ${atom + 1}`
      : `select sele or index ${atom + 1}`;
    return run(line, source);
  };

  const windowAction = async (line: string) => {
    if (line === ":cancel") {
      // Escape cancels the command being collected; with none, it leaves the Draw tool.
      if (!prompting.command && tool === "draw") setTool("select");
      setPreview(null);
      setShowKeys(false);
      setInput("");
      // The service cancels the command being collected, or says nothing when there is none.
      // The request is always sent, because a command typed just before may not have been
      // answered yet; requests reach the service in the order they are made.
      await cancel();
    } else if (line === ":keys") {
      setShowKeys((shown) => !shown);
    } else if (line === ":focus-command-line") {
      inputRef.current?.focus();
    } else {
      await run(line, "hotkey");
    }
  };

  /** Hotkeys that apply anywhere in the editor. Returns true when the key was used. */
  const hotkey = (event: KeyboardEvent): boolean => {
    const chord = chordOf(event);
    const inLine = event.target === inputRef.current;
    // While the command line holds text, standard editing keys act on that text.
    if (inLine && input !== "" && ["ctrl+z", "ctrl+y", "ctrl+shift+z", "ctrl+a", "delete"].includes(chord)) return false;
    // On an empty command line ? shows the key list; with text, ? and / are typed.
    if (inLine && chord === "?" && input === "") {
      event.preventDefault();
      setShowKeys(true);
      return true;
    }
    if (inLine && (chord === "?" || chord === "/")) return false;
    const line = keymap.lookup(chord);
    if (line === undefined) return false;
    event.preventDefault();
    void windowAction(line);
    return true;
  };

  const onInputKey = async (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key === "Enter") {
      event.preventDefault();
      const text = input;
      setInput("");
      setPreview(null);
      if (text.trim() !== "" && !prompting.command) history.current.push(text);
      historyIndex.current = null;
      await enter(text);
    } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
      // Up and Down browse the lines typed in this editor, newest first.
      event.preventDefault();
      const lines = history.current;
      if (lines.length === 0) return;
      let i = historyIndex.current;
      if (event.key === "ArrowUp") i = i === null ? lines.length - 1 : Math.max(0, i - 1);
      else i = i === null || i + 1 >= lines.length ? null : i + 1;
      historyIndex.current = i;
      setInput(i === null ? "" : lines[i] ?? "");
    } else if (event.key === "Tab" && input.trim() !== "" && state) {
      event.preventDefault();
      const { completions } = await client.complete(state.session_id, input).catch(() => ({ completions: [] as string[] }));
      if (completions.length > 0) {
        setInput(completions[0] + (completions.length === 1 ? " " : ""));
        if (completions.length > 1) report([{ kind: "message", text: completions.map((c) => c.split(" ").pop()).join("  ") }]);
      }
    } else {
      hotkey(event);
    }
  };

  const onViewerKey = async (event: KeyboardEvent<HTMLDivElement>) => {
    const viewer = viewerRef.current;
    const count = active?.elements.length ?? 0;
    if (hotkey(event)) return;
    const plain = !event.ctrlKey && !event.metaKey && !event.altKey;
    switch (event.key) {
      case "ArrowLeft":
      case "ArrowRight":
      case "ArrowUp":
      case "ArrowDown": {
        event.preventDefault();
        if (event.altKey && state && state.selection.length > 0 && viewer) {
          // Alt+arrows turn the selection as one rigid body about the screen's axes.
          const horizontal = event.key === "ArrowLeft" || event.key === "ArrowRight";
          const axis = viewer.screenAxis(horizontal ? "y" : "x").map(round);
          const sign = event.key === "ArrowRight" || event.key === "ArrowDown" ? 1 : -1;
          await run(`pivot sele, ${axis.join(" ")}, ${sign * PIVOT_STEP_DEGREES}`, "hotkey");
          return;
        }
        if (event.shiftKey && (event.key === "ArrowUp" || event.key === "ArrowDown")) {
          viewer?.zoom(event.key === "ArrowUp" ? 0.85 : 1 / 0.85);
        } else {
          const step = 15;
          viewer?.orbit(event.key === "ArrowLeft" ? -step : event.key === "ArrowRight" ? step : 0, event.key === "ArrowUp" ? step : event.key === "ArrowDown" ? -step : 0);
        }
        return;
      }
      case "]":
      case "[":
        if (count > 0) {
          event.preventDefault();
          const delta = event.key === "]" ? 1 : -1;
          setFocusAtom(focused === null ? (delta > 0 ? 0 : count - 1) : (focused + delta + count) % count);
        }
        return;
      case " ":
        if (focused !== null) {
          event.preventDefault();
          await selectAtom(focused, "toggle", "hotkey");
        }
        return;
      case "Enter": {
        // Enter picks the focused atom for a prompt that asks for an atom. A prompt that waits
        // for anything else, or with no atom focused, takes Enter as on the command line: it
        // accepts the argument's default, such as measuring for distance.
        const wantsAtom = ["atom", "atoms", "anchor"].includes(prompting.expects?.kind ?? "");
        if (focused !== null && (wantsAtom || !prompting.command)) {
          event.preventDefault();
          if (!(await answerWithAtom(focused, "hotkey"))) await selectAtom(focused, "replace", "hotkey");
        } else if (prompting.command) {
          event.preventDefault();
          setInput("");
          setPreview(null);
          await enter("", "hotkey");
        }
        return;
      }
    }
    if (tool === "draw" && plain && drawKeys.key(event.key)) {
      event.preventDefault();
      setDrawTick((n) => n + 1);
      return;
    }
    // In the Select tool, typing goes to the command line.
    if (plain && event.key.length === 1) {
      event.preventDefault();
      setInput((text) => text + event.key);
      inputRef.current?.focus();
    }
  };

  const onPointerDown = (event: PointerEvent<HTMLDivElement>) => {
    const viewer = viewerRef.current;
    if (!viewer || !active || !state) return;
    const pick = viewer.pick(event.clientX, event.clientY);
    const start: DragStart = { x: event.clientX, y: event.clientY, pick, button: event.button, shift: event.shiftKey, ctrl: event.ctrlKey || event.metaKey, moved: false };
    if (pick.kind === "atom" && tool === "select" && event.button === 0 && !prompting.command && event.altKey) {
      // Alt-drag turns the selection, or the atom's molecule, as one rigid body (pivot).
      const inSelection = state.selection.includes(pick.atom);
      start.pivot = inSelection ? { atoms: [...state.selection], spec: "sele" }
        : { atoms: moleculeOf(active.bonds, pick.atom), spec: `bm. index ${pick.atom + 1}` };
      viewer.rotationEnabled = false;
    } else if (pick.kind === "atom" && tool === "select" && event.button === 0 && !prompting.command) {
      const inSelection = state.selection.includes(pick.atom);
      start.atoms = inSelection ? [...state.selection] : [pick.atom];
      start.spec = inSelection ? "sele" : `index ${pick.atom + 1}`;
      const at = active.coordinates_angstrom[pick.atom];
      if (at) start.from = viewer.pointOnViewPlane(event.clientX, event.clientY, at);
      viewer.rotationEnabled = false;
    }
    // In the Draw tool a press on an atom starts a bond or an edit of that atom, so the view
    // does not turn while the pointer moves.
    if (pick.kind === "atom" && tool === "draw") {
      start.drawFrom = pick.atom;
      viewer.rotationEnabled = false;
    }
    // While the prompt asks for a distance, angle or dihedral, a drag in empty space sets it.
    if (pick.kind === "empty" && prompting.preview && prompting.expects?.kind === "number") {
      start.motion = prompting.preview;
      viewer.rotationEnabled = false;
    }
    drag.current = start;
    setDragKind(start.motion ? { kind: "value" } : start.atoms || start.pivot ? { kind: "atoms" }
      : start.drawFrom !== undefined ? { kind: "bond" } : { kind: "view", button: event.button });
  };

  const onPointerMove = (event: PointerEvent<HTMLDivElement>) => {
    const start = drag.current;
    if (!start) {
      const viewer = viewerRef.current;
      if (!viewer || !active) return;
      const kind = viewer.pick(event.clientX, event.clientY).kind;
      const modifier = event.shiftKey || event.ctrlKey || event.metaKey;
      setHover((h) => (h.over === kind && h.modifier === modifier ? h : { over: kind, modifier }));
      return;
    }
    if (!active) return;
    if (Math.hypot(event.clientX - start.x, event.clientY - start.y) > DRAG_THRESHOLD_PX) start.moved = true;
    if (!start.moved) return;
    if (start.pivot && viewerRef.current) {
      const turn = pivotFromDrag(viewerRef.current.screenAxis("y"), viewerRef.current.screenAxis("x"), event.clientX - start.x, event.clientY - start.y);
      start.pivot.axis = turn.axis;
      start.pivot.degrees = turn.degrees;
      setPreview(previewPivot(active.coordinates_angstrom, start.pivot.atoms, turn.axis, turn.degrees));
    } else if (start.motion) {
      start.value = valueFromDrag(start.motion, event.clientY - start.y);
      setInput(start.value);
      setPreview(previewValue(active.coordinates_angstrom, start.motion, Number(start.value)));
    } else if (start.atoms && start.from) {
      const to = viewerRef.current!.pointOnViewPlane(event.clientX, event.clientY, start.from);
      setPreview(previewMove(active.coordinates_angstrom, start.atoms, [to[0] - start.from[0], to[1] - start.from[1], to[2] - start.from[2]]));
    }
  };

  const onPointerUp = async (event: PointerEvent<HTMLDivElement>) => {
    const viewer = viewerRef.current;
    const start = drag.current;
    drag.current = null;
    setDragKind(null);
    if (!viewer || !start || !active) return;
    viewer.rotationEnabled = true;
    if (start.moved && start.motion && start.value !== undefined) {
      // The drag ends: the service sets the value and answers with the new structure.
      setInput("");
      await enter(start.value, "mouse");
      setPreview(null);
      return;
    }
    if (start.moved && start.pivot?.axis && start.pivot.degrees) {
      const axis = start.pivot.axis.map(round);
      await run(`pivot ${start.pivot.spec}, ${axis.join(" ")}, ${start.pivot.degrees.toFixed(2)}`, "mouse");
      setPreview(null);
      return;
    }
    if (start.pivot) return; // an Alt-click without a drag changes nothing
    if (start.moved && start.spec && start.from) {
      const to = viewer.pointOnViewPlane(event.clientX, event.clientY, start.from);
      const by = [to[0] - start.from[0], to[1] - start.from[1], to[2] - start.from[2]].map(round4);
      await run(`move ${start.spec}, ${by.join(" ")}`, "mouse");
      setPreview(null);
      return;
    }
    if (start.moved && start.drawFrom !== undefined) {
      // A drag in the Draw tool from one atom to another bonds them; a drag that ends anywhere
      // else changes nothing.
      const end = viewer.pick(event.clientX, event.clientY);
      if (start.button === 0 && end.kind === "atom" && end.atom !== start.drawFrom) {
        await run(`bond ${start.drawFrom + 1}, ${end.atom + 1}, ${drawKeys.current.bondOrder}`, "mouse");
      }
      return;
    }
    if (start.moved) return; // the view was rotated
    const pick = start.pick;
    const { element, bondOrder } = drawKeys.current;
    if (tool === "draw") {
      if (start.button === 2) {
        if (pick.kind === "atom") await run(`delete index ${pick.atom + 1}`, "mouse");
        else if (pick.kind === "bond") await run(`unbond ${pick.a + 1}, ${pick.b + 1}`, "mouse");
      } else if (pick.kind === "empty") {
        await run(`add ${element}, ${pick.point.map(round4).join(" ")}`, "mouse");
      } else if (pick.kind === "atom") {
        if (active.elements[pick.atom] !== element) await run(`element ${element}, index ${pick.atom + 1}`, "mouse");
        else await run(`add ${element}, ${pick.atom + 1}, ${bondOrder}`, "mouse");
      } else if (pick.kind === "bond") {
        const current = active.bonds.find(([a, b]) => a === pick.a && b === pick.b)?.[2] ?? 1;
        await run(`bond ${pick.a + 1}, ${pick.b + 1}, ${current >= 3 ? 1 : Math.floor(current) + 1}`, "mouse");
      }
      return;
    }
    if (pick.kind === "atom") {
      if (!(await answerWithAtom(pick.atom, "mouse"))) await selectAtom(pick.atom, start.ctrl ? "toggle" : start.shift ? "add" : "replace", "mouse");
    } else if (pick.kind === "empty" && state && state.selection.length > 0 && !prompting.command) {
      await run("select none", "mouse");
    }
  };

  /** Writes the active structure in a format and hands it to the browser as a download. */
  const saveAs = async (format: WriteFormat) => {
    if (!state) return;
    try {
      const file = await client.writeFile(state.session_id, format);
      const url = URL.createObjectURL(new Blob([file.text], { type: "text/plain" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = file.file_name;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 0);
      report([{ kind: "message", text: `saved ${file.file_name}` }]);
    } catch (error) {
      failed(error);
    }
  };

  // A ligand the host sketched is added once, when the editor shows a session.
  useEffect(() => {
    if (!sketchedLigand || !state || ligandsAdded.current.has(sketchedLigand.id)) return;
    ligandsAdded.current.add(sketchedLigand.id);
    client.addLigand(state.session_id, sketchedLigand.molfile).then(finished, failed);
  }, [sketchedLigand, state, client]);

  const addTypedLigand = () => {
    const smiles = ligandSmiles.trim();
    if (smiles === "") return;
    setLigandSmiles("");
    void run(`ligand ${smiles}`, "mouse");
  };

  const reopen = () => {
    if (!state) return;
    // The service lost the session (it restarted, or the session expired): open a new one on the
    // structures this editor last showed. Undo history does not survive.
    closeReopened.current?.();
    closeReopened.current = openSession({ structures: state.structures.map(structureRecord) });
  };

  // Structures of a scene whose chemistry check the service has not done yet (it checks a few
  // structures in each answer), by 0-based position.
  const unchecked = state ? state.structures.flatMap((s, i) => (s.chemistry_checked ? [] : [i])) : [];
  const drawingMode = tool === "draw";
  // The groups the fragment command attaches, from the service's vocabulary.
  const fragments = vocabulary?.commands.find((c) => c.name === "fragment")?.args[0]?.choices ?? [];
  /** What a hotkey does, in the service's plain words: its description of the line, or the summary
   * of a command the line names alone; a line it has no words for is shown as typed. */
  const describe = (line: string): string => vocabulary?.key_descriptions[line]
    ?? vocabulary?.commands.find((c) => c.name === line.trim())?.summary.replace(/\.$/, "")
    ?? line;
  /** A fragment from the menu starts the fragment command as typing its name would, and the
   * prompt asks for the atom. A command still being collected is cancelled first. */
  const startFragment = async (group: string) => {
    if (prompting.command) await cancel();
    setInput("");
    await enter(`fragment ${group}`, "mouse");
    viewerHost.current?.focus();
  };

  return (
    <div className="qcw-editor">
      <div className="qcw-toolbar" role="toolbar" aria-label="Editor tools">
        <button type="button" aria-pressed={tool === "select"} onClick={() => void run("tool select", "mouse")}>Select</button>
        <button type="button" aria-pressed={tool === "draw"} onClick={() => void run("tool draw", "mouse")}>Draw</button>
        <label className="qcw-fragment">
          <span>Attach a group</span>
          <select value="" disabled={fragments.length === 0 || !state} onChange={(e) => { if (e.target.value) void startFragment(e.target.value); }}>
            <option value="" disabled>Fragment</option>
            {fragments.map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
        </label>
        <form className="qcw-fragment" onSubmit={(e) => { e.preventDefault(); addTypedLigand(); }}>
          <label htmlFor="qcw-ligand">Add a ligand</label>
          <input id="qcw-ligand" className="qcw-ligand-input" value={ligandSmiles} onChange={(e) => setLigandSmiles(e.target.value)}
            placeholder="SMILES, e.g. c1ccccc1O" spellCheck={false} autoComplete="off" disabled={!state} data-testid="ligand-smiles" />
          <button type="submit" disabled={!state || ligandSmiles.trim() === ""}>Add</button>
        </form>
        <label className="qcw-fragment">
          <span>Save as</span>
          <select value="" disabled={!state} onChange={(e) => { if (e.target.value) void saveAs(e.target.value as WriteFormat); }} data-testid="save-as">
            <option value="" disabled>Format</option>
            {SAVE_FORMATS.map(([format, label]) => <option key={format} value={format}>{label}</option>)}
          </select>
        </label>
        <button type="button" ref={keysButton} onClick={() => setShowKeys((shown) => !shown)} aria-expanded={showKeys}>Keys</button>
      </div>
      <div className="qcw-main">
      <div
        className="qcw-viewer"
        ref={viewerHost}
        tabIndex={0}
        role="region"
        aria-label="3D view. Arrow keys rotate, Shift with Up or Down zooms, Alt with the arrows turns the selected atoms, ] and [ move between atoms, Space selects the atom, Enter picks it."
        data-testid="viewer"
        onKeyDown={onViewerKey}
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={() => { drag.current = null; setDragKind(null); if (viewerRef.current) viewerRef.current.rotationEnabled = true; }}
        onPointerLeave={() => { if (!drag.current) setHover((h) => ({ ...h, over: "empty" })); }}
        style={{ cursor: viewerCursor({ tool, over: hover.over, modifier: hover.modifier, drag: dragKind,
          valuePrompt: Boolean(prompting.preview && prompting.expects?.kind === "number") }) }}
        onContextMenu={(e) => e.preventDefault()}
      />
      {active && <StructurePanel structure={active} run={(line) => void run(line, "mouse")} />}
      </div>
      <div className="qcw-status" data-testid="status">
        {lost && (
          <span className="qcw-issue" role="alert">
            {lost} <button onClick={reopen}>Reopen the structure</button>
          </span>
        )}
        {state && state.structures.length > 1 && <span>structure {state.active + 1} of {state.structures.length}</span>}
        {active && <span>{active.elements.length} atoms</span>}
        {active && <span>charge {active.charge}</span>}
        {active && <span>{active.electrons} electrons</span>}
        {state && <span>{state.selection.length} selected</span>}
        {focused !== null && active && <span data-testid="focused-atom">atom {focused + 1}: {active.elements[focused]}</span>}
        {active && active.chemistry_problems.length > 0 && (
          <div className="qcw-problems" data-testid="problems">
            <div className="qcw-problems-head">
              <span>Chemistry check</span>
              {fixes(active.chemistry_problems).map((fix) => (
                <button key={fix} type="button" onClick={() => void run(fix, "mouse")}>{FIX_LABELS[fix] ?? fix}</button>
              ))}
            </div>
            <ul>
              {active.chemistry_problems.map((p, i) => (
                <li key={i}>
                  {p.message}
                  {p.atoms.length > 0 && (
                    <button type="button" className="qcw-link" onClick={() => void run(`select index ${p.atoms.map((a) => a + 1).join("+")}`, "mouse")}>
                      {p.atoms.length === 1 ? "Select the atom" : "Select the atoms"}</button>
                  )}
                </li>
              ))}
            </ul>
          </div>
        )}
        {unchecked.length > 0 && (
          <span data-testid="unchecked">
            {unchecked.length > 3 ? `chemistry check pending for ${unchecked.length} structures` : `chemistry check pending for structure ${unchecked.map((i) => i + 1).join(", ")}`}
          </span>
        )}
        {active && active.v1_issues.length > 0 && <span className="qcw-issue">{active.v1_issues.join("; ")}</span>}
        {active && active.has_metal && !metalDismissed.has(active.entry_id ?? "") && (
          <span className="qcw-issue" role="note" data-testid="metal-note">
            {METAL_NOTE}{" "}
            <button type="button" className="qcw-link" onClick={() => setMetalDismissed((s) => new Set([...s, active.entry_id ?? ""]))}>Dismiss</button>
          </span>
        )}
        {active && hidesWaters(active) && <span data-testid="waters-hidden">waters hidden; type show everything, solvent to show them</span>}
      </div>
      <div className="qcw-output" ref={outputRef} role="log" aria-live="polite" data-testid="output">
        {output.map((f, i) => (
          <div key={i} className={`qcw-${f.kind}`}>{f.kind === "echo" ? `> ${f.text}` : f.text}</div>
        ))}
      </div>
      <div className="qcw-commandline">
        <label htmlFor="qcw-command" className="qcw-prompt" data-testid="prompt">{prompting.prompt}:</label>
        <input
          id="qcw-command"
          ref={inputRef}
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={onInputKey}
          autoComplete="off"
          spellCheck={false}
          data-testid="command-input"
        />
        <span className={drawingMode ? "qcw-mode qcw-mode-draw" : "qcw-mode"} data-testid="mode">
          {drawingMode ? `Draw: keys set the element (${drawKeys.current.element}) and bond order (${drawKeys.current.bondOrder})` : "Keys type commands"}
        </span>
      </div>
      {showKeys && (
        <div className="qcw-keys" role="dialog" aria-label="Editor keys" data-testid="keys" ref={keysPanel}>
          <div className="qcw-keys-head">
            <h2>Editor keys</h2>
            <button type="button" aria-label="Close the key list" onClick={() => setShowKeys(false)}>×</button>
          </div>
          <table>
            <tbody>
              {keymap.entries().map(([chord, line]) => (
                <tr key={chord}><td><kbd>{chord}</kbd></td><td>{describe(line)}</td></tr>
              ))}
            </tbody>
          </table>
          <p>In the 3D view: arrows rotate, Shift+Up and Shift+Down zoom, ] and [ move between atoms, Space selects, Enter picks the atom for a prompt or accepts the prompt's default.</p>
          <p>Drag a selected atom to move the selection. Alt with the arrows turns the selected atoms by 15°, and an Alt-drag on an atom turns the selection, or the atom's molecule, about its centre (<code>pivot</code>).</p>
          <p>On an empty command line, ? shows this list.</p>
          <p>In the Draw tool: type an element symbol, or 1, 2 or 3 for the bond order. Press / to type a command.</p>
          <p>Change a hotkey with <code>bind ctrl+k, dihedral</code>, or remove one with <code>bind ctrl+k, none</code>. Press Escape or click outside this list to close it.</p>
        </div>
      )}
    </div>
  );
}
