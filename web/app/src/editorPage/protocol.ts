// The messages between the interface and the 3D editor page (editor.html), which the interface
// opens in a frame of its own origin (src/editor/EditorDialog.tsx). Every message is an object
// with a `type`:
// - the interface sends "qcw:editor-open" with what the editor opens, structure records or a
//   structure file, once the editor has said "qcw:editor-ready";
// - the editor sends "qcw:editor-session" with the ID of each service session it opens, so the
//   interface can close the session when the dialog or the page closes;
// - the editor sends "qcw:editor-use" with the edited structure, its XYZ text, its command log and
//   the structure the log starts from (XYZ text and charge, as the service exported them) when
//   the researcher chooses Use this structure, and "qcw:editor-error" when it cannot.
// The editor page takes a message only from its parent window with the page's own origin, and the
// interface takes one only from the frame's window with the same origin.
import type { EditorSessionIn, ExportOut } from "@qcw/editor";

export type Molecule = NonNullable<ExportOut["molecule"]>;

export type EditorOpenMessage = { type: "qcw:editor-open" } & EditorSessionIn;

export type EditorMessage =
  | { type: "qcw:editor-ready" }
  | { type: "qcw:editor-session"; session_id: string }
  | { type: "qcw:editor-use"; molecule: Molecule; xyz: string; log: string; name: string | null; start_xyz: string; start_charge: number }
  | { type: "qcw:editor-error"; message: string };

type Loose = Record<string, unknown> | null | undefined;

/** True for a message the editor page sends to the interface, with every field of its type. */
export function isEditorMessage(data: unknown): data is EditorMessage {
  if (typeof data !== "object" || data === null) return false;
  const d = data as Loose & object;
  switch (d.type) {
    case "qcw:editor-ready":
      return true;
    case "qcw:editor-session":
      return typeof d.session_id === "string" && /^[A-Za-z0-9_-]{1,64}$/.test(d.session_id);
    case "qcw:editor-use":
      return typeof d.molecule === "object" && d.molecule !== null && typeof d.xyz === "string"
        && typeof d.log === "string" && (d.name === null || typeof d.name === "string")
        && typeof d.start_xyz === "string" && Number.isInteger(d.start_charge);
    case "qcw:editor-error":
      return typeof d.message === "string";
    default:
      return false;
  }
}

/** True for the interface's request to open structure records or one structure file. */
export function isEditorOpenMessage(data: unknown): data is EditorOpenMessage {
  if (typeof data !== "object" || data === null) return false;
  const d = data as Loose & object;
  if (d.type !== "qcw:editor-open") return false;
  const file = d.file as Loose;
  if (file !== undefined) {
    return typeof file === "object" && file !== null && typeof file.name === "string" && typeof file.text === "string"
      && d.structures === undefined;
  }
  return Array.isArray(d.structures);
}

/** What the editor opens, from the interface's request, without the message's own type. */
export function sessionOf(message: EditorOpenMessage): EditorSessionIn {
  return message.file !== undefined && message.file !== null ? { file: message.file } : { structures: message.structures ?? [] };
}
