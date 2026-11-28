import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { JobScreen } from "./JobScreen";

const NINE = Date.parse("2026-11-24T09:00:00Z");

function setup(jobId: string, mock = new MockWorkbench({ clock: { now: () => NINE } }), routerOut: { router?: { navigate: (o: { to: string }) => Promise<void> } } = {}) {
  const root = createRootRoute({ component: Outlet });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId",
    component: function Route() { return <JobScreen jobId={job.useParams().jobId} />; } });
  const others = ["/sets/$setId", "/projects/$projectId", "/submit", "/projects"].map((path) =>
    createRoute({ getParentRoute: () => root, path, component: () => null }));
  const router = createRouter({ routeTree: root.addChildren([job, ...others]),
    history: createMemoryHistory({ initialEntries: [`/jobs/${jobId}`] }) });
  routerOut.router = router as unknown as { navigate: (o: { to: string }) => Promise<void> };
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return mock;
}

const ONE_JOB = (name: string) => ({ project: "prj-thesis", input_toml:
  `[calculation]
task = "single-point"

[[molecule]]
name = "${name}"
smiles = "C"
`,
  files: {}, device: null, not_before: null, after: [], priority: 0, set_name: null });

describe("a job page's way back and on", () => {
  it("links to the job set the job belongs to by the set's name", async () => {
    setup("job-vinyl-alcohol");
    const link = await screen.findByRole("link", { name: "Part of job set: C2H4O isomers" });
    expect(link.getAttribute("href")).toBe("/sets/set-c2h4o");
  });

  it("offers New job in this project with the project's identifier in the address", async () => {
    setup("job-vinyl-alcohol");
    const link = await screen.findByRole("link", { name: "New job in this project" });
    expect(link.getAttribute("href")).toBe("/submit?project=prj-thesis");
  });

  it("shows the breadcrumbs Projects, project, job set, job", async () => {
    setup("job-vinyl-alcohol");
    const nav = await screen.findByRole("navigation", { name: "Breadcrumbs" });
    expect(within(nav).getAllByRole("listitem").filter((li) => li.getAttribute("aria-hidden") !== "true").map((li) => li.textContent))
      .toEqual(["Projects", "Thesis chapter 3", "C2H4O isomers", "vinyl alcohol"]);
  });

  it("names the provisional defaults in plain words and links to the Provenance tab once, not on the Summary tab", async () => {
    setup("job-vinyl-alcohol");
    const notes = await screen.findAllByText(/^Provisional defaults, pending a chemist's review: /);
    expect(notes).toHaveLength(1);
    expect(notes[0]!.textContent).toMatch(/integration grid/);
    expect(notes[0]!.textContent).not.toMatch(/grid_level/);
    await userEvent.setup().click(await screen.findByRole("button", { name: "Provenance tab" }));
    expect((await screen.findByRole("tab", { name: "Provenance" })).getAttribute("aria-selected")).toBe("true");
  });
});

describe("cancelling a job", () => {
  it("cancels a job only after the researcher confirms", async () => {
    const mock = setup("job-tonight");
    const cancel = vi.spyOn(mock, "cancel");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Cancel the job" }));
    const dialog = screen.getByRole("dialog", { name: "Cancel this job?" });
    expect(cancel).not.toHaveBeenCalled();
    await user.click(within(dialog).getByRole("button", { name: "Cancel the job" }));
    expect(cancel).toHaveBeenCalledTimes(1);
  });

  it("keeps the job when the researcher chooses Keep the job", async () => {
    const mock = setup("job-tonight");
    const cancel = vi.spyOn(mock, "cancel");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Cancel the job" }));
    await user.click(screen.getByRole("button", { name: "Keep the job" }));
    expect([cancel.mock.calls.length, screen.queryByRole("dialog")]).toEqual([0, null]);
  });
});

describe("why a job waits", () => {
  it("shows the run-window wait on the job page as the Jobs list does", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    // A window that opens two hours from now in local time, so it is closed now.
    const hour = (new Date(NINE).getHours() + 2) % 24;
    const pad = (h: number) => String(h).padStart(2, "0");
    await mock.patchTarget("stub", { run_windows: [`daily ${pad(hour)}:00-${pad((hour + 1) % 24)}:00`] });
    const [job] = (await mock.submit({ ...ONE_JOB("methane"), target: "stub" })).jobs;
    setup(job!.job_id, mock);
    expect(await screen.findByText("Outside the run window:", { exact: false })).toBeTruthy();
  });
});

describe("a job on a remote target", () => {
  it("names the job's folder on the host", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const [job] = (await mock.submit({ ...ONE_JOB("methane"), target: "hpc" })).jobs;
    setup(job!.job_id, mock);
    expect((await screen.findByText("Job folder on hpc.example.org")).nextElementSibling!.textContent)
      .toBe(`/home/clg_demo/scratch/qcw/jobs/${job!.job_id}`);
  });
});

describe("moving from one job's page to another's", () => {
  it("shows the second job's IR tab without the first job's measured peaks, even when the second job is already read", async () => {
    const out: Parameters<typeof setup>[2] = {};
    setup("job-water", undefined, out);
    const user = userEvent.setup();
    await screen.findByRole("tab", { name: "IR spectrum" });
    await act(() => out.router!.navigate({ to: "/jobs/job-acetaldehyde" }));
    await user.click(await screen.findByRole("tab", { name: "IR spectrum" }));
    await user.type(screen.getByLabelText("Measured peaks"), "1748 s");
    await act(() => out.router!.navigate({ to: "/jobs/job-water" }));
    await screen.findByRole("img", { name: /Predicted IR spectrum of water/ });
    expect((screen.getByLabelText("Measured peaks") as HTMLTextAreaElement).value).toBe("");
  });
});
