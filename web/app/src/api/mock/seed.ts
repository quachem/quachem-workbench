// The mock API's starting state: two projects, a finished IR job, a finished isomer set, a reaction set
// for HCN to HNC with its transition state, a relaxed scan, a
// structure that is not a minimum (in a set with the optimised water, so the set's table shows its
// NOT A MINIMUM note), a failed job, a running job, a job scheduled for tonight,
// a job that depends on it, and a command-line job waiting for approval. Finished jobs ran on
// the "stub" target, whose results come from the stub engine (results.json, written by
// scripts/make_mock_results.py) and are labelled as stand-in values; the jobs that show the
// scheduler's states use the "local" target.
import type { ProjectOut, Task } from "../types";

export const START = Date.parse("2026-11-24T09:00:00Z");
const at = (minutes: number) => new Date(START + minutes * 60_000).toISOString();

export const SEED_PROJECTS: ProjectOut[] = [
  { project_id: "prj-thesis", name: "Thesis chapter 3", path: "/home/researcher/qchem-workbench/thesis-chapter-3",
    created_at: at(-3000), route: "interface", actor: null, available: true, job_count: 0, set_count: 0 },
  { project_id: "prj-nmr-references", name: "NMR references",
    path: "/home/researcher/qchem-workbench/nmr-references", created_at: at(-800), route: "interface", actor: null,
    available: true, job_count: 0, set_count: 0 },
  { project_id: "prj-teaching", name: "Teaching examples",
    path: "/home/researcher/qchem-workbench/teaching-examples", created_at: at(-9000), route: "cli",
    actor: null, available: true, job_count: 0, set_count: 0 },
];

export interface SeedJob {
  job_id: string;
  project_id: string;
  set_id: string | null;
  name: string;
  task: Task;
  /** "stub" for stand-in results; "local" for the jobs that show the local target's states. */
  target: "stub" | "local";
  route: "cli" | "interface";
  actor: string | null;
  created: number; // minutes from START
  /** The demonstration result this job finishes with, a key of results.json. */
  result: string;
  state: "queued" | "running" | "finished";
  not_before?: number; // minutes from START
  depends_on?: string[];
  approval_reasons?: string[];
  atoms: number;
  /** True for a job with an NMR step. */
  nmr?: boolean;
  /** The job's UV-Vis step as the service describes it (uv_vis_display); absent for a job without one. */
  uv_vis_display?: string;
  /** The measured UV-Vis bands the researcher saved with this job, so the demo shows the saved-data path. */
  uv_vis_saved?: { bands: { wavelength_nm: number; epsilon: number | null; label: string }[]; fwhm_ev: number;
    shift_ev: number };
}

export const SEED_SETS = [
  { set_id: "set-c2h4o", project_id: "prj-thesis", name: "C2H4O isomers", created: -600,
    route: "interface" as const, actor: null },
  { set_id: "set-water", project_id: "prj-thesis", name: "Water, optimised and constrained", created: -720,
    route: "interface" as const, actor: null },
  { set_id: "set-hcn", project_id: "prj-thesis", name: "HCN isomerisation", created: -200,
    route: "interface" as const, actor: null, set_kind: "reaction" as const,
    members: [{ job_id: "job-hcn", role: "reactant" as const, count: 1 }, { job_id: "job-hcn-ts", role: "ts" as const, count: 1 },
      { job_id: "job-hnc", role: "product" as const, count: 1 }] },
  { set_id: "set-menthol-nmr", project_id: "prj-thesis", name: "menthol, conformers", created: -240,
    route: "interface" as const, actor: null },
];

export const SEED_JOBS: SeedJob[] = [
  { job_id: "job-water", project_id: "prj-thesis", target: "stub", set_id: "set-water", name: "water", task: "opt-freq",
    route: "interface", actor: null, created: -720, result: "job-water", state: "finished",
    atoms: 3 },
  { job_id: "job-acetaldehyde", project_id: "prj-thesis", target: "stub", set_id: "set-c2h4o",
    name: "acetaldehyde", task: "opt-freq", route: "interface", actor: null, created: -600,
    result: "job-acetaldehyde", state: "finished", atoms: 7 },
  { job_id: "job-vinyl-alcohol", project_id: "prj-thesis", target: "stub", set_id: "set-c2h4o",
    name: "vinyl alcohol", task: "opt-freq", route: "interface", actor: null, created: -600,
    result: "job-vinyl-alcohol", state: "finished", atoms: 7 },
  { job_id: "job-oxirane", project_id: "prj-thesis", target: "stub", set_id: "set-c2h4o", name: "oxirane",
    task: "opt-freq", route: "interface", actor: null, created: -600, result: "job-oxirane",
    state: "finished", atoms: 7 },
  { job_id: "job-not-minimum", project_id: "prj-thesis", target: "stub", set_id: "set-water",
    name: "water, constrained", task: "freq", route: "interface", actor: null, created: -500,
    result: "job-not-minimum", state: "finished", atoms: 3 },
  { job_id: "job-scf-failed", project_id: "prj-teaching", target: "stub", set_id: null, name: "difficult case",
    task: "single-point", route: "cli", actor: "claude-code", created: -400,
    result: "job-scf-failed", state: "finished", atoms: 3 },
  { job_id: "job-uvvis-step-failed", project_id: "prj-teaching", target: "stub", set_id: null,
    name: "water, UV-Vis", task: "opt-freq", route: "interface", actor: null, created: -350,
    result: "job-uvvis-step-failed", state: "finished", atoms: 3,
    uv_vis_display: "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP" },
  { job_id: "job-acetophenone-uvvis", project_id: "prj-teaching", target: "stub", set_id: null,
    name: "acetophenone, UV-Vis in ethanol", task: "opt-freq", route: "interface", actor: null,
    created: -300, result: "job-acetophenone-uvvis", state: "finished", atoms: 17,
    uv_vis_display: "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)",
    // The two bands below are invented for the demo. They are not literature data and have no
    // source, so their labels say so.
    uv_vis_saved: { bands: [{ wavelength_nm: 244, epsilon: 12000, label: "example maximum, illustrative value" },
      { wavelength_nm: 280, epsilon: 1100, label: "example shoulder, illustrative value" }], fwhm_ev: 0.3, shift_ev: 0 } },
  { job_id: "job-hcn", project_id: "prj-thesis", target: "stub", set_id: "set-hcn", name: "HCN isomerisation: HCN",
    task: "opt-freq", route: "interface", actor: null, created: -200, result: "job-hcn", state: "finished", atoms: 3 },
  { job_id: "job-hcn-ts", project_id: "prj-thesis", target: "stub", set_id: "set-hcn",
    name: "HCN isomerisation: transition state", task: "ts", route: "interface", actor: null, created: -200,
    result: "job-hcn-ts", state: "finished", atoms: 3 },
  { job_id: "job-hnc", project_id: "prj-thesis", target: "stub", set_id: "set-hcn", name: "HCN isomerisation: HNC",
    task: "opt-freq", route: "interface", actor: null, created: -200, result: "job-hnc", state: "finished", atoms: 3 },
  { job_id: "job-hcn-scan", project_id: "prj-thesis", target: "stub", set_id: null, name: "HCN, C–H scan",
    task: "scan", route: "interface", actor: null, created: -150, result: "job-hcn-scan", state: "finished", atoms: 3 },
  // An NMR job, its TMS reference in the NMR references project, and an NMR set of menthol's conformers from the
  // conformer search, the last of which failed (nmr.json holds what the service's NMR routes answer for them).
  { job_id: "job-butanone-nmr", nmr: true, project_id: "prj-thesis", target: "stub", set_id: null, name: "2-butanone, NMR",
    task: "opt-freq", route: "interface", actor: null, created: -260, result: "job-butanone-nmr", state: "finished",
    atoms: 13 },
  { job_id: "job-tms-nmr", nmr: true, project_id: "prj-nmr-references", target: "stub", set_id: null,
    name: "TMS reference, B3LYP/pcSseg-2 at r2SCAN-3c structures", task: "opt", route: "interface", actor: null,
    created: -259, result: "job-tms-nmr", state: "finished", atoms: 17 },
  { job_id: "job-menthol-1", nmr: true, project_id: "prj-thesis", target: "stub", set_id: "set-menthol-nmr", name: "menthol, conformer 1",
    task: "opt-freq", route: "interface", actor: null, created: -240, result: "job-menthol-1", state: "finished", atoms: 31 },
  { job_id: "job-menthol-2", nmr: true, project_id: "prj-thesis", target: "stub", set_id: "set-menthol-nmr", name: "menthol, conformer 2",
    task: "opt-freq", route: "interface", actor: null, created: -240, result: "job-menthol-2", state: "finished", atoms: 31 },
  { job_id: "job-menthol-3", nmr: true, project_id: "prj-thesis", target: "stub", set_id: "set-menthol-nmr", name: "menthol, conformer 3",
    task: "opt-freq", route: "interface", actor: null, created: -240, result: "job-menthol-3", state: "finished", atoms: 31 },
  { job_id: "job-running", project_id: "prj-thesis", target: "local", set_id: null,
    name: "water, tight convergence", task: "opt-freq", route: "interface", actor: null,
    created: -1, result: "job-water", state: "running", atoms: 3 },
  { job_id: "job-tonight", project_id: "prj-thesis", target: "local", set_id: null, name: "water, overnight",
    task: "opt-freq", route: "interface", actor: null, created: -60, result: "job-water",
    state: "queued", not_before: 660, atoms: 3 },
  { job_id: "job-after-tonight", project_id: "prj-thesis", target: "local", set_id: null,
    name: "water, after the overnight run", task: "freq", route: "interface", actor: null,
    created: -59, result: "job-water", state: "queued", depends_on: ["job-tonight"], atoms: 3 },
  { job_id: "job-awaiting", project_id: "prj-teaching", target: "local", set_id: null, name: "large ester",
    task: "opt", route: "cli", actor: "claude-code", created: -30, result: "job-water",
    state: "queued", approval_reasons: ["a molecule with 64 atoms is above the limit of 50 atoms"],
    atoms: 64 },
];
