// The 3D editor in a frame. The editor page (editor.html, src/editorPage/main.tsx) has the
// interface's own origin and policy, and it sends every edit to the workbench service with the
// browser session's key, as this page does. This dialog opens the service session on what the
// editor shows, and the two windows talk by postMessage (src/editorPage/protocol.ts): the frame
// says "qcw:editor-ready", this dialog answers "qcw:editor-open" with the session's ID, the frame
// sends "qcw:editor-session" with the ID of each session it shows, and when the researcher chooses
// the dialog's Use this structure, this dialog sends "qcw:editor-export" and the frame answers
// "qcw:editor-use" with the edited structure and its command log. Only the frame's own window, with
// this page's origin, is heard.
//
// The dialog closes the sessions when it closes, because a frame that is removed ends without
// running its own clean-up, and the service keeps at most 32 sessions open. A session the service
// creates after the researcher has closed the dialog is closed when it arrives. When the page is
// discarded, the dialog closes the sessions with a keepalive request; when the browser keeps the
// page in its back-forward cache, the sessions stay open, so the editor works again when the
// researcher comes back.
import { useEffect, useId, useRef, useState } from "react";
import type { EditorSessionIn } from "@qcw/editor";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { useApi } from "../app/api-context";
import { isEditorMessage, type EditorExportMessage, type EditorLigandMessage, type EditorOpenMessage, type MarkedCoordinate, type SceneStructure, type StructureRecord } from "../editorPage/protocol";
import type { Purpose } from "../submit/handoff";
import { SketchDialog } from "../submit/SketchDialog";
import { Marking } from "../ui/Badges";
import { Dialog } from "../ui/Dialog";

/** What the editor hands back: the structure as XYZ text, its command log, its name and charge,
 *  and the structure the log starts from, as the service exported it: a molecule record with its
 *  bonds and bond orders, and its charge. */
export interface EditedStructure {
  xyz: string;
  log: string;
  name: string | null;
  charge: number;
  start: { record: StructureRecord; charge: number };
  /** True when the structure holds a metal, so the form shows "Metals are unvalidated. Please check your work." */
  hasMetal?: boolean;
  /** What the structure is for, when the researcher chose Use as transition-state guess or Scan this coordinate. */
  purpose?: Purpose;
}

const LOAD_TIMEOUT_MS = 15_000;
// How long Use this structure waits for the frame's answer before it is offered again. The frame
// answers after one request to the local service, which takes well under a second for a structure
// of the editor's size limits.
const EXPORT_TIMEOUT_MS = 8_000;
const EXPORT_TIMEOUT_MESSAGE = "The 3D editor did not hand the structure over within 8 seconds, so the workbench has not used it. " +
  "Choose Use this structure again, or reload the page and open the editor again.";

export { editedOrigin, logCommands } from "./editLog";

export function EditorDialog({ open, onUse, onUseCrystal, onUseAll, onUseSetup, onClose }: { open: EditorSessionIn; onUse?: (m: EditedStructure) => void;
  /** Takes a structure with a lattice, which a molecular job cannot run. */
  onUseCrystal?: (record: StructureRecord, name: string | null) => void;
  /** When given, the dialog offers Use all structures for a scene of several, which hands every structure over. */
  onUseAll?: (structures: SceneStructure[]) => void;
  /** For a QM/MM protein system: the dialog offers Use this quantum region in place of Use this structure, and hands over
   *  the setup file (QmmmSetup JSON) of the region chosen with qmregion. */
  onUseSetup?: (setup: string) => void; onClose: () => void }) {
  const api = useApi();
  const markId = useId();
  const frame = useRef<HTMLIFrameElement>(null);
  // What the dialog opens, as it was when the dialog opened; a host that renders a new object
  // with the same content does not open another session.
  const opening = useRef(open);
  // The service sessions the dialog and the frame opened, which this dialog closes.
  const sessions = useRef(new Set<string>());
  const [session, setSession] = useState<string | null>(null);
  const [ready, setReady] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  // Use this structure waits until the editor shows a session, and while an export is under way.
  const [showing, setShowing] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [sceneCount, setSceneCount] = useState(1);
  // The reaction coordinate marked in the editor, which Scan this coordinate hands over.
  const [marked, setMarked] = useState<MarkedCoordinate | null>(null);
  const [sketching, setSketching] = useState(false);
  // A sketched ligand goes to the editor, which adds it near the selection.
  const sendLigand = (molfile: string) => {
    setSketching(false);
    const own = frame.current?.contentWindow;
    if (!own) return;
    const message: EditorLigandMessage = { type: "qcw:editor-ligand", molfile };
    own.postMessage(message, location.origin);
  };
  const exportTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  // True from Use this structure until the answer or the timeout, so the dialog ignores an
  // answer that arrives after the timeout message (the researcher may have kept editing).
  const exportPending = useRef(false);
  const stopExportTimer = () => {
    if (exportTimer.current !== null) clearTimeout(exportTimer.current);
    exportTimer.current = null;
  };
  useEffect(() => stopExportTimer, []);
  const exportStructure = (what: "structure" | "all" | "qmmm" | "ts-guess" | "scan" = "structure") => {
    const own = frame.current?.contentWindow;
    if (!own) return;
    setProblem(null);
    setExporting(true);
    exportPending.current = true;
    stopExportTimer();
    exportTimer.current = setTimeout(() => {
      exportTimer.current = null;
      exportPending.current = false;
      setExporting(false);
      setProblem(what === "qmmm" ? EXPORT_TIMEOUT_MESSAGE.replaceAll("structure", "quantum region") : EXPORT_TIMEOUT_MESSAGE);
    }, EXPORT_TIMEOUT_MS);
    const message: EditorExportMessage = { type: "qcw:editor-export", ...(what === "all" ? { all: true } : what === "qmmm" ? { qmmm: true } : what === "structure" ? {} : { purpose: what }) };
    own.postMessage(message, location.origin);
  };
  useEffect(() => {
    const opened = sessions.current;
    const closeAll = (keepalive: boolean) => {
      for (const id of opened) void api.closeEditorSession(id, { keepalive }).catch(() => undefined);
      opened.clear();
    };
    // persisted is true when the browser keeps the page in its back-forward cache.
    const unload = (event: PageTransitionEvent) => { if (!event.persisted) closeAll(true); };
    window.addEventListener("pagehide", unload);
    return () => {
      window.removeEventListener("pagehide", unload);
      closeAll(false);
    };
  }, [api]);
  // The dialog asks the service for one session, however often React runs the effect: StrictMode
  // runs it, its clean-up and it again when the dialog mounts in development. Whether the dialog
  // is still open is decided when the answer arrives, so a session that arrives after the
  // dialog has closed is closed.
  const mounted = useRef(false);
  const requested = useRef(false);
  useEffect(() => {
    mounted.current = true;
    if (!requested.current) {
      requested.current = true;
      api.openEditorSession(opening.current).then((state) => {
        if (!mounted.current) {
          void api.closeEditorSession(state.session_id).catch(() => undefined);
          return;
        }
        sessions.current.add(state.session_id);
        setSession(state.session_id);
      }, (error: unknown) => {
        if (mounted.current) setProblem(`The workbench service could not open the structure in the 3D editor: ${error instanceof Error ? error.message : String(error)}`);
      });
    }
    return () => { mounted.current = false; };
  }, [api]);
  const loadTimer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const stopLoadTimer = () => {
    if (loadTimer.current !== null) clearTimeout(loadTimer.current);
    loadTimer.current = null;
  };
  useEffect(() => {
    const own = frame.current?.contentWindow;
    if (!ready || session === null || !own) return;
    const message: EditorOpenMessage = { type: "qcw:editor-open", session_id: session };
    own.postMessage(message, location.origin);
  }, [ready, session]);
  useEffect(() => {
    const listen = (event: MessageEvent) => {
      const own = frame.current?.contentWindow;
      if (!own || event.source !== own || event.origin !== location.origin || !isEditorMessage(event.data)) return;
      const data = event.data;
      if (data.type === "qcw:editor-ready") {
        stopLoadTimer();
        setReady(true);
      } else if (data.type === "qcw:editor-session") {
        sessions.current.add(data.session_id);
        setShowing(true);
      } else if (data.type === "qcw:editor-scene") {
        setSceneCount(data.count);
      } else if (data.type === "qcw:editor-coordinate") {
        setMarked(data.coordinate);
      } else if (data.type === "qcw:editor-use-all") {
        if (!exportPending.current) return;
        exportPending.current = false;
        stopExportTimer();
        setExporting(false);
        setProblem(null);
        onUseAll?.(data.structures);
      } else if (data.type === "qcw:editor-use-crystal") {
        if (!exportPending.current) return;
        exportPending.current = false;
        stopExportTimer();
        setExporting(false);
        setProblem(onUseCrystal ? null : "This structure is a crystal. Open it from New job under Crystal or slab to compute it.");
        onUseCrystal?.(data.record, data.name);
      } else if (data.type === "qcw:editor-use-qmmm") {
        if (!exportPending.current) return;
        exportPending.current = false;
        stopExportTimer();
        setExporting(false);
        setProblem(null);
        onUseSetup?.(data.setup);
      } else if (data.type === "qcw:editor-error") {
        exportPending.current = false;
        stopExportTimer();
        setExporting(false);
        setProblem(data.message);
      } else {
        if (!exportPending.current) return;
        exportPending.current = false;
        stopExportTimer();
        setExporting(false);
        setProblem(null);
        onUse?.({ xyz: data.xyz, log: data.log, name: data.name, charge: data.molecule.charge ?? 0,
          start: { record: data.start, charge: data.start_charge }, ...(data.has_metal ? { hasMetal: true } : {}),
          ...(data.purpose === "ts-guess" ? { purpose: { task: "ts" } } : data.purpose === "scan" && data.coordinate
            ? { purpose: { task: "scan", coordinate: data.coordinate } } : {}) });
      }
    };
    window.addEventListener("message", listen);
    return () => window.removeEventListener("message", listen);
  }, [onUse, onUseCrystal, onUseAll, onUseSetup]);
  useEffect(() => {
    loadTimer.current = setTimeout(() => {
      loadTimer.current = null;
      setProblem((p) => p ?? "The 3D editor did not load. Reload the page and open the editor again.");
    }, LOAD_TIMEOUT_MS);
    return stopLoadTimer;
  }, []);
  return (
    <Dialog title={onUseSetup ? "Choose the quantum region" : "Edit in 3D"} size="lg" maximisable resizable className="group/editor" initialFocus={frame}
      onClose={() => { stopLoadTimer(); onClose(); }}
      actions={(close) => <>
        {onUseSetup
          ? <Button type="button" disabled={!showing || exporting} onClick={() => exportStructure("qmmm")}>Use this quantum region</Button>
          : <Button type="button" disabled={!showing || exporting} onClick={() => exportStructure()}>Use this structure</Button>}
        {!onUseSetup && <>
          <Button type="button" variant="outline" disabled={!showing || exporting} onClick={() => exportStructure("ts-guess")}>Use as transition-state guess</Button>
          <Button type="button" variant="outline" disabled={!showing || exporting || !marked} aria-describedby={markId}
            title={marked ? undefined : "Mark the coordinate with the reaction_coordinate command first."} onClick={() => exportStructure("scan")}>Scan this coordinate</Button>
        </>}
        {onUseAll && sceneCount > 1 && (
          <Button type="button" variant="outline" disabled={!showing || exporting} onClick={() => exportStructure("all")}>Use all {sceneCount} structures</Button>
        )}
        {!onUseSetup && <Button type="button" variant="outline" disabled={!showing} onClick={() => setSketching(true)}>Sketch a ligand</Button>}
        <Button type="button" variant="outline" onClick={() => close()}>Cancel</Button>
      </>}>
      <div className="flex h-full flex-col">
        {onUseSetup ? <Hint className="mb-2">Select atoms and type <code>qmregion sele</code>, or type a selection, for example{" "}
          <code>qmregion (byres within 4 of resi 57) and sidechain and not resn PRO</code>. The editor lists the bonds the region cuts, or says why a job
          could not run it. Then choose Use this quantum region.</Hint> : <Hint className="mb-2">The workbench service applies each edit, keeps a log of the commands, and stores the log
          in the job's provenance. Type help in the editor's command line for the list of commands.</Hint>}
        <iframe ref={frame} title="3D editor" src="editor.html"
          className="block h-[70vh] w-full rounded-md border border-input bg-surface group-data-[maximised=true]/editor:h-auto group-data-[maximised=true]/editor:min-h-0 group-data-[maximised=true]/editor:flex-1" />
        {!onUseSetup && <Hint id={markId} className="mt-2" role="status">{marked
          ? `Marked reaction coordinate: ${marked.kind} ${marked.atoms.join("-")}, ${marked.kind === "distance" ? `${marked.value.toFixed(3)} Å` : `${marked.value.toFixed(1)}°`}.`
          : <>To scan a bond length, angle or dihedral, mark its atoms with <code>reaction_coordinate</code>, for example <code className="whitespace-nowrap">rc 1, 3</code>.</>}</Hint>}
        {!ready && !problem && <p role="status" className="mt-2">Loading the 3D editor...</p>}
        {ready && !showing && !problem && <p role="status" className="mt-2">Opening the structure...</p>}
        {problem && <Marking as="p" tone="warning" role="alert">{problem}</Marking>}
      </div>
      {sketching && <SketchDialog onUse={sendLigand} onClose={() => setSketching(false)} />}
    </Dialog>
  );
}
