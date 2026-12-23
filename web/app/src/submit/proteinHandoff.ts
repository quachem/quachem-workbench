// A prepared protein system that a preparation's job page hands to New job, which opens its QM/MM
// form with it. Kept in memory only, so it fills one form; a reload of the page drops it.
import type { ProteinSystem } from "../api/types";

let handed: ProteinSystem | null = null;

export function handSystemToNewJob(system: ProteinSystem): void {
  handed = system;
}

/** The system handed to New job, or null; taking it clears it. */
export function takeHandedSystem(): ProteinSystem | null {
  const system = handed;
  handed = null;
  return system;
}
