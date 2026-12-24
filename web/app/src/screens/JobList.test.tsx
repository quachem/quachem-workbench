import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { JobState, SetSummaryOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { setStateText, submittedFrom } from "../format/labels";
import { LiveProvider } from "../live/LiveProvider";
import { setCalculation } from "./JobList";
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

describe("the calculation of a job set in one line", () => {
  const hf = { task: "single-point", method: "hf", basis: "def2-svp", method_display: "HF/def2-SVP" } as const;
  const step = "UV-Vis, 10 singlet states, CAM-B3LYP/def2-TZVP, in ethanol (IEF-PCM)";
  const of = (calculations: SetSummaryOut["calculations"]) => ({ calculations }) as SetSummaryOut;

  it("names the UV-Vis step of a set whose jobs all have it", () => {
    expect(setCalculation(of([{ ...hf, uv_vis_display: step }]))).toBe(`Single point, HF/def2-SVP; then ${step}`);
  });

  it("names no step for a set whose jobs have none", () => {
    expect(setCalculation(of([{ ...hf, uv_vis_display: null }]))).toBe("Single point, HF/def2-SVP");
  });

  it("counts two calculations for a set with and without the step", () => {
    expect(setCalculation(of([{ ...hf, uv_vis_display: null }, { ...hf, uv_vis_display: step }]))).toBe("2 calculations");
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
  it("links the set's name to the set's page", async () => {
    setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    expect(within(row).getByRole("link", { name: "C2H4O isomers" }).getAttribute("href")).toMatch(/^#\/sets\//);
  });

  it("shows the set's jobs as level 2 rows after a click on the chevron", async () => {
    setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    await userEvent.setup().click(within(row).getByRole("button", { name: "Show the jobs of C2H4O isomers" }));
    expect((await screen.findByRole("link", { name: "vinyl alcohol" })).closest("tr")!.getAttribute("aria-level")).toBe("2");
  });

  it("shows the set's combined state as 3 of 3 finished", async () => {
    setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    expect(within(row).getByTestId("set-state").textContent).toBe("3 of 3 finished");
  });

  it("moves from a member job back to its set row with Left", async () => {
    setup();
    const user = userEvent.setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    row.focus();
    await user.keyboard("{ArrowRight}");
    await screen.findByRole("link", { name: "oxirane" });
    await user.keyboard("{ArrowDown}{ArrowDown}{ArrowLeft}");
    expect(document.activeElement).toBe(row);
  });

  it("opens a member job's page with one click on its row", async () => {
    const { router } = setup();
    const user = userEvent.setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    await user.click(within(row).getByRole("button", { name: "Show the jobs of C2H4O isomers" }));
    await user.click((await screen.findByRole("row", { name: /vinyl alcohol/ })).querySelectorAll("td")[2]!);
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
  const headers = async () => {
    await screen.findByRole("row", { name: /C2H4O isomers/ });
    return screen.getAllByRole("columnheader").map((h) => h.textContent);
  };

  it("is headed Last checked", async () => {
    setup();
    expect(await headers()).toContain("Last checked");
  });

  it("has no column headed Confirmed", async () => {
    setup();
    expect(await headers()).not.toContain("Confirmed");
  });
});

describe("the Jobs list as an outline", () => {
  it("is a treegrid whose set row is expanded by Right and collapsed by Left", async () => {
    setup();
    const user = userEvent.setup();
    const grid = await screen.findByRole("treegrid", { name: "Jobs" });
    const row = await within(grid).findByRole("row", { name: /C2H4O isomers/ });
    row.focus();
    await user.keyboard("{ArrowRight}");
    expect(row.getAttribute("aria-expanded")).toBe("true");
    await user.keyboard("{ArrowLeft}");
    expect(row.getAttribute("aria-expanded")).toBe("false");
  });

  it("reads the jobs of an expanded set from the service when the listing did not carry them", async () => {
    const { api } = setup();
    const set = vi.spyOn(api, "set");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Show the jobs of C2H4O isomers" }));
    expect(await screen.findByRole("link", { name: "oxirane" })).toBeTruthy();
    expect(set.mock.calls).toEqual([["set-c2h4o"]]);
  });

  it("gives each member row its place among the set's three jobs", async () => {
    setup();
    await userEvent.setup().click(await screen.findByRole("button", { name: "Show the jobs of C2H4O isomers" }));
    const member = (await screen.findByRole("link", { name: "oxirane" })).closest("tr")!;
    expect([member.getAttribute("aria-level"), member.getAttribute("aria-posinset"), member.getAttribute("aria-setsize")])
      .toEqual(["2", "3", "3"]);
  });

  it("keeps the focus on the set row after a click on its chevron", async () => {
    setup();
    const row = await screen.findByRole("row", { name: /C2H4O isomers/ });
    await userEvent.setup().click(within(row).getByRole("button", { name: "Show the jobs of C2H4O isomers" }));
    expect(document.activeElement).toBe(row);
  });
});

describe("script jobs in the Jobs list", () => {
  it("names a script job's calculation by its script", async () => {
    setup();
    const row = await screen.findByRole("row", { name: /water angle scan/ });
    expect(within(row).getByText("Script: water_angle_scan.py")).toBeTruthy();
  });

  it("links an agent's waiting script to its job page to be read, in place of Approve", async () => {
    const { api } = setup();
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    const row = await screen.findByRole("row", { name: new RegExp(job!.name) });
    expect(within(row).getByRole("link", { name: "Read the script to approve it" }).getAttribute("href")).toBe(`/jobs/${job!.job_id}`);
    expect(within(row).queryByRole("button", { name: `Approve ${job!.name}` })).toBeNull();
  });

  it("says a script ran without approval when the researcher had turned off the approval of agent scripts", async () => {
    const { api } = setup();
    await api.setAgentScriptApproval(false);
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    const row = await screen.findByRole("row", { name: new RegExp(job!.name) });
    expect(within(row).getByText("Ran without approval: you turned off approval of agent scripts")).toBeTruthy();
  });
});
