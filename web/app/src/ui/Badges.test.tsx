import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { JobOut } from "../api/types";
import { jobStatusText } from "../format/labels";
import { jobTone, NotMinimum, StateBadge } from "./Badges";

const job = (state: JobOut["state"], extra: Partial<JobOut> = {}) => ({ state, outcome: null, holds: [], ...extra }) as unknown as JobOut;

describe("the job-state tone", () => {
  it("gives each state its tone, a failed outcome the failed tone and an approval wait the review tone", () => {
    expect(["queued", "submitted", "running", "finished", "failed", "cancelled"].map((s) => jobTone(job(s as JobOut["state"]))))
      .toEqual(["idle", "busy", "busy", "ok", "error", "idle"]);
    expect(jobTone(job("finished", { outcome: "failed" } as Partial<JobOut>))).toBe("error");
    expect(jobTone(job("queued", { holds: [{ code: "awaiting_approval", message: "x" }] } as Partial<JobOut>))).toBe("review");
  });

  it("keeps the state badge's test id, its text and its tone on the pill", () => {
    render(<StateBadge job={job("running")} />);
    const badge = screen.getByTestId("state-badge");
    expect([badge.textContent, badge.dataset.tone, badge.dataset.slot]).toEqual(["Running", "busy", "badge"]);
  });

  it("shows a finished job whose structure is not a minimum as NOT A MINIMUM in the error tone, never as plain Finished", () => {
    render(<StateBadge job={job("finished", { outcome: "completed", is_minimum: false, imaginary_count: 1 })} />);
    const badge = screen.getByTestId("state-badge");
    expect([badge.textContent, badge.dataset.tone]).toEqual(["NOT A MINIMUM: 1 imaginary frequency", "error"]);
    expect(badge.getAttribute("title")).toBe("The calculation finished, but the structure is not a minimum, so it must " +
      "not be reported as an optimised structure. Open the job for what that means.");
  });

  it("shows a transition-state search with one imaginary frequency as finished, and one with two as not a transition state", () => {
    const ts = (imaginary_count: number) => job("finished", { outcome: "completed", task: "ts", is_minimum: false, imaginary_count });
    expect([jobStatusText(ts(1)), jobTone(ts(1))]).toEqual(["Finished: 1 imaginary frequency, as a transition state has", "ok"]);
    expect([jobStatusText(ts(2)), jobTone(ts(2))]).toEqual(["NOT A TRANSITION STATE: 2 imaginary frequencies", "error"]);
  });

  it("says on the Summary tab that a saddle point is what the search looked for, unless its gradient is too large", () => {
    const gradient = (is_stationary: boolean) => ({ is_stationary });
    const { rerender } = render(<NotMinimum count={1} task="ts" frequencies={[-1199.7, 2267, 2902]} residualGradient={gradient(true)} />);
    expect(screen.getByRole("note").textContent).toBe("1 imaginary frequency (1200i cm⁻¹), as a transition state has. " +
      "The Transition state tab shows the mode and the reaction path.");
    rerender(<NotMinimum count={1} task="ts" frequencies={[-1199.7, 2267, 2902]} residualGradient={gradient(false)} />);
    expect(screen.getByTestId("not-minimum").textContent).toMatch(/^NOT A TRANSITION STATE: 1 imaginary frequency \(1200i cm⁻¹\) and the residual gradient/);
  });

  it("names a non-minimum without imaginary frequencies NOT A MINIMUM, and a minimum plain Finished", () => {
    expect(jobStatusText(job("finished", { outcome: "completed", is_minimum: false, imaginary_count: 0 }))).toBe("NOT A MINIMUM");
    expect(jobTone(job("finished", { outcome: "completed", is_minimum: true, imaginary_count: 0 }))).toBe("ok");
    expect(jobStatusText(job("finished", { outcome: "completed", is_minimum: true, imaginary_count: 0 }))).toBe("Finished");
    expect(jobStatusText(job("finished", { outcome: "completed", is_minimum: null, imaginary_count: null }))).toBe("Finished");
  });

  it("says a job whose GPU could not be used stopped before the calculation started, and other failed outcomes calculation failed", () => {
    expect(jobStatusText(job("finished", { outcome: "failed", outcome_reason: "gpu_unavailable" })))
      .toBe("Finished: stopped before the calculation started");
    expect(jobStatusText(job("finished", { outcome: "failed", outcome_reason: "scf_not_converged" })))
      .toBe("Finished: calculation failed");
  });
});
