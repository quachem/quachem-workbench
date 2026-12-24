import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { downloadText } from "../ui/download";
import { handedScript } from "../submit/scriptHandoff";
import { JobPage } from "./JobScreen";

vi.mock("../ui/download", async (original) => ({ ...(await original<typeof import("../ui/download")>()), downloadText: vi.fn() }));

const NINE = Date.parse("2026-11-24T09:00:00Z");

function setup(jobId: string, mock = new MockWorkbench({ clock: { now: () => NINE } }), routerOut: { router?: { navigate: (o: { to: string }) => Promise<void> } } = {}) {
  const root = createRootRoute({ component: Outlet });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId",
    component: function Route() { return <JobPage jobId={job.useParams().jobId} />; } });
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

  it("counts the provisional defaults in one line, names them in plain words behind a disclosure, and links to the Provenance tab", async () => {
    setup("job-vinyl-alcohol");
    const lines = await screen.findAllByText(/settings? (is|are) provisional, pending a chemist's review\.$/);
    expect(lines).toHaveLength(1);
    const names = screen.getByTestId("provisional-names");
    expect(names.closest("details")?.open).toBe(false);
    expect(names.textContent).toMatch(/integration grid/);
    expect(names.textContent).not.toMatch(/grid_level/);
    await userEvent.setup().click(await screen.findByRole("button", { name: "See sources in Provenance" }));
    expect((await screen.findByRole("tab", { name: "Provenance" })).getAttribute("aria-selected")).toBe("true");
  });
});

describe("a job's history", () => {
  it("lists each state of a finished job as its own step, in order, from Queued to Finished", async () => {
    setup("job-vinyl-alcohol");
    const steps = within(await screen.findByRole("list", { name: "History" })).getAllByRole("listitem");
    expect(steps.map((li) => li.textContent?.match(/^[A-Za-z ]+?(?=\d)/)?.[0])).toEqual(["Queued", "Submitted", "Running", "Finished"]);
  });
});

describe("the provisional defaults of a UV-Vis job", () => {
  it("name every UV-Vis setting in plain words", async () => {
    setup("job-acetophenone-uvvis");
    const names = await screen.findByTestId("provisional-names");
    expect(names.textContent).toContain(
      "UV-Vis approximation, UV-Vis basis set, UV-Vis excited-state convergence threshold, UV-Vis density fitting, " +
      "UV-Vis effective core potentials, UV-Vis extra states, UV-Vis integration grid, UV-Vis maximum excited-state iterations, " +
      "UV-Vis maximum number of states, UV-Vis method, UV-Vis cavity discretisation, UV-Vis cavity Lebedev grid order, UV-Vis cavity radii, " +
      "UV-Vis SCF convergence threshold, UV-Vis maximum SCF iterations, UV-Vis solvent response, UV-Vis solvent model, UV-Vis spin, UV-Vis number of states.");
    expect(names.textContent).not.toMatch(/uv vis|uv_vis/);
  });

  it("show no provisional line, and never a raw key, while the plain names are still loading", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const real = mock.methods.bind(mock);
    let release: () => void = () => {};
    const gate = new Promise<void>((resolve) => { release = resolve; });
    vi.spyOn(mock, "methods").mockImplementation(async () => { await gate; return real(); });
    setup("job-acetophenone-uvvis", mock);
    await screen.findByRole("heading", { name: /acetophenone/i });
    expect(screen.queryByTestId("provisional-names")).toBeNull();
    expect(document.body.textContent).not.toMatch(/uv vis|uv_vis|conv tol/);
    await act(async () => { release(); await gate; });
    expect((await screen.findByTestId("provisional-names")).textContent).toContain("UV-Vis method");
  });
});

describe("a job waiting for approval", () => {
  it("is approved from its own page, with Approve as the main action", async () => {
    const mock = setup("job-awaiting");
    const approve = vi.spyOn(mock, "approve");
    const button = await screen.findByRole("button", { name: "Approve large ester" });
    expect(button.getAttribute("data-variant")).toBe("default");
    await userEvent.setup().click(button);
    expect(approve).toHaveBeenCalledWith("job-awaiting");
    await waitFor(() => expect(screen.queryByRole("button", { name: "Approve large ester" })).toBeNull());
  });

  it("is rejected only after the researcher confirms, which cancels it", async () => {
    const mock = setup("job-awaiting");
    const reject = vi.spyOn(mock, "reject");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Reject large ester" }));
    expect(reject).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Reject and cancel large ester" }));
    expect(reject).toHaveBeenCalledWith("job-awaiting");
  });
});

describe("scheduling a queued job", () => {
  it("shows the start time and priority as text, with the job's place in its target's queue", async () => {
    setup("job-after-tonight");
    const schedule = await screen.findByRole("group", { name: "Schedule" });
    await waitFor(() => expect(schedule.textContent).toContain("2nd of 3 waiting on local"));
    expect(schedule.textContent).toContain("As soon as possible");
    expect(within(schedule).queryByRole("spinbutton")).toBeNull();
  });

  it("sets the start time chosen in the date and time picker at once", async () => {
    const mock = setup("job-after-tonight");
    const reschedule = vi.spyOn(mock, "reschedule");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Change start time" }));
    const picker = screen.getByRole("dialog", { name: "Choose a date and time" });
    await user.click(within(picker).getByRole("radio", { name: "At a set time" }));
    const time = within(picker).getByLabelText("Time");
    await user.clear(time);
    await user.type(time, "21:30");
    await user.click(within(picker).getByRole("button", { name: "Set" }));
    await waitFor(() => expect(reschedule).toHaveBeenCalledTimes(1));
    const [id, at] = reschedule.mock.calls[0]!;
    const local = new Date(at!);
    expect([id, local.getHours(), local.getMinutes()]).toEqual(["job-after-tonight", 21, 30]);
    await screen.findByText("Saved");
  });

  it("sends no start time when As soon as possible is chosen for a scheduled job", async () => {
    const mock = setup("job-tonight");
    const reschedule = vi.spyOn(mock, "reschedule");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Change start time" }));
    await user.click(within(screen.getByRole("dialog", { name: "Choose a date and time" })).getByRole("radio", { name: "As soon as possible" }));
    await waitFor(() => expect(reschedule).toHaveBeenLastCalledWith("job-tonight", null));
    await waitFor(() => expect(screen.getByRole("group", { name: "Schedule" }).textContent).toContain("As soon as possible"));
  });

  it("raises and lowers the priority by one with the plus and minus buttons", async () => {
    const mock = setup("job-tonight");
    const setPriority = vi.spyOn(mock, "setPriority");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Raise priority" }));
    await waitFor(() => expect(setPriority).toHaveBeenLastCalledWith("job-tonight", 1));
    await waitFor(() => expect(screen.getByTestId("priority-value").textContent).toBe("1"));
    await user.click(screen.getByRole("button", { name: "Lower priority" }));
    await waitFor(() => expect(setPriority).toHaveBeenLastCalledWith("job-tonight", 0));
  });

  it("moves the job to the top or the bottom of the queue", async () => {
    const mock = setup("job-tonight");
    const move = vi.spyOn(mock, "move");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Move to the top of the queue" }));
    await waitFor(() => expect(move).toHaveBeenLastCalledWith("job-tonight", { to: "top" }));
    await user.click(screen.getByRole("button", { name: "Move to the bottom of the queue" }));
    await waitFor(() => expect(move).toHaveBeenLastCalledWith("job-tonight", { to: "bottom" }));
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
    const reasons = await screen.findByRole("list", { name: "Why the job waits" });
    expect(reasons.textContent).toMatch(/^Outside the run windows of target stub \(daily \d\d:00-\d\d:00\)/);
  });

  it("names the job it waits for in one sentence, without its ID", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const [first] = (await mock.submit({ ...ONE_JOB("methane"), target: "stub", not_before: "2026-11-25T20:00:00Z" })).jobs;
    const [second] = (await mock.submit({ ...ONE_JOB("propane"), target: "stub", after: [first!.job_id] })).jobs;
    setup(second!.job_id, mock);
    const reasons = await screen.findByRole("list", { name: "Why the job waits" });
    expect(within(reasons).getAllByRole("listitem").map((li) => li.textContent)).toEqual(["Waiting for methane to finish."]);
  });
});

describe("why a job waits for approval", () => {
  it("names the submission's reason on the page of a job held only by the job count", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    await mock.setApprovalLimits({ max_jobs_per_submission: 2, max_atoms: 50, targets_requiring_approval: [], scripts_from_cli: false });
    const sub = mock.submitFromCommandLine("agent-1", [{ name: "a", atoms: 3 }, { name: "b", atoms: 3 }, { name: "c", atoms: 3 }]);
    setup(sub.jobs[0]!.job_id, mock);
    expect(await screen.findByText("Waiting for your approval: 3 jobs in one submission is above the limit of 2")).toBeTruthy();
  });

  it("names the job's own reason after the submission's", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    await mock.setApprovalLimits({ max_jobs_per_submission: 1, max_atoms: 5, targets_requiring_approval: [], scripts_from_cli: false });
    const sub = mock.submitFromCommandLine("agent-1", [{ name: "big", atoms: 10 }, { name: "small", atoms: 3 }]);
    setup(sub.jobs[0]!.job_id, mock);
    expect(await screen.findByText("Waiting for your approval: 2 jobs in one submission is above the limit of 1; " +
      "a molecule with 10 atoms is above the limit of 5 atoms")).toBeTruthy();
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

describe("measured peaks across tabs and jobs", () => {
  const peaksField = () => screen.getByLabelText("Measured peaks") as HTMLTextAreaElement;
  const openIr = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.click(await screen.findByRole("tab", { name: "IR spectrum" }));
    await vi.waitFor(() => expect(peaksField().disabled).toBe(false));
  };

  it("shows the saved peaks again after the researcher switches tabs and back", async () => {
    setup("job-water");
    const user = userEvent.setup();
    await openIr(user);
    await user.type(peaksField(), "1595 m");
    await screen.findByText("Saved with the job", {}, { timeout: 3000 });
    await user.click(screen.getByRole("tab", { name: "Summary" }));
    await openIr(user);
    expect(peaksField().value).toBe("1595 m");
  });

  it("keeps each job's own saved peaks when the researcher goes from one job to another and back", async () => {
    const out: Parameters<typeof setup>[2] = {};
    setup("job-water", undefined, out);
    const user = userEvent.setup();
    await openIr(user);
    await user.type(peaksField(), "1595 m");
    await screen.findByText("Saved with the job", {}, { timeout: 3000 });
    await act(() => out.router!.navigate({ to: "/jobs/job-acetaldehyde" }));
    await openIr(user);
    expect(peaksField().value).toBe("");
    await act(() => out.router!.navigate({ to: "/jobs/job-water" }));
    await openIr(user);
    expect(peaksField().value).toBe("1595 m");
  });
});

describe("following a link from one job's page to another's", () => {
  it("shows the second job's own priority in the schedule fields", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    await mock.setPriority("job-tonight", 5);
    const out: Parameters<typeof setup>[2] = {};
    setup("job-tonight", mock, out);
    const priority = () => screen.getByTestId("priority-value").textContent;
    await vi.waitFor(() => expect(priority()).toBe("5"));
    await act(() => out.router!.navigate({ to: "/jobs/job-after-tonight" }));
    await vi.waitFor(() => expect(priority()).toBe("0"));
    await userEvent.setup().click(screen.getByRole("link", { name: "water, overnight" }));
    await screen.findByRole("heading", { name: "water, overnight" });
    expect(priority()).toBe("5");
  });
});

describe("a result that is not a minimum", () => {
  it("names the imaginary frequency on the Summary tab and opens the IR tab with mode 1 highlighted", async () => {
    setup("job-not-minimum");
    expect((await screen.findByTestId("not-minimum")).querySelector("strong")!.textContent)
      .toBe("NOT A MINIMUM: 1 imaginary frequency (412i cm⁻¹)");
    await userEvent.click(screen.getByRole("button", { name: "Show this mode in the IR tab" }));
    expect(screen.getByRole("tab", { name: "IR spectrum" }).getAttribute("aria-selected")).toBe("true");
    const marked = document.querySelectorAll("tr[data-highlighted]");
    expect([...marked].map((r) => r.querySelector("td")!.textContent)).toEqual(["1"]);
  });
});

describe("a structure edited in the 3D editor", () => {
  const LOG = "# qcw editor log 1\nfragment methyl, 9  # typed\n";
  const START = { schema_version: 1 as const, name: "water", elements: ["O", "H"],
    coordinates_angstrom: [[0, 0, 0.1173], [0, 0.7572, -0.4692]] as [number, number, number][], charge: 0, multiplicity: 1,
    bonds: [[0, 1, 1]] as [number, number, number][], parent_hash: null };
  const START_JSON = '{\n  "schema_version": 1,\n  "name": "water",\n  "elements": ["O","H"],\n  "coordinates_angstrom": [\n'
    + '    [0,0,0.1173],\n    [0,0.7572,-0.4692]\n  ],\n  "charge": 0,\n  "multiplicity": 1,\n  "bonds": [\n    [0,1,1]\n  ],\n'
    + '  "parent_hash": null\n}\n';
  const START_XYZ = "2\nwater\nO 0.0 0.0 0.1173\nH 0.0 0.7572 -0.4692\n";
  type Start = { start: typeof START; start_xyz: null } | { start: null; start_xyz: string };
  function editedMock(endCharge: number, start: Start = { start: START, start_xyz: null }) {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const real = mock.result.bind(mock);
    vi.spyOn(mock, "result").mockImplementation(async (id) => {
      const out = await real(id);
      const edit = { log: LOG, ...start, start_charge: 0, end_charge: endCharge };
      return { ...out, result: { ...out.result, provenance: { ...out.result.provenance, edit } } };
    });
    return mock;
  }

  it("shows the command log and the starting structure on the Provenance tab, with a way to copy each", async () => {
    setup("job-vinyl-alcohol", editedMock(0));
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Provenance" }));
    expect(await screen.findByRole("heading", { name: "Edited in the 3D editor" })).toBeTruthy();
    expect(screen.getByTestId("edit-log").textContent).toBe(LOG);
    expect(screen.getByTestId("edit-start").textContent).toBe(START_JSON);
    expect(screen.getByRole("button", { name: /command log/ })).toBeTruthy();
    expect(screen.getByRole("button", { name: /starting structure/ })).toBeTruthy();
  });

  it("states what the workbench checked at submission and gives the command that repeats the edits", async () => {
    setup("job-vinyl-alcohol", editedMock(0));
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Provenance" }));
    expect((await screen.findByText(/To repeat them/)).textContent).toBe(
      "When the job was submitted, the workbench checked that the command log starts on the starting structure below and "
      + "ends on this job's input atoms and coordinates with charge 0. The workbench did not run the commands at submission. "
      + "To repeat them, save start.json and edits.log below into one folder and run "
      + "qcw edit run start.json --replay edits.log there.");
  });

  it("saves the starting structure as start.json and the log as edits.log", async () => {
    const saved = vi.mocked(downloadText);
    saved.mockClear();
    setup("job-vinyl-alcohol", editedMock(0));
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Provenance" }));
    await user.click(await screen.findByRole("button", { name: "Save start.json" }));
    await user.click(screen.getByRole("button", { name: "Save edits.log" }));
    expect(saved.mock.calls).toEqual([["start.json", START_JSON, "application/json"], ["edits.log", LOG]]);
  });

  it("gives an older job's XYZ start the command with its charge and says that its bonds are single", async () => {
    setup("job-vinyl-alcohol", editedMock(0, { start: null, start_xyz: START_XYZ }));
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Provenance" }));
    expect((await screen.findByText(/To repeat them/)).textContent).toContain(
      "save start.xyz and edits.log below into one folder and run qcw edit run start.xyz --charge 0 --replay edits.log there.");
    expect(screen.getByTestId("edit-start").textContent).toBe(START_XYZ);
    expect(screen.getByText(/has no bond orders/).textContent).toBe(
      "This job keeps its starting structure as XYZ text, which has no bond orders. When the commands are repeated on it, "
      + "every bond is single, so a command that reads bond orders, such as addh, can end on another structure.");
  });

  it("says so when the job's input sets another charge than the edits ended with", async () => {
    setup("job-vinyl-alcohol", editedMock(1));
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Provenance" }));
    expect((await screen.findByText(/The edits ended with charge/)).textContent).toBe(
      "The edits ended with charge 1, and the job's input sets charge 0.");
  });

  it("says nothing about the 3D editor for a structure that was not edited there", async () => {
    setup("job-vinyl-alcohol");
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Provenance" }));
    await screen.findByRole("heading", { name: "Resolved settings" });
    expect(screen.queryByRole("heading", { name: "Edited in the 3D editor" })).toBeNull();
  });

  it("offers to edit the result's structure as a new structure on the Structure tab", async () => {
    setup("job-vinyl-alcohol");
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Structure" }));
    expect(await screen.findByRole("button", { name: "Edit as a new structure" })).toBeTruthy();
  });
});

describe("a job whose UV-Vis step failed after its ground-state task finished", () => {
  async function failedStep() {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const water = await mock.result("job-water");
    const failure = { reason: "excited_states_not_converged", message: "3 of 5 excited states converged", suggestions: [] };
    vi.spyOn(mock, "result").mockResolvedValue({ ...water,
      summary: { ...water.summary, status: "failed", failure, ground_state_kept: true },
      result: { ...water.result, status: "failed", failure } } as typeof water);
    return mock;
  }

  it("shows the IR spectrum tab with the kept frequencies", async () => {
    setup("job-water", await failedStep());
    await userEvent.click(await screen.findByRole("tab", { name: "IR spectrum" }));
    expect(await screen.findByLabelText("Measured peaks")).toBeTruthy();
  });

  it("names the failed UV-Vis step and still shows the kept energy and thermochemistry", async () => {
    setup("job-water", await failedStep());
    expect(await screen.findByText(/The UV-Vis step failed: 3 of 5 excited states converged/)).toBeTruthy();
    expect(screen.getByText("The ground-state calculation finished, so its results are shown below.")).toBeTruthy();
    expect(screen.getByText("Electronic energy")).toBeTruthy();
    expect(screen.getByText("Gibbs energy G")).toBeTruthy();
  });

  it("offers the Export tab, which says the ground-state results are complete", async () => {
    setup("job-water", await failedStep());
    await userEvent.click(await screen.findByRole("tab", { name: "Export" }));
    expect(await screen.findByText(/The UV-Vis step of this job failed\. The downloads below hold its ground-state results/)).toBeTruthy();
  });
});

describe("the mock's job whose UV-Vis step failed", () => {
  it("shows the failed-step banner above the kept ground-state results", async () => {
    setup("job-uvvis-step-failed");
    expect(await screen.findByText(/The UV-Vis step failed: 3 of 5 excited states converged/)).toBeTruthy();
    expect(screen.getByText("The ground-state calculation finished, so its results are shown below.")).toBeTruthy();
    expect(screen.getByText("Gibbs energy G")).toBeTruthy();
    expect(screen.getByRole("tab", { name: "IR spectrum" })).toBeTruthy();
  });
});

describe("a transition-state search and a scan", () => {
  it("shows the imaginary frequency, the animated mode and the IRC ends on the Transition state tab", async () => {
    setup("job-hcn-ts");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Transition state" }));
    expect(screen.getByText(/a first-order saddle point, so it is a transition state/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Pause the mode" })).toBeTruthy();
    const ends = screen.getByRole("table", { name: "The ends of the IRC" });
    expect(within(ends).getAllByRole("row").map((r) => r.textContent)).toEqual([
      "EndFragmentsEnergy relative to the saddle pointNote", "ForwardCHN-169.1 kJ/mol", "BackwardCHN-210.0 kJ/mol"]);
    expect(screen.queryByText(/not part of a reaction set/)).toBeNull();
  });

  it("starts a transition-state search from the scan's guess", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const search = vi.spyOn(mock, "tsFromScan");
    setup("job-hcn-scan", mock);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Scan" }));
    await user.click(screen.getByRole("button", { name: /Search for a transition state from point/ }));
    await waitFor(() => expect(search).toHaveBeenCalledTimes(1));
    expect(search.mock.calls[0]![0]).toBe("job-hcn-scan");
  });
});

describe("the Export tab's PySCF script", () => {
  const TEXT = "from pyscf import gto\nprint('Total energy')\n";

  /** A mock whose job-water ran on a real engine, so the service offers its script. */
  function withScript() {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const result = mock.result.bind(mock);
    vi.spyOn(mock, "result").mockImplementation(async (id) => ({ ...(await result(id)), script_refusal: null }));
    vi.spyOn(mock, "jobScript").mockResolvedValue({ job_id: "job-water", origin: "generated", name: "water-opt-freq.py", text: TEXT,
      sha256: "a".repeat(64), device: "gpu", time_limit_minutes: 1440, inputs: [] });
    return mock;
  }

  it("downloads the script under the name the service gives it", async () => {
    setup("job-water", withScript());
    await userEvent.click(await screen.findByRole("tab", { name: "Export" }));
    await userEvent.click(await screen.findByRole("button", { name: "Download the script (.py)" }));
    await waitFor(() => expect(downloadText).toHaveBeenCalledWith("water-opt-freq.py", TEXT, "text/x-python"));
  });

  it("hands the script, its name and its device to New job", async () => {
    setup("job-water", withScript());
    await userEvent.click(await screen.findByRole("tab", { name: "Export" }));
    await userEvent.click(await screen.findByRole("button", { name: "Open as a script job" }));
    await waitFor(() => expect(handedScript()).toEqual(
      { fileName: "water-opt-freq.py", text: TEXT, device: "gpu", inputs: [], timeLimitMinutes: null }));
  });

  it("gives the reason and no button for a job the workbench cannot save", async () => {
    setup("job-water");
    await userEvent.click(await screen.findByRole("tab", { name: "Export" }));
    expect(await screen.findByText(/cannot save this job as a script: the demonstration target wrote stand-in values/)).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Open as a script job" })).toBeNull();
  });
});
