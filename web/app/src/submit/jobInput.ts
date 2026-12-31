// Build the declarative job input (TOML) that the service parses (Plan 1, core/inputfile.py).
// The interface sends the same input a researcher could write by hand, so a job from the
// interface and one from `qcw submit` go through the same parsing and checks.
import type { ReactionRole, StructureRecord } from "../api/types";
import { textToBase64 } from "./base64";

export type Task = "single-point" | "opt" | "freq" | "opt-freq" | "ts" | "scan";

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
  /** The part the molecule plays in a reaction set, and its count in the balanced reaction. */
  role?: ReactionRole;
  count?: number;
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
  /** null for a reaction set, whose tasks follow from the roles. */
  task: Task | null;
  /** Left out when null, so the service applies its (provisional) default and records it. */
  method: string | null;
  basis: string | null;
  /** Written only for a reaction set; any other submission names its device beside the input. */
  device?: "cpu" | "gpu";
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

/** The NMR step of the New job form; with conformerSearch the form submits an NMR set. */
export interface NmrChoice {
  enabled: boolean;
  method: string | null;
  conformerSearch: boolean;
}

export const NO_NMR: NmrChoice = { enabled: false, method: null, conformerSearch: false };

export const NO_UV_VIS: UvVisChoice = { enabled: false, method: null, basis: null, approximation: null, states: null,
  minWavelengthNm: null, spin: null, solvent: null };

/** The transition-state step: whether to follow the IRC from the saddle point, and whether a search that does not converge
 *  starts once more with a new Hessian. */
export interface TsChoice { irc: boolean; restart?: boolean }

/** One scanned coordinate: 1-based atoms (2 for a distance, 3 for an angle, 4 for a dihedral) and its range. */
export interface ScanCoordinateChoice {
  kind: "distance" | "angle" | "dihedral";
  atoms: number[];
  start: number;
  stop: number;
  points: number;
}

/** A coordinate the researcher marked in the 3D editor, with its value in the structure (Å or degrees); atoms count from 1. */
export interface CoordinateMark { kind: ScanCoordinateChoice["kind"]; atoms: number[]; value: number }

/** The scan a marked coordinate starts with (display defaults, provisional): a distance over the next 1.0 Å in 11 points, an
 *  angle from 30° below to 30° above in 13, kept between 1° and 179°, and a dihedral through a full turn in 12 points of 30°. */
export function scanOfMark(mark: CoordinateMark): ScanChoice {
  const round = (v: number) => Number(v.toFixed(3));
  const { kind, atoms, value } = mark;
  const [start, stop, points] = kind === "distance" ? [value, value + 1, 11]
    : kind === "angle" ? [Math.max(1, value - 30), Math.min(179, value + 30), 13] : [value, value + 330, 12];
  return { coordinates: [{ kind, atoms: [...atoms], start: round(start), stop: round(stop), points }] };
}

/** The relaxed scan of the form: one or two coordinates. */
export interface ScanChoice { coordinates: ScanCoordinateChoice[] }

export const DEFAULT_TS: TsChoice = { irc: true };
export const DEFAULT_SCAN: ScanChoice = { coordinates: [{ kind: "distance", atoms: [1, 2], start: 1.0, stop: 2.0, points: 11 }] };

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

export function buildJobInput(calc: CalculationChoice, molecules: readonly MoleculeEntry[], uvVis?: UvVisChoice,
  nmr?: NmrChoice, steps: { ts?: TsChoice; scan?: ScanChoice } = {}): string {
  if (molecules.length === 0) {
    throw new Error("a job input needs at least one molecule");
  }
  const lines = ["[calculation]", ...(calc.task === null ? [] : [`task = ${tomlString(calc.task)}`])];
  if (calc.method !== null) lines.push(`method = ${tomlString(calc.method)}`);
  if (calc.basis !== null) lines.push(`basis = ${tomlString(calc.basis)}`);
  if (calc.device) lines.push(`device = ${tomlString(calc.device)}`);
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
  if (nmr?.enabled) {
    lines.push("", "[calculation.nmr]");
    if (nmr.method !== null) lines.push(`method = ${tomlString(nmr.method)}`);
  }
  if ((calc.task === "ts" || calc.task === null) && steps.ts) {
    lines.push("", "[calculation.ts]", `irc = ${steps.ts.irc}`, ...(steps.ts.restart ? ["hessian_restarts = 1"] : []));
  }
  if (calc.task === "scan" && steps.scan) {
    const rows = steps.scan.coordinates.map((c) => `{ kind = ${tomlString(c.kind)}, atoms = ${tomlArray(c.atoms)}, `
      + `start = ${tomlNumber(c.start)}, stop = ${tomlNumber(c.stop)}, points = ${tomlNumber(c.points)} }`);
    lines.push("", "[calculation.scan]", `coordinates = [${rows.join(", ")}]`);
  }
  for (const m of molecules) lines.push(...moleculeLines(m));
  return lines.join("\n") + "\n";
}

/** A [[molecule]] entry, with the blank line that comes before it. */
function moleculeLines(m: MoleculeEntry): string[] {
  const lines = ["", "[[molecule]]", `name = ${tomlString(m.name)}`];
  if (m.source.kind === "smiles") {
    lines.push(`smiles = ${tomlString(m.source.smiles.trim())}`);
  } else {
    lines.push(`xyz = ${tomlString(m.source.xyz.trim())}`);
  }
  if (m.charge !== null) lines.push(`charge = ${m.charge}`);
  if (m.role !== undefined) lines.push(`role = ${tomlString(m.role)}`, `count = ${tomlNumber(m.count ?? 1)}`);
  if (m.edit !== undefined) {
    lines.push(`edit_log = ${tomlString(m.edit.log)}`, `edit_start = ${tomlRecord(m.edit.start)}`,
      `edit_start_charge = ${m.edit.startCharge}`, `edit_end_charge = ${m.edit.endCharge}`);
  }
  return lines;
}

/** An input file of a script job, read in the browser: its size and its bytes as base64 text. */
export interface ScriptInputFile { name: string; bytes: number; base64: string }

/** The researcher's own script on the New job form (core/script.py, ScriptRequest, holds the service's side). */
export interface ScriptDraft {
  /** The name the job keeps the script under; it ends in .py. */
  fileName: string;
  text: string;
  inputs: ScriptInputFile[];
  device: "cpu" | "gpu";
  /** Left out of the job input when null, so the service applies its provisional default of one day. */
  timeLimitMinutes: number | null;
}

/**
 * The job input of a script job and the files it sends with it: the [script] table, then one [[molecule]]
 * entry per molecule (each becomes one job; with none, the service makes one job without a structure), and
 * script_files with the script's text and each input file as base64 text.
 */
export function buildScriptInput(script: ScriptDraft, molecules: readonly MoleculeEntry[]): {
  inputToml: string; scriptFiles: Record<string, string> } {
  const lines = ["[script]", `file = ${tomlString(script.fileName)}`];
  if (script.inputs.length > 0) lines.push(`inputs = [${script.inputs.map((i) => tomlString(i.name)).join(", ")}]`);
  lines.push(`device = ${tomlString(script.device)}`);
  if (script.timeLimitMinutes !== null) lines.push(`time_limit_minutes = ${tomlNumber(script.timeLimitMinutes)}`);
  for (const m of molecules) lines.push(...moleculeLines(m));
  const scriptFiles: Record<string, string> = { [script.fileName]: textToBase64(script.text) };
  for (const input of script.inputs) scriptFiles[input.name] = input.base64;
  return { inputToml: lines.join("\n") + "\n", scriptFiles };
}
