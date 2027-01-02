// The notes of unvalidated capabilities, as the service works them out
// (src/qchem_workbench/core/validation_status.py, unvalidated_capabilities), for the mock's jobs
// and its New job form check.
import type { Task, UnvalidatedCapability } from "../types";
import { methodDisplay, unvalidatedUvVis, type UvVisStep } from "./methodDisplay";

const END = "Please check your work.";
const VALIDATED_LEVELS = new Set(["r2scan-3c/def2-mtzvpp", "wb97x-3c/grimme vdzp", "b3lyp-d3bj/def2-tzvp",
  "pbe0-d3bj/def2-tzvp", "wb97x-v/def2-tzvp", "hf/def2-tzvp"]);
const SINGLE_POINT_LEVELS = new Set(["pbe0-d3bj/def2-qzvp"]);
const LARGEST_VALIDATED_ATOMS = 36;
const VALIDATED_ELEMENTS = new Set(["H", "C", "N", "O", "F", "S", "Cl"]);
const ENERGY_ONLY_ELEMENTS = new Set(["B", "Si", "P", "Br", "Sb", "Te", "I"]);
const NONMETALS = new Set(["H", "He", "B", "C", "N", "O", "F", "Ne", "Si", "P", "S", "Cl", "Ar", "Ge", "As", "Se", "Br",
  "Kr", "Sb", "Te", "I", "Xe", "At", "Rn"]);
const PERIODIC = ["H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar", "K",
  "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y",
  "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe"];

export const DEFAULT_BASIS: Record<string, string> = { "r2scan-3c": "def2-mtzvpp", "wb97x-3c": "grimme vdzp" };

export interface UnvalidatedQuery {
  task: Task; method: string | null; basis: string | null; uvVis: UvVisStep | null; nmr?: boolean;
  elements: Iterable<string>; charges: Iterable<number>; atomCounts?: Iterable<number>;
}

function flag(key: string, subject: string, plural = false): UnvalidatedCapability {
  return { key, note: `${subject} ${plural ? "are" : "is"} unvalidated. ${END}` };
}

export function mockUnvalidated(q: UnvalidatedQuery): UnvalidatedCapability[] {
  const method = (q.method ?? "r2scan-3c").toLowerCase();
  const basis = (DEFAULT_BASIS[method] ?? q.basis ?? "def2-tzvp").toLowerCase();
  const level = `${method}/${basis}`;
  const found: UnvalidatedCapability[] = [];
  if (!VALIDATED_LEVELS.has(level) && !(SINGLE_POINT_LEVELS.has(level) && q.task === "single-point")) {
    found.push(flag("method:other", methodDisplay(method, basis)));
  }
  const energyOnly = q.task === "single-point" && !q.uvVis && !q.nmr;
  const present = new Set(q.elements);
  if ([...present].some((e) => !NONMETALS.has(e))) found.push(flag("elements:metals", "Metals", true));
  const others = [...present].filter((e) => NONMETALS.has(e) && !VALIDATED_ELEMENTS.has(e)
    && !(energyOnly && ENERGY_ONLY_ELEMENTS.has(e)))
    .sort((a, b) => PERIODIC.indexOf(a) - PERIODIC.indexOf(b));
  if (others.length) found.push(flag("elements:other", `Molecules with ${others.join(", ")}`, true));
  if ([...q.charges].some((c) => c !== 0 && !(energyOnly && Math.abs(c) === 1))) found.push(flag("charge:ions", "Charged molecules", true));
  if ([...(q.atomCounts ?? [])].some((n) => n > LARGEST_VALIDATED_ATOMS)) {
    found.push(flag("size:large", `Molecules of more than ${LARGEST_VALIDATED_ATOMS} atoms`, true));
  }
  if (q.task === "freq" || q.task === "opt-freq" || q.task === "ts") {
    found.push(flag("property:thermochemistry", "Thermochemistry"), flag("property:ir-intensities", "IR intensities", true));
  }
  if (q.task === "ts") found.push(flag("job-type:transition-state", "Transition-state searches", true));
  if (q.task === "scan") found.push(flag("job-type:relaxed-scan", "Relaxed scans", true));
  if (q.uvVis) {
    const level = unvalidatedUvVis(q.uvVis);
    if (level !== null) found.push(flag("spectrum:uv-vis-other", `UV-Vis spectra with ${level}`, true));
  }
  if (q.nmr) found.push(flag("spectrum:nmr", "NMR shifts", true));
  return found;
}

/** The elements and charge a SMILES string or XYZ text names, read roughly: the browser has no RDKit. */
export function roughElements(source: { smiles: string | null; xyz: string | null }): { elements: string[]; charge: number } {
  if (source.xyz !== null) {
    const elements = source.xyz.split("\n").map((l) => l.trim().split(/\s+/)).filter((p) => p.length >= 4).map((p) => p[0]!);
    return { elements, charge: 0 };
  }
  const text = source.smiles ?? "";
  const elements = [...text.matchAll(/\[([A-Z][a-z]?)|Br|Cl|[BCNOFPSI]/g)].map((m) => m[1] ?? m[0]);
  const charge = [...text.matchAll(/\[[^\]]*?([+-])\d*\]/g)].reduce((sum, m) => sum + (m[1] === "+" ? 1 : -1), 0);
  return { elements: [...elements, "H"], charge };
}
