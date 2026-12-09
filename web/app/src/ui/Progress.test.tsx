import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { JobOut, ProgressOut } from "../api/types";
import { formatLocal } from "../format/time";
import { LiveProvider } from "../live/LiveProvider";
import { StateBadge } from "./Badges";
import { compactProgress, ProgressLine, ProgressPanel } from "./Progress";

const THRESHOLDS = { energy_hartree: 1e-6, rms_gradient_hartree_per_bohr: 3e-4, max_gradient_hartree_per_bohr: 4.5e-4,
  rms_displacement_angstrom: 1.2e-3, max_displacement_angstrom: 1.8e-3 };
const STEP_12: ProgressOut = { stage: "optimisation", step: 12, energy_hartree: -154.07312,
  energy_change_hartree: -2.1e-5, max_gradient_hartree_per_bohr: 3.4e-4, rms_gradient_hartree_per_bohr: 3.6e-4,
  thresholds: THRESHOLDS, at: "2026-11-24T08:59:30Z",
  summary: "optimisation step 12: energy -154.0731 hartree, down 2.1e-5; max gradient 3.4e-4",
  stage_index: 1, stage_count: 4, stage_started_at: "2026-11-24T08:58:57Z", job_started_at: "2026-11-24T08:58:57Z",
  energies_hartree: [-154.0702, -154.0729, -154.0731], measured_at: "2026-11-24T09:00:00Z" };
const HESSIAN: ProgressOut = { stage: "hessian", step: null, energy_hartree: null, energy_change_hartree: null,
  max_gradient_hartree_per_bohr: null, rms_gradient_hartree_per_bohr: null, thresholds: null,
  at: "2026-11-24T09:00:00Z", summary: "frequencies (Hessian)",
  stage_index: 3, stage_count: 4, stage_started_at: "2026-11-24T09:00:00Z", job_started_at: "2026-11-24T08:50:00Z",
  energies_hartree: [-154.0702, -154.0729, -154.0731], measured_at: "2026-11-24T09:00:00Z" };

/** 09:00:00 UTC, when the jobs below are read. */
const NOW = Date.parse("2026-11-24T09:00:00Z");

async function runningJob(progress: ProgressOut | null) {
  const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const job: JobOut = { ...(await mock.job("job-running")), progress };
  return { mock, job };
}

function show(mock: MockWorkbench, ui: React.ReactNode) {
  render(<QueryClientProvider client={new QueryClient()}><LiveProvider api={mock}>{ui}</LiveProvider></QueryClientProvider>);
}

describe("live progress", () => {
  // The elapsed times are counted to the computer's clock, which these tests set to NOW.
  beforeEach(() => { vi.useFakeTimers({ toFake: ["Date"] }); vi.setSystemTime(NOW); });
  afterEach(() => { vi.useRealTimers(); });

  it("reads stage 3 of 4 with the elapsed time and no percentage", () => {
    const p = { ...HESSIAN, stage_index: 3, stage_count: 4, job_started_at: "2026-11-27T10:00:00Z" } as ProgressOut;
    expect(compactProgress(p, Date.parse("2026-11-27T10:04:10Z"))).toBe("Stage 3 of 4, frequencies (Hessian), 4 min 10 s");
  });

  it("reads an optimisation step with its energy change and the elapsed time", () => {
    expect(compactProgress(STEP_12, NOW)).toBe("Stage 1 of 4, optimisation step 12, energy down 2.1e-5 hartree, 1 min 3 s");
    expect(compactProgress({ ...STEP_12, step: 1, energy_change_hartree: null }, NOW))
      .toBe("Stage 1 of 4, optimisation step 1, 1 min 3 s");
  });

  it("reads a running script with its latest message", () => {
    const p: ProgressOut = { ...HESSIAN, stage: "script", message: "conformer 3 of 10",
      summary: "running your script: conformer 3 of 10", stage_index: 1, stage_count: 1 };
    expect(compactProgress(p, NOW)).toBe("Stage 1 of 1, running your script: conformer 3 of 10, 10 min 0 s");
  });

  it("shows a running script's stage and latest message on the job page", async () => {
    const p: ProgressOut = { ...HESSIAN, stage: "script", message: "conformer 3 of 10",
      summary: "running your script: conformer 3 of 10", stage_index: 1, stage_count: 1 };
    const { mock, job } = await runningJob(p);
    show(mock, <ProgressPanel job={job} />);
    const panel = await screen.findByRole("group", { name: "Progress" });
    const facts = Object.fromEntries(within(panel).getAllByRole("term").map((dt) => [dt.textContent, dt.nextElementSibling!.textContent]));
    expect([facts.Stage, facts["Latest message from the script"]]).toEqual(["Running your script (stage 1 of 1)", "conformer 3 of 10"]);
  });

  it("names a stage the task does not plan without a stage number", () => {
    expect(compactProgress({ ...HESSIAN, stage_index: null }, NOW)).toBe("frequencies (Hessian), 10 min 0 s");
  });

  it("draws the energy line beside an optimisation step and none during the Hessian", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <><ProgressLine job={job} /><ProgressLine job={{ ...job, job_id: "other", progress: HESSIAN }} /></>);
    expect(screen.getAllByRole("img", { name: "Energy at each optimisation step" })).toHaveLength(1);
  });

  it("shows the short line in a running job's row, with the full line as its title", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <ProgressLine job={job} />);
    const line = screen.getByTestId("progress-line");
    expect(line.textContent).toBe("Stage 1 of 4, optimisation step 12, energy down 2.1e-5 hartree, 1 min 3 s");
    expect(line.getAttribute("title")).toBe(STEP_12.summary);
  });

  it("measures the elapsed time on the service's clock when this computer's clock is three hours ahead", async () => {
    const { mock, job } = await runningJob(STEP_12);
    vi.setSystemTime(NOW + 3 * 3600_000);
    show(mock, <ProgressLine job={job} />);
    expect(screen.getByTestId("progress-line").textContent).toMatch(/, 1 min 3 s$/);
  });

  it("shows no progress for a job that has ended", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <><ProgressLine job={{ ...job, state: "finished" }} /><ProgressPanel job={{ ...job, state: "finished" }} /></>);
    expect(screen.queryByTestId("progress-line")).toBeNull();
    expect(screen.queryByRole("group", { name: /progress/i })).toBeNull();
  });

  it("lists the stage, step, energy, change and each gradient against its threshold on the job page", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <ProgressPanel job={job} />);
    const panel = await screen.findByRole("group", { name: "Progress" });
    const facts = Object.fromEntries(within(panel).getAllByRole("term").map((dt) => [dt.textContent, dt.nextElementSibling!.textContent]));
    expect(facts).toEqual({
      Stage: "Geometry optimisation (stage 1 of 4)", "Running for": "1 min 3 s", "In this stage for": "1 min 3 s",
      Step: "12", Energy: "-154.073120 hartree",
      "Energy change": "down 2.1e-5 hartree (converged below 1.0e-6)",
      "Largest force on one atom (max gradient)": "3.4 × 10⁻⁴ hartree/bohr, below the 4.5 × 10⁻⁴ needed",
      "Remaining force on the atoms (RMS gradient)": "3.6 × 10⁻⁴ hartree/bohr, still above the 3.0 × 10⁻⁴ needed",
      Reported: formatLocal(STEP_12.at),
    });
  });

  it("charts the energies the service kept against their step numbers, 10 to 12 at step 12", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <ProgressPanel job={job} />);
    const panel = await screen.findByRole("group", { name: "Progress" });
    expect(within(panel).getByRole("img", { name: /^Energy at each optimisation step, relative to step 10, in kJ\/mol: step 10, 0; step 11, −7\.09; step 12, −7\.61\.$/ }))
      .toBeTruthy();
  });

  it("keeps the last known progress with its time when the connection drops, and never shows the job as failed", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <><StateBadge job={job} /><ProgressPanel job={job} /></>);
    await screen.findByRole("group", { name: "Progress" });
    act(() => mock.setLink("down"));
    const panel = await screen.findByRole("group", { name: "Progress, last known" });
    expect(within(panel).getByText(formatLocal(STEP_12.at))).toBeTruthy();
    expect(within(panel).getByText("12", { selector: "dd" })).toBeTruthy();
    expect(screen.getByTestId("state-badge").textContent).toBe("Running");
  });
});
