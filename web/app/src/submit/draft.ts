// The new-job form's state, checked before it is sent. The service checks everything again;
// these checks give the researcher feedback before a round trip.
import type { FragmentOut, StructureRecord, SubmissionIn } from "../api/types";
import { logCommands } from "../editor/editLog";
import { buildJobInput, type EditRecord, type MoleculeEntry, type Task, type UvVisChoice } from "./jobInput";

export interface DraftMolecule {
  name: string;
  /** True once the researcher has typed a name; see withArrivingName for the rule. */
  nameTyped?: boolean;
  /** Where the name in the field came from, shown under it, so the researcher sees which name is used. */
  nameNote?: string;
  kind: "smiles" | "xyz";
  text: string;
  charge: string; // "" leaves the charge to the SMILES or to 0
  /** Where the structure came from, shown under it: typed text, a file, a sketch or a PubChem lookup. */
  origin?: string;
  /** The source's credit, a link to the page the structure came from, shown beside the origin. */
  credit?: { text: string; url: string };
  /** The structure's history in the 3D editor, when it was edited there: the command log, the
   *  structure the log starts from and the charge at each end. The job input carries it and the
   *  service checks it against the structure. Typing over the structure, bringing in another one
   *  or switching between SMILES and XYZ drops it; changing the charge keeps it. */
  edit?: EditRecord;
}

export interface Draft {
  project: string;
  molecules: DraftMolecule[];
  task: Task;
  /** null leaves the method or basis set to the service's provisional defaults. */
  method: string | null;
  basis: string | null;
  /** The optional UV-Vis step. A draft saved before the step existed has none, which reads as unticked. */
  uvVis?: UvVisChoice;
  target: string;
  device: "auto" | "cpu" | "gpu";
  startAt: string | null; // ISO, or null to start as soon as possible
  priority: string;
  after: string[];
  setName: string;
}

export function emptyMolecule(): DraftMolecule {
  return { name: "", kind: "smiles", text: "", charge: "" };
}

/** The researcher typed or pasted structure text; the line under the field says so. Text emptied again has no origin. */
export function withTypedText(m: DraftMolecule, text: string): DraftMolecule {
  const origin = text.trim() === "" ? undefined : m.kind === "smiles" ? "Typed as a SMILES string" : "Typed as XYZ coordinates";
  return { ...m, text, origin, credit: undefined, edit: undefined };
}

/** The researcher typed in the Name field. A field left empty counts as not typed, so the next
 *  structure that arrives fills it again. */
export function withTypedName(m: DraftMolecule, name: string): DraftMolecule {
  return { ...m, name, nameTyped: name.trim() !== "", nameNote: undefined };
}

/**
 * The name rule for a structure that arrives from a file, a PubChem lookup or the sketcher:
 * while the researcher has not typed a name (the field is empty or still holds a name an
 * earlier structure brought), the new structure's name replaces it, so a job is never filed
 * under the previous molecule's name. A name the researcher typed is kept. Either way the note
 * under the field says which name the job will use and where it came from. `from` names the
 * source in words, for example "the file methanol.xyz", "PubChem" or "the drawing's formula".
 */
export function withArrivingName(m: DraftMolecule, name: string, from: string): DraftMolecule {
  if (m.nameTyped && m.name.trim() !== "") {
    const note = m.name.trim() === name.trim() ? undefined
      : `The job keeps the name you typed, ${m.name.trim()}. ${from[0]!.toUpperCase()}${from.slice(1)} names this structure ${name}.`;
    return { ...m, nameNote: note };
  }
  return { ...m, name, nameTyped: false, nameNote: `Name taken from ${from}. Type a name to use your own.` };
}

/** A structure the 3D editor handed back: its XYZ text, charge and history, and its name by the
 *  name rule (withArrivingName) when the editor named it. A session without commands keeps no
 *  history, since nothing was edited. */
export function withEditedStructure(m: DraftMolecule,
  e: { xyz: string; log: string; name: string | null; charge: number; start: { record: StructureRecord; charge: number } },
  origin: string): DraftMolecule {
  const named = e.name !== null && e.name.trim() !== "" ? withArrivingName(m, e.name, "the 3D editor") : m;
  const edit = logCommands(e.log) === 0 ? undefined
    : { log: e.log, start: e.start.record, startCharge: e.start.charge, endCharge: e.charge };
  return { ...named, kind: "xyz", text: e.xyz, charge: String(e.charge), origin, credit: undefined, edit };
}

/** The researcher switched the row between SMILES and XYZ. The text no longer holds the structure
 *  the editor's history ends on, so the history is dropped. */
export function withKind(m: DraftMolecule, kind: DraftMolecule["kind"]): DraftMolecule {
  return kind === m.kind ? m : { ...m, kind, edit: undefined };
}

/** One row per separate molecule, each named by its formula until the researcher names it. Each
 *  row carries its own formal charge, because an XYZ row has no other way to know it. The row
 *  being replaced is not copied: a name the researcher typed for it is replaced by the formulas,
 *  because one name cannot describe several molecules. */
export function fromFragments(_base: DraftMolecule, fragments: readonly FragmentOut[], from: string,
  credit?: DraftMolecule["credit"]): DraftMolecule[] {
  return fragments.map((f, i) => ({
    ...emptyMolecule(), charge: String(f.molecule.charge ?? 0),
    name: f.formula, nameTyped: false, nameNote: "Name taken from the formula. Type a name to use your own.",
    kind: "xyz" as const, text: f.xyz, origin: `${f.formula}, molecule ${i + 1} of ${fragments.length} from ${from}.`, credit,
  }));
}

export function xyzAtomCount(text: string): number {
  return text.split(/\r?\n/).map((l) => l.trim().split(/\s+/))
    .filter((p) => p.length >= 4 && /^[A-Za-z]{1,3}$/.test(p[0]!) && p.slice(1, 4).every((v) => Number.isFinite(Number(v))))
    .length;
}

export function draftProblems(d: Draft): string[] {
  const problems: string[] = [];
  if (d.project === "") problems.push("Choose a project.");
  if (d.molecules.length === 0) problems.push("Add at least one molecule.");
  const names = new Set<string>();
  d.molecules.forEach((m, i) => {
    const which = `Molecule ${i + 1}`;
    if (m.name.trim() === "") problems.push(`${which} needs a name.`);
    else if (names.has(m.name.trim())) problems.push(`${which}: the name ${m.name.trim()} is used twice.`);
    names.add(m.name.trim());
    if (m.text.trim() === "") problems.push(`${which} needs a ${m.kind === "smiles" ? "SMILES string" : "structure"}.`);
    else if (m.kind === "smiles" && m.text.includes(".")) {
      problems.push(`${which}: the dot in this SMILES string separates molecules. Choose Use these molecules, then choose what to do with each.`);
    }
    else if (m.kind === "xyz" && xyzAtomCount(m.text) === 0) {
      problems.push(`${which}: no line reads as an element and three coordinates in ångström.`);
    }
    if (m.charge.trim() !== "" && !/^[+-]?\d+$/.test(m.charge.trim())) {
      problems.push(`${which}: the charge must be a whole number.`);
    }
  });
  const uv = d.uvVis;
  if (uv?.enabled) {
    if (uv.states !== null && !(Number.isInteger(uv.states) && uv.states >= 1 && uv.states <= 50)) {
      problems.push("UV-Vis: the number of states must be a whole number from 1 to 50.");
    }
    if (uv.minWavelengthNm !== null && !(uv.minWavelengthNm > 50 && uv.minWavelengthNm < 2000)) {
      problems.push("UV-Vis: the wavelength must be a number of nm between 50 and 2000.");
    }
  }
  if (!/^[+-]?\d+$/.test(d.priority.trim())) problems.push("The priority must be a whole number.");
  return problems;
}

export function toSubmission(d: Draft): SubmissionIn {
  const molecules: MoleculeEntry[] = d.molecules.map((m) => ({ name: m.name.trim(),
    source: m.kind === "smiles" ? { kind: "smiles", smiles: m.text } : { kind: "xyz", xyz: m.text },
    charge: m.charge.trim() === "" ? null : Number(m.charge), edit: m.edit }));
  return {
    project: d.project,
    input_toml: buildJobInput({ task: d.task, method: d.method, basis: d.basis }, molecules, d.uvVis),
    files: {},
    target: d.target,
    device: d.device === "auto" ? null : d.device,
    not_before: d.startAt,
    after: d.after,
    priority: Number(d.priority),
    set_name: d.setName.trim() === "" ? null : d.setName.trim(),
  };
}

/**
 * The molecule a refused submission names. The service words its refusals as
 * `<file>: molecule 'name': reason` (chem/materialise.py), so the form can show the reason
 * under that molecule. Returns null for any other refusal.
 */
export function moleculeProblem(d: Draft, message: string): { index: number; reason: string } | null {
  // Python writes the name with repr(), in single quotes unless the name holds one.
  const found = /molecule ('[^']*'|"[^"]*"): ([^]*)$/.exec(message);
  if (!found) return null;
  const name = found[1]!.slice(1, -1);
  const index = d.molecules.findIndex((m) => m.name.trim() === name);
  return index < 0 ? null : { index, reason: found[2]!.trim() };
}
