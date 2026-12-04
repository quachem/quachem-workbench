import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { act, render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiError, type WorkbenchApi } from "../api/port";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { JobsScreen } from "./JobsScreen";

function setup(extraJobs: number, failJobsWith?: ApiError) {
  const clock = { t: Date.parse("2026-11-24T09:00:00Z"), now() { return this.t; } };
  const mock = new MockWorkbench({ clock });
  // Each one submitted alone, so each is its own row: a submission of several is a job set.
  for (let i = 0; i < extraJobs; i++) mock.submitFromCommandLine("claude-code", [{ name: `mol-${i + 1}`, atoms: 3 }]);
  const api: WorkbenchApi = failJobsWith
    ? Object.assign(Object.create(mock) as WorkbenchApi, { jobEntries: async () => { throw failJobsWith; } })
    : mock;
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/jobs", component: JobsScreen });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null });
  const set = createRoute({ getParentRoute: () => root, path: "/sets/$setId", component: () => null });
  const router = createRouter({ routeTree: root.addChildren([page, job, set]),
    history: createMemoryHistory({ initialEntries: ["/jobs"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={api}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return { api: mock, clock };
}

const rowCount = () => within(screen.getByRole("treegrid", { name: "Jobs" })).getAllByRole("row").length - 1;

describe("the jobs page paging", () => {
  it("shows no paging controls when every job fits on the page", async () => {
    setup(0);
    expect(await screen.findByText("C2H4O isomers")).toBeTruthy();
    expect(screen.queryByRole("navigation", { name: "Pages of jobs" })).toBeNull();
  });

  it("says Showing 200 of 249 and lists the newest jobs first", async () => {
    setup(240);
    expect(await screen.findByText("Showing 200 of 249")).toBeTruthy();
    expect(rowCount()).toBe(200);
    const firstRow = within(screen.getByRole("treegrid", { name: "Jobs" })).getAllByRole("row")[1]!;
    expect(within(firstRow).getByText("mol-1")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Previous page" }) as HTMLButtonElement).disabled).toBe(true);
  });

  it("opens the next page with the Next page button and goes back with Previous page", async () => {
    setup(240);
    const user = userEvent.setup();
    await screen.findByText("Showing 200 of 249");
    await user.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByText("Showing 201 to 249 of 249")).toBeTruthy();
    expect(rowCount()).toBe(49);
    expect(screen.getByText("mol-201")).toBeTruthy();
    expect((screen.getByRole("button", { name: "Next page" }) as HTMLButtonElement).disabled).toBe(true);
    await user.click(screen.getByRole("button", { name: "Previous page" }));
    expect(await screen.findByText("Showing 200 of 249")).toBeTruthy();
  });

  it("opens the next page when the focused Next page button is activated with the keyboard", async () => {
    setup(240);
    const user = userEvent.setup();
    await screen.findByText("Showing 200 of 249");
    screen.getByRole("button", { name: "Next page" }).focus();
    await user.keyboard("{Enter}");
    expect(await screen.findByText("Showing 201 to 249 of 249")).toBeTruthy();
  });

  it("stays on the page the researcher is reading when a job event arrives, and counts the new job", async () => {
    const { api, clock } = setup(240);
    const user = userEvent.setup();
    await screen.findByText("Showing 200 of 249");
    await user.click(screen.getByRole("button", { name: "Next page" }));
    await screen.findByText("Showing 201 to 249 of 249");
    clock.t += 60_000;
    await act(async () => {
      await api.submit({ project: "prj-thesis", input_toml:
        '[calculation]\ntask = "single-point"\n\n[[molecule]]\nname = "late arrival"\nsmiles = "O"\n',
        files: {}, target: "local", device: null, not_before: null, after: [], priority: 0, set_name: null });
    });
    await vi.waitFor(() => expect(screen.getByText("Showing 201 to 249 of 249")).toBeTruthy());
    expect(screen.queryByText("late arrival")).toBeNull(); // it is at the top of page 1
  });

  it("says how many jobs there are beside the page title, and the pager says which ones are shown", async () => {
    setup(240);
    expect(await screen.findByText("249 jobs and job sets")).toBeTruthy();
    expect(screen.getAllByText("Showing 200 of 249")).toHaveLength(1);
  });

  it("gives the calculation cell its full text, which a screen reader reads, and shows it in the title", async () => {
    setup(0);
    const row = (await screen.findByText("C2H4O isomers")).closest("tr")!;
    const cell = within(row).getAllByRole("gridcell")[1]!;
    const full = "Optimisation then frequencies, r2SCAN-3c";
    expect([cell.textContent, cell.querySelector("[title]")?.getAttribute("title")]).toEqual([full, full]);
  });

  it("shows the service's own message when the list fails with a 500", async () => {
    setup(0, new ApiError(500, "the index file jobs.db is damaged"));
    expect((await screen.findByRole("alert")).textContent).toBe("the index file jobs.db is damaged");
  });
});

// These tests type into the search box, and jsdom renders the table again for each key: the first
// two over a list of 200 rows from 240 extra jobs, the Hill-formula test over the 7 seeded rows.
// Alone the first two take up to 3.5 s; with the whole suite running in parallel on a loaded
// machine they took more than Vitest's default 5 s, so the group has a budget of 20 s.
describe("the jobs page search", { timeout: 20_000 }, () => {
  it("sends the text to the service once, after typing pauses, and pages through the matches", async () => {
    const { api } = setup(240);
    const spy = vi.spyOn(api, "jobEntries");
    const user = userEvent.setup();
    await screen.findByText("Showing 200 of 249");
    await user.type(screen.getByRole("searchbox"), "mol-2");
    expect(spy.mock.calls.filter(([q]) => q?.q !== undefined)).toEqual([]); // still inside the 300 ms pause
        // mol-2, mol-20 to mol-29 and mol-200 to mol-240 are 1 + 10 + 41 = 52 matches, all on one page.
    await vi.waitFor(() => expect(rowCount()).toBe(52));
    expect(spy.mock.calls.filter(([q]) => q?.q !== undefined).map(([q]) => q!.q)).toEqual(["mol-2"]);
  });

  it("finds a job on a later page and counts all matches in the pager", async () => {
    setup(240);
    const user = userEvent.setup();
    await screen.findByText("Showing 200 of 249");
    await user.type(screen.getByRole("searchbox"), "mol-");
    expect(await screen.findByText("Showing 200 of 240")).toBeTruthy();
    expect(screen.queryByText(/only the jobs on this page/)).toBeNull();
    await user.type(screen.getByRole("searchbox"), "240");
    await vi.waitFor(() => expect(rowCount()).toBe(1));
    expect(screen.getByText("mol-240")).toBeTruthy();
  });

  it("matches a Hill formula", async () => {
    setup(0);
    const user = userEvent.setup();
    await screen.findByText("C2H4O isomers");
    await user.type(screen.getByRole("searchbox"), "c2h4o");
    // The C2H4O isomers' set row, with its three jobs shown below it because a search is set.
    await vi.waitFor(() => expect(rowCount()).toBe(4));
    expect(screen.queryByText("water")).toBeNull();
  });
});

describe("the jobs page progress", () => {
  it("shows a running job's latest stage in its row as progress events arrive, without fetching the list again", async () => {
    // The seeded opt-freq job has run for 48 s of its 90 s; the mock reports each stage in turn.
    const { api, clock } = setup(0);
    const row = () => within(screen.getByRole("treegrid", { name: "Jobs" })).getByText("water, tight convergence").closest("tr")!;
    await screen.findByText("water, tight convergence");
    const fetches = vi.spyOn(api, "jobEntries");
    clock.t += 30_000;
    act(() => api.tick());
    // The elapsed time at the end is counted to the computer's clock, not the mock's.
    expect((await within(row()).findByTestId("progress-line")).textContent).toMatch(/^Stage 3 of 4, frequencies \(Hessian\), /);
    clock.t += 8_000;
    act(() => api.tick());
    await vi.waitFor(() => expect(within(row()).getByTestId("progress-line").textContent).toMatch(/^Stage 4 of 4, IR intensities, /));
    expect(fetches).not.toHaveBeenCalled();
  });
});

describe("a job waiting for approval in the jobs list", () => {
  it("is approved from its row without opening the job", async () => {
    const { api } = setup(0);
    const approve = vi.spyOn(api, "approve");
    const row = (await screen.findByText("large ester")).closest("tr")!;
    await userEvent.setup().click(within(row).getByRole("button", { name: "Approve large ester" }));
    expect(approve).toHaveBeenCalledWith("job-awaiting");
  });
});
