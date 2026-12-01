// The mock API's copy of the service's job-set comparison (src/qchem_workbench/core/isomers.py),
// so the interface can be developed and tested without the service. Both copies are tested
// against tests/fixtures/isomer-comparison.json, so they give the same output. The chemistry
// choices are the service's and are provisional (docs/decisions.md, "Job-set comparison (provisional)").
import type { IsomerGroup, IsomerRow } from "../types";
import { methodDisplay } from "./methodDisplay";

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

/** CODATA 2022, the edition chem/units.ts uses (https://physics.nist.gov/cgi-bin/cuu/Value?r). */
export const GAS_CONSTANT_J_PER_MOL_K = 8.314462618;
const HARTREE_TO_KJ_PER_MOL = 2625.499639479;
const HARTREE_TO_KCAL_PER_MOL = HARTREE_TO_KJ_PER_MOL / 4.184;
const HARTREE_TO_EV = 27.211386245981;
const UNITS = ["kJ/mol", "kcal/mol", "eV"] as const;
type Unit = (typeof UNITS)[number];
const SPIN_STATES: Record<number, string> = { 1: "singlet", 2: "doublet", 3: "triplet", 4: "quartet", 5: "quintet", 6: "sextet" };
export const UNCHECKED_CAUTION = "These structures were not checked with a frequency calculation, so the workbench " +
  "cannot tell whether each is a minimum; the ranking assumes they are.";

export interface Conditions { temperature_k: number; pressure_pa: number }

/** One job of a set as the comparison reads it; energies in hartree. */
export interface IsomerInput {
  job_id: string;
  name: string;
  method: string;
  basis: string;
  /** null when the job has no completed result. */
  elements: string[] | null;
  energy_hartree: number | null;
  charge: number;
  multiplicity: number;
  /** True while the job has not ended, so a result may still come. */
  pending: boolean;
  /** True for a job whose ground-state task finished and whose UV-Vis step failed. */
  step_failed?: boolean;
  gibbs_hartree: number | null;
  zpe_hartree: number | null;
  enthalpy_hartree: number | null;
  conditions: Conditions | null;
  is_minimum: boolean | null;
  /** Negative numbers in cm-1, as the engine stores them. */
  imaginary_frequencies_cm1: number[];
  grid_level: number | null;
  ecp: Record<string, string> | null;
  stand_in: boolean;
}

function minimumCheck(row: IsomerInput): string {
  if (row.is_minimum === true) return "minimum";
  if (row.is_minimum === null) return "not checked (no frequencies)";
  const count = row.imaginary_frequencies_cm1.length;
  if (count === 0) return "not a minimum (not at a stationary point)";
  const values = row.imaginary_frequencies_cm1.map((f) => `${Math.abs(f).toFixed(0)}i cm⁻¹`).join(", ");
  return `not a minimum (${count} imaginary frequenc${count === 1 ? "y" : "ies"}, ${values})`;
}

const hasResult = (m: IsomerInput) => m.energy_hartree !== null && m.elements !== null;

function note(row: IsomerInput): string | null {
  if (!hasResult(row)) {
    if (row.step_failed) return "not compared: the UV-Vis step failed, so the job has no completed result";
    return row.pending ? "no result yet" : "no result: the job ended without one";
  }
  if (row.is_minimum === false) return "not a minimum, so no Gibbs energy";
  if (row.is_minimum === null) return "no frequencies, so no Gibbs energy";
  if (row.gibbs_hartree === null) return "no thermochemistry";
  return null;
}

/** The Hill formula with the charge: C2H4O, C2H4O+, C2H4O2-. */
export function chargedFormula(elements: readonly string[], charge: number): string {
  if (charge === 0) return hillFormula(elements);
  return `${hillFormula(elements)}${Math.abs(charge) === 1 ? "" : Math.abs(charge)}${charge > 0 ? "+" : "-"}`;
}

const spinState = (multiplicity: number) => SPIN_STATES[multiplicity] ?? `multiplicity ${multiplicity}`;

function relative(values: Map<string, number>): Map<string, number> {
  if (values.size < 2) return new Map();
  const low = Math.min(...values.values());
  return new Map([...values].map(([k, v]) => [k, (v - low) * HARTREE_TO_KJ_PER_MOL]));
}

function convert(kj: number, unit: Unit): number {
  if (unit === "kJ/mol") return kj;
  return unit === "kcal/mol" ? kj / HARTREE_TO_KJ_PER_MOL * HARTREE_TO_KCAL_PER_MOL : kj / HARTREE_TO_KJ_PER_MOL * HARTREE_TO_EV;
}

/** Python's `:g` for the numbers the comparison prints (six significant digits). */
const number = (v: number) => String(Number(v.toPrecision(6)));

function join(parts: string[]): string {
  return parts.length === 1 ? parts[0]! : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
}

const names = (list: string[], one: string, many: string) => `${join(list)} ${list.length === 1 ? one : many}`;

function sentences(rows: [string, number][], symbol: string): Record<string, string> | null {
  if (rows.length < 2) return null;
  const [[first], ...rest] = rows as [[string, number], ...[string, number][]];
  const head = `${first.slice(0, 1).toUpperCase()}${first.slice(1)} is lowest in ${symbol}`;
  return Object.fromEntries(UNITS.map((unit) =>
    [unit, `${head}; ${join(rest.map(([name, v]) => `${name} is ${convert(v, unit).toFixed(2)} ${unit} higher`))}.`]));
}

/** Python's json.dumps(sort_keys=True), for comparing assignments. */
const ecpKey = (ecp: Record<string, string>) =>
  `{${Object.keys(ecp).sort().map((k) => `${JSON.stringify(k)}: ${JSON.stringify(ecp[k])}`).join(", ")}}`;
const assignment = (ecp: Record<string, string>) =>
  Object.keys(ecp).sort().map((k) => `${k}: ${ecp[k]}`).join(", ") || "none";

function group(level: string, members: IsomerInput[], severalLevels: boolean): IsomerGroup {
  const shown = methodDisplay(members[0]!.method, members[0]!.basis);
  const warnings: string[] = [];
  if (severalLevels) {
    warnings.push("These jobs used different methods or basis sets, so energies are compared " +
      "only within each level of theory.");
  }
  const done = members.filter(hasResult);
  const formula = new Map(done.map((m) => [m.job_id, chargedFormula(m.elements!, m.charge)]));
  const formulas = [...new Set(formula.values())];
  const sameFormula = formulas.length <= 1;
  if (!sameFormula) {
    warnings.push(`The structures have different formulas or charges (${formulas.join(", ")}), so they ` +
      "are not isomers and their energies are not compared.");
  }
  const spins = [...new Set(done.map((m) => spinState(m.multiplicity)))];
  if (sameFormula && spins.length > 1) {
    warnings.push(`These structures have different spin states (${spins.join(", ")}), so the ranking ` +
      "compares spin states as well as structures; check that the method describes each spin state reliably.");
  }
  const grids = [...new Set(done.flatMap((m) => (m.grid_level === null ? [] : [m.grid_level])))].sort((a, b) => a - b);
  if (sameFormula && grids.length > 1) {
    warnings.push(`These jobs used different integration grids (levels ${join(grids.map(String))}), so part ` +
      "of each energy difference may come from the grids rather than the structures.");
  }
  const ecps = new Map<string, Record<string, string>>();
  for (const m of done) if (m.ecp !== null && !ecps.has(ecpKey(m.ecp))) ecps.set(ecpKey(m.ecp), m.ecp);
  if (sameFormula && ecps.size > 1) {
    warnings.push(`These jobs assigned effective core potentials differently (${[...ecps.values()].map(assignment).join("; ")}), ` +
      "so their energies may not be comparable.");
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
  const dE = relative(new Map(compared.map((m) => [m.job_id, m.energy_hartree!])));
  const dG = relative(new Map(withThermo.map((m) => [m.job_id, m.gibbs_hartree!])));
  const dH = relative(new Map(withThermo.filter((m) => m.enthalpy_hartree !== null).map((m) => [m.job_id, m.enthalpy_hartree!])));
  const dEZpe = relative(new Map(compared.filter((m) => m.is_minimum === true && m.zpe_hartree !== null)
    .map((m) => [m.job_id, m.energy_hartree! + m.zpe_hartree!])));
  const comparable = dE.size >= 2;
  const rankBy: "dG" | "dE" = comparable && compared.every((m) => dG.has(m.job_id)) ? "dG" : "dE";
  const ranked = rankBy === "dG" ? dG : dE;
  const conditions = rankBy === "dG" ? [...seen.values()][0]! : null;
  const hasG = new Set(withThermo.map((m) => m.job_id));
  let rankByReason: string | null = null;
  if (comparable && rankBy === "dE") {
    const lacking = compared.filter((m) => !hasG.has(m.job_id));
    const kinds: [string[], string, string][] = [
      [lacking.filter((m) => m.is_minimum === false).map((m) => m.name), "is not a minimum", "are not minima"],
      [lacking.filter((m) => m.is_minimum === null).map((m) => m.name), "had no frequency calculation", "had no frequency calculation"],
      [lacking.filter((m) => m.is_minimum === true && m.gibbs_hartree === null).map((m) => m.name), "has no thermochemistry", "have no thermochemistry"],
    ];
    const parts = kinds.filter(([list]) => list.length > 0).map(([list, one, many]) => names(list, one, many));
    let reason = parts.length > 0 ? `a Gibbs energy needs a frequency calculation at a minimum, and ${join(parts)}` : "";
    if (!sameConditions) reason = join([reason, "the Gibbs energies were computed at different conditions"].filter(Boolean));
    rankByReason = `This group is ranked by E because ${reason}.`;
  }
  // Populations: jobs that ended without a result are left out; unfinished jobs hold them back.
  const ended = members.filter((m) => !hasResult(m) && !m.pending);
  const eligible = members.filter((m) => !ended.includes(m));
  const populations = new Map<string, number>();
  let populationNote: string | null = null;
  if (conditions !== null && eligible.length >= 2 && eligible.every((m) => dG.has(m.job_id))) {
    const rt = GAS_CONSTANT_J_PER_MOL_K * conditions.temperature_k / 1000; // kJ/mol
    const weights = new Map([...dG].map(([k, v]) => [k, Math.exp(-v / rt)]));
    const total = [...weights.values()].reduce((a, b) => a + b, 0);
    for (const [k, w] of weights) populations.set(k, w / total);
    populationNote = `Boltzmann populations at ${number(conditions.temperature_k)} K from ΔG; they assume the isomers interconvert and reach equilibrium.`;
    if (ended.length > 0) populationNote += ` They leave out ${join(ended.map((m) => m.name))}, which ended without a result.`;
  } else if (comparable) {
    if (!sameConditions) {
      populationNote = "Populations appear when every structure has a Gibbs energy at the same temperature and pressure.";
    } else {
      const waiting = eligible.filter((m) => !hasG.has(m.job_id) && m.pending).map((m) => m.name);
      const without = eligible.filter((m) => !hasG.has(m.job_id) && !m.pending).map((m) => m.name);
      const parts = [...(waiting.length ? [names(waiting, "has none yet", "have none yet")] : []),
        ...(without.length ? [names(without, "has none", "have none")] : [])];
      populationNote = `Populations appear when every structure has a Gibbs energy; ${join(parts)}.`;
    }
  }
  const order = members.map((_, i) => i).sort((i, j) => {
    const a = members[i]!.job_id;
    const b = members[j]!.job_id;
    return (ranked.has(a) ? 0 : 1) - (ranked.has(b) ? 0 : 1) || (ranked.get(a) ?? 0) - (ranked.get(b) ?? 0) || i - j;
  });
  let rank = 0;
  const rows: IsomerRow[] = order.map((i) => {
    const m = members[i]!;
    if (ranked.has(m.job_id)) rank += 1;
    const has = hasResult(m);
    return { job_id: m.job_id, name: m.name, formula: formula.get(m.job_id) ?? null,
      spin_state: has ? spinState(m.multiplicity) : null,
      energy_hartree: m.energy_hartree, gibbs_hartree: m.gibbs_hartree,
      rank: ranked.has(m.job_id) ? rank : null,
      delta_e_kj: dE.get(m.job_id) ?? null, delta_e_zpe_kj: dEZpe.get(m.job_id) ?? null,
      delta_g_kj: dG.get(m.job_id) ?? null, delta_h_kj: dH.get(m.job_id) ?? null,
      population: populations.get(m.job_id) ?? null,
      minimum_check: has ? minimumCheck(m) : m.pending ? "not checked (no result yet)" : "not checked (no result)",
      note: note(m), stand_in: m.stand_in };
  });
  const byId = new Map(members.map((m) => [m.job_id, m]));
  const inOrder = rows.filter((r) => ranked.has(r.job_id)).map((r): [string, number] => [byId.get(r.job_id)!.name, ranked.get(r.job_id)!]);
  const eOrder = [...dE].map(([k, v]): [string, number] => [byId.get(k)!.name, v]).sort((a, b) => a[1] - b[1]);
  const lowest = comparable ? inOrder[0]![0] : null;
  if (comparable) {
    const first = byId.get(rows[0]!.job_id)!;
    if (first.is_minimum === false) {
      warnings.push(`The lowest structure, ${lowest}, is not a minimum, so this ranking may be wrong; ` +
        "re-optimise it before you rely on the order.");
    } else if (first.is_minimum === null) {
      warnings.push(UNCHECKED_CAUTION);
    }
  }
  let summaryNote: string | null = null;
  if (sameFormula && !comparable) {
    summaryNote = done.length === 0 ? `No job at ${shown} has a result yet.`
      : `Only ${done[0]!.name} has a result at ${shown}, so there is nothing to compare at this level${members.some((m) => m.pending) ? " yet" : ""}.`;
  }
  return { level, level_display: shown, rows, warnings, rank_by: rankBy, rank_by_reason: rankByReason, conditions, lowest,
    sentences: sentences(inOrder, rankBy === "dG" ? "G" : "E"), sentences_e: sentences(eOrder, "E"),
    summary_note: summaryNote, population_note: populationNote };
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
