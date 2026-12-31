// A running job's latest progress (JobOut.progress, docs/decisions.md, "Live progress of running
// jobs"): a short line in the job lists and the stage, step, energy and gradients on the job page.
// The engine reports no fraction of a stage (PySCF gives none for a Hessian), so the progress is
// the stage out of the task's stages, the optimisation step, the elapsed times and the energy at
// each step, and never a percentage. It stays on screen as last known while the window cannot
// reach the service.
import { useState } from "react";
import { Facts, Fieldset } from "@/components/app/layout";
import type { JobOut, ProgressOut } from "../api/types";
import { formatDuration, formatLocal } from "../format/time";
import { useLink } from "../live/LiveProvider";
import { OptimisationChart } from "../results/OptimisationChart";
import { gradientAgainst, MAX_FORCE, RMS_FORCE } from "../results/optimisation";
import { Sparkline } from "./Sparkline";
import { useNow } from "./useNow";

const ENDED: readonly JobOut["state"][] = ["finished", "failed", "cancelled"];

const STAGE_LABEL: Record<ProgressOut["stage"], string> = {
  scf: "SCF on the starting structure", optimisation: "Geometry optimisation",
  final_scf: "SCF on the optimised structure", hessian: "Frequencies (Hessian)", ir_intensities: "IR intensities",
  excited_states: "UV-Vis excited states", nmr: "NMR shieldings", script: "Running your script",
  ts_hessian: "Hessian at the starting structure", ts_search: "Searching for the saddle point",
  irc: "Following the reaction path", irc_ends: "Optimising the ends of the reaction path", scan: "Scanning",
  relaxation: "Relaxing the crystal", bands: "Band structure", band_gap_step: "Hybrid band-gap step",
};

/** Two significant figures: 3.4e-4. */
const sci = (x: number) => Math.abs(x).toExponential(1);
const change = (x: number) => (x < 0 ? "down " : x > 0 ? "up " : "unchanged") + (x === 0 ? "" : sci(x));

const shown = (job: JobOut): ProgressOut | null => (ENDED.includes(job.state) ? null : job.progress ?? null);

const isoAt = (ms: number) => new Date(ms).toISOString();
const ENERGY_LINE = "Energy at each optimisation step";

/** "Stage 1 of 4, " for a stage the task plans; nothing for one it does not. */
const stageOf = (p: ProgressOut) => (p.stage_index === null ? "" : `Stage ${p.stage_index} of ${p.stage_count}, `);

/** What the job is doing, in a few words: "optimisation step 12, energy down 2.1e-5 hartree". */
function doing(p: ProgressOut): string {
  if (p.stage !== "optimisation" || p.step === null) return p.summary;
  const x = p.energy_change_hartree;
  return `optimisation step ${p.step}` + (x === null ? "" : x === 0 ? ", energy unchanged" : `, energy ${change(x)} hartree`);
}

/**
 * The progress in one line for a job list, with how long the job has run: "Stage 3 of 4,
 * frequencies (Hessian), 4 min 10 s" or "Stage 1 of 4, optimisation step 12, energy down 2.1e-5
 * hartree, 1 min 3 s".
 */
export function compactProgress(p: ProgressOut, now: number): string {
  return `${stageOf(p)}${doing(p)}, ${formatDuration(p.job_started_at, isoAt(now))}`;
}

/** The optimisation's energies, while the optimisation runs and there is a line to draw. */
const energyLine = (p: ProgressOut) => (p.stage === "optimisation" && p.energies_hartree.length > 1 ? p.energies_hartree : null);

/**
 * The time on the service's clock: the reading's measured_at plus the time since it arrived in this
 * window. Every elapsed time is a difference of service times, so a difference between the
 * service's clock and this computer's never enters it. It refreshes every second.
 */
function useServiceNow(p: ProgressOut): number {
  const [arrived, setArrived] = useState(() => ({ reading: p.measured_at, at: Date.now() }));
  if (arrived.reading !== p.measured_at) setArrived({ reading: p.measured_at, at: Date.now() });
  const now = useNow(1000);
  return Date.parse(p.measured_at) + Math.max(0, now - arrived.at);
}

export function ProgressLine({ job }: { job: JobOut }) {
  const p = shown(job);
  return p === null ? null : <LiveLine p={p} />;
}

/** The line itself, rendered only while there is progress, so a list of ended jobs keeps no timers. */
function LiveLine({ p }: { p: ProgressOut }) {
  const now = useServiceNow(p);
  const energies = energyLine(p);
  return (
    <span className="mt-0.5 flex max-w-72 items-center gap-2 whitespace-normal">
      <span data-testid="progress-line" title={p.summary} className="min-w-0 text-xs text-muted-foreground">{compactProgress(p, now)}</span>
      {energies && <span className="shrink-0"><Sparkline values={energies} label={ENERGY_LINE} width={64} height={20} /></span>}
    </span>
  );
}

function Gradient({ label, value, threshold }: { label: string; value: number; threshold: number | undefined }) {
  return <><dt>{label}</dt><dd>{gradientAgainst(value, threshold)}</dd></>;
}

export function ProgressPanel({ job }: { job: JobOut }) {
  const p = shown(job);
  return p === null ? null : <LivePanel job={job} p={p} />;
}

function LivePanel({ job, p }: { job: JobOut; p: ProgressOut }) {
  const { link } = useLink();
  const now = useServiceNow(p);
  const t = p.thresholds;
  const energies = energyLine(p);
  const lastKnown = link !== "open" || job.confirmation !== "current";
  return (
    <Fieldset legend={lastKnown ? "Progress, last known" : "Progress"}>
      <Facts>
        <dt>Stage</dt><dd>{STAGE_LABEL[p.stage]}{p.stage_index !== null && ` (stage ${p.stage_index} of ${p.stage_count})`}</dd>
        <dt>Running for</dt><dd>{formatDuration(p.job_started_at, isoAt(now))}</dd>
        <dt>In this stage for</dt><dd>{formatDuration(p.stage_started_at, isoAt(now))}</dd>
        {p.message && <><dt>Latest message from the script</dt><dd>{p.message}</dd></>}
        {p.step !== null && <><dt>Step</dt><dd>{p.step}</dd></>}
        {p.energy_hartree !== null && <><dt>Energy</dt><dd className="mono">{p.energy_hartree.toFixed(6)} hartree</dd></>}
        {p.energy_change_hartree !== null && <><dt>Energy change</dt>
          <dd>{change(p.energy_change_hartree)} hartree{t && ` (converged below ${sci(t.energy_hartree)})`}</dd></>}
        {p.max_gradient_hartree_per_bohr !== null &&
          <Gradient label={MAX_FORCE} value={p.max_gradient_hartree_per_bohr} threshold={t?.max_gradient_hartree_per_bohr} />}
        {p.rms_gradient_hartree_per_bohr !== null &&
          <Gradient label={RMS_FORCE} value={p.rms_gradient_hartree_per_bohr} threshold={t?.rms_gradient_hartree_per_bohr} />}
        <dt>Reported</dt><dd>{formatLocal(p.at)}</dd>
      </Facts>
      {energies && <OptimisationChart energiesHartree={energies}
        firstStep={p.step === null ? 1 : Math.max(1, p.step - energies.length + 1)} />}
    </Fieldset>
  );
}
