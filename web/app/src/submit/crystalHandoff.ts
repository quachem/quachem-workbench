// A crystal that another screen hands to New job, such as one edited in the 3D editor from a
// result: New job opens its form for crystals with it. Kept in memory only, so it fills one form;
// a reload of the page drops it.
import type { DraftCrystal } from "./periodicInput";

let handed: DraftCrystal | null = null;

export function handCrystalToNewJob(crystal: DraftCrystal): void {
  handed = crystal;
}

/** The crystal handed to New job, or null; taking it clears it. */
export function takeHandedCrystal(): DraftCrystal | null {
  const crystal = handed;
  handed = null;
  return crystal;
}
