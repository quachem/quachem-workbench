// The relative-energy table of a job set (spec section 2, job 2). Energies are compared only
// when they are comparable: the same method and basis set, the same formula, and for Gibbs
// energies the same temperature and pressure and a structure that is a minimum.
import { HARTREE_TO_KJ_PER_MOL } from "./units";

export interface IsomerInput {
  jobId: string;
  name: string;
  method: string;
  basis: string;
  /** null when the job has no completed result yet. */
  elements: readonly string[] | null;
  energy: number | null; // hartree
  gibbs: number | null; // hartree, absolute, including E0
  conditions: { temperature_k: number; pressure_pa: number } | null;
  isMinimum: boolean | null;
}

export interface IsomerRow extends IsomerInput {
  formula: string | null;
  deltaE: number | null; // kJ/mol
  deltaG: number | null; // kJ/mol
  note: string | null;
}

export interface IsomerGroup {
  level: string;
  rows: IsomerRow[];
  warnings: string[];
}

/** The Hill formula: C first, then H, then the other elements in alphabetical order. */
export function hillFormula(elements: readonly string[]): string {
  const counts = new Map<string, number>();
  for (const e of elements) counts.set(e, (counts.get(e) ?? 0) + 1);
  const keys = [...counts.keys()];
  const order = counts.has("C")
    ? ["C", ...(counts.has("H") ? ["H"] : []), ...keys.filter((k) => k !== "C" && k !== "H").sort()]
    : keys.sort();
  return order.map((k) => `${k}${counts.get(k)! > 1 ? counts.get(k) : ""}`).join("");
}

export function isomerTable(inputs: readonly IsomerInput[]): IsomerGroup[] {
  const levels = new Map<string, IsomerInput[]>();
  for (const row of inputs) {
    const level = `${row.method}/${row.basis}`;
    levels.set(level, [...(levels.get(level) ?? []), row]);
  }
  const groups: IsomerGroup[] = [];
  for (const [level, members] of levels) {
    const warnings: string[] = [];
    if (levels.size > 1) {
      warnings.push("These jobs used different methods or basis sets, so energies are compared " +
        "only within each level of theory.");
    }
    const done = members.filter((m) => m.energy !== null && m.elements !== null);
    const formulas = [...new Set(done.map((m) => hillFormula(m.elements!)))];
    const sameFormula = formulas.length <= 1;
    if (!sameFormula) {
      warnings.push(`The structures have different formulas (${formulas.join(", ")}), so they ` +
        "are not isomers and their energies are not compared.");
    }
    const minE = Math.min(...done.map((m) => m.energy!));
    const withG = done.filter((m) => m.gibbs !== null && m.isMinimum === true);
    const conditions = [...new Set(withG.map((m) =>
      `${m.conditions!.temperature_k} K and ${m.conditions!.pressure_pa} Pa`))];
    const sameConditions = conditions.length <= 1;
    if (!sameConditions) {
      warnings.push(`The Gibbs energies were computed at different conditions (${conditions.join("; ")}), ` +
        "so they are not compared.");
    }
    const minG = Math.min(...withG.map((m) => m.gibbs!));
    const rows = members.map((m): IsomerRow => {
      const formula = m.elements ? hillFormula(m.elements) : null;
      if (m.energy === null || m.elements === null) {
        return { ...m, formula, deltaE: null, deltaG: null, note: "no result yet" };
      }
      const hasG = m.gibbs !== null && m.isMinimum === true;
      let note: string | null = null;
      if (m.isMinimum === false) note = "NOT A MINIMUM: no Gibbs energy";
      else if (m.isMinimum === null) note = "no frequencies: no Gibbs energy";
      else if (m.gibbs === null) note = "no thermochemistry";
      return { ...m, formula,
        deltaE: sameFormula ? (m.energy - minE) * HARTREE_TO_KJ_PER_MOL : null,
        deltaG: sameFormula && sameConditions && hasG ? (m.gibbs! - minG) * HARTREE_TO_KJ_PER_MOL : null,
        note };
    });
    rows.sort((a, b) => (a.deltaE ?? Infinity) - (b.deltaE ?? Infinity));
    groups.push({ level, rows, warnings });
  }
  return groups;
}
