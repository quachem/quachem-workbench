// Unit conversions for displayed energies. The service reports energies in hartree; the
// interface converts only for display and export, and always states the unit.
//
// Source: CODATA 2022 (NIST, https://physics.nist.gov/cgi-bin/cuu/Value?hr): the Hartree energy
// is 4.3597447222060e-18 J and 27.211386245981 eV; the Avogadro constant is 6.02214076e23 mol^-1
// (exact). The thermochemical calorie is 4.184 J (exact).

export const HARTREE_TO_KJ_PER_MOL = 2625.499639479; // 4.3597447222060e-18 J x 6.02214076e23 / 1000
export const HARTREE_TO_KCAL_PER_MOL = HARTREE_TO_KJ_PER_MOL / 4.184;
export const HARTREE_TO_EV = 27.211386245981;

export type EnergyUnit = "kJ/mol" | "kcal/mol" | "eV";

export function fromHartree(value: number, unit: EnergyUnit): number {
  switch (unit) {
    case "kJ/mol":
      return value * HARTREE_TO_KJ_PER_MOL;
    case "kcal/mol":
      return value * HARTREE_TO_KCAL_PER_MOL;
    case "eV":
      return value * HARTREE_TO_EV;
  }
}

/** An absolute energy in hartree with ten decimals, as the command line prints it. */
export function formatHartree(value: number): string {
  return `${value.toFixed(10)} hartree`;
}

/** A relative energy with a fixed number of decimals and an explicit sign for non-zero values. */
export function formatRelative(value: number, unit: EnergyUnit, decimals = 2): string {
  const rounded = value.toFixed(decimals);
  const zero = Number(rounded) === 0;
  return `${zero ? (0).toFixed(decimals) : value > 0 ? `+${rounded}` : rounded} ${unit}`;
}

/** The length of a dipole vector in debye. */
export function dipoleMagnitude(vector: readonly number[]): number {
  return Math.hypot(...vector);
}
