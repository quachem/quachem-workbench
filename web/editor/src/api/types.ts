// Names for the editor's schemas in docs/api/openapi.json. schema.d.ts is generated from that
// file (npm run gen:api) and never edited by hand.
import type { components } from "./schema";

type Schemas = components["schemas"];

export type StructureIn = Schemas["StructureIn"];
export type StructureOut = Schemas["StructureOut"];
export type EditorSessionIn = Schemas["EditorSessionIn"];
export type EditorStateOut = Schemas["EditorStateOut"];
export type ArgOut = Schemas["ArgOut"];
export type ActionOut = Schemas["ActionOut"];
export type CommandOut = Schemas["CommandOut"];
export type FeedbackOut = Schemas["FeedbackOut"];
export type PreviewOut = Schemas["PreviewOut"];
export type InputOut = Schemas["InputOut"];
export type CompleteOut = Schemas["CompleteOut"];
export type ReplayOut = Schemas["ReplayOut"];
export type ExportOut = Schemas["ExportOut"];
export type VocabularyOut = Schemas["VocabularyOut"];
export type ElementOut = Schemas["ElementOut"];
export type ProblemOut = Schemas["ProblemOut"];
/** How a command reached the editor: typed, from a hotkey, from the mouse, or from a script. */
export type Source = Schemas["CommandIn"]["source"];
