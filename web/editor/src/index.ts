// The editor package's public interface, which the interface (Plan 4b) imports as "@qcw/editor".
// The host gives the editor an EditorClient built on its own authenticated fetch, and mounts
// MoleculeEditor in any element with a height; the editor fills it.
export { MoleculeEditor, type MoleculeEditorProps } from "./ui/MoleculeEditor";
export { EditorApiError, EditorClient, structureRecord, type Timing, type Transport } from "./api/client";
export type {
  ActionOut,
  CommandOut,
  EditorSessionIn,
  EditorStateOut,
  ExportOut,
  InputOut,
  ProblemOut,
  ReplayOut,
  Source,
  StructureIn,
  StructureOut,
  VocabularyOut,
} from "./api/types";
export { DEFAULT_BINDINGS, Keymap } from "./ui/keymap";
