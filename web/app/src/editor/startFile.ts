// The files that repeat a job's edits in the 3D editor from its record: the structure the edits
// started from and the command log, with the qcw edit run command that opens one and replays the
// other (core/edit_history.py in the service).
import type { StructureRecord } from "../api/types";

/** A molecule record as JSON that qcw edit run opens, one atom's coordinates and one bond to a
 *  line. JavaScript writes each coordinate with the digits that read back to the same float, so
 *  the replay starts on the editor's own coordinates. */
export function recordJson(r: StructureRecord): string {
  const rows = (xs: readonly (readonly number[])[]) =>
    xs.length === 0 ? "[]" : `[\n${xs.map((x) => `    ${JSON.stringify(x)}`).join(",\n")}\n  ]`;
  const fields: [string, string][] = [
    ["schema_version", JSON.stringify(r.schema_version ?? 1)],
    ["name", JSON.stringify(r.name ?? null)],
    ["elements", JSON.stringify(r.elements)],
    ["coordinates_angstrom", rows(r.coordinates_angstrom)],
    ["charge", JSON.stringify(r.charge ?? 0)],
    ["multiplicity", JSON.stringify(r.multiplicity ?? 1)],
    ["bonds", r.bonds == null ? "null" : rows(r.bonds)],
    ["parent_hash", JSON.stringify(r.parent_hash ?? null)],
  ];
  // Record version 2 adds residues, names, groups and a lattice; each is written only when the
  // record has it, so a version-1 record is written as before.
  for (const key of ["atom_names", "residue_index", "residues", "b_factors", "groups", "lattice", "pbc", "bond_images"] as const) {
    const value = (r as Record<string, unknown>)[key];
    if (value !== undefined && value !== null) fields.push([key, JSON.stringify(value)]);
  }
  return `{\n${fields.map(([k, v]) => `  "${k}": ${v}`).join(",\n")}\n}\n`;
}

/** The starting structure's file and the command that repeats the edits on it. A job submitted
 *  before the workbench kept the start as a molecule record has it as XYZ text, which carries no
 *  charge, so its command gives the charge. */
export function repeatFiles(edit: { start?: StructureRecord | null; start_xyz?: string | null; start_charge: number }):
  { name: string; text: string; command: string; hasBondOrders: boolean } {
  if (edit.start != null) {
    return { name: "start.json", text: recordJson(edit.start), command: "qcw edit run start.json --replay edits.log", hasBondOrders: true };
  }
  return { name: "start.xyz", text: edit.start_xyz ?? "", hasBondOrders: false,
    command: `qcw edit run start.xyz --charge ${edit.start_charge} --replay edits.log` };
}
