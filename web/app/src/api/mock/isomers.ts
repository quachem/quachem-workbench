// The mock API's copy of the service's job-set comparison (src/qchem_workbench/core/isomers.py),
// so the interface can be developed and tested without the service. Both copies are tested
// against tests/fixtures/isomer-comparison.json, so they give the same output. The chemistry
// choices are the service's and are provisional (docs/decisions.md, "Job-set comparison (provisional)").
import type { IsomerGroup, IsomerRow } from "../types";

/** The Hill formula of a list of element symbols: carbon, hydrogen, then the rest alphabetically. */
export function hillFormula(elements: readonly string[]): string {
  const counts = new Map<string, number>();
  for (const e of elements) counts.set(e, (counts.get(e) ?? 0) + 1);
  const symbols = [...counts.keys()].sort();
  const ordered = counts.has("C")
    ? ["C", ...(counts.has("H") ? ["H"] : []), ...symbols.filter((s) => s !== "C" && s !== "H")]
    : symbols;
  return ordered.map((s) => `${s}${counts.get(s) === 1 ? "" : counts.get(s)}`).join("");
}

/** CODATA 2018, https://physics.nist.gov/cgi-bin/cuu/Value?r */
export const GAS_CONSTANT_J_PER_MOL_K = 8.314462618;
const HARTREE_TO_KJ_PER_MOL = 2625.499639479;

export interface Conditions { temperature_k: number; pressure_pa: number }

/** One job of a set as the comparison reads it; energies in hartree. */
export interface IsomerInput {
  job_id: string;
  name: string;
  method: string;
  basis: string;
  /** null when the job has no completed result yet. */
  elements: string[] | null;
  energy_hartree: number | null;
  gibbs_hartree: number | null;
  zpe_hartree: number | null;
  enthalpy_hartree: number | null;
  conditions: Conditions | null;
  is_minimum: boolean | null;
  /** Negative numbers in cm-1, as the engine stores them. */
  imaginary_frequencies_cm1: number[];
}

function minimumCheck(row: IsomerInput): string {
  if (row.is_minimum === true) return "minimum";
  if (row.is_minimum === null) return "not checked (no frequencies)";
  const count = row.imaginary_frequencies_cm1.length;
  if (count === 0) return "not a minimum (not at a stationary point)";
  const values = row.imaginary_frequencies_cm1.map((f) => `${Math.abs(f).toFixed(0)}i cm⁻¹`).join(", ");
  return `not a minimum (${count} imaginary frequenc${count === 1 ? "y" : "ies"}, ${values})`;
}

function note(row: IsomerInput): string | null {
  if (row.energy_hartree === null || row.elements === null) return "no result yet";
  if (row.is_minimum === false) return "not a minimum, so no Gibbs energy";
  if (row.is_minimum === null) return "no frequencies, so no Gibbs energy";
  if (row.gibbs_hartree === null) return "no thermochemistry";
  return null;
}

function relative(values: Map<string, number>): Map<string, number> {
  const low = Math.min(...values.values());
  return new Map([...values].map(([k, v]) => [k, (v - low) * HARTREE_TO_KJ_PER_MOL]));
}

/** Python's `:g` for the numbers the comparison prints (six significant digits). */
const number = (v: number) => String(Number(v.toPrecision(6)));

function join(parts: string[]): string {
  return parts.length === 1 ? parts[0]! : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
}

function sentence(rows: [string, number][], symbol: string): string | null {
  if (rows.length === 0) return null;
  const [[first], ...rest] = rows as [[string, number], ...[string, number][]];
  const head = `${first.slice(0, 1).toUpperCase()}${first.slice(1)} is lowest in ${symbol}`;
  if (rest.length === 0) return `${head}.`;
  return `${head}; ${join(rest.map(([name, v]) => `${name} is ${v.toFixed(1)} kJ/mol higher`))}.`;
}

function group(level: string, members: IsomerInput[], severalLevels: boolean): IsomerGroup {
  const warnings: string[] = [];
  if (severalLevels) {
    warnings.push("These jobs used different methods or basis sets, so energies are compared " +
      "only within each level of theory.");
  }
  const done = members.filter((m) => m.energy_hartree !== null && m.elements !== null);
  const formulas = [...new Set(done.map((m) => hillFormula(m.elements!)))];
  const sameFormula = formulas.length <= 1;
  if (!sameFormula) {
    warnings.push(`The structures have different formulas (${formulas.join(", ")}), so they ` +
      "are not isomers and their energies are not compared.");
  }
  const thermo = done.filter((m) => m.gibbs_hartree !== null && m.is_minimum === true && m.conditions !== null);
  const seen = new Map<string, Conditions>();
  for (const m of thermo) seen.set(`${m.conditions!.temperature_k}|${m.conditions!.pressure_pa}`, m.conditions!);
  const sameConditions = seen.size <= 1;
  if (!sameConditions) {
    const text = [...seen.values()].map((c) => `${number(c.temperature_k)} K and ${number(c.pressure_pa)} Pa`).join("; ");
    warnings.push(`The Gibbs energies were computed at different conditions (${text}), so they are not compared.`);
  }
  const compared = sameFormula ? done : [];
  const withThermo = sameFormula && sameConditions ? thermo : [];
  // A value relative to itself alone says nothing beside rows ranked another way, so a subset
  // of the compared rows needs at least two members.
  const subset = (values: Map<string, number>) =>
    values.size >= 2 || values.size === compared.length ? relative(values) : new Map<string, number>();
  const dE = relative(new Map(compared.map((m) => [m.job_id, m.energy_hartree!])));
  const dG = subset(new Map(withThermo.map((m) => [m.job_id, m.gibbs_hartree!])));
  const dH = subset(new Map(withThermo.filter((m) => m.enthalpy_hartree !== null)
    .map((m) => [m.job_id, m.enthalpy_hartree!])));
  const dEZpe = subset(new Map(compared.filter((m) => m.is_minimum === true && m.zpe_hartree !== null)
    .map((m) => [m.job_id, m.energy_hartree! + m.zpe_hartree!])));
  const rankBy: "dG" | "dE" = compared.length > 0 && compared.every((m) => dG.has(m.job_id)) ? "dG" : "dE";
  const ranked = rankBy === "dG" ? dG : dE;
  const conditions = withThermo.length > 0 && rankBy === "dG" ? [...seen.values()][0]! : null;
  const populations = new Map<string, number>();
  if (conditions !== null && members.length >= 2 && members.every((m) => dG.has(m.job_id))) {
    const rt = GAS_CONSTANT_J_PER_MOL_K * conditions.temperature_k / 1000; // kJ/mol
    const weights = new Map([...dG].map(([k, v]) => [k, Math.exp(-v / rt)]));
    const total = [...weights.values()].reduce((a, b) => a + b, 0);
    for (const [k, w] of weights) populations.set(k, w / total);
  }
  const order = members.map((_, i) => i).sort((i, j) => {
    const a = members[i]!.job_id;
    const b = members[j]!.job_id;
    const ra = ranked.has(a) ? 0 : 1;
    const rb = ranked.has(b) ? 0 : 1;
    return ra - rb || (ranked.get(a) ?? 0) - (ranked.get(b) ?? 0) || i - j;
  });
  const doneIds = new Set(done.map((m) => m.job_id));
  let rank = 0;
  const rows: IsomerRow[] = order.map((i) => {
    const m = members[i]!;
    if (ranked.has(m.job_id)) rank += 1;
    return { job_id: m.job_id, name: m.name, formula: m.elements ? hillFormula(m.elements) : null,
      energy_hartree: m.energy_hartree, gibbs_hartree: m.gibbs_hartree,
      rank: ranked.has(m.job_id) ? rank : null,
      delta_e_kj: dE.get(m.job_id) ?? null, delta_e_zpe_kj: dEZpe.get(m.job_id) ?? null,
      delta_g_kj: dG.get(m.job_id) ?? null, delta_h_kj: dH.get(m.job_id) ?? null,
      population: populations.get(m.job_id) ?? null,
      minimum_check: doneIds.has(m.job_id) ? minimumCheck(m) : "not checked (no result yet)",
      note: note(m) };
  });
  const byName = new Map(members.map((m) => [m.job_id, m.name]));
  const inOrder = rows.filter((r) => ranked.has(r.job_id)).map((r): [string, number] => [byName.get(r.job_id)!, ranked.get(r.job_id)!]);
  const eOrder = [...dE].map(([k, v]): [string, number] => [byName.get(k)!, v]).sort((a, b) => a[1] - b[1]);
  const lowest = inOrder[0]?.[0] ?? null;
  if (lowest !== null && members.find((m) => m.job_id === rows[0]!.job_id)!.is_minimum === false) {
    warnings.push(`The lowest structure, ${lowest}, is not a minimum, so this ranking may be wrong; ` +
      "re-optimise it before you rely on the order.");
  }
  return { level, rows, warnings, rank_by: rankBy, conditions, lowest,
    sentence: sentence(inOrder, rankBy === "dG" ? "G" : "E"), sentence_e: sentence(eOrder, "E"),
    population_note: populations.size > 0 && conditions !== null
      ? `Boltzmann populations at ${number(conditions.temperature_k)} K from ΔG; they assume the isomers interconvert and reach equilibrium.`
      : null };
}

/** The set's comparison, one group per method and basis set, in the order the jobs first use each. */
export function compareIsomers(inputs: readonly IsomerInput[]): IsomerGroup[] {
  const levels = new Map<string, IsomerInput[]>();
  for (const row of inputs) {
    const level = `${row.method}/${row.basis}`;
    levels.set(level, [...(levels.get(level) ?? []), row]);
  }
  return [...levels].map(([level, members]) => group(level, members, levels.size > 1));
}
