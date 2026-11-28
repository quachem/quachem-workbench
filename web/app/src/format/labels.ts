// The words the interface uses for job states, holds, routes and chemistry markings. Where the
// command line prints a marking, the interface prints the same words (spec section 4, "Same
// chemistry checks").
import type { HoldCode, JobOut, JobState } from "../api/types";

export const STATE_LABEL: Record<JobState, string> = {
  queued: "Queued",
  submitted: "Submitted",
  running: "Running",
  finished: "Finished",
  failed: "Failed",
  cancelled: "Cancelled",
};

export const STATE_HELP: Record<JobState, string> = {
  queued: "Waiting in the workbench's queue for its target.",
  submitted: "Handed to the target, which will start it.",
  running: "The engine is running the calculation.",
  finished: "The calculation ended and wrote its result; the outcome says whether it succeeded.",
  failed: "The job produced no usable result.",
  cancelled: "The job was cancelled.",
};

export const HOLD_LABEL: Record<HoldCode, string> = {
  awaiting_approval: "Waiting for approval",
  rejected: "Rejected",
  dependency: "Waiting for another job",
  start_time: "Scheduled",
  run_window: "Outside the run window",
  target_unavailable: "Target unavailable",
  disk_low: "Disk nearly full",
  target_full: "Waiting for a free slot",
  gpu_busy: "Waiting for a GPU",
  gpu_unavailable: "No usable GPU right now",
  interactive_login: "Waiting for your login",
};

/** The plain name of each setting, as the service gives it (GET /api/v1/methods, `defaults`). */
export type SettingLabels = Readonly<Record<string, string>>;

/** A setting's plain name; a setting the service has no name for is shown with spaces for underscores. */
export function plainSetting(key: string, labels: SettingLabels = {}): string {
  return labels[key] ?? key.replaceAll("_", " ");
}

/** The command line's own sentence (cli/main.py) for the settings left at their provisional defaults. */
export function provisionalSentence(names: readonly string[]): string {
  return `Provisional defaults, pending a chemist's review: ${names.join(", ")}.`;
}

export function provisionalLine(keys: readonly string[], labels: SettingLabels = {}): string {
  return provisionalSentence(keys.map((k) => plainSetting(k, labels)));
}

export const GAS_PHASE = "All results are gas-phase values.";

/** The command line's marking for a structure that is not a minimum (cli/main.py). */
export function notMinimumLabel(imaginaryCount: number | null): string {
  return "NOT A MINIMUM" + (imaginaryCount ? ": imaginary frequencies present" : "");
}

export const NOT_MINIMUM_HELP =
  "This structure is not a minimum on the potential-energy surface: it has imaginary " +
  "frequencies or a residual gradient above the optimiser's thresholds. Its frequencies may " +
  "be unreliable, it has no thermochemistry, and it should not be reported as an optimised " +
  "structure. Re-optimise it, for example from a slightly displaced geometry, and repeat the " +
  "frequency calculation.";

export function submittedBy(job: Pick<JobOut, "route" | "actor">): string {
  const where = job.route === "cli" ? "the command line" : "the interface";
  return job.actor ? `Submitted from ${where} by ${job.actor}` : `Submitted from ${where}`;
}

export const TASK_LABEL: Record<JobOut["task"], string> = {
  "single-point": "Single point",
  opt: "Optimisation",
  freq: "Frequencies",
  "opt-freq": "Optimisation then frequencies",
};

/** True for a finished job whose result is not a minimum: it is never shown as plainly finished
 *  (spec section 4, "Error handling", and the section 7 invariant). */
export function finishedNotMinimum(job: Pick<JobOut, "state" | "outcome" | "is_minimum">): boolean {
  return job.state === "finished" && job.outcome === "completed" && job.is_minimum === false;
}

export const NOT_MINIMUM_STATE_HELP = "The calculation finished, but the structure is not a minimum, so it must " +
  "not be reported as an optimised structure. Open the job for what that means.";

/** The outcome-aware status a researcher reads first. */
export function jobStatusText(job: JobOut): string {
  if (finishedNotMinimum(job)) return notMinimumLabel(job.imaginary_count);
  if (job.state === "finished") return job.outcome === "failed" ? "Finished: calculation failed" : "Finished";
  if (job.state === "queued" && job.holds.length > 0) return HOLD_LABEL[job.holds[0]!.code];
  return STATE_LABEL[job.state];
}
