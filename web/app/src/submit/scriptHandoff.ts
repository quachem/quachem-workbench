// A script that a job's Export tab hands to New job ("Open as a script job"), which opens its script
// editor with it. Kept in memory only, so it fills one form; a reload of the page drops it.
import type { ScriptOut } from "../api/types";
import { emptyScript } from "./draft";
import type { ScriptDraft } from "./jobInput";

let handed: ScriptDraft | null = null;

export function handScriptToNewJob(script: Pick<ScriptOut, "name" | "text" | "device">): void {
  handed = { ...emptyScript(), fileName: script.name, text: script.text, device: script.device };
}

/** The script handed to New job, or null. Reading it changes nothing: React can start to render New job and
 *  drop that render, so the form clears the script only once it is on the page. */
export function handedScript(): ScriptDraft | null {
  return handed;
}

export function clearHandedScript(): void {
  handed = null;
}
