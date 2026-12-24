// Plain-language wording for a geometry optimisation: whether it converged, how far the forces on
// the atoms fell, and the energy at each step relative to the first, in kJ/mol.

/** CODATA 2018: 1 hartree = 2625.4996394799 kJ/mol. */
export const KJ_MOL_PER_HARTREE = 2625.4996394799;

/** Each energy minus the first, in kJ/mol; the first is 0. */
export function relativeKjMol(energiesHartree: readonly number[]): number[] {
  const first = energiesHartree[0];
  return first === undefined ? [] : energiesHartree.map((e) => (e - first) * KJ_MOL_PER_HARTREE);
}

const SUPERSCRIPT: Record<string, string> = { "-": "⁻", "0": "⁰", "1": "¹", "2": "²", "3": "³", "4": "⁴", "5": "⁵",
  "6": "⁶", "7": "⁷", "8": "⁸", "9": "⁹" };

/** Two significant figures in written scientific notation: 7.3 × 10⁻⁵. */
export function timesTen(x: number): string {
  const [mantissa, exponent] = Math.abs(x).toExponential(1).split("e") as [string, string];
  const power = String(Number(exponent));
  return power === "0" ? mantissa : `${mantissa} × 10${[...power].map((c) => SUPERSCRIPT[c]).join("")}`;
}

/** A signed kJ/mol value to three significant figures, with a true minus sign: −0.0812. */
export function kjMol(x: number): string {
  if (x === 0) return "0";
  const text = String(Number(Math.abs(x).toPrecision(3)));
  return x < 0 ? `−${text}` : text;
}

const steps = (n: number) => `${n} step${n === 1 ? "" : "s"}`;

/** The first line a researcher reads about the optimisation. */
export function optimisationVerdict(converged: boolean | null | undefined, stepCount: number): string {
  if (converged === true) return `Optimisation converged: the structure settled in ${steps(stepCount)}.`;
  if (converged === false) {
    return `Optimisation did not converge after ${steps(stepCount)}: the structure may not be at its lowest-energy shape.`;
  }
  return `Optimisation: ${steps(stepCount)}.`;
}

/** The gradient against what convergence needs, in words: "7.3 × 10⁻⁵ hartree/bohr, below the 3.0 × 10⁻⁴ needed". */
export function gradientAgainst(value: number, threshold: number | null | undefined): string {
  const amount = `${timesTen(value)} hartree/bohr`;
  if (threshold === null || threshold === undefined) return amount;
  return `${amount}, ${value < threshold ? "below" : "still above"} the ${timesTen(threshold)} needed`;
}

export const RMS_FORCE = "Remaining force on the atoms (RMS gradient)";
export const MAX_FORCE = "Largest force on one atom (max gradient)";
