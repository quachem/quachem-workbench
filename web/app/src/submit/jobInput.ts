// Build the declarative job input (TOML) that the service parses (Plan 1, core/inputfile.py).
// The interface sends the same input a researcher could write by hand, so a job from the
// interface and one from `qcw submit` go through the same parsing and checks.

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
 *  XYZ text, and the charge at each end. The service checks the log's start and end against them. */
export interface EditRecord {
  log: string;
  startXyz: string;
  startCharge: number;
  endCharge: number;
}

export interface CalculationChoice {
  task: Task;
  /** Left out when null, so the service applies its (provisional) default and records it. */
  method: string | null;
  basis: string | null;
}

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

export function buildJobInput(calc: CalculationChoice, molecules: readonly MoleculeEntry[]): string {
  if (molecules.length === 0) {
    throw new Error("a job input needs at least one molecule");
  }
  const lines = ["[calculation]", `task = ${tomlString(calc.task)}`];
  if (calc.method !== null) lines.push(`method = ${tomlString(calc.method)}`);
  if (calc.basis !== null) lines.push(`basis = ${tomlString(calc.basis)}`);
  for (const m of molecules) {
    lines.push("", "[[molecule]]", `name = ${tomlString(m.name)}`);
    if (m.source.kind === "smiles") {
      lines.push(`smiles = ${tomlString(m.source.smiles.trim())}`);
    } else {
      lines.push(`xyz = ${tomlString(m.source.xyz.trim())}`);
    }
    if (m.charge !== null) lines.push(`charge = ${m.charge}`);
    if (m.edit !== undefined) {
      lines.push(`edit_log = ${tomlString(m.edit.log)}`, `edit_start = ${tomlString(m.edit.startXyz)}`,
        `edit_start_charge = ${m.edit.startCharge}`, `edit_end_charge = ${m.edit.endCharge}`);
    }
  }
  return lines.join("\n") + "\n";
}
