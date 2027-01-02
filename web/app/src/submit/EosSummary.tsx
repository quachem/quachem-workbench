// The New job form's summary of an equation of state: one list for all its jobs, which differ only in
// their volume. The size is the largest cell's, because the plane-wave mesh grows with the cell.
import type { PeriodicCheckOut, PeriodicSummaryOut } from "../api/types";
import { meshText } from "../results/periodic";
import { Marking } from "../ui/Badges";

const percent = (fraction: number) => `${Number((fraction * 100).toFixed(2))}%`;

export function EosSummary({ plan, jobs }: { plan: NonNullable<PeriodicCheckOut["equation_of_state"]>; jobs: readonly PeriodicSummaryOut[] }) {
  const first = jobs[0]!;
  const last = jobs[jobs.length - 1]!;
  const atoms = plan.settings.relax_atoms!;
  const volumes = plan.volume_fractions;
  return (
    <ul data-testid="eos-summary" className="my-2 flex list-none flex-col divide-y divide-dashed divide-border border-b border-border p-0 pb-1 [&>li]:py-1">
      <li className="font-medium">Equation of state of {last.reduced_formula}</li>
      <li>{volumes.length} volumes, from {percent(volumes[0]!)} to {percent(volumes[volumes.length - 1]!)} of the crystal's own ({first.lattice.volume_angstrom3.toFixed(2)} to {last.lattice.volume_angstrom3.toFixed(2)} Å³)</li>
      <li>{atoms.origin === "default" ? `${atoms.source}.` : atoms.value ? "The atoms relax at each volume in a fixed cell." : "The atoms keep their places in the cell at every volume."}</li>
      <li>{last.method_display}</li>
      <li data-testid="kmesh">k-mesh: {meshText(last.kmesh)} at every volume{last.kmesh_capped ? ", limited to 12 along a direction" : ""}</li>
      <li data-testid="pw-mesh">Plane-wave mesh: up to {meshText(last.size.pw_mesh)}, set by {last.size.set_by}{last.size.gpu_pw_mesh ? `, or ${meshText(last.size.gpu_pw_mesh)} on a GPU` : ""}</li>
      {last.size.warning && <li><Marking as="p" tone="warning" role="note" className="my-1">For each job: {last.size.warning}</Marking></li>}
    </ul>
  );
}
