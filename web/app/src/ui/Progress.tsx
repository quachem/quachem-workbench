// A running job's latest progress (JobOut.progress, docs/decisions.md, "Live progress of running
// jobs"): a short line in the job lists and the stage, step, energy and gradients on the job page.
// The progress stays on screen as last known while the window cannot reach the service.
import { Facts, Fieldset } from "@/components/app/layout";
import type { JobOut, ProgressOut } from "../api/types";
import { formatLocal } from "../format/time";
import { useLink } from "../live/LiveProvider";

const ENDED: readonly JobOut["state"][] = ["finished", "failed", "cancelled"];

const STAGE_LABEL: Record<ProgressOut["stage"], string> = {
  scf: "SCF on the starting structure", optimisation: "Geometry optimisation",
  final_scf: "SCF on the optimised structure", hessian: "Frequencies (Hessian)", ir_intensities: "IR intensities",
};

/** Two significant figures: 3.4e-4. */
const sci = (x: number) => Math.abs(x).toExponential(1);
const change = (x: number) => (x < 0 ? "down " : x > 0 ? "up " : "unchanged") + (x === 0 ? "" : sci(x));

const shown = (job: JobOut): ProgressOut | null => (ENDED.includes(job.state) ? null : job.progress ?? null);

/** The progress in a few words for a job list: "step 12: -154.0731 hartree, down 2.1e-5". */
export function compactProgress(p: ProgressOut): string {
  if (p.step === null || p.energy_hartree === null) return p.step === null ? p.summary : `step ${p.step}`;
  const text = `step ${p.step}: ${p.energy_hartree.toFixed(4)} hartree`;
  return p.energy_change_hartree === null ? text : `${text}, ${change(p.energy_change_hartree)}`;
}

export function ProgressLine({ job }: { job: JobOut }) {
  const p = shown(job);
  if (p === null) return null;
  return <span data-testid="progress-line" title={p.summary} className="mt-0.5 block text-xs text-muted-foreground">{compactProgress(p)}</span>;
}

function Gradient({ label, value, threshold }: { label: string; value: number; threshold: number | undefined }) {
  return (
    <><dt>{label}</dt><dd>{sci(value)} hartree/bohr{threshold !== undefined &&
      `, ${value < threshold ? "below" : "above"} the threshold of ${sci(threshold)}`}</dd></>
  );
}

export function ProgressPanel({ job }: { job: JobOut }) {
  const { link } = useLink();
  const p = shown(job);
  if (p === null) return null;
  const t = p.thresholds;
  const lastKnown = link !== "open" || job.confirmation !== "current";
  return (
    <Fieldset legend={lastKnown ? "Progress, last known" : "Progress"}>
      <Facts>
        <dt>Stage</dt><dd>{STAGE_LABEL[p.stage]}</dd>
        {p.step !== null && <><dt>Step</dt><dd>{p.step}</dd></>}
        {p.energy_hartree !== null && <><dt>Energy</dt><dd className="mono">{p.energy_hartree.toFixed(6)} hartree</dd></>}
        {p.energy_change_hartree !== null && <><dt>Energy change</dt>
          <dd>{change(p.energy_change_hartree)} hartree{t && ` (converged below ${sci(t.energy_hartree)})`}</dd></>}
        {p.max_gradient_hartree_per_bohr !== null &&
          <Gradient label="Max gradient" value={p.max_gradient_hartree_per_bohr} threshold={t?.max_gradient_hartree_per_bohr} />}
        {p.rms_gradient_hartree_per_bohr !== null &&
          <Gradient label="RMS gradient" value={p.rms_gradient_hartree_per_bohr} threshold={t?.rms_gradient_hartree_per_bohr} />}
        <dt>Reported</dt><dd>{formatLocal(p.at)}</dd>
      </Facts>
    </Fieldset>
  );
}
