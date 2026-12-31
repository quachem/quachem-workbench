// A structure that another screen hands to New job, such as one edited in the 3D editor from a
// result's Structure tab. The screen that hands it over navigates to New job, which reads it as
// its first molecule and then clears it, so it fills one form only. It is kept in memory only, so
// a reload of the page drops it.
import type { DraftMolecule } from "./draft";
import type { CoordinateMark } from "./jobInput";

/** What the structure is for, which sets the form's task: a guess for a transition state, or a scan of a marked coordinate. */
export type Purpose = { task: "ts" } | { task: "scan"; coordinate: CoordinateMark };

let handed: DraftMolecule | null = null;
let purpose: Purpose | null = null;

export function handToNewJob(m: DraftMolecule, forTask: Purpose | null = null): void {
  handed = m;
  purpose = forTask;
}

/** What the handed structure is for, or null for the form's usual task. */
export function handedPurpose(): Purpose | null {
  return purpose;
}

/** The structure handed to New job, or null. Reading it changes nothing. */
export function handedStructure(): DraftMolecule | null {
  return handed;
}

export function clearHandedStructure(): void {
  handed = null;
  purpose = null;
}
