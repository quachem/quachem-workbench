// The method and basis set as researchers write them, as the service writes method_display
// (src/qchem_workbench/core/methods.py), for the mock's jobs and its job-set comparison.
import basisJson from "./basis.json";
import methodsJson from "./methods.json";

const UV_VIS = methodsJson as unknown as {
  uv_vis_methods: { name: string; display: string; default_basis: string; basis_fixed: boolean }[];
  solvents: { name: string }[];
};

/** The UV-Vis step's settings as a job input gives them; each unset setting takes the step's default. */
export interface UvVisStep { method?: string; basis?: string; states?: number; spin?: string; solvent?: string;
  approximation?: string; min_wavelength_nm?: number }

const VALIDATED_UV_VIS_LEVELS = new Set(["cam-b3lyp/def2-tzvp/tddft", "pbe0/def2-tzvp/tddft", "b3lyp/def2-tzvp/tddft", "hf/def2-tzvp/tddft",
  "cam-b3lyp/aug-cc-pvtz/tddft", "pbe0/aug-cc-pvtz/tddft", "b3lyp/aug-cc-pvtz/tddft", "wb97x-3c/grimme vdzp/tddft"]);

/** What the note of a UV-Vis step names when no validation tier tested its level, else null (_uv_vis_flag in
 *  src/qchem_workbench/core/validation_status.py). */
export function unvalidatedUvVis(step: UvVisStep): string | null {
  const wanted = (step.method ?? "cam-b3lyp").toLowerCase();
  const spec = UV_VIS.uv_vis_methods.find((m) => m.name === wanted || m.display.toLowerCase() === wanted)
    ?? UV_VIS.uv_vis_methods[0]!;
  const basis = spec.basis_fixed ? spec.default_basis : step.basis ?? spec.default_basis;
  const approximation = step.approximation?.toLowerCase() ?? "tddft";
  if (VALIDATED_UV_VIS_LEVELS.has(`${spec.name}/${basis.toLowerCase()}/${approximation}`)) return null;
  const level = spec.basis_fixed ? spec.display : `${spec.display}/${basisShown(basis)}`;
  return approximation === "tda" ? `${level} (TDA)` : level;
}

/** A short description of a job's UV-Vis step, as the service writes uv_vis_display
 *  (uv_vis_description in src/qchem_workbench/core/spectrum_files.py). */
export function uvVisDisplay(step: UvVisStep): string {
  const wanted = (step.method ?? "cam-b3lyp").toLowerCase();
  const spec = UV_VIS.uv_vis_methods.find((m) => m.name === wanted || m.display.toLowerCase() === wanted)
    ?? UV_VIS.uv_vis_methods[0]!;
  const level = spec.basis_fixed ? spec.display : `${spec.display}/${basisShown(step.basis ?? spec.default_basis)}`;
  const spin = step.spin ?? "singlet";
  const kind = spin === "both" ? "singlet and triplet" : spin;
  const states = step.min_wavelength_nm !== undefined ? `${kind} states down to ${step.min_wavelength_nm} nm`
    : `${step.states ?? 10} ${kind} states`;
  const solvent = step.solvent === undefined ? null
    : UV_VIS.solvents.find((s) => s.name === step.solvent!.toLowerCase())?.name ?? step.solvent;
  return `UV-Vis, ${states}, ${level}${solvent === null ? "" : `, in ${solvent} (IEF-PCM)`}`;
}

const basisShown = (basis: string): string =>
  (basisJson as [string, string, string][]).find(([key]) => key === basis.toLowerCase())?.[1] ?? basis;

export function methodDisplay(method: string, basis: string): string {
  const spec = (methodsJson as { methods: { name: string; display: string; basis_fixed: boolean }[] }).methods
    .find((m) => m.name === method);
  if (!spec) return `${method}/${basis}`;
  if (spec.basis_fixed) return spec.display;
  return `${method === "hf" ? "HF" : spec.display}/${basisShown(basis)}`;
}
