// A prepared protein system that a preparation's job page hands to New job, which opens its QM/MM
// form with it. Kept in memory only, so it fills one form; a reload of the page drops it.
import type { ProteinSystem } from "../api/types";

let handed: ProteinSystem | null = null;

export function handSystemToNewJob(system: ProteinSystem): void {
  handed = system;
}

/** The system handed to New job, or null. Reading it changes nothing: React can start to render New job and
 *  drop that render, so the form clears the system only once it is on the page. */
export function handedSystem(): ProteinSystem | null {
  return handed;
}

export function clearHandedSystem(): void {
  handed = null;
}
