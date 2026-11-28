import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { WorkbenchApi } from "../api/port";
import type { JobOut } from "../api/types";
import { formatLocal } from "../format/time";
import { LinkStore, LiveProvider } from "../live/LiveProvider";
import { LastChecked, StateConfirmation } from "./Badges";

const CONFIRMED = "2026-11-25T21:31:00Z";
const job = (state: JobOut["state"], confirmation: JobOut["confirmation"]) => ({
  job_id: "job-1", state, target: "local", confirmation, confirmed_current: confirmation === "current",
  last_confirmed_at: CONFIRMED, holds: [], outcome: null }) as unknown as JobOut;

function show(ui: React.ReactNode, link: "open" | "retrying" = "open") {
  const store = new LinkStore();
  store.set({ link });
  return render(<QueryClientProvider client={new QueryClient()}>
    <LiveProvider api={{ subscribe: () => () => {} } as unknown as WorkbenchApi} store={store}>{ui}</LiveProvider>
  </QueryClientProvider>);
}

describe("the note on a job whose state is not confirmed", () => {
  it("says a queued job's target is being checked and the job starts when the check ends, never that it cannot be reached", () => {
    show(<StateConfirmation job={job("queued", "checking")} />);
    expect(screen.getByRole("status").textContent).toBe(
      `Checking target local; the job starts when the check ends. Last confirmed ${formatLocal(CONFIRMED)}.`);
    expect(screen.queryByText(/cannot be reached/)).toBeNull();
  });

  it("says a running job's state updates when the check of its target ends", () => {
    show(<StateConfirmation job={job("running", "checking")} />);
    expect(screen.getByRole("status").textContent).toBe(
      `Checking target local; the state shown updates when the check ends. Last confirmed ${formatLocal(CONFIRMED)}.`);
  });

  it("names a remote target's wait for a login pod while its jobs are checked", () => {
    const wait = "Signed in. hpc.example.org is waiting for login pod capacity in Slurm partition 'login' " +
      "(Slurm reason: Resources). The login goes on by itself once Slurm starts the pod, which can take minutes; " +
      "jobs already on the cluster keep running.";
    show(<StateConfirmation job={{ ...job("running", "checking"), target: "hpc", unconfirmed_reason: wait }} />);
    expect(screen.getByRole("status").textContent).toBe(
      `Checking target hpc; the state shown updates when the check ends. ${wait} Last confirmed ${formatLocal(CONFIRMED)}.`);
    expect(screen.queryByText(/cannot be reached/)).toBeNull();
  });

  it("says the target cannot be reached only when the service reports it unreachable", () => {
    show(<StateConfirmation job={job("running", "target_unreachable")} />);
    expect(screen.getByRole("status").textContent).toBe(
      `This is the last known state, confirmed ${formatLocal(CONFIRMED)}. Target local cannot be reached right now; ` +
      "see Targets and queues. The job keeps running and is never marked failed because of this.");
    expect(screen.getByRole("link", { name: "Targets and queues" }).getAttribute("href")).toBe("#/targets");
  });

  it("shows nothing for a confirmed or ended job", () => {
    const { container } = show(<><StateConfirmation job={job("running", "current")} />
      <StateConfirmation job={job("finished", "current")} /></>);
    expect(container.textContent).toBe("");
  });

  it("marks the confirmation time as being checked, not as last known, while the target is checked", () => {
    const now = Date.parse(CONFIRMED) + 120_000;
    show(<><LastChecked job={job("queued", "checking")} now={now} />
      <LastChecked job={job("running", "target_unreachable")} now={now} /></>);
    expect(screen.getByText("checking, 2 min ago").className).toContain("text-muted-foreground");
    expect(screen.getByText(`not checked since ${formatLocal(CONFIRMED).slice(11)}`).className).toContain("text-warning");
  });
});
