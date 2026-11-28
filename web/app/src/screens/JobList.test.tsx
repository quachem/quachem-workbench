import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { JobState, SetSummaryOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { setStateText, submittedFrom } from "../format/labels";
import { LiveProvider } from "../live/LiveProvider";
import { JobsScreen } from "./JobsScreen";

const counts = (c: Partial<Record<JobState, number>>) => ({ queued: 0, submitted: 0, running: 0, finished: 0, failed: 0, cancelled: 0, ...c });

describe("the state of a job set in one line", () => {
  it.each([
    [counts({ queued: 3 }), 0, "3 queued"],
    [counts({ running: 1, queued: 2 }), 0, "1 running, 2 queued"],
    [counts({ finished: 2, running: 1 }), 0, "2 of 3 finished, 1 running"],
    [counts({ finished: 3 }), 0, "3 of 3 finished"],
    [counts({ finished: 2, failed: 1 }), 0, "2 of 3 finished, 1 failed"],
    [counts({ finished: 3 }), 1, "3 of 3 finished, 1 not a minimum"],
  ])("reads %j with %i not minimum as %s", (state_counts, not_minimum, text) => {
    expect(setStateText({ job_count: 3, state_counts, not_minimum } as SetSummaryOut)).toBe(text);
  });
});

describe("where a job was submitted from", () => {
  it.each([
    [{ route: "cli", actor: "claude-code" }, " (command line, claude-code)"],
    [{ route: "cli", actor: null }, " (command line)"],
    [{ route: "interface", actor: null }, ""],
  ] as const)("reads %j as %j", (job, text) => {
    expect(submittedFrom(job)).toBe(text);
  });
});

function setup(seed: "demo" | "empty" = "demo") {
  const clock = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const api = new MockWorkbench({ clock, seed });
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/jobs", component: JobsScreen });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => <p>job page</p> });
  const set = createRoute({ getParentRoute: () => root, path: "/sets/$setId", component: () => <p>set page</p> });
  const router = createRouter({ routeTree: root.addChildren([page, job, set]),
    history: createMemoryHistory({ initialEntries: ["/jobs"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={api}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return { api, router };
}

describe("a job set in the Jobs list", () => {
  it("opens the set's page from its name and expands its jobs with the chevron", async () => {
    setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    expect(within(row).getByRole("link", { name: "C2H4O isomers" }).getAttribute("href")).toMatch(/^#\/sets\//);
    await userEvent.setup().click(within(row).getByRole("button", { name: "Show the jobs of C2H4O isomers" }));
    expect(screen.getAllByRole("row").map((r) => r.getAttribute("aria-level"))).toContain("2");
    expect(screen.getByRole("link", { name: "vinyl alcohol" })).toBeTruthy();
  });

  it("shows the set's combined state as 3 of 3 finished", async () => {
    setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    expect(within(row).getByTestId("set-state").textContent).toBe("3 of 3 finished");
  });

  it("expands a focused set row with Right and collapses it with Left", async () => {
    setup();
    const user = userEvent.setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    row.focus();
    await user.keyboard("{ArrowRight}");
    expect(within(row).getByRole("button", { name: "Hide the jobs of C2H4O isomers" }).getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByRole("link", { name: "oxirane" })).toBeTruthy();
    await user.keyboard("{ArrowLeft}");
    expect(screen.queryByRole("link", { name: "oxirane" })).toBeNull();
  });

  it("moves from a member job back to its set row with Left", async () => {
    setup();
    const user = userEvent.setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    row.focus();
    await user.keyboard("{ArrowRight}{ArrowDown}{ArrowDown}{ArrowLeft}");
    expect(document.activeElement).toBe(row);
  });

  it("opens a member job's page with one click on its row", async () => {
    const { router } = setup();
    const user = userEvent.setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    await user.click(within(row).getByRole("button", { name: "Show the jobs of C2H4O isomers" }));
    await user.click(screen.getByRole("row", { name: /vinyl alcohol/ }).querySelectorAll("td")[2]!);
    expect(router.state.location.pathname).toBe("/jobs/job-vinyl-alcohol");
  });

  it("says No jobs yet on a fresh installation", async () => {
    setup("empty");
    expect(await screen.findByText("No jobs yet. Choose New job to start one.")).toBeTruthy();
  });

  it("says no jobs match when a state filter leaves none", async () => {
    setup("empty");
    const user = userEvent.setup();
    await screen.findByText("No jobs yet. Choose New job to start one.");
    await user.click(screen.getByRole("checkbox", { name: "Failed" }));
    expect(await screen.findByText("No jobs match these states or this search.")).toBeTruthy();
  });
});

describe("the Last checked column", () => {
  it("is headed Last checked, and no column is headed Confirmed", async () => {
    setup();
    await screen.findByRole("row", { name: /C2H4O isomers/ });
    const headers = screen.getAllByRole("columnheader").map((h) => h.textContent);
    expect([headers.includes("Last checked"), headers.includes("Confirmed")]).toEqual([true, false]);
  });
});
