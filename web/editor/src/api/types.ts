// Names for the editor's schemas in docs/api/openapi.json. schema.d.ts is generated from that
// file (npm run gen:api) and never edited by hand.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type StructureIn = Schemas["StructureIn"];
export type StructureOut = Schemas["StructureOut"];
export type EditorSessionIn = Schemas["EditorSessionIn"];
/** The state as the service sends it: a structure the client already holds may be null. */
export type EditorStateWire = Schemas["EditorStateOut"];
/** The state as the client hands it on, with every structure filled in (api/client.ts). */
export type EditorStateOut = Omit<EditorStateWire, "structures"> & { structures: StructureOut[] };
export type ArgOut = Schemas["ArgOut"];
export type ActionOut = Schemas["ActionOut"];
export type CommandOut = Omit<Schemas["CommandOut"], "state"> & { state: EditorStateOut };
export type FeedbackOut = Schemas["FeedbackOut"];
export type PreviewOut = Schemas["PreviewOut"];
export type InputOut = Omit<Schemas["InputOut"], "state"> & { state: EditorStateOut };
export type CompleteOut = Schemas["CompleteOut"];
export type ReplayOut = Omit<Schemas["ReplayOut"], "state"> & { state: EditorStateOut };
export type FileOut = Schemas["FileOut"];
export type FetchedFileOut = Schemas["FetchedFileOut"];
export type WriteFormat = Schemas["FileOut"]["format"];
export type Residue = Schemas["Residue"];
export type ExportOut = Schemas["ExportOut"];
export type VocabularyOut = Schemas["VocabularyOut"];
export type ElementOut = Schemas["ElementOut"];
export type ProblemOut = Schemas["ProblemOut"];
/** How a command reached the editor: typed, from a hotkey, from the mouse, or from a script. */
export type Source = Schemas["CommandIn"]["source"];
