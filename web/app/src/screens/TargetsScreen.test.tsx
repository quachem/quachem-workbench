import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import type { JobOut } from "../api/types";
import { TargetsScreen, waitsFor } from "./TargetsScreen";

function setup() {
  const clock = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const mock = new MockWorkbench({ clock });
  const jobs = vi.spyOn(mock, "jobs");
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/targets", component: TargetsScreen });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null });
  const router = createRouter({ routeTree: root.addChildren([page, job]),
    history: createMemoryHistory({ initialEntries: ["/targets"] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return { mock, clock, jobs };
}

describe("a target's queue", () => {
  it("asks the service for the queue in the scheduler's order and shows it as given", async () => {
    const { mock, jobs } = setup();
    await mock.setPriority("job-after-tonight", 5);
    const queue = await screen.findByRole("table", { name: "Queue of target local" });
    await within(queue).findByText("water, after the overnight run");
    expect(jobs).toHaveBeenCalledWith({ target: "local", state: ["queued"], order: "queue", limit: 200, offset: 0 });
    const names = within(queue).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").slice(0, 2).map((c) => c.textContent));
    expect(names).toEqual([["1", "water, after the overnight run"], ["2", "water, overnight"], ["3", "large ester"]]);
  });
});

describe("what a queued job waits for", () => {
  it("names the job's state in words when nothing holds it", () => {
    expect(waitsFor({ state: "queued", holds: [] } as unknown as JobOut)).toBe("Queued");
    expect(waitsFor({ state: "queued", holds: [{ code: "start_time", message: "scheduled to start at 20:00" }] } as unknown as JobOut))
      .toBe("scheduled to start at 20:00");
  });
});

describe("a target the service has not checked yet", () => {
  it("shows Not checked yet and never Ready", async () => {
    const { mock } = setup();
    mock.setTargetUnchecked("local");
    const heading = await screen.findByRole("heading", { name: "Target local" });
    const panel = heading.closest("section")!;
    expect(await within(panel).findByText("Not checked yet")).toBeTruthy();
    expect(within(panel).queryByText("Ready")).toBeNull();
  });

  it("shows Not checked yet as a warning pill with the alert icon, beside the target's name", async () => {
    const { mock } = setup();
    mock.setTargetUnchecked("local");
    const heading = await screen.findByRole("heading", { name: "Target local" });
    const pill = await within(heading.parentElement!).findByText("Not checked yet");
    const badge = pill.closest("[data-slot=badge]")!;
    expect([badge.getAttribute("data-tone"), badge.querySelector("svg")?.getAttribute("class")]).toEqual(["warning", expect.stringContaining("lucide-triangle-alert")]);
  });
});

describe("a target that is being checked", () => {
  it("shows its last known state with checking until the target event says the check ended", async () => {
    const { mock, clock } = setup();
    const heading = await screen.findByRole("heading", { name: "Target local" });
    const panel = heading.closest("section")!;
    expect(within(panel).getByText("Running")).toBeTruthy();
    act(() => mock.startTargetCheck("local"));
    expect(await within(panel).findByText("Running, checking…")).toBeTruthy();
    expect(within(panel).getByText(/is checking target local now\. The state shown is from the check at /)).toBeTruthy();
    expect(within(panel).queryByText(/Failed/)).toBeNull();
    clock.t += 60_000;
    act(() => mock.setTargetAvailable("local", false, "Docker Desktop is not running"));
    expect(await within(panel).findByText("Unavailable")).toBeTruthy();
    expect(within(panel).queryByText(/checking…/)).toBeNull();
  });
});

describe("a job that waits for other jobs", () => {
  const waiting = (message: string) => ({ state: "queued", depends_on: ["job-water", "job-oxirane"],
    depends_on_names: ["water", "oxirane"], holds: [{ code: "dependency", message }] }) as unknown as JobOut;

  it("says what a dependent job waits for once, naming the job", () => {
    expect(waitsFor(waiting("waiting for 1 job(s) it depends on to finish: job-water"))).toBe("Waiting for water to finish");
  });

  it("names every unfinished job it waits for", () => {
    expect(waitsFor(waiting("waiting for 2 job(s) it depends on to finish: job-water, job-oxirane")))
      .toBe("Waiting for water and oxirane to finish");
  });
});

describe("a target's GPU memory per job", () => {
  it("saves the share in GB, and an empty field returns to the default", async () => {
    const { mock } = setup();
    const patch = vi.spyOn(mock, "patchTarget");
    const form = await screen.findByRole("form", { name: "Settings of target local" });
    const field = within(form).getByLabelText(/GPU memory per job, in GB/);
    fireEvent.change(field, { target: { value: "3" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save target local" }));
    await within(form).findByText("Saved.");
    expect(patch).toHaveBeenLastCalledWith("local", { max_concurrent: 1, run_windows: [], jobs_per_gpu: 1, gpu_memory_gb: 3 });
    fireEvent.change(field, { target: { value: "" } });
    fireEvent.click(within(form).getByRole("button", { name: "Save target local" }));
    await vi.waitFor(() => expect(patch).toHaveBeenLastCalledWith("local", { max_concurrent: 1, run_windows: [], jobs_per_gpu: 1, clear: ["gpu_memory_gb"] }));
  });

  it("refuses a share below a quarter of a GB", async () => {
    setup();
    const form = await screen.findByRole("form", { name: "Settings of target local" });
    fireEvent.change(within(form).getByLabelText(/GPU memory per job, in GB/), { target: { value: "0.1" } });
    expect(within(form).getByRole("alert").textContent).toContain("from 0.25 to 1024");
    expect((within(form).getByRole("button", { name: "Save target local" }) as HTMLButtonElement).disabled).toBe(true);
  });
});

describe("adding a cluster on the Targets page", () => {
  it("puts the cluster's setup where the form was, above the targets", async () => {
    setup();
    await screen.findByRole("heading", { name: /^Target local/ });
    fireEvent.click(screen.getByRole("button", { name: "Add a target" }));
    for (const [label, value] of [["Name", "new"], ["Address", "new.example.org"], ["Your user name there", "alex"]] as const) {
      fireEvent.change(screen.getByLabelText(label), { target: { value } });
    }
    fireEvent.click(screen.getByRole("button", { name: "Connect and look" }));
    const started = await screen.findByRole("heading", { name: "new: being set up" });
    expect(screen.queryByRole("heading", { name: "Add a target" })).toBeNull();
    const local = screen.getByRole("heading", { name: /^Target local/ });
    expect(started.compareDocumentPosition(local) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy();
  });
});
