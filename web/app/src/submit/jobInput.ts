// Build the declarative job input (TOML) that the service parses (Plan 1, core/inputfile.py).
// The interface sends the same input a researcher could write by hand, so a job from the
// interface and one from `qcw submit` go through the same parsing and checks.
import type { StructureRecord } from "../api/types";

export type Task = "single-point" | "opt" | "freq" | "opt-freq";

export type MoleculeSource =
  | { kind: "smiles"; smiles: string }
  | { kind: "xyz"; xyz: string };

export interface MoleculeEntry {
  name: string;
  source: MoleculeSource;
  /** Left out of the input when null, so the service takes it from the SMILES or uses 0. */
  charge: number | null;
  /** The structure's history in the 3D editor, which the result's provenance keeps. */
  edit?: EditRecord;
}

/** A structure's history in the 3D editor: the command log, the structure the log starts from as
 *  a molecule record with its bonds and bond orders, and the charge at each end. The service
 *  checks that the log starts on that structure and ends on the job's atoms and coordinates. */
export interface EditRecord {
  log: string;
  start: StructureRecord;
  startCharge: number;
  endCharge: number;
}

export interface CalculationChoice {
  task: Task;
  /** Left out when null, so the service applies its (provisional) default and records it. */
  method: string | null;
  basis: string | null;
}

/** The UV-Vis step of the form. A null setting is left out of the job input, so the service applies its
 *  provisional default and records it. */
export interface UvVisChoice {
  enabled: boolean;
  method: string | null;
  basis: string | null;
  approximation: "tddft" | "tda" | null;
  states: number | null;
  minWavelengthNm: number | null;
  spin: "singlet" | "triplet" | "both" | null;
  solvent: string | null;
}

export const NO_UV_VIS: UvVisChoice = { enabled: false, method: null, basis: null, approximation: null, states: null,
  minWavelengthNm: null, spin: null, solvent: null };

/** A TOML basic string: quotes, backslashes and control characters are escaped. */
export function tomlString(value: string): string {
  let out = '"';
  for (const ch of value) {
    const code = ch.codePointAt(0)!;
    if (ch === '"') out += '\\"';
    else if (ch === "\\") out += "\\\\";
    else if (ch === "\n") out += "\\n";
    else if (ch === "\t") out += "\\t";
    else if (ch === "\r") out += "\\r";
    else if (code < 0x20 || code === 0x7f) out += `\\u${code.toString(16).padStart(4, "0")}`;
    else out += ch;
  }
  return out + '"';
}

/** A TOML number. JavaScript writes the fewest digits that read back to the same float, in a form
 *  TOML reads (1e-7, 1.5e+21). */
function tomlNumber(value: number): string {
  if (!Number.isFinite(value)) throw new Error(`a job input cannot hold the number ${value}`);
  return String(value);
}

/** A TOML array of numbers, or of such arrays. */
function tomlArray(values: readonly (number | readonly number[])[]): string {
  return `[${values.map((v) => (typeof v === "number" ? tomlNumber(v) : tomlArray(v))).join(", ")}]`;
}

/** A molecule record as a TOML inline table, its fields in the record's order; a null field is
 *  left out, as TOML has no null. */
export function tomlRecord(r: StructureRecord): string {
  const fields: string[] = [`schema_version = ${r.schema_version ?? 1}`];
  if (r.name != null) fields.push(`name = ${tomlString(r.name)}`);
  fields.push(`elements = [${r.elements.map(tomlString).join(", ")}]`,
    `coordinates_angstrom = ${tomlArray(r.coordinates_angstrom)}`,
    `charge = ${tomlNumber(r.charge ?? 0)}`, `multiplicity = ${tomlNumber(r.multiplicity ?? 1)}`);
  if (r.bonds != null) fields.push(`bonds = ${tomlArray(r.bonds)}`);
  if (r.parent_hash != null) fields.push(`parent_hash = ${tomlString(r.parent_hash)}`);
  return `{ ${fields.join(", ")} }`;
}

export function buildJobInput(calc: CalculationChoice, molecules: readonly MoleculeEntry[], uvVis?: UvVisChoice): string {
  if (molecules.length === 0) {
    throw new Error("a job input needs at least one molecule");
  }
  const lines = ["[calculation]", `task = ${tomlString(calc.task)}`];
  if (calc.method !== null) lines.push(`method = ${tomlString(calc.method)}`);
  if (calc.basis !== null) lines.push(`basis = ${tomlString(calc.basis)}`);
  // The step's table follows every [calculation] key and precedes the first molecule, because TOML gives a key to the last table header.
  if (uvVis?.enabled) {
    lines.push("", "[calculation.uv_vis]");
    if (uvVis.method !== null) lines.push(`method = ${tomlString(uvVis.method)}`);
    if (uvVis.basis !== null) lines.push(`basis = ${tomlString(uvVis.basis)}`);
    if (uvVis.approximation !== null) lines.push(`approximation = ${tomlString(uvVis.approximation)}`);
    if (uvVis.states !== null) lines.push(`states = ${tomlNumber(uvVis.states)}`);
    if (uvVis.minWavelengthNm !== null) lines.push(`min_wavelength_nm = ${tomlNumber(uvVis.minWavelengthNm)}`);
    if (uvVis.spin !== null) lines.push(`spin = ${tomlString(uvVis.spin)}`);
    if (uvVis.solvent !== null) lines.push(`solvent = ${tomlString(uvVis.solvent)}`);
  }
  for (const m of molecules) {
    lines.push("", "[[molecule]]", `name = ${tomlString(m.name)}`);
    if (m.source.kind === "smiles") {
      lines.push(`smiles = ${tomlString(m.source.smiles.trim())}`);
    } else {
      lines.push(`xyz = ${tomlString(m.source.xyz.trim())}`);
    }
    if (m.charge !== null) lines.push(`charge = ${m.charge}`);
    if (m.edit !== undefined) {
      lines.push(`edit_log = ${tomlString(m.edit.log)}`, `edit_start = ${tomlRecord(m.edit.start)}`,
        `edit_start_charge = ${m.edit.startCharge}`, `edit_end_charge = ${m.edit.endCharge}`);
    }
  }
  return lines.join("\n") + "\n";
}
