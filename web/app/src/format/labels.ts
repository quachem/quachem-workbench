// The words the interface uses for job states, holds, routes and chemistry markings. Where the
// command line prints a marking, the interface prints the same words (spec section 4, "Same
// chemistry checks").
import type { HoldCode, JobOut, JobState, MethodsOut, SetSummaryOut } from "../api/types";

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

/** One hold of a job in words. The dependency hold names the jobs the job waits for, because the
 *  service's message names them by ID; every other hold reads as the service wrote it. */
export function holdText(job: JobOut, hold: JobOut["holds"][number]): string {
  if (hold.code !== "dependency") return hold.message;
  // The service's message names the unfinished jobs by ID; the others it waits for no longer.
  const pending = job.depends_on.flatMap((id, i) => hold.message.includes(id) ? [job.depends_on_names[i] ?? id] : []);
  const names = pending.length > 0 ? pending : job.depends_on_names;
  const shown = names.length > 3 ? [...names.slice(0, 3), `${names.length - 3} more`] : names;
  const list = shown.length > 1 ? `${shown.slice(0, -1).join(", ")} and ${shown[shown.length - 1]}` : shown[0] ?? "other jobs";
  return `Waiting for ${list} to finish`;
}

/** One hold as a sentence for the job page, where the state badge already gives the hold's label. */
export function holdSentence(job: JobOut, hold: JobOut["holds"][number]): string {
  const text = holdText(job, hold).trim();
  const capital = text.charAt(0).toUpperCase() + text.slice(1);
  return /[.!?]$/.test(capital) ? capital : `${capital}.`;
}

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
  script_jobs_off: "Script jobs switched off",
};

/** The plain name of each setting, as the service gives it (GET /api/v1/methods, `defaults`). */
export type SettingLabels = Readonly<Record<string, string>>;

const ACRONYMS: Readonly<Record<string, string>> = { scf: "SCF", pcm: "PCM", ecp: "ECP", fwhm: "FWHM", uv: "UV", tda: "TDA", tddft: "TDDFT" };
/** Unit suffixes that a key carries for the input file but a reader does not need in the name. */
const UNIT_SUFFIXES = new Set(["k", "pa", "nm", "ev", "bohr", "au"]);

/** A key the workbench has no name for, in words: "pcm_surface_points" reads "PCM surface points". */
function wordsOfKey(key: string): string {
  const words = key.split("_").filter(Boolean);
  if (words.length > 1 && UNIT_SUFFIXES.has(words.at(-1)!)) words.pop();
  return words.map((w) => ACRONYMS[w] ?? w).join(" ");
}

/** A setting's readable name, from its key in the job input or a job's list of provisional defaults.
 *  The service names every setting it lists (see `settingLabels`); a key it did not name is put into
 *  words, with "UV-Vis" in front for a UV-Vis setting ("uv_vis.approximation"). */
export function plainSetting(key: string, labels: SettingLabels = {}): string {
  const named = labels[key];
  if (named) return named;
  return key.startsWith("uv_vis.") ? `UV-Vis ${wordsOfKey(key.slice("uv_vis.".length))}` : wordsOfKey(key);
}

/** The service's names for every setting (GET /api/v1/methods): the ground-state and crystal settings by key, and
 *  the UV-Vis step's by "uv_vis.<key>", as a job lists them among its provisional defaults. `uv_vis_labels`
 *  also names the settings a UV-Vis step records that are not defaults of their own, such as its SCF settings. */
export function settingLabels(list: Pick<MethodsOut, "defaults" | "uv_vis_defaults"> & Partial<Pick<MethodsOut, "uv_vis_labels" | "setting_labels">>): SettingLabels {
  return Object.fromEntries([
    ...Object.entries(list.setting_labels ?? {}),
    ...list.defaults.map((d) => [d.key, d.label] as const),
    ...Object.entries(list.uv_vis_defaults).map(([k, d]) => [`uv_vis.${k}`, d.label] as const),
    ...Object.entries(list.uv_vis_labels ?? {}).map(([k, label]) => [`uv_vis.${k}`, label] as const),
  ]);
}

/** The command line's own sentence (cli/main.py) for the settings left at their provisional defaults. */
export function provisionalSentence(names: readonly string[]): string {
  return `Provisional defaults, pending a chemist's review: ${names.join(", ")}.`;
}

export function provisionalLine(keys: readonly string[], labels: SettingLabels = {}): string {
  return provisionalSentence(keys.map((k) => plainSetting(k, labels)));
}

export const GAS_PHASE = "All results are gas-phase values.";

const GRADIENT_ABOVE = "the residual gradient is above the optimiser's thresholds";

/** Whether a structure that is not a minimum has what its job looked for: a transition-state search ends at a structure
 *  with exactly one imaginary frequency (core/minimum.py, is_expected_saddle). */
export function isExpectedSaddle(task: string | null | undefined, imaginaryCount: number | null | undefined): boolean {
  return task === "ts" && imaginaryCount === 1;
}

/** The marking of a structure that is not a minimum (core/minimum.py, not_minimum_label). Job lists know only how many
 *  imaginary frequencies a result has; `cause` is notMinimumCause's sentence where the result is at hand. One imaginary
 *  frequency is the expected result of a transition-state search; any other count is marked NOT A TRANSITION STATE. */
export function notMinimumLabel(imaginaryCount: number | null, task?: string | null, cause?: string): string {
  const what = cause || (imaginaryCount ? `${imaginaryCount} imaginary frequenc${imaginaryCount === 1 ? "y" : "ies"}` : "");
  if (isExpectedSaddle(task, imaginaryCount) && !what.includes(GRADIENT_ABOVE)) return `${what}, as a transition state has`;
  const head = task === "ts" ? "NOT A TRANSITION STATE" : "NOT A MINIMUM";
  return what ? `${head}: ${what}` : head;
}

function joined(parts: readonly string[]): string {
  return parts.length === 1 ? parts[0]! : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
}

/**
 * What makes a structure not a minimum, as the command line names it (core/minimum.py,
 * not_minimum_cause): "1 imaginary frequency (845i cm⁻¹)", the residual gradient, or both.
 */
export function notMinimumCause({ imaginary, gradientAbove }: { imaginary: readonly number[]; gradientAbove: boolean }): string {
  const parts: string[] = [];
  if (imaginary.length > 0) {
    const n = imaginary.length;
    parts.push(`${n} imaginary frequenc${n === 1 ? "y" : "ies"} (${joined(imaginary.map((f) => `${Math.round(Math.abs(f))}i`))} cm⁻¹)`);
  }
  if (gradientAbove) parts.push(GRADIENT_ABOVE);
  return parts.join(" and ");
}

export const NOT_MINIMUM_HELP =
  "Its frequencies may be unreliable, the workbench computed no thermochemistry for it, and it " +
  "should not be reported as an optimised structure. Re-optimise it, for example from a slightly " +
  "displaced geometry, and repeat the frequency calculation.";

export function submittedBy(job: Pick<JobOut, "route" | "actor">): string {
  const where = job.route === "cli" ? "the command line" : "the interface";
  return job.actor ? `Submitted from ${where} by ${job.actor}` : `Submitted from ${where}`;
}

/** The tasks of a periodic job as the interface names them. */
export const PERIODIC_TASK_LABEL: Record<NonNullable<JobOut["periodic"]>["task"], string> = {
  "single-point": "Single point", "relax-atoms": "Relax the atoms", "relax-cell": "Relax the cell",
};

export const TASK_LABEL: Record<NonNullable<JobOut["task"]>, string> = {
  "single-point": "Single point",
  opt: "Optimisation",
  freq: "Frequencies",
  "opt-freq": "Optimisation then frequencies",
  ts: "Transition state",
  scan: "Relaxed scan",
};

/** What a job calculates, as one line: the ground-state task and method, then the UV-Vis step when the
 *  job has one, such as "Optimisation then frequencies, r2SCAN-3c; then UV-Vis, 10 singlet states,
 *  CAM-B3LYP/def2-TZVP". */
export function jobCalculation(job: Pick<JobOut, "task" | "method_display" | "uv_vis_display">
  & Partial<Pick<JobOut, "script" | "kind" | "periodic">>): string {
  if (job.periodic) {
    const p = job.periodic;
    return `${PERIODIC_TASK_LABEL[p.task]} of a ${p.slab ? "slab" : "crystal"}, ${p.method_display}${p.band_gap_display ? `; then ${p.band_gap_display}` : ""}`;
  }
  if (job.kind === "prepare-protein") return "Protein preparation";
  // A script job has no task or method; it is named by its script.
  if (job.task === null || job.method_display === null) return job.script ? `Script: ${job.script.name}` : "Script";
  const ground = `${job.kind === "qmmm" ? "QM/MM " : ""}${TASK_LABEL[job.task]}, ${job.method_display}`;
  return job.uv_vis_display ? `${ground}; then ${job.uv_vis_display}` : ground;
}

/** What a job that started without the researcher's approval of its agent's script says about it
 *  (JobOut.approval_skipped), on the job page and in the Jobs list. */
export const APPROVAL_SKIPPED_TEXT: Record<NonNullable<JobOut["approval_skipped"]>, string> = {
  agent_script_approval_off: "Ran without approval: you turned off approval of agent scripts",
};

/** True for a finished job whose result is not a minimum: it is never shown as plainly finished
 *  (spec section 4, "Error handling", and the section 7 invariant). A transition-state search with one
 *  imaginary frequency found what it looked for, and its label says so. */
export function finishedNotMinimum(job: Pick<JobOut, "state" | "outcome" | "is_minimum"> & Partial<Pick<JobOut, "task" | "imaginary_count">>): boolean {
  return job.state === "finished" && job.outcome === "completed" && job.is_minimum === false && !isExpectedSaddle(job.task, job.imaginary_count);
}

export const NOT_MINIMUM_STATE_HELP = "The calculation finished, but the structure is not a minimum, so it must " +
  "not be reported as an optimised structure. Open the job for what that means.";

/** The outcome-aware status a researcher reads first. */
export function jobStatusText(job: JobOut): string {
  if (finishedNotMinimum(job)) return notMinimumLabel(job.imaginary_count, job.task);
  if (job.state === "finished" && job.outcome === "completed" && job.is_minimum === false) {
    return `Finished: ${notMinimumLabel(job.imaginary_count, job.task)}`;
  }
  // gpu_unavailable: CUDA refused the GPU before the calculation started (runner/run.py).
  if (job.state === "finished" && job.outcome === "failed" && job.outcome_reason === "gpu_unavailable")
    return "Finished: stopped before the calculation started";
  if (job.state === "finished") return job.outcome === "failed" ? "Finished: calculation failed" : "Finished";
  if (job.state === "queued" && job.holds.length > 0) return HOLD_LABEL[job.holds[0]!.code];
  return STATE_LABEL[job.state];
}

/** The order in which a job set's line names the states other than finished. */
const SET_STATE_ORDER: readonly JobState[] = ["running", "submitted", "queued", "failed", "cancelled"];

/**
 * A job set's state in one line, as the command line prints it (qcw jobs grouped): "3 queued",
 * "1 running, 2 queued", "2 of 3 finished, 1 failed", with "1 not a minimum" added when a
 * finished structure is not one.
 */
export function setStateText(s: Pick<SetSummaryOut, "job_count" | "state_counts" | "not_minimum">): string {
  const counts = s.state_counts;
  const parts: string[] = [];
  if (counts.finished) parts.push(`${counts.finished} of ${s.job_count} finished`);
  for (const state of SET_STATE_ORDER) if (counts[state]) parts.push(`${counts[state]} ${state}`);
  if (s.not_minimum) parts.push(`${s.not_minimum} not a minimum`);
  return parts.join(", ") || "no jobs";
}

/** Where a job came from, after its submission time: " (command line, claude-code)", or nothing from the interface. */
export function submittedFrom(job: Pick<JobOut, "route" | "actor">): string {
  const parts = [...(job.route === "cli" ? ["command line"] : []), ...(job.actor ? [job.actor] : [])];
  return parts.length ? ` (${parts.join(", ")})` : "";
}
