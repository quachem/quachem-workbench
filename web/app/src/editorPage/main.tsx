// The 3D editor page, editor.html, which the interface opens in a frame of its own origin
// (src/editor/EditorDialog.tsx). The page says "qcw:editor-ready" to its parent, shows the
// service session whose ID the parent sends with "qcw:editor-open", posts "qcw:editor-session"
// with the ID of each session it shows so the parent can close it, and posts "qcw:editor-use"
// with the edited structure and its command log when the parent sends "qcw:editor-export", which it
// does when the researcher chooses Use this structure in the dialog (protocol.ts). The parent opens the first session itself, so a session the service creates
// after the researcher has closed the dialog still reaches the parent, which closes it. The
// workbench service edits the structure; this page draws it. The parent closes the sessions,
// because a frame that the parent removes ends without running React's clean-up. The page has
// the interface's own policy (style-src 'self'), so its styles come from the bundle's stylesheet
// only; the viewer and three.js set style properties on elements, which that policy allows.
import { EditorClient, MoleculeEditor, type EditorStateOut } from "@qcw/editor";
import { StrictMode, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import "../styles/tokens.css";
import "./editorPage.css";
import { isEditorExportMessage, isEditorLigandMessage, isEditorOpenMessage, type EditorMessage, type StructureRecord, type UsePurpose } from "./protocol";
import { editorTransport, signedIn } from "./transport";

const framed = window.parent !== window;

function post(message: EditorMessage): void {
  window.parent.postMessage(message, location.origin);
}

function EditorPage() {
  const client = useMemo(() => new EditorClient(editorTransport), []);
  const [open, setOpen] = useState<{ session_id: string } | null>(null);
  const [ligand, setLigand] = useState<{ molfile: string; id: number } | null>(null);
  const state = useRef<EditorStateOut | null>(null);
  const busy = useRef(false);

  const useAll = useCallback(async () => {
    const current = state.current;
    if (!current || busy.current) return;
    busy.current = true;
    try {
      const structures = [];
      for (let i = 1; i <= current.structures.length; i++) {
        const s = current.structures[i - 1]!;
        if (s.v1_issues.length > 0) {
          post({ type: "qcw:editor-error", message: `The workbench cannot use structure ${i} (${s.name ?? "unnamed"}) in a job: ${s.v1_issues.join("; ")}.` });
          return;
        }
        const file = await client.writeFile(current.session_id, "xyz", i);
        structures.push({ xyz: file.text, name: s.name ?? null, charge: s.charge });
      }
      post({ type: "qcw:editor-use-all", structures });
    } catch (error) {
      post({ type: "qcw:editor-error",
        message: `The workbench service could not export the structures: ${error instanceof Error ? error.message : String(error)}` });
    } finally {
      busy.current = false;
    }
  }, [client]);

  const use = useCallback(async (purpose?: UsePurpose) => {
    const current = state.current;
    if (!current || busy.current) return;
    busy.current = true;
    try {
      const coordinate = current.reaction_coordinate ?? undefined;
      if (purpose === "scan" && !coordinate) {
        post({ type: "qcw:editor-error", message: "No reaction coordinate is marked, so there is nothing to scan. Mark one with reaction_coordinate, for example rc 1, 3." });
        return;
      }
      const exported = await client.exportSession(current.session_id);
      const active = exported.structures[exported.active];
      if (active?.lattice) {
        if (purpose) {
          post({ type: "qcw:editor-error", message: "Scans and transition-state searches do not work for crystals and slabs yet. Use this structure without a reaction coordinate." });
          return;
        }
        // A crystal goes to a periodic job as its record, which keeps the lattice and the groups.
        const file = await client.writeFile(current.session_id, "json");
        post({ type: "qcw:editor-use-crystal", record: JSON.parse(file.text) as StructureRecord, name: active.name ?? null });
        return;
      }
      if (exported.molecule === null || exported.xyz === null) {
        const why = active && active.v1_issues.length > 0 ? active.v1_issues.join("; ") : "the structure has no atoms";
        post({ type: "qcw:editor-error", message: `The workbench cannot use this structure in a job: ${why}.` });
        return;
      }
      post({ type: "qcw:editor-use", molecule: exported.molecule, xyz: exported.xyz, log: exported.log, name: active?.name ?? null,
        start: exported.start, start_charge: exported.start_charge, has_metal: active?.has_metal ?? false,
        ...(purpose ? { purpose } : {}), ...(purpose === "scan" ? { coordinate } : {}) });
    } catch (error) {
      post({ type: "qcw:editor-error",
        message: `The workbench service could not export the structure: ${error instanceof Error ? error.message : String(error)}` });
    } finally {
      busy.current = false;
    }
  }, [client]);

  const useQuantumRegion = useCallback(async () => {
    const current = state.current;
    if (!current || busy.current) return;
    busy.current = true;
    try {
      post({ type: "qcw:editor-use-qmmm", setup: (await client.writeFile(current.session_id, "qmmm")).text });
    } catch (error) {
      post({ type: "qcw:editor-error",
        message: `The quantum region cannot be used: ${error instanceof Error ? error.message : String(error)}` });
    } finally {
      busy.current = false;
    }
  }, [client]);

  useEffect(() => {
    const listen = (event: MessageEvent) => {
      if (event.origin !== location.origin || event.source !== window.parent) return;
      if (isEditorOpenMessage(event.data)) setOpen({ session_id: event.data.session_id });
      else if (isEditorExportMessage(event.data)) void (event.data.qmmm ? useQuantumRegion() : event.data.all ? useAll() : use(event.data.purpose));
      else if (isEditorLigandMessage(event.data)) {
        const molfile = event.data.molfile;
        setLigand((previous) => ({ molfile, id: (previous?.id ?? 0) + 1 }));
      }
    };
    window.addEventListener("message", listen);
    if (framed) post({ type: "qcw:editor-ready" });
    return () => window.removeEventListener("message", listen);
  }, [use, useAll, useQuantumRegion]);

  // Each session the page shows is reported once, which also tells the dialog that Use this
  // structure can export it.
  const onChange = useCallback((next: EditorStateOut) => {
    if (state.current?.session_id !== next.session_id) post({ type: "qcw:editor-session", session_id: next.session_id });
    if (state.current?.structures.length !== next.structures.length) post({ type: "qcw:editor-scene", count: next.structures.length });
    const mark = next.reaction_coordinate ?? null;
    if (JSON.stringify(mark) !== JSON.stringify(state.current?.reaction_coordinate ?? null)) post({ type: "qcw:editor-coordinate", coordinate: mark });
    state.current = next;
  }, []);

  if (!signedIn()) {
    return <p className="qcw-editor-page-message">This tab is not signed in to the workbench. Open the workbench from the command line with qcw open, then open the editor from New job.</p>;
  }
  if (!framed) {
    return <p className="qcw-editor-page-message">Open the 3D editor from New job or from a result's Structure tab in the workbench.</p>;
  }
  return (
    <div className="qcw-editor-page">
      {open !== null && <MoleculeEditor client={client} open={open} onChange={onChange} sketchedLigand={ligand} />}
    </div>
  );
}

createRoot(document.getElementById("editor")!).render(
  <StrictMode>
    <EditorPage />
  </StrictMode>,
);
