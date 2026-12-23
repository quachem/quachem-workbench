// The demonstration service's protein preparation and QM/MM jobs: the [prepare] and [qmmm]
// tables it reads, the setup check, and the stand-in results and system it answers with.
import { ApiError } from "../port";
import type { ComparisonOut, PreparationResultOut, ProteinSystem, QmmmCheckIn, QmmmCheckOut, QmmmResultOut } from "../types";

export const METAL_NOTE = "Metals are unvalidated. Please check your work.";
export const QMMM_NOTE = "QM/MM is unvalidated. Please check your work.";
export const MINIMISED_WARNING = "This system was prepared by energy minimisation without molecular dynamics, so its water " +
  "and side chains are not equilibrated. Sun and Ryde (J. Chem. Theory Comput. 2025, 21, 7711) found that QM/MM reaction " +
  "and activation energies on minimised structures of a solvent-exposed active site differed by 24 and 33 kJ/mol between " +
  "three runs of the same setup. Compare energies only between structures prepared the same way, and check them against " +
  "more than one starting structure.";
const HARTREE_TO_KJ = 2625.499639479;
// The metals of core/validation_status.py: every element that is neither a nonmetal nor a metalloid.
const NONMETALS = new Set(["H", "He", "B", "C", "N", "O", "F", "Ne", "Si", "P", "S", "Cl", "Ar", "Ge", "As", "Se", "Br",
  "Kr", "Sb", "Te", "I", "Xe", "At", "Rn"]);
export const isMetal = (element: string) => !NONMETALS.has(element);
// core/qmmm.py, OPEN_SHELL_METALS: the d-block metals of groups 3 to 11.
const OPEN_SHELL_METALS = new Set(["Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Y", "Zr", "Nb", "Mo", "Tc", "Ru",
  "Rh", "Pd", "Ag", "La", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au"]);
/** core/qmmm.py, open_shell_metal_note, word for word. */
export function openShellNote(metals: string[], multiplicity: number): string {
  return `The quantum region holds ${metals.join(", ")} in a state of multiplicity ${multiplicity}. High-spin transition-metal ` +
    "states often fail to converge with the default SCF settings: in the engine's own test, an iron(II) quintet did not " +
    "converge on the CPU or the GPU. The job then stops with an SCF that did not converge, and no energy is reported.";
}

export type ProteinTable =
  | { kind: "prepare"; structure: string; ph: number }
  | { kind: "qmmm"; setups: string[]; system: string; topology: string | null; task: "single-point" | "opt";
      method: string; boundary: "rcd" | "z1"; radius: number };

/** The [prepare] or [qmmm] table of a job input, or null when it has neither. */
export function readProteinTable(text: string): ProteinTable | null {
  let section = "";
  const values: Record<string, unknown> = {};
  for (const raw of text.split("\n")) {
    const line = raw.trim();
    if (line.startsWith("[")) { section = line; continue; }
    if ((section === "[prepare]" || section === "[qmmm]") && line.includes("=")) {
      values[line.slice(0, line.indexOf("=")).trim()] = JSON.parse(line.slice(line.indexOf("=") + 1).trim());
    }
  }
  if (text.includes("[prepare]")) {
    if (typeof values.structure !== "string") throw new ApiError(422, "the job input: the [prepare] table needs structure");
    return { kind: "prepare", structure: values.structure, ph: (values.ph as number | undefined) ?? 7 };
  }
  if (!text.includes("[qmmm]")) return null;
  const setups = typeof values.setup === "string" ? [values.setup] : (values.setup as string[] | undefined) ?? [];
  if (setups.length === 0 || typeof values.system !== "string") {
    throw new ApiError(422, "the job input: the [qmmm] table needs setup and system");
  }
  return { kind: "qmmm", setups, system: values.system, topology: (values.topology as string | undefined) ?? null,
    task: (values.task as "single-point" | "opt" | undefined) ?? "single-point",
    method: (values.method as string | undefined) ?? "wb97x-3c", boundary: (values.boundary_charges as "rcd" | "z1" | undefined) ?? "rcd",
    radius: (values.movable_radius_angstrom as number | undefined) ?? 5 };
}

/** The setup check, as core/qmmm.py makes it for the rules the mock can see: atoms in range, single cuts from carbon, charge sign. */
export function checkSetup(body: QmmmCheckIn): QmmmCheckOut {
  const { system, setup } = body;
  const n = system.atoms.length;
  const quantum = new Set(setup.quantum_atoms);
  const problems: string[] = [];
  const outside = setup.quantum_atoms.filter((i) => i < 0 || i >= n);
  if (outside.length > 0) {
    return { problems: [`The quantum atoms [${outside.join(", ")}] are not in the system of ${n} atoms.`], metal_note: null,
      boundary_bonds: [], movable_atoms: [] };
  }
  const label = (i: number) => {
    const a = system.atoms[i]!;
    return `${a.name} of ${a.residue} ${a.chain}${a.residue_number} (atom ${i})`;
  };
  const cuts: [number, number][] = [];
  for (const [a, b, order] of system.bonds) {
    if (quantum.has(a) === quantum.has(b)) continue;
    const [q, m] = quantum.has(a) ? [a, b] : [b, a];
    cuts.push([q, m]);
    if (isMetal(system.atoms[q]!.element) || isMetal(system.atoms[m]!.element)) {
      problems.push(`The selection cuts the bond from ${label(q)} to ${label(m)}, a bond to a metal; a metal's whole first coordination shell must be in the quantum region.`);
    } else if (order !== 1) {
      problems.push(`The selection cuts the bond of order ${order} between ${label(q)} and ${label(m)}; only single bonds can be cut.`);
    } else if (system.atoms[q]!.element !== "C") {
      problems.push(`The selection cuts the bond between ${label(q)} and ${label(m)}, but a cut needs an sp3 carbon (four single bonds) on the quantum side; move the boundary to a C-C bond such as CA-CB.`);
    }
  }
  const metal = setup.quantum_atoms.some((i) => isMetal(system.atoms[i]!.element));
  const openShell = [...new Set(setup.quantum_atoms.map((i) => system.atoms[i]!.element))]
    .filter((e) => OPEN_SHELL_METALS.has(e)).sort();
  return { problems, metal_note: metal ? METAL_NOTE : null,
    open_shell_note: openShell.length > 0 && (setup.multiplicity ?? 1) > 2 ? openShellNote(openShell, setup.multiplicity!) : null,
    boundary_bonds: cuts,
    movable_atoms: [...setup.quantum_atoms].sort((x, y) => x - y) };
}

/** A small stand-in system: alanine with its side chain, enough for the result pages to show. */
export function standInSystem(preparationJob: string | null): ProteinSystem {
  const atoms = [
    ["N", "N", -0.85, 0.08, 0.79], ["C", "CA", -0.18, -0.20, -0.50], ["C", "CB", -0.98, 0.41, -1.66],
    ["H", "HB1", -0.47, 0.24, -2.62], ["H", "HB2", -1.98, -0.03, -1.74], ["H", "HB3", -1.10, 1.49, -1.54],
    ["C", "C", 1.24, 0.45, -0.53], ["O", "O", 1.46, 1.60, -0.13],
  ] as const;
  return {
    schema_version: 1,
    atoms: atoms.map(([element, name, x, y, z]) => ({ element, name, residue: "ALA", residue_number: 2, insertion_code: "",
      chain: "A", xyz: [x, y, z] as [number, number, number] })),
    bonds: [[0, 1, 1], [1, 2, 1], [2, 3, 1], [2, 4, 1], [2, 5, 1], [1, 6, 1], [6, 7, 2]],
    ligands: [], force_field: { name: "amber-ff14sb-tip3p", prmtop_sha256: null }, protonation: [], ph: 7,
    origin: preparationJob ? { preparation_job: preparationJob, imported: [] } : { preparation_job: null, imported: [{ name: "upload.system.json", sha256: "0".repeat(64) }] },
    warnings: [],
  };
}

const PROVENANCE_BASE = { workbench_version: "0.9.0", engine_versions: { "stub-engine": "demonstration" },
  image: { reference: "qcw-engine:demo", digest: `sha256:${"0".repeat(64)}` }, environment: null };

export function standInQmmmResult(jobId: string, table: Extract<ProteinTable, { kind: "qmmm" }>, metal: boolean,
  prepared: boolean, at: string, target: string): QmmmResultOut {
  const quantum = -40.2128, classical = -0.0412;
  const warnings = [...(metal ? [METAL_NOTE] : []), ...(prepared ? [MINIMISED_WARNING] : [])];
  return {
    kind: "qmmm", job_id: jobId, unvalidated_notes: [QMMM_NOTE, ...warnings],
    result: {
      schema_version: 1, kind: "qmmm", result_id: `r-${jobId}`, job_id: jobId, status: "completed", failure: null, warnings,
      energies: { total_hartree: quantum + classical, embedded_quantum_hartree: quantum, classical_hartree: classical,
        classical_environment_hartree: -0.0471, quantum_classical_lj_hartree: 0.0021, boundary_bonded_hartree: 0.0038,
        dispersion_hartree: -0.0011 },
      orbitals: { homo_hartree: -0.412, lumo_hartree: 0.083 }, scf_converged: true,
      optimisation_converged: table.task === "opt" ? true : null,
      optimisation_trajectory: table.task === "opt" ? [1, 2, 3].map((step) => ({ step,
        energy_hartree: quantum + classical + (3 - step) * 0.0004, max_gradient_hartree_per_bohr: 0.003 / step,
        rms_gradient_hartree_per_bohr: 0.001 / step })) : [],
      final_movable_coordinates_angstrom: [], link_atoms_angstrom: [[-0.59, 0.10, -1.03]],
      partition_hash: `sha256:${"7".repeat(64)}`,
      provenance: { ...PROVENANCE_BASE, engine_variant: null, task: table.task, settings: {}, settings_qmmm: {}, device: "cpu",
        gpu: null, gpu_mode: null, device_reason: "the demonstration target runs no calculation", device_warning: null,
        engine_patches: [], memory: null, force_field: "amber-ff14sb-tip3p",
        force_field_files: [{ name: "amber14-all.xml", sha256: "1".repeat(64) }], openmm_version: "8.6.1",
        openmm_platform: "Reference", system_hash: `sha256:${"2".repeat(64)}`,
        system_origin: { preparation_job: null, imported: [{ name: table.system, sha256: "0".repeat(64) }] },
        protonation: [], boundary_scheme: table.boundary, boundary_bonds: [[2, 1]], link_ratio: 0.714,
        quantum_atoms: [2, 3, 4, 5], movable_atoms: [0, 1, 2, 3, 4, 5, 6, 7], charge: 0, multiplicity: 1, target,
        route: "interface", actor: null, started_at: at, finished_at: at },
    },
  };
}

export function standInPreparationResult(jobId: string, structure: string, ph: number, at: string,
  target: string): PreparationResultOut {
  return {
    kind: "prepare-protein", job_id: jobId, unvalidated_notes: [QMMM_NOTE],
    result: {
      schema_version: 1, kind: "prepare-protein", result_id: `r-${jobId}`, job_id: jobId, status: "completed", failure: null,
      warnings: [], removed_heterogens: [], chain_breaks: [], atom_count: 1482, water_count: 431,
      system_hash: `sha256:${"3".repeat(64)}`,
      protonation: [
        { chain: "A", residue_number: 8, residue: "LYS", pka: 10.42, state: "LYS", source: "propka" },
        { chain: "A", residue_number: 9, residue: "ASP", pka: 3.88, state: ph < 3.88 ? "ASH" : "ASP", source: "propka" },
      ],
      provenance: { ...PROVENANCE_BASE, request: { structure, ph, remove_waters: false, force_field: "amber-ff14sb-tip3p", states: [] },
        structure_sha256: "4".repeat(64), water_layer_angstrom: 8, restraint_kj_per_mol_a2: 41.84, target,
        route: "interface", actor: null, started_at: at, finished_at: at },
    },
  };
}

export const kjPerMol = (hartree: number) => hartree * HARTREE_TO_KJ;

/** A QM/MM set's comparison, as core/qmmm_compare.py makes it: grouped by partition hash, relative to each group's lowest. */
export function qmmmComparison(rows: { name: string; result: QmmmResultOut | null }[]): ComparisonOut {
  const groups = new Map<string, { name: string; total: number }[]>();
  const leftOut: string[] = [];
  for (const { name, result } of rows) {
    const energies = result?.result.status === "completed" ? result.result.energies : null;
    if (!result || !energies) { leftOut.push(name); continue; }
    const key = result.result.partition_hash;
    groups.set(key, [...(groups.get(key) ?? []), { name, total: energies.total_hartree }]);
  }
  const out = [...groups.entries()].map(([key, members]) => {
    const lowest = Math.min(...members.map((m) => m.total));
    return { partition_hash: key, label: "one structure each, no sampling of the environment",
      rows: [...members].sort((a, b) => a.total - b.total).map((m) => ({ name: m.name, total_hartree: m.total,
        relative_kj_per_mol: (m.total - lowest) * HARTREE_TO_KJ })) };
  });
  const first = rows.find((r) => r.result?.result.status === "completed");
  return { groups: [], gas_phase: null, stand_in: true, citations: [],
    methods_paragraph: first ? "The calculation is a QM/MM calculation with electrostatic embedding. These are stand-in values from the demonstration service." : null,
    qmmm: { groups: out, note: out.length > 1 ? "different environments: these jobs differ in their atoms, force field, quantum region, boundary scheme or fixed atoms, so their energies are not compared" : null,
      left_out: leftOut } };
}
