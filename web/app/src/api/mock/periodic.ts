// The demonstration service's periodic jobs. It does not read crystal files: whatever is sent, it
// answers with silicon, whose curves come from a textbook tight-binding model (periodic.json), so
// the values are stand-ins and the result says so.
import { ApiError } from "../port";
import type { ComparisonOut, PeriodicCheckIn, PeriodicCheckOut, PeriodicResultOut, PeriodicSummaryOut } from "../types";
import OPTIONS from "../../submit/periodicOptions.json";
import STAND_IN from "./periodic.json";

export const PERIODIC_NOTE = "Periodic DFT is unvalidated. Please check your work.";
const SILICON_NOTE = "Crystals with Si are unvalidated. Please check your work.";
const METHODS = "These are stand-in values from the workbench's stub engine. No calculation was run, so they must not be reported as results.";

export interface PeriodicTable { jobs: PeriodicSummaryOut[] }

const value = (text: string, key: string) => new RegExp(`^${key} = (.*)$`, "m").exec(text)?.[1]?.replace(/^"|"$/g, "");
/** core/crystal.py, kmesh_for: the density divided by each cell length, rounded up, at most 12. */
const mesh = (lengths: number[], density: number) => lengths.map((x) => Math.min(12, Math.max(1, Math.ceil(density / x - 1e-9)))) as [number, number, number];

const SMALL: PeriodicSummaryOut["size"] = { pw_mesh: [41, 41, 41], set_by: "Si", gpu_pw_mesh: null, memory_gb: 5.9, single_point_hours: 0.11, warning: null };
/** The size of magnesium oxide, which the stand-in gives any crystal named after it. */
const LARGE: PeriodicSummaryOut["size"] = { pw_mesh: [99, 99, 99], set_by: "Mg", gpu_pw_mesh: [169, 169, 169], memory_gb: 6.2, single_point_hours: 7.77,
  warning: "If the target has no usable GPU, this job runs on the CPU. Mg needs a dense plane-wave mesh, 99 × 99 × 99 points in this cell. On the CPU the job needs about 6 GB of memory by the workbench's estimate, and a single point takes roughly 8 hours on 8 threads. The jobs measured so far took from half to 1.6 times their estimates. A relaxation takes about that long for each step." };

/** What a CPU job with a large plane-wave mesh records (runner/periodic/scf.py, WHOLE_MESH_CORRECTION). */
const LARGE_FITTING = { density_fitting: "multigrid", density_fitting_correction: "The functions of every atom use the whole mesh (R_RATIO_SUBLOOP = 0), because PySCF's smaller boxes around atoms cut off part of the density in cells whose lattice vectors are not at right angles." };

/** The jobs of a [periodic] job input, or null when it has no such table. */
export function readPeriodicTable(text: string, files: Record<string, string>): PeriodicTable | null {
  if (!/^\[periodic\]/m.test(text)) return null;
  const [table = "", ...crystals] = text.split(/^\[\[crystal\]\]$/m);
  const [main = "", gap] = table.split(/^\[periodic\.band_gap\]$/m);
  if (crystals.length === 0) throw new ApiError(422, "the job input: a [periodic] table needs at least one [[crystal]] entry");
  const base = STAND_IN.summary as unknown as PeriodicSummaryOut;
  const lengths = [base.lattice.a_angstrom, base.lattice.b_angstrom, base.lattice.c_angstrom];
  const named = (list: { name: string; display: string }[], name: string) => list.find((x) => x.name === name)!.display;
  const jobs = crystals.flatMap((c): PeriodicSummaryOut[] => {
    const file = value(c, "file");
    if (file && !(file in files)) throw new ApiError(422, `the job input: the crystal ${file} was not sent with the job input`);
    const hybrid = gap === undefined ? null : `${named(OPTIONS.methods, value(gap, "method") ?? "hse06")}, ${
      mesh(lengths, Number(value(gap, "kpoint_density") ?? OPTIONS.defaults.bandGapDensity)).join(" × ")} k-mesh`;
    const one: PeriodicSummaryOut = { ...base, task: (value(main, "task") ?? "single-point") as PeriodicSummaryOut["task"], name: value(c, "name") ?? "silicon",
      slab: value(c, "slab") === "true", bands: value(main, "bands") === "true", band_gap_display: hybrid, role: null,
      size: /^MgO/.test(value(c, "name") ?? "") ? LARGE : SMALL,
      kmesh: mesh(lengths, Number(value(main, "kpoint_density") ?? OPTIONS.defaults.kpointDensity)),
      method_display: `${named(OPTIONS.methods, value(main, "method") ?? OPTIONS.defaults.method)}/${named(OPTIONS.basisSets, value(main, "basis") ?? OPTIONS.defaults.basis)}` };
    if (!value(c, "adsorbate_atoms")) return [one];
    return [{ ...one, name: `${one.name} with adsorbate`, role: "combined" }, { ...one, name: `${one.name} alone`, role: "slab" },
      { ...one, name: `${one.name} adsorbate`, role: "adsorbate" }];
  });
  return { jobs };
}

export function checkPeriodic(body: PeriodicCheckIn): PeriodicCheckOut {
  try {
    const table = readPeriodicTable(body.input_toml, body.script_files ?? {});
    if (table === null) return { problem: "the job input has no [periodic] table", jobs: [] };
    return { problem: null, jobs: table.jobs };
  } catch (error) {
    return { problem: (error as Error).message.replace("the job input: ", ""), jobs: [] };
  }
}

export const periodicNotes = [{ key: "job-type:periodic", note: PERIODIC_NOTE }, { key: "elements:other", note: SILICON_NOTE }];

export function standInPeriodicResult(jobId: string, job: PeriodicSummaryOut, at: string, target: string): PeriodicResultOut {
  const r = STAND_IN.result as unknown as PeriodicResultOut["result"];
  return { kind: "periodic", job_id: jobId, unvalidated_notes: periodicNotes.map((n) => n.note), labels: STAND_IN.labels, methods_paragraph: METHODS,
    citations: [], result: { ...r, result_id: `r-${jobId}`, job_id: jobId, bands: job.bands ? r.bands : null,
      band_gap_step: job.band_gap_display ? r.band_gap_step : null, relaxation_trajectory: job.task === "single-point" ? [] : r.relaxation_trajectory,
      relaxation_converged: job.task === "single-point" ? null : true,
      provenance: { ...r.provenance, ...(job.size.pw_mesh[0]! >= 63 ? LARGE_FITTING : {}), pw_mesh: job.size.pw_mesh,
        settings_band_gap: job.band_gap_display ? r.provenance.settings_band_gap : null, task: job.task, kmesh: job.kmesh, target, started_at: at, finished_at: at } } };
}

export function standInCrystal(format: string): string {
  return `# stand-in ${format} file: the demonstration target runs no calculation\n`;
}

/** The comparison of a periodic set, whose stand-in results are all the same crystal. */
export function periodicComparison(rows: { name: string; role: PeriodicSummaryOut["role"]; result: PeriodicResultOut | null }[]): ComparisonOut {
  const done = rows.filter((r) => r.result !== null);
  const roles = rows.some((r) => r.role !== null);
  const s = STAND_IN.result;
  const reason = roles ? (done.length < 3 ? "The adsorption energy needs the results of all three jobs." : null)
    : done.length < 2 ? "The comparison needs at least two completed results." : null;
  return { groups: [], gas_phase: null, qmmm: null, stand_in: true, methods_paragraph: null, citations: [], periodic: {
    reason, left_out: rows.filter((r) => r.result === null).map((r) => r.name),
    adsorption: roles && !reason ? { combined_hartree: -30.51, slab_hartree: -20, adsorbate_hartree: -10.5, kj_per_mol: -26.255, ev: -0.272 } : null,
    polymorphs: roles || reason ? null : { formula: "Si", rows: done.map((r, i) => ({ name: r.name, space_group: s.space_group_final.symbol, formula_units: 2,
      volume_per_formula_unit_angstrom3: s.lattice.volume_angstrom3 / 2, energy_hartree: s.energy_hartree, relative_kj_per_mol: i * 1.2 })) } } };
}
