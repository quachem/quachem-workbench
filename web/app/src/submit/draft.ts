// The new-job form's state, checked before it is sent. The service checks everything again;
// these checks give the researcher feedback before a round trip.
import type { FragmentOut, NmrSetIn, ReactionRole, ReactionSetIn, StructureRecord, SubmissionIn } from "../api/types";
import { logCommands } from "../editor/editLog";
import { fileSize } from "../format/size";
import { utf8Length } from "./base64";
import type { Purpose } from "./handoff";
import { buildJobInput, buildScriptInput, DEFAULT_SCAN, DEFAULT_TS, type EditRecord, type MoleculeEntry, type NmrChoice,
  scanOfMark, type ScanChoice, type ScriptDraft, type Task, type TsChoice, type UvVisChoice } from "./jobInput";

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
  /** Its part in a reaction, once the researcher has chosen one (rolesOf gives the others theirs), and its count as typed. */
  role?: ReactionRole;
  count?: string;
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
  /** The transition-state step and the relaxed scan, used with task "ts" and "scan". */
  ts?: TsChoice;
  scan?: ScanChoice;
  nmr?: NmrChoice;
  /** A preset calculation (task, method, basis and the UV-Vis step), a reaction barrier (the molecules
   *  with roles, submitted as one reaction set), or the researcher's own script. A draft
   *  without a mode is a preset. */
  mode?: "preset" | "reaction" | "script";
  /** The script, kept while the researcher switches between the two modes. */
  script?: ScriptDraft;
  target: string;
  device: "auto" | "cpu" | "gpu";
  startAt: string | null; // ISO, or null to start as soon as possible
  priority: string;
  after: string[];
  setName: string;
}

export function emptyScript(): ScriptDraft {
  return { fileName: "script.py", text: "", inputs: [], device: "cpu", timeLimitMinutes: null };
}

/** The script limits of the service (core/script.py), provisional and chosen to fit its 16 MB request limit. */
export const SCRIPT_MAX_BYTES = 256 * 1024;
export const INPUTS_MAX_FILES = 20;
export const INPUTS_MAX_BYTES = 10 * 1024 * 1024;
export const MAX_TIME_LIMIT_MINUTES = 10080;
const FILE_NAME = /^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$/;
const NAME_RULE = "1 to 100 letters, digits, '.', '_' or '-', starting with a letter or digit";

/** The script's problems against the service's limits, in words; empty when the service would take it. */
export function scriptProblems(script: ScriptDraft): string[] {
  const problems: string[] = [];
  if (!FILE_NAME.test(script.fileName) || !script.fileName.endsWith(".py")) {
    problems.push(`The script's file name must be ${NAME_RULE}, and end in .py.`);
  }
  if (script.text.trim() === "") problems.push("Write a script, upload one or start from a template.");
  const size = utf8Length(script.text);
  if (size > SCRIPT_MAX_BYTES) {
    problems.push(`The script is ${fileSize(size)} (${size} bytes), and a script holds at most 256 KiB (262144 bytes).`);
  }
  if (script.inputs.length > INPUTS_MAX_FILES) {
    problems.push(`There are ${script.inputs.length} input files, and a script job takes at most ${INPUTS_MAX_FILES}.`);
  }
  const seen = new Set<string>();
  for (const input of script.inputs) {
    if (!FILE_NAME.test(input.name)) problems.push(`The input file name ${input.name} must be ${NAME_RULE}.`);
    else if (input.name === "structure.xyz" || input.name === "structure.json") {
      problems.push(`An input file cannot be called ${input.name}, because the job folder holds the molecule under that name.`);
    } else if (input.name === script.fileName) problems.push(`An input file cannot have the script's name, ${input.name}.`);
    else if (seen.has(input.name)) problems.push(`The input file ${input.name} is added twice.`);
    seen.add(input.name);
  }
  const total = script.inputs.reduce((sum, i) => sum + i.bytes, 0);
  if (total > INPUTS_MAX_BYTES) {
    problems.push(`The input files come to ${fileSize(total)}, and a script job takes at most 10 MiB of input files.`);
  }
  const limit = script.timeLimitMinutes;
  if (limit !== null && !(Number.isInteger(limit) && limit >= 1 && limit <= MAX_TIME_LIMIT_MINUTES)) {
    problems.push("The time limit must be from 1 minute to 168 hours (7 days), in whole minutes.");
  }
  return problems;
}

/** The molecules a script job gets: every row that holds something. A script may run without a molecule, so empty
 *  rows are left out. */
export function scriptMolecules(molecules: readonly DraftMolecule[]): DraftMolecule[] {
  return molecules.filter((m) => m.name.trim() !== "" || m.text.trim() !== "");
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

/** Every structure of an editor scene as its own molecule, so the form submits them as one job
 *  set: conformers, or the structures of a reaction. */
export function sceneMolecules(structures: readonly { xyz: string; name: string | null; charge: number }[]): DraftMolecule[] {
  return structures.map((s, i) => ({
    ...emptyMolecule(), charge: String(s.charge), name: s.name ?? `structure ${i + 1}`, nameTyped: s.name !== null,
    kind: "xyz" as const, text: s.xyz, origin: `Structure ${i + 1} of ${structures.length} from the 3D editor's scene.`,
  }));
}

export function xyzAtomCount(text: string): number {
  return text.split(/\r?\n/).map((l) => l.trim().split(/\s+/))
    .filter((p) => p.length >= 4 && /^[A-Za-z]{1,3}$/.test(p[0]!) && p.slice(1, 4).every((v) => Number.isFinite(Number(v))))
    .length;
}

/** The part each molecule plays: the one chosen, and otherwise the first is a reactant, the next the transition-state guess
 *  when no molecule has that part, and the rest products. */
export function rolesOf(molecules: readonly Pick<DraftMolecule, "role">[]): ReactionRole[] {
  const taken = new Set(molecules.map((m) => m.role));
  return molecules.map((m) => {
    const role = m.role ?? (!taken.has("reactant") ? "reactant" : !taken.has("ts") ? "ts" : "product");
    taken.add(role);
    return role;
  });
}

/** The draft once molecule `i` came with a purpose. In a reaction barrier a transition-state guess takes that role, and the
 *  molecule that had it takes molecule i's; otherwise the purpose sets the task, and a marked coordinate the scan. */
export function withPurpose(d: Draft, i: number, purpose: Purpose | null | undefined): Draft {
  if (!purpose) return d;
  if (purpose.task === "scan") return { ...d, mode: "preset", task: "scan", scan: scanOfMark(purpose.coordinate) };
  if (d.mode !== "reaction") return { ...d, mode: "preset", task: "ts" };
  const roles = rolesOf(d.molecules);
  return { ...d, molecules: d.molecules.map((m, j) => ({ ...m, role: j === i ? "ts" as const : roles[j] === "ts" ? roles[i]! : roles[j]! })) };
}

/** What keeps the molecules from being a reaction. */
export function reactionProblems(molecules: readonly DraftMolecule[]): string[] {
  const roles = rolesOf(molecules);
  const count = (role: ReactionRole) => roles.filter((r) => r === role).length;
  const problems: string[] = [];
  if (count("ts") !== 1) problems.push("A reaction needs exactly one transition-state guess. Add it in section 1 and give it that role.");
  if (count("reactant") === 0) problems.push("A reaction needs at least one reactant.");
  if (count("reactant-complex") > 1 || count("product-complex") > 1) problems.push("A reaction takes at most one reactant complex and one product complex.");
  molecules.forEach((m, i) => {
    if (!/^[1-9]\d*$/.test((m.count ?? "1").trim())) problems.push(`Molecule ${i + 1}: the count must be a whole number, 1 or more.`);
  });
  return problems;
}

/** The scan's atoms that a molecule given as coordinates does not have, in the service's words (core/ts_settings.py). */
export function scanAtomProblems(scan: ScanChoice, molecules: readonly DraftMolecule[]): string[] {
  const highest = Math.max(...scan.coordinates.flatMap((c) => c.atoms).filter((a) => Number.isInteger(a)), 0);
  return molecules.flatMap((m, i) => {
    const n = m.kind === "xyz" ? xyzAtomCount(m.text) : 0;
    if (n === 0 || highest <= n) return [];
    return [`${molecules.length > 1 ? `Molecule ${i + 1}: atom` : "Atom"} ${highest} is not in this molecule, which has ${n} atoms.`];
  });
}

export function draftProblems(d: Draft): string[] {
  const problems: string[] = [];
  const script = d.mode === "script";
  if (d.project === "") problems.push("Choose a project.");
  if (d.molecules.length === 0 && !script) problems.push("Add at least one molecule.");
  const names = new Set<string>();
  d.molecules.forEach((m, i) => {
    if (script && m.name.trim() === "" && m.text.trim() === "") return; // an empty row: no job for it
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
  if (!script && d.task === "scan") problems.push(...scanProblems(d.scan ?? DEFAULT_SCAN), ...scanAtomProblems(d.scan ?? DEFAULT_SCAN, d.molecules));
  if (d.mode === "reaction") problems.push(...reactionProblems(d.molecules));
  if (script) problems.push(...scriptProblems(d.script ?? emptyScript()));
  else if (uv?.enabled) {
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

const ATOM_COUNT = { distance: 2, angle: 3, dihedral: 4 } as const;

/** What keeps a scan from being submitted, in the service's terms (core/ts_settings.py). */
export function scanProblems(scan: ScanChoice): string[] {
  const problems: string[] = [];
  let total = 1;
  scan.coordinates.forEach((c, i) => {
    const which = `Scan coordinate ${i + 1}`;
    const need = ATOM_COUNT[c.kind];
    if (c.atoms.length !== need || new Set(c.atoms).size !== need || c.atoms.some((a) => !Number.isInteger(a) || a < 1)) {
      problems.push(`${which}: a ${c.kind} needs ${need} different atom numbers, counted from 1.`);
    }
    if (!(Number.isInteger(c.points) && c.points >= 2 && c.points <= 51)) problems.push(`${which}: the number of points must be a whole number from 2 to 51.`);
    if (!Number.isFinite(c.start) || !Number.isFinite(c.stop) || c.start === c.stop) problems.push(`${which}: give two different values for the range.`);
    else if (c.kind === "distance" && !(c.start >= 0.3 && c.stop >= 0.3 && c.start <= 10 && c.stop <= 10)) problems.push(`${which}: a distance scan runs between 0.3 and 10 Å.`);
    else if (c.kind === "angle" && !(c.start >= 1 && c.stop >= 1 && c.start <= 179 && c.stop <= 179)) problems.push(`${which}: an angle scan runs between 1 and 179 degrees.`);
    total *= c.points;
  });
  if (total > 441) problems.push(`This scan has ${total} points; a scan can have at most 441. Use fewer points per coordinate.`);
  return problems;
}

/** The UV-Vis and NMR steps the job runs. A transition state and a scan take no property step, because it belongs at a
 *  minimum; a step switched on before the task was changed is left out. */
export function propertySteps(d: Draft): { uvVis?: UvVisChoice; nmr?: NmrChoice } {
  return d.task === "ts" || d.task === "scan" ? {} : { uvVis: d.uvVis, nmr: d.nmr };
}

/** The NMR set a draft submits when its NMR step asks for a conformer search (POST /api/v1/sets/nmr); null otherwise. */
export function toNmrSetSubmission(d: Draft): NmrSetIn | null {
  if (d.mode === "script" || !d.nmr?.enabled || !d.nmr.conformerSearch) return null;
  const s = toSubmission(d);
  const name = d.setName.trim() || d.molecules.map((m) => m.name.trim()).filter(Boolean).join(", ") || "NMR set";
  return { project: s.project, name, input_toml: s.input_toml, files: {}, conformer_search: true, target: s.target ?? "local",
    after: s.after ?? [], priority: s.priority ?? 0 };
}

const entry = (m: DraftMolecule): MoleculeEntry => ({ name: m.name.trim(),
  source: m.kind === "smiles" ? { kind: "smiles", smiles: m.text } : { kind: "xyz", xyz: m.text },
  charge: m.charge.trim() === "" ? null : Number(m.charge), edit: m.edit });

/** The reaction set a draft submits in the Reaction barrier mode (POST /api/v1/sets/reaction); null otherwise. */
export function toReactionSubmission(d: Draft): ReactionSetIn | null {
  if (d.mode !== "reaction") return null;
  const roles = rolesOf(d.molecules);
  const names = (role: ReactionRole) => d.molecules.filter((_, i) => roles[i] === role).map((m) => m.name.trim()).join(" + ");
  const products = names("product");
  const molecules = d.molecules.map((m, i) => ({ ...entry(m), role: roles[i]!,
    count: roles[i] === "reactant" || roles[i] === "product" ? Number(m.count ?? "1") : 1 }));
  return { project: d.project, name: d.setName.trim() || `${names("reactant")}${products ? ` to ${products}` : ", barrier"}`.slice(0, 200),
    input_toml: buildJobInput({ task: null, method: d.method, basis: d.basis, ...(d.device === "auto" ? {} : { device: d.device }) }, molecules,
      undefined, undefined, { ts: d.ts ?? DEFAULT_TS }),
    files: {}, target: d.target, not_before: d.startAt, after: d.after, priority: Number(d.priority) };
}

export function toSubmission(d: Draft): SubmissionIn {
  const script = d.mode === "script";
  const molecules = (script ? scriptMolecules(d.molecules) : d.molecules).map(entry);
  if (script) {
    // The script's device is in its [script] table, so the body names none.
    const { inputToml, scriptFiles } = buildScriptInput(d.script ?? emptyScript(), molecules);
    return { project: d.project, input_toml: inputToml, files: {}, script_files: scriptFiles, target: d.target,
      device: null, not_before: d.startAt, after: d.after, priority: Number(d.priority),
      set_name: d.setName.trim() === "" ? null : d.setName.trim() };
  }
  const { uvVis, nmr } = propertySteps(d);
  return {
    project: d.project,
    input_toml: buildJobInput({ task: d.task, method: d.method, basis: d.basis }, molecules, uvVis, nmr,
      { ts: d.ts ?? DEFAULT_TS, scan: d.scan ?? DEFAULT_SCAN }),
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
