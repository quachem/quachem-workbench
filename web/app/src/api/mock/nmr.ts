// The mock's NMR routes, answered from nmr.json, which web/app/scripts/make_mock_results.py writes with the service's
// own code (core/nmr_shifts.py and core/nmr_sets.py). The mock applies the saved merges and splits and pairs the
// saved measured shifts with the interface's copies of the service's rules (chem/nmr.ts), as the service does.
import { matchShifts, regroup } from "../../chem/nmr";
import type { NmrAnnotationsOut, NmrSetAverage, NmrShiftsMatchOut } from "../types";
import nmrJson from "./nmr.json";

interface NmrViews {
  jobs: Record<string, Record<string, NmrShiftsMatchOut>>;
  sets: Record<string, NmrSetAverage & { members: { job_id: string; candidate: string; conformer: number }[] }>;
  pairing_note: string;
}
export const NMR_VIEWS = nmrJson as unknown as NmrViews;

export const EMPTY_NMR_RECORD: NmrAnnotationsOut = { measured: { H: [], C: [] }, merges: [], splits: [], reference: "auto",
  nucleus_view: "H", updated_at: null };

/** The job's shifts for a conversion, with the record's merges, splits and measured shifts applied. */
export function mockJobNmr(result: string, record: NmrAnnotationsOut, reference: string): NmrShiftsMatchOut | null {
  const views = NMR_VIEWS.jobs[result];
  if (!views) return null;
  const view = structuredClone(views[reference.startsWith("published:") ? "auto" : reference] ?? views.auto!);
  view.groups = regroup(view.atoms, view.groups, record.merges, record.splits) as typeof view.groups;
  for (const nucleus of ["H", "C"] as const) {
    const measured = record.measured[nucleus] ?? [];
    const groups = view.groups.filter((g) => g.element === nucleus && g.shift_ppm !== null)
      .map((g) => ({ key: g.key, atoms: g.atoms, shiftPpm: g.shift_ppm! }));
    if (measured.length === 0 || groups.length === 0) { view.match[nucleus] = null; continue; }
    const m = matchShifts(measured.map((v) => ({ valuePpm: v.value_ppm, atoms: v.atoms ?? [], label: v.label ?? "" })), groups);
    view.match[nucleus] = { pairs: m.pairs.map((p) => ({ value_ppm: p.measured.valuePpm, atoms: p.measured.atoms,
      label: p.measured.label, group: p.groupKey, computed_ppm: p.computedPpm, difference_ppm: p.differencePpm, how: p.how })),
    unpaired_groups: m.unpairedGroups, mae_ppm: m.maePpm, max_abs_ppm: m.maxAbsPpm, note: NMR_VIEWS.pairing_note };
  }
  return view;
}
