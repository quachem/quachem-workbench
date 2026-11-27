import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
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
  summary: "optimisation step 12: energy -154.0731 hartree, down 2.1e-5; max gradient 3.4e-4" };
const HESSIAN: ProgressOut = { stage: "hessian", step: null, energy_hartree: null, energy_change_hartree: null,
  max_gradient_hartree_per_bohr: null, rms_gradient_hartree_per_bohr: null, thresholds: null,
  at: "2026-11-24T09:00:00Z", summary: "frequencies (Hessian)" };

async function runningJob(progress: ProgressOut | null) {
  const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const job: JobOut = { ...(await mock.job("job-running")), progress };
  return { mock, job };
}

function show(mock: MockWorkbench, ui: React.ReactNode) {
  render(<QueryClientProvider client={new QueryClient()}><LiveProvider api={mock}>{ui}</LiveProvider></QueryClientProvider>);
}

describe("live progress", () => {
  it("shortens an optimisation step for the jobs list and keeps a stage as it is", () => {
    expect(compactProgress(STEP_12)).toBe("step 12: -154.0731 hartree, down 2.1e-5");
    expect(compactProgress(HESSIAN)).toBe("frequencies (Hessian)");
    expect(compactProgress({ ...STEP_12, step: 1, energy_change_hartree: null })).toBe("step 1: -154.0731 hartree");
  });

  it("shows the short line in a running job's row, with the full line as its title", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <ProgressLine job={job} />);
    const line = screen.getByTestId("progress-line");
    expect(line.textContent).toBe("step 12: -154.0731 hartree, down 2.1e-5");
    expect(line.getAttribute("title")).toBe(STEP_12.summary);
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
      Stage: "Geometry optimisation", Step: "12", Energy: "-154.073120 hartree",
      "Energy change": "down 2.1e-5 hartree (converged below 1.0e-6)",
      "Max gradient": "3.4e-4 hartree/bohr, below the threshold of 4.5e-4",
      "RMS gradient": "3.6e-4 hartree/bohr, above the threshold of 3.0e-4",
      Reported: formatLocal(STEP_12.at),
    });
  });

  it("keeps the last known progress with its time when the connection drops, and never shows the job as failed", async () => {
    const { mock, job } = await runningJob(STEP_12);
    show(mock, <><StateBadge job={job} /><ProgressPanel job={job} /></>);
    await screen.findByRole("group", { name: "Progress" });
    act(() => mock.setLink("down"));
    const panel = await screen.findByRole("group", { name: "Progress, last known" });
    expect(within(panel).getByText(formatLocal(STEP_12.at))).toBeTruthy();
    expect(within(panel).getByText("12")).toBeTruthy();
    expect(screen.getByTestId("state-badge").textContent).toBe("Running");
  });
});
