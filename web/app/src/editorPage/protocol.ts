// The messages between the interface and the 3D editor page (editor.html), which the interface
// opens in a frame of its own origin (src/editor/EditorDialog.tsx). Every message is an object
// with a `type`:
// - the interface opens the service session on what the editor shows, and sends
//   "qcw:editor-open" with the session's ID once the editor has said "qcw:editor-ready";
// - the editor sends "qcw:editor-session" with the ID of each service session it shows, including
//   one it opens when it reopens a structure the service lost, so the interface can close the
//   session when the dialog or the page closes;
// - the interface sends "qcw:editor-ligand" with a MOL block when the researcher sketches a
//   ligand from the dialog, and the editor adds it near the selection;
// - the editor sends "qcw:editor-scene" with the number of structures in the scene after each
//   answer, so the dialog can offer Use all structures;
// - the editor sends "qcw:editor-use-all" with every structure of the scene as XYZ text, its name
//   and charge, when the interface sends "qcw:editor-export" with all set;
// - the editor sends "qcw:editor-use" with the edited structure, its XYZ text, its command log and
//   the structure the log starts from (a molecule record with its bonds, and its charge, as the
//   service exported them) when the interface sends "qcw:editor-export" because the researcher
//   chose Use this structure in the dialog, and "qcw:editor-error" when it cannot.
// - the editor sends "qcw:editor-use-crystal" in place of "qcw:editor-use" when the structure has a
//   lattice, with its record (lattice, periodic directions and named groups), for a periodic job.
// - for a QM/MM protein system the interface sends "qcw:editor-export" with qmmm set (Use this
//   quantum region), and the editor answers "qcw:editor-use-qmmm" with the setup file the service
//   wrote for the qm group, or "qcw:editor-error" with the reason there is none.
// - the editor sends "qcw:editor-coordinate" when the marked reaction coordinate changes, so the
//   dialog can offer Scan this coordinate;
// - the interface sends "qcw:editor-export" with a purpose when the researcher chooses Use as
//   transition-state guess ("ts-guess") or Scan this coordinate ("scan"), and the editor's
//   "qcw:editor-use" repeats it, with the marked coordinate for a scan.
// The editor page takes a message only from its parent window with the page's own origin, and the
// interface takes one only from the frame's window with the same origin.
import type { EditorStateOut, ExportOut } from "@qcw/editor";

export type Molecule = NonNullable<ExportOut["molecule"]>;
/** A structure as a molecule record with its bonds and bond orders and its exact coordinates. */
export type StructureRecord = ExportOut["start"];

/** What the researcher wants the edited structure for, when it is more than a new molecule. */
export type UsePurpose = "ts-guess" | "scan";
/** The reaction coordinate marked in the editor: 1-based atoms, and its value in Å or degrees. */
export type MarkedCoordinate = NonNullable<EditorStateOut["reaction_coordinate"]>;

export type EditorOpenMessage = { type: "qcw:editor-open"; session_id: string };
/** The interface's request to export the structure the editor shows, sent by Use this structure. */
export type EditorExportMessage = { type: "qcw:editor-export"; all?: boolean; qmmm?: boolean; purpose?: UsePurpose };
/** The interface's sketched ligand, sent by Sketch a ligand, which the editor adds near the selection. */
export type EditorLigandMessage = { type: "qcw:editor-ligand"; molfile: string };
/** One structure of the scene as Use all structures hands it over. */
export type SceneStructure = { xyz: string; name: string | null; charge: number };

export type EditorMessage =
  | { type: "qcw:editor-ready" }
  | { type: "qcw:editor-session"; session_id: string }
  | { type: "qcw:editor-use"; molecule: Molecule; xyz: string; log: string; name: string | null; start: StructureRecord; start_charge: number;
      has_metal?: boolean; purpose?: UsePurpose; coordinate?: MarkedCoordinate }
  | { type: "qcw:editor-use-crystal"; record: StructureRecord; name: string | null }
  | { type: "qcw:editor-coordinate"; coordinate: MarkedCoordinate | null }
  | { type: "qcw:editor-scene"; count: number }
  | { type: "qcw:editor-use-all"; structures: SceneStructure[] }
  | { type: "qcw:editor-use-qmmm"; setup: string }
  | { type: "qcw:editor-error"; message: string };

type Loose = Record<string, unknown> | null | undefined;

/** True for a service session ID of the form the service gives. */
const isSessionId = (id: unknown): id is string => typeof id === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(id);

/** True for an object with a molecule record's two required lists. The service checks the rest when a job uses it. */
function isRecord(data: unknown): data is StructureRecord {
  if (typeof data !== "object" || data === null) return false;
  const d = data as Loose & object;
  return Array.isArray(d.elements) && Array.isArray(d.coordinates_angstrom);
}

const COORDINATE_ATOMS: Record<string, number> = { distance: 2, angle: 3, dihedral: 4 };

/** True for a marked coordinate with a finite value and as many 1-based atoms as its kind takes. */
function isCoordinate(data: unknown): data is MarkedCoordinate {
  if (typeof data !== "object" || data === null) return false;
  const d = data as Loose & object;
  return typeof d.kind === "string" && Object.hasOwn(COORDINATE_ATOMS, d.kind) && Number.isFinite(d.value)
    && Array.isArray(d.atoms) && d.atoms.length === COORDINATE_ATOMS[d.kind]
    && d.atoms.every((a: unknown) => Number.isInteger(a) && (a as number) >= 1);
}

/** True for a message the editor page sends to the interface, with every field of its type. */
export function isEditorMessage(data: unknown): data is EditorMessage {
  if (typeof data !== "object" || data === null) return false;
  const d = data as Loose & object;
  switch (d.type) {
    case "qcw:editor-ready":
      return true;
    case "qcw:editor-session":
      return isSessionId(d.session_id);
    case "qcw:editor-use":
      return typeof d.molecule === "object" && d.molecule !== null && typeof d.xyz === "string"
        && typeof d.log === "string" && (d.name === null || typeof d.name === "string")
        && isRecord(d.start) && Number.isInteger(d.start_charge)
        && (d.purpose === undefined || d.purpose === "ts-guess" || (d.purpose === "scan" && isCoordinate(d.coordinate)));
    case "qcw:editor-coordinate":
      return d.coordinate === null || isCoordinate(d.coordinate);
    case "qcw:editor-use-crystal":
      return isRecord(d.record) && Array.isArray((d.record as Loose & object).lattice) && (d.name === null || typeof d.name === "string");
    case "qcw:editor-use-qmmm":
      return typeof d.setup === "string";
    case "qcw:editor-error":
      return typeof d.message === "string";
    case "qcw:editor-scene":
      return Number.isInteger(d.count) && (d.count as number) >= 0;
    case "qcw:editor-use-all":
      return Array.isArray(d.structures) && d.structures.every((s: unknown) => {
        const x = s as Loose;
        return typeof x === "object" && x !== null && typeof x.xyz === "string" && (x.name === null || typeof x.name === "string")
          && Number.isInteger(x.charge);
      });
    default:
      return false;
  }
}

/** True for the interface's request to export the structure the editor shows. */
export function isEditorExportMessage(data: unknown): data is EditorExportMessage {
  return typeof data === "object" && data !== null && (data as Loose & object).type === "qcw:editor-export";
}

/** True for the interface's sketched ligand: a MOL block of at most a megabyte. */
export function isEditorLigandMessage(data: unknown): data is EditorLigandMessage {
  if (typeof data !== "object" || data === null) return false;
  const d = data as Loose & object;
  return d.type === "qcw:editor-ligand" && typeof d.molfile === "string" && d.molfile.length > 0 && d.molfile.length <= 1_000_000;
}

/** True for the interface's request to show the service session it opened. */
export function isEditorOpenMessage(data: unknown): data is EditorOpenMessage {
  if (typeof data !== "object" || data === null) return false;
  const d = data as Loose & object;
  return d.type === "qcw:editor-open" && isSessionId(d.session_id);
}
