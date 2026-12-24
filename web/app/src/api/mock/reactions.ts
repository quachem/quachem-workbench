// What the service's transition-state, scan and reaction-set routes answer, for the mock API:
// api/ts.py's documents built from a stored result, and the barrier table of a reaction set. The
// demo's tables were computed by the service's own code (scripts/make_mock_results.py), so the
// mock holds no barrier arithmetic.
import { HARTREE_TO_KJ_PER_MOL } from "../../chem/units";
import type { BarrierTable, ReactionAnnotationsIn, ReactionAnnotationsOut, ReactionRole, Result, ScanOut, TsOut } from "../types";
import tables from "./reactions.json";

export interface MockMember { job_id: string; role: ReactionRole; count: number }
/** A member with what its job holds: the stored result's key once the job has finished. */
export interface ReadMember extends MockMember { name: string; state: string; result: string | null; stored: Result | null }

const STANDALONE = "This transition state is not part of a reaction set, so its IRC ends were not compared with a reactant and a product.";
const DEMO_RESULTS = ["job-hcn", "job-hcn-ts", "job-hnc"];

export function tsOut(result: Result, sets: { set_id: string; name: string }[]): TsOut {
  const saddle = result.energy_hartree ?? null;
  const relative = (e: number | null | undefined) => (e === null || e === undefined || saddle === null ? null : (e - saddle) * HARTREE_TO_KJ_PER_MOL);
  const imaginary = (result.vibrations?.frequencies_cm1 ?? []).filter((f) => f < 0);
  const irc = result.irc;
  const search = result.ts_search;
  const point = result.vibrations?.stationary_point ?? null;
  return { stationary_point: point, imaginary_cm1: imaginary.length ? Math.min(...imaginary) : null,
    message: point !== "higher-order saddle" ? null : `This structure has ${imaginary.length} imaginary frequencies (${
      imaginary.map((f) => `${Math.abs(f).toFixed(1)}i`).join(", ")} cm⁻¹), so it is a higher-order saddle point and not a transition state. `
      + "Displace it along the second imaginary mode and search again.",
    guess_imaginary_count: search?.guess_imaginary_count ?? null, trajectory: structuredClone(search?.trajectory ?? []) as TsOut["trajectory"],
    converged: search?.converged ?? null,
    irc: irc ? {
      points: irc.points.map((p, index) => ({ direction: p.direction, index, relative_kj_mol: relative(p.energy_hartree)!,
        signed_path_bohr_amu: p.direction === "forward" || p.path_bohr_amu === 0 ? p.path_bohr_amu : -p.path_bohr_amu })),
      ends: irc.ends.map((e) => ({ direction: e.direction, fragments: [...e.fragments], bonds: structuredClone(e.bonds) as [number, number][],
        relative_kj_mol: relative(e.optimised_energy_hartree), optimisation_converged: e.optimisation_converged ?? null, problem: e.problem ?? null })),
      evaluations: irc.evaluations, problem: irc.problem ?? null } : null,
    standalone_note: sets.length ? null : STANDALONE, reaction_sets: sets };
}

export function scanOut(scan: NonNullable<Result["scan"]>): ScanOut {
  const converged = scan.points.filter((p) => p.converged && p.energy_hartree !== null).map((p) => p.energy_hartree!);
  const lowest = converged.length ? Math.min(...converged) : null;
  return { coordinates: structuredClone(scan.coordinates) as ScanOut["coordinates"],
    points: scan.points.map((p) => ({ grid_index: [...p.grid_index], targets: [...p.targets], achieved: p.achieved ? [...p.achieved] : null,
      relative_kj_mol: p.energy_hartree === null || lowest === null ? null : (p.energy_hartree - lowest) * HARTREE_TO_KJ_PER_MOL, converged: p.converged })),
    guess_point: scan.guess_point ?? null, guess_warning: scan.guess_warning ?? null, saddle_points: [...(scan.saddle_points ?? [])] };
}

const DEMO_ONLY = "The demonstration has stand-in results only for HCN, its transition state and HNC, so it shows no barrier for this set.";

/** The barrier table of a set: the stored one for the demo's HCN, transition state and HNC, and otherwise what is missing. */
export function mockBarrierTable(setId: string, members: readonly ReadMember[], saved: ReactionAnnotationsOut,
  choices: Partial<ReactionAnnotationsIn>): BarrierTable {
  const chosen = { thermo: choices.thermo ?? saved.thermo, standard_state: choices.standard_state ?? saved.standard_state, wigner: choices.wigner ?? saved.wigner };
  const rows: BarrierTable["members"] = members.map((m) => ({ job_id: m.job_id, name: m.name, role: m.role, count: m.count, state: m.state,
    stationary_point: m.stored?.vibrations?.stationary_point ?? null, energy_hartree: m.stored?.energy_hartree ?? null }));
  const empty: BarrierTable = { set_id: setId, choices: chosen, members: rows, rows: [], rates: [], imaginary_cm1: null, diagram: [],
    diagram_quantity: null, connection: { verdict: "not checked", text: "", forward: null, backward: null }, refusal: null, warnings: [], notes: [],
    temperature_k: null, pressure_pa: null, methods_sentences: "" };
  const failed = members.find((m) => m.state === "failed" || m.stored?.status === "failed");
  if (failed) return { ...empty, refusal: `${failed.name} failed, so no barrier can be computed from this set.` };
  const waiting = members.filter((m) => m.stored === null);
  if (waiting.length) return { ...empty, warnings: waiting.map((m) => `${m.name} has not finished; the barrier will appear when it has.`) };
  const same = members.length === 3 && DEMO_RESULTS.every((r) => members.some((m) => m.result === r && m.count === 1
    && m.role === { "job-hcn": "reactant", "job-hcn-ts": "ts", "job-hnc": "product" }[r]));
  if (!same) return { ...empty, refusal: DEMO_ONLY };
  const key = `${chosen.thermo}/${chosen.standard_state}/${String(chosen.wigner)}`;
  return { ...structuredClone((tables as unknown as Record<string, BarrierTable>)[key]!), set_id: setId, members: rows };
}

/** The role and count of each molecule of a reaction set's job input, in order. */
export function readRoles(text: string): { role: ReactionRole | null; count: number }[] {
  return text.split("[[molecule]]").slice(1).map((entry) => ({
    role: (/^role = "([a-z-]+)"$/m.exec(entry)?.[1] ?? null) as ReactionRole | null,
    count: Number(/^count = (\d+)$/m.exec(entry)?.[1] ?? 1) }));
}
