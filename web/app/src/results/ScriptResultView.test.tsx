// A script job's page against the mock: the trust label, the reported values, files, log, script and provenance,
// a failed script, a structure a new job cannot start from, and the approval of an agent's script.
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import type { JobOut, ScriptResultOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { JobPage } from "../screens/JobScreen";
import { clearHandedStructure, handedStructure } from "../submit/handoff";
import { downloadBlob } from "../ui/download";
import { ScriptResultView, structureProblems } from "./ScriptResultView";

vi.mock("../ui/download", async (original) => ({ ...(await original<typeof import("../ui/download")>()), downloadBlob: vi.fn() }));

const NINE = Date.parse("2026-11-24T09:00:00Z");

function routed(element: () => React.ReactNode, at: string, mock: MockWorkbench) {
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: element });
  const others = ["/sets/$setId", "/projects/$projectId", "/submit", "/projects"].map((path) =>
    createRoute({ getParentRoute: () => root, path, component: () => <p>Another page</p> }));
  const router = createRouter({ routeTree: root.addChildren([page, ...others]), history: createMemoryHistory({ initialEntries: [at] }) });
  render(<ApiProvider api={mock}><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    <LiveProvider api={mock}><RouterProvider router={router} /></LiveProvider></QueryClientProvider></ApiProvider>);
  return router;
}

function jobPage(jobId: string, mock = new MockWorkbench({ clock: { now: () => NINE } })) {
  const router = routed(function Route() { return <JobPage jobId={jobId} />; }, `/jobs/${jobId}`, mock);
  return { mock, router };
}

afterEach(() => clearHandedStructure());

describe("a finished script job's page", () => {
  it("shows the trust label and the unvalidated note under the job's title", async () => {
    jobPage("job-script-scan");
    expect((await screen.findByTestId("trust-label")).textContent).toBe("Computed by your script");
    expect(screen.getByRole("note", { name: "Unvalidated" }).textContent).toBe("Your own scripts are unvalidated. Please check your work.");
    expect(screen.getByText("Script: water_angle_scan.py")).toBeTruthy();
  });

  it("lists the reported energies in hartree and in kJ/mol relative to the lowest", async () => {
    jobPage("job-script-scan");
    const table = await screen.findByRole("table", { name: "Reported energies" });
    const rows = within(table).getAllByRole("row").map((r) => within(r).queryAllByRole("cell").map((c) => c.textContent));
    expect(rows.slice(1)).toEqual([
      ["Angle 104.5 degrees", "HF/def2-SVP", "-75.9609839871", "0.00"],
      ["Angle 110 degrees", "HF/def2-SVP", "-75.9597112034", "+3.34"]]);
  });

  it("hands a reported structure to a new job in the same project", async () => {
    const { router } = jobPage("job-script-scan");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Use in a new job" }));
    const handed = handedStructure()!;
    expect([handed.name, handed.kind, handed.charge, handed.text.split("\n")[0]]).toEqual(["Lowest-energy angle", "xyz", "0", "3"]);
    await waitFor(() => expect(router.state.location.href).toBe("/submit?project=prj-teaching"));
  });

  it("lists the files with their sizes and hashes, the log last, and downloads one", async () => {
    const { mock } = jobPage("job-script-scan");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("tab", { name: "Files" }));
    const table = await screen.findByRole("table", { name: "Files the script wrote" });
    const rows = within(table).getAllByRole("row").slice(1).map((r) => within(r).getAllByRole("cell").slice(0, 2).map((c) => c.textContent));
    expect(rows).toEqual([["scan.csv", "69 bytes"], ["notes/summary.txt", "35 bytes"], ["script.log", "76 bytes"]]);
    const file = vi.spyOn(mock, "jobFile");
    await user.click(screen.getByRole("button", { name: "Download notes/summary.txt" }));
    await waitFor(() => expect(downloadBlob).toHaveBeenCalledWith("summary.txt", expect.any(Blob)));
    expect(file).toHaveBeenCalledWith("job-script-scan", "notes/summary.txt");
  });

  it("shows the script's log", async () => {
    jobPage("job-script-scan");
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Log" }));
    expect((await screen.findByLabelText("The script's log")).textContent).toBe(
      "converged SCF energy = -75.9609839871\nconverged SCF energy = -75.9597112034");
  });

  it("shows the whole script with line numbers, its SHA-256 and its input file", async () => {
    const { mock } = jobPage("job-script-scan");
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Script" }));
    const text = await screen.findByLabelText("The script water_angle_scan.py");
    const script = await mock.jobScript("job-script-scan");
    expect(text.textContent).toBe(script.text.replace(/\n$/, "").split("\n").map((l, i) => `${i + 1}${l}`).join(""));
    const review = screen.getByTestId("script-review");
    expect(review.textContent).toContain(script.sha256);
    expect(review.textContent).toContain("angles.csv, 12 bytes");
  });

  it("keeps the Python packages folded in the provenance", async () => {
    jobPage("job-script-scan");
    await userEvent.setup().click(await screen.findByRole("tab", { name: "Provenance" }));
    expect(await screen.findByText("1 packages")).toBeTruthy();
    expect(screen.getByText("None: the script ran without network access")).toBeTruthy();
  });

  it("offers only the Script tab while the script runs", async () => {
    jobPage("job-script-running");
    await screen.findByTestId("trust-label");
    expect(screen.getAllByRole("tab").map((t) => t.textContent)).toEqual(["Script"]);
  });
});

const FAILED: ScriptResultOut = { job_id: "job-f", kind: "script", trust_label: "Computed by your script", stand_in: false,
  unvalidated_notes: ["Your own scripts are unvalidated. Please check your work."],
  result: { result_id: "r-f", job_id: "job-f", kind: "script", schema_version: 1, status: "failed", exit_code: 1, warnings: [],
    failure: { reason: "script_exited_with_error", message: "the script exited with code 1", exit_code: 1,
      log_tail: ["Traceback (most recent call last):", "ZeroDivisionError: division by zero"] },
    reported: { energies: [], values: [{ label: "Steps done", value: 2, unit: null }],
      structures: [{ label: "Triplet methylene", elements: ["C", "H", "H"], charge: 0, multiplicity: 3,
        coordinates_angstrom: [[0, 0, 0], [1, 0, 0], [0, 1, 0]] }] },
    files: [],
    provenance: { workbench_version: "0.5.0", engine_versions: {}, python_packages: {}, python_version: "3.12.8",
      image: { reference: "qcw-engine:0.5.0", digest: "sha256:0" }, device: "cpu", gpu: null, gpu_mode: null, memory: null,
      script: { name: "bad.py", bytes: 10, sha256: "0" }, inputs: [], molecule_hash: null, time_limit_minutes: 60,
      target: "local", route: "interface", actor: null, network: "none", engine_patches: [],
      started_at: "2026-11-24T08:00:00Z", finished_at: "2026-11-24T08:01:00Z" } } };

describe("a failed script's result", () => {
  it("shows the exit code and the end of the log, and why a new job cannot start from its structure", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const job = { job_id: "job-f", name: "bad", project_id: "prj-teaching", kind: "script" } as JobOut;
    routed(() => <ScriptResultView job={job} out={FAILED} />, "/jobs/job-f", mock);
    const alert = await screen.findByRole("alert");
    expect(within(alert).getByText("The script failed: the script exited with code 1")).toBeTruthy();
    expect(within(alert).getByText("Exit code 1")).toBeTruthy();
    expect(within(alert).getByLabelText("The end of the script's log").textContent).toBe(
      "Traceback (most recent call last):\nZeroDivisionError: division by zero");
    expect(screen.getByTestId("trust-label").textContent).toBe("Computed by your script");
    expect(screen.getByText("A new job cannot start from this structure: open-shell molecules (multiplicity other than 1) are outside version 1.")).toBeTruthy();
    expect(screen.queryByRole("button", { name: "Use in a new job" })).toBeNull();
  });
});

describe("the reasons a reported structure cannot start a new job", () => {
  it("names an unknown element and an odd electron count", () => {
    expect(structureProblems({ elements: ["X", "H"], coordinates_angstrom: [[0, 0, 0], [1, 0, 0]], charge: 0, multiplicity: 1 }))
      .toEqual(["unknown element 'X'"]);
    expect(structureProblems({ elements: ["O", "H"], coordinates_angstrom: [[0, 0, 0], [1, 0, 0]], charge: 0, multiplicity: 1 }))
      .toEqual(["an odd number of electrons (9) cannot be closed-shell; check the charge"]);
    expect(structureProblems({ elements: ["O", "H"], coordinates_angstrom: [[0, 0, 0], [1, 0, 0]], charge: -1, multiplicity: 1 })).toEqual([]);
  });
});

describe("an agent's script waiting for approval on its job page", () => {
  it("shows the whole script above Approve, and approves it", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const { jobs: [job] } = mock.submitScriptFromCommandLine("claude-code");
    jobPage(job!.job_id, mock);
    const section = (await screen.findByRole("heading", { name: "Read the script before you approve it" })).closest("section")!;
    expect((await within(section).findByLabelText("The script agent_check.py")).textContent).toContain('qcw.report_value("Answer", 42)');
    const approve = within(section).getByRole("button", { name: `Approve ${job!.name}` });
    await waitFor(() => expect((approve as HTMLButtonElement).disabled).toBe(false));
    await userEvent.setup().click(approve);
    await waitFor(async () => expect((await mock.job(job!.job_id)).approval).toBe("approved"));
  });

  it("says a job ran without approval when the researcher had turned off the approval of agent scripts", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    await mock.setAgentScriptApproval(false);
    const { jobs: [job] } = mock.submitScriptFromCommandLine("claude-code");
    jobPage(job!.job_id, mock);
    expect((await screen.findByTestId("approval-skipped")).textContent).toBe(
      "Ran without approval: you turned off approval of agent scripts");
  });
});

describe("don't ask again for scripts from my agents, on the job page", () => {
  it("approves the agent's script and turns the approval of agent scripts off", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const approve = vi.spyOn(mock, "approve");
    const { jobs: [job] } = mock.submitScriptFromCommandLine("claude-code");
    jobPage(job!.job_id, mock);
    const section = (await screen.findByRole("heading", { name: "Read the script before you approve it" })).closest("section")!;
    const user = userEvent.setup();
    await user.click(await within(section).findByRole("checkbox", { name: "Don't ask again for scripts from my agents" }));
    const button = within(section).getByRole("button", { name: `Approve ${job!.name}` });
    await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));
    await user.click(button);
    await waitFor(() => expect(approve).toHaveBeenCalledWith(job!.job_id, { stop_asking_for_agent_scripts: true }));
    expect((await mock.service()).scripts.agent_script_approval).toBe("off");
  });

  it("shows the refusal when the administrator requires the approval", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    const { jobs: [job] } = mock.submitScriptFromCommandLine("claude-code");
    jobPage(job!.job_id, mock);
    const section = (await screen.findByRole("heading", { name: "Read the script before you approve it" })).closest("section")!;
    const user = userEvent.setup();
    await user.click(await within(section).findByRole("checkbox", { name: "Don't ask again for scripts from my agents" }));
    mock.policyForcesAgentApproval = true;
    const button = within(section).getByRole("button", { name: `Approve ${job!.name}` });
    await waitFor(() => expect((button as HTMLButtonElement).disabled).toBe(false));
    await user.click(button);
    expect((await within(section).findByRole("alert")).textContent).toContain("cannot be turned off");
    expect((await mock.job(job!.job_id)).approval).toBe("pending");
  });

  it("is not offered once the approval of agent scripts is off and the script waits as a command-line script", async () => {
    const mock = new MockWorkbench({ clock: { now: () => NINE } });
    await mock.setAgentScriptApproval(false);
    await mock.setApprovalLimits({ max_jobs_per_submission: 10, max_atoms: 50, targets_requiring_approval: [], scripts_from_cli: true });
    const { jobs: [job] } = mock.submitScriptFromCommandLine("claude-code");
    jobPage(job!.job_id, mock);
    await screen.findByLabelText("The script agent_check.py");
    expect(screen.getByRole("button", { name: `Approve ${job!.name}` })).toBeTruthy();
    expect(screen.queryByRole("checkbox", { name: "Don't ask again for scripts from my agents" })).toBeNull();
  });
});
