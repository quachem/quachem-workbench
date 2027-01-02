// The job input of the New job form for crystals: the [periodic] table and one [[crystal]] entry
// per crystal, with the crystal files sent beside it. The service reads the files and works out
// the k-mesh (POST /periodic/check), so the form never computes either.
import type { StructureRecord } from "../api/types";
import { bytesToBase64 } from "./base64";
import OPTIONS from "./periodicOptions.json";

export { OPTIONS };
export type PeriodicTask = "single-point" | "relax-atoms" | "relax-cell";
/** What the form offers as a task: one of a job's tasks, or one of the two that make a set of jobs from one crystal. */
export type DraftTask = PeriodicTask | "equation-of-state" | "elastic-constants";
/** An equation of state makes one job per volume, and elastic constants one per strained cell. Both choose the jobs' task themselves. */
export const isSeries = (task: DraftTask) => task === "equation-of-state" || task === "elastic-constants";
export type EosAtoms = "auto" | "relax" | "hold";
export type BandGapMethod = "none" | "hse06" | "pbe0";

export interface DraftCrystal {
  name: string;
  /** Where it came from, as the form says it: a file's name, or the 3D editor. */
  source: string;
  /** A crystal file as the researcher chose it, or a structure from the 3D editor. */
  file: { name: string; text: string } | null;
  record: StructureRecord | null;
  slab: boolean;
  /** 1-based atoms, such as "1-4, 9"; empty keeps the file's own fixed atoms. */
  fixed: string;
  adsorbate: string;
}

export interface PeriodicDraft {
  crystals: DraftCrystal[];
  task: DraftTask;
  method: string;
  basis: string;
  /** The k-point density in Å as typed. */
  density: string;
  smearing: boolean;
  bands: boolean;
  bandGap: BandGapMethod;
  bandGapDensity: string;
  device: "auto" | "cpu" | "gpu";
  /** An equation of state's number of volumes and its range in percent, as typed, and what its atoms do. */
  eosPoints: string;
  eosRange: string;
  eosAtoms: EosAtoms;
  /** The largest strain of elastic constants in percent, as typed. */
  elasticStrain: string;
  /** Whether the atoms start with moments, and the moments as typed: "Ni 2" by element, or one number for each atom. */
  magnetic: boolean;
  moments: string;
  /** One job for each magnetic order: non-magnetic, ferromagnetic and each pattern. */
  compareOrders: boolean;
  patterns: { name: string; moments: string }[];
}

export const EMPTY_PERIODIC: PeriodicDraft = {
  crystals: [], task: "single-point", method: OPTIONS.defaults.method, basis: OPTIONS.defaults.basis,
  density: String(OPTIONS.defaults.kpointDensity), smearing: false, bands: false, bandGap: "none",
  bandGapDensity: String(OPTIONS.defaults.bandGapDensity), device: "auto",
  eosPoints: String(OPTIONS.defaults.eosPoints), eosRange: String(OPTIONS.defaults.eosRangePercent), eosAtoms: "auto",
  elasticStrain: String(OPTIONS.defaults.elasticMaxStrainPercent), magnetic: false, moments: "", compareOrders: false, patterns: [],
};

/** Elastic constants take no starting moments. */
export const isMagnetic = (d: PeriodicDraft) => d.magnetic && d.task !== "elastic-constants";
/** The orders are compared in one cell, so the form offers it for one crystal and a task that keeps the cell. */
export const ordersOffered = (d: PeriodicDraft) => isMagnetic(d) && (d.task === "single-point" || d.task === "relax-atoms") && d.crystals.length <= 1;
const comparesOrders = (d: PeriodicDraft) => ordersOffered(d) && d.compareOrders;

export type Moments = { byElement: [string, number][] } | { byAtom: number[] };

const NUMBER = /^[+-]?(\d+\.?\d*|\.\d+)$/;

/** Starting moments as typed: "Ni 2, Fe 3" by element, or "2, -2, 0, 0" with one number for each atom; null for anything else. */
export function readMoments(text: string): Moments | null {
  const clean = text.replaceAll("\u2212", "-").trim();
  const numbers = clean.split(/[\s,;]+/).filter(Boolean);
  if (numbers.length === 0) return null;
  if (numbers.every((n) => NUMBER.test(n))) return { byAtom: numbers.map(Number) };
  const found = new Map<string, number>();
  for (const part of clean.split(/[,;\n]+/).map((p) => p.trim()).filter(Boolean)) {
    const m = /^([A-Za-z]{1,2})\s*[=:\s]\s*(\S+)$/.exec(part);
    if (!m || !NUMBER.test(m[2]!)) return null;
    const element = m[1]![0]!.toUpperCase() + m[1]!.slice(1).toLowerCase();
    if (found.has(element)) return null;
    found.set(element, Number(m[2]));
  }
  return { byElement: [...found] };
}

const atomMoments = (moments: readonly number[]) => `atom_moments = [${moments.join(", ")}]`;

function magnetismLines(d: PeriodicDraft): string[] {
  const moments = isMagnetic(d) ? readMoments(d.moments) : null;
  if (!moments) return [];
  const lines = ["", "[magnetism]", "byAtom" in moments ? atomMoments(moments.byAtom)
    : `moments = { ${moments.byElement.map(([e, m]) => `${e} = ${m}`).join(", ")} }`];
  if (!comparesOrders(d)) return lines;
  lines.push("compare_orders = true");
  for (const p of d.patterns) {
    const own = readMoments(p.moments);
    lines.push("", "[[magnetism.pattern]]", `name = ${JSON.stringify(p.name.trim())}`, atomMoments(own && "byAtom" in own ? own.byAtom : []));
  }
  return lines;
}

function magnetismProblems(d: PeriodicDraft): string[] {
  if (!isMagnetic(d)) return [];
  const out: string[] = [];
  const moments = readMoments(d.moments);
  if (!moments) out.push("The starting moments must be by element, such as Ni 2, or one number for each atom, such as 2, -2, 0, 0.");
  else if ("byAtom" in moments && d.crystals.length > 1) out.push("Several crystals take their starting moments by element, such as Ni 2.");
  if (d.crystals.some((c) => adsorbateShown(d, c) && c.adsorbate.trim() !== "")) out.push("An adsorption energy takes no starting moments yet. Clear the adsorbate atoms, or turn the starting moments off.");
  if (!comparesOrders(d)) return out;
  d.patterns.forEach((p, i) => {
    const own = readMoments(p.moments);
    if (p.name.trim() === "") out.push(`Pattern ${i + 1} needs a name.`);
    if (!own || !("byAtom" in own)) out.push(`Pattern ${i + 1} needs one number for each atom, such as 2, -2, 0, 0.`);
  });
  return out;
}

/** 0-based atoms from 1-based numbers and ranges, such as "1-4, 9"; null when the text is not a list of them. */
export function atomList(text: string): number[] | null {
  const found = new Set<number>();
  for (const part of text.split(/[\s,;]+/).filter(Boolean)) {
    const m = /^(\d+)(?:[-–](\d+))?$/.exec(part);
    if (!m) return null;
    const from = Number(m[1]);
    const to = m[2] === undefined ? from : Number(m[2]);
    if (from < 1 || to < from || to > 20_000) return null;
    for (let i = from; i <= to; i++) found.add(i - 1);
  }
  return [...found].sort((a, b) => a - b);
}

/** 1-based ranges for 0-based atoms: [0, 1, 2, 8] is "1-3, 9". */
export function atomText(atoms: readonly number[]): string {
  const sorted = [...atoms].sort((a, b) => a - b);
  const out: string[] = [];
  for (let i = 0; i < sorted.length;) {
    let j = i;
    while (sorted[j + 1] === sorted[j]! + 1) j++;
    out.push(j > i ? `${sorted[i]! + 1}-${sorted[j]! + 1}` : String(sorted[i]! + 1));
    i = j + 1;
  }
  return out.join(", ");
}

export const isCrystalFile = (name: string) => /\.(cif|vasp|poscar|extxyz|json)$/i.test(name) || /^(POSCAR|CONTCAR)/i.test(name);

export function crystalFromFile(name: string, text: string): DraftCrystal {
  return { name: name.replace(/\.[^.]+$/, ""), source: name, file: { name, text }, record: null, slab: false, fixed: "", adsorbate: "" };
}

/** A structure from the 3D editor: its groups named fixed and adsorbate fill the form's atom lists. */
export function crystalFromRecord(record: StructureRecord, name: string | null): DraftCrystal {
  const groups = Object.fromEntries(Object.entries(record.groups ?? {}).map(([k, v]) => [k.toLowerCase(), v]));
  return { name: name ?? record.name ?? "crystal", source: "the 3D editor", file: null, record,
    slab: record.pbc?.[2] === false, fixed: atomText(groups.fixed ?? []), adsorbate: atomText(groups.adsorbate ?? []) };
}

/** The name a crystal's file has in the submission: plain, unique and with the ending that names its format. */
function sentName(c: DraftCrystal, i: number): string {
  if (c.record) return `crystal-${i + 1}.json`;
  const ending = /\.(cif|vasp|poscar|extxyz|json)$/i.exec(c.file!.name)?.[0].toLowerCase() ?? ".vasp";
  return `crystal-${i + 1}${ending}`;
}

/** What stops the form from asking the service, in the form's words. */
export function periodicProblems(d: PeriodicDraft): string[] {
  const out: string[] = [];
  if (d.crystals.length === 0) out.push("Add a crystal: choose a CIF, POSCAR or extended XYZ file, or open the 3D editor.");
  const density = (text: string) => Number(text) > 0 && Number(text) <= 200;
  if (!density(d.density)) out.push("The k-point density must be a number above 0 and at most 200 Å.");
  if (d.task === "equation-of-state") {
    const points = Number(d.eosPoints), range = Number(d.eosRange);
    if (!Number.isInteger(points) || points < 5 || points > 15) out.push("The number of volumes must be a whole number from 5 to 15.");
    if (d.eosRange.trim() === "" || !(range >= 1 && range <= 15)) out.push("The volume range must be a number from 1 to 15%.");
    if (d.crystals.length > 1) out.push("An equation of state takes one crystal. Remove the others, or submit each one on its own.");
  }
  if (d.task === "elastic-constants") {
    const strain = Number(d.elasticStrain);
    if (!(strain >= 0.2 && strain <= 3)) out.push("The largest strain must be a number from 0.2 to 3%.");
    if (d.crystals.length > 1) out.push("Elastic constants take one crystal. Remove the others, or submit each one on its own.");
  }
  if (!isSeries(d.task) && d.bandGap !== "none" && !density(d.bandGapDensity)) out.push("The band-gap step's k-point density must be a number above 0 and at most 200 Å.");
  out.push(...magnetismProblems(d));
  d.crystals.forEach((c, i) => {
    const which = d.crystals.length > 1 ? `Crystal ${i + 1}: ` : "";
    if (atomList(c.fixed) === null) out.push(`${which}the fixed atoms must be numbers or ranges, such as 1-4, 9.`);
    if (adsorbateShown(d, c) && atomList(c.adsorbate) === null) out.push(`${which}the adsorbate's atoms must be numbers or ranges, such as 9-11.`);
  });
  return out;
}

/** An adsorption energy needs one slab and a task of its own, so the form asks for the adsorbate only then. */
export const adsorbateShown = (d: PeriodicDraft, c: DraftCrystal) => !isSeries(d.task) && d.crystals.length === 1 && c.slab;

/** The job input and the files it names. */
export function periodicSubmission(d: PeriodicDraft): { input_toml: string; script_files: Record<string, string> } {
  const series = isSeries(d.task);
  // The [equation_of_state] and [elastic_constants] tables choose the task and take no band structure or band gap.
  const lines = ["[periodic]", ...(series ? [] : [`task = "${d.task}"`]), `method = "${d.method}"`, `basis = "${d.basis}"`];
  // A default left alone is left out, so the result records it as the workbench's default.
  const left = { [`method = "${OPTIONS.defaults.method}"`]: 1, [`basis = "${OPTIONS.defaults.basis}"`]: 1 };
  const kept = lines.filter((l) => !(l in left));
  if (Number(d.density) !== OPTIONS.defaults.kpointDensity) kept.push(`kpoint_density = ${Number(d.density)}`);
  if (d.smearing) kept.push("smearing = true");
  if (d.bands && !series) kept.push("bands = true");
  if (d.device !== "auto") kept.push(`device = "${d.device}"`);
  if (d.task === "elastic-constants") {
    kept.push("", "[elastic_constants]");
    if (Number(d.elasticStrain) !== OPTIONS.defaults.elasticMaxStrainPercent) kept.push(`max_strain_percent = ${Number(d.elasticStrain)}`);
  } else if (d.task === "equation-of-state") {
    kept.push("", "[equation_of_state]");
    if (Number(d.eosPoints) !== OPTIONS.defaults.eosPoints) kept.push(`points = ${Number(d.eosPoints)}`);
    if (Number(d.eosRange) !== OPTIONS.defaults.eosRangePercent) kept.push(`range_percent = ${Number(d.eosRange)}`);
    if (d.eosAtoms !== "auto") kept.push(`relax_atoms = ${d.eosAtoms === "relax"}`);
  } else if (d.bandGap !== "none") {
    kept.push("", "[periodic.band_gap]", `method = "${d.bandGap}"`);
    if (Number(d.bandGapDensity) !== OPTIONS.defaults.bandGapDensity) kept.push(`kpoint_density = ${Number(d.bandGapDensity)}`);
  }
  kept.push(...magnetismLines(d));
  const files: Record<string, string> = {};
  d.crystals.forEach((c, i) => {
    const name = sentName(c, i);
    files[name] = bytesToBase64(new TextEncoder().encode(c.record ? JSON.stringify(c.record) : c.file!.text));
    kept.push("", "[[crystal]]", `name = ${JSON.stringify(c.name.trim() || `crystal ${i + 1}`)}`, `file = "${name}"`);
    if (c.slab || c.record?.pbc?.[2] === false) kept.push(`slab = ${c.slab}`);
    const fixed = atomList(c.fixed) ?? [];
    if (fixed.length > 0 && d.task === "relax-atoms") kept.push(`fixed_atoms = [${fixed.join(", ")}]`);
    // An editor's fixed group is read with the structure, so another task sets it aside.
    else if (c.record?.groups?.fixed) kept.push("fixed_atoms = []");
    const adsorbate = adsorbateShown(d, c) ? atomList(c.adsorbate) ?? [] : [];
    if (adsorbate.length > 0) kept.push(`adsorbate_atoms = [${adsorbate.join(", ")}]`);
  });
  return { input_toml: kept.join("\n") + "\n", script_files: files };
}
