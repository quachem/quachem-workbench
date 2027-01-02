// The New job form's summary of elastic constants: one list for all its jobs, which differ only in
// their strain, with the crystal's symmetry, which decides how many jobs there are.
import type { PeriodicCheckOut, PeriodicSummaryOut } from "../api/types";
import { meshText } from "../results/periodic";
import { strainText, VOIGT } from "../sets/voigt";
import { Marking } from "../ui/Badges";

const hoursText = (hours: number) => hours < 1 ? `${Math.max(1, Math.round(hours * 60))} minutes` : `${Number(hours.toPrecision(2))} hours`;

export function ElasticSummary({ plan, jobs }: { plan: NonNullable<PeriodicCheckOut["elastic_constants"]>; jobs: readonly PeriodicSummaryOut[] }) {
  const one = jobs[0]!;
  // The plane-wave mesh grows with the cell, so the largest one and its warning stand for every job.
  const largest = jobs.reduce((a, b) => (b.size.single_point_hours > a.size.single_point_hours ? b : a));
  const components = [...new Set(plan.strains.map((s) => VOIGT[s.component - 1]!))];
  const sizes = [...new Set(plan.strains.map((s) => strainText(s.strain)))];
  return (
    <ul data-testid="elastic-summary" className="my-2 flex list-none flex-col divide-y divide-dashed divide-border border-b border-border p-0 pb-1 [&>li]:py-1">
      <li className="font-medium">Elastic constants of {one.reduced_formula}</li>
      <li>Space group {plan.space_group.symbol} ({plan.space_group.number}), {plan.crystal_system}: {plan.independent_constants.length} independent constants</li>
      <li>Strains of {sizes.join(", ")} in {components.join(", ")}</li>
      <li>The atoms relax in each strained cell.</li>
      <li>{one.method_display}</li>
      <li data-testid="kmesh">k-mesh: {meshText(one.kmesh)} in every cell{one.kmesh_capped ? ", limited to 12 along a direction" : ""}</li>
      <li data-testid="pw-mesh">Plane-wave mesh: up to {meshText(largest.size.pw_mesh)}, set by {largest.size.set_by}{largest.size.gpu_pw_mesh ? `, or ${meshText(largest.size.gpu_pw_mesh)} on a GPU` : ""}</li>
      <li>One single point for each job takes roughly {hoursText(jobs.reduce((sum, j) => sum + j.size.single_point_hours, 0))} in all on 8 CPU threads. Relaxing the atoms takes several for each job.</li>
      {largest.size.warning && <li><Marking as="p" tone="warning" role="note" className="my-1">For each job: {largest.size.warning}</Marking></li>}
    </ul>
  );
}
