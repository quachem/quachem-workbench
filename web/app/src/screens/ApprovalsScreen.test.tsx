import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { createMemoryHistory, createRootRoute, createRoute, createRouter, Outlet, RouterProvider } from "@tanstack/react-router";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { ApprovalsScreen } from "./ApprovalsScreen";

function setup() {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
  const root = createRootRoute({ component: Outlet });
  const page = createRoute({ getParentRoute: () => root, path: "/approvals", component: ApprovalsScreen });
  const job = createRoute({ getParentRoute: () => root, path: "/jobs/$jobId", component: () => null });
  const router = createRouter({ routeTree: root.addChildren([page, job]),
    history: createMemoryHistory({ initialEntries: ["/approvals"] }) });
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <RouterProvider router={router} /></QueryClientProvider></ApiProvider>);
  return api;
}

describe("the approvals page", () => {
  it("shows who submitted a waiting job and why it waits, and approves it", async () => {
    const api = setup();
    const row = (await screen.findByText("large ester")).closest("tr")!;
    expect(within(row).getByText("claude-code")).toBeTruthy();
    expect(within(row).getByText("a molecule with 64 atoms is above the limit of 50 atoms")).toBeTruthy();
    await userEvent.setup().click(within(row).getByRole("button", { name: "Approve large ester" }));
    expect((await api.job("job-awaiting")).approval).toBe("approved");
  });

  it("asks for confirmation before rejecting, then cancels the job", async () => {
    const api = setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Reject large ester" }));
    expect((await api.job("job-awaiting")).state).toBe("queued");
    await user.click(screen.getByRole("button", { name: "Reject and cancel large ester" }));
    expect((await api.job("job-awaiting")).state).toBe("cancelled");
  });

  it("explains the refusal and refreshes the list when the job is no longer queued", async () => {
    const api = setup();
    await screen.findByText("large ester");
    await api.cancel("job-awaiting");
    await userEvent.setup().click(screen.getByRole("button", { name: "Approve large ester" }));
    const alert = await screen.findByRole("alert");
    expect(alert.textContent).toContain("job job-awaiting is not waiting for approval");
    expect(await screen.findByText("No job is waiting for approval.")).toBeTruthy();
  });
});

describe("a submission over the limits", () => {
  it("names each job's own reason, gives the submission's reason once and approves all three at once", async () => {
    const api = setup();
    await api.setApprovalLimits({ max_jobs_per_submission: 2, max_atoms: 5, targets_requiring_approval: [], scripts_from_cli: false });
    api.submitFromCommandLine("claude-code", [{ name: "big", atoms: 10 }, { name: "small", atoms: 3 }, { name: "tiny", atoms: 2 }]);
    const group = (await screen.findByText(/3 jobs from one submission/)).closest("tr")!;
    expect(group.textContent).toContain("the submission waits because 3 jobs in one submission is above the limit of 2");
    expect(within(screen.getByText("big").closest("tr")!).getByText("a molecule with 10 atoms is above the limit of 5 atoms")).toBeTruthy();
    expect(within(screen.getByText("small").closest("tr")!).queryByText(/10 atoms/)).toBeNull();
    await userEvent.setup().click(within(group).getByRole("button", { name: "Approve all 3 from this submission" }));
    const jobs = (await api.jobs({ project: "prj-teaching" })).items.filter((j) => ["big", "small", "tiny"].includes(j.name));
    expect(jobs.map((j) => j.approval)).toEqual(["approved", "approved", "approved"]);
  });
});

describe("an agent's script waiting for approval", () => {
  it("shows the whole script and its inputs above the job's row, and approves it", async () => {
    const api = setup();
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    const text = await screen.findByLabelText("The script agent_check.py", {}, { timeout: 3000 });
    expect(text.textContent).toContain('qcw.report_value("Answer", 42)');
    expect(screen.getByTestId("script-review").textContent).toContain("Input filesNone");
    const row = screen.getByText(job!.name, { selector: "a" }).closest("tr")!;
    expect(screen.getByText(/1 job from one submission/).textContent).toContain("a script submitted by 'claude-code' always needs your approval");
    const approve = within(row).getByRole("button", { name: `Approve ${job!.name}` });
    await userEvent.setup().click(approve);
    expect((await api.job(job!.job_id)).approval).toBe("approved");
  });
});

describe("don't ask again for scripts from my agents, on the Approvals screen", () => {
  it("approves the agent's script and turns the approval of agent scripts off", async () => {
    const api = setup();
    const approve = vi.spyOn(api, "approve");
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    const row = (await screen.findByText(job!.name, { selector: "a" })).closest("tr")!;
    const user = userEvent.setup();
    await user.click(await within(row).findByRole("checkbox", { name: "Don't ask again for scripts from my agents" }));
    await waitFor(() => expect((within(row).getByRole("button", { name: `Approve ${job!.name}` }) as HTMLButtonElement).disabled).toBe(false));
    await user.click(within(row).getByRole("button", { name: `Approve ${job!.name}` }));
    await waitFor(() => expect(approve).toHaveBeenCalledWith(job!.job_id, { stop_asking_for_agent_scripts: true }));
    expect((await api.job(job!.job_id)).approval).toBe("approved");
    expect((await api.service()).scripts.agent_script_approval).toBe("off");
  });

  it("shows the refusal and approves nothing when the administrator requires the approval", async () => {
    const api = setup();
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    const row = (await screen.findByText(job!.name, { selector: "a" })).closest("tr")!;
    const user = userEvent.setup();
    await user.click(await within(row).findByRole("checkbox", { name: "Don't ask again for scripts from my agents" }));
    api.policyForcesAgentApproval = true;
    await waitFor(() => expect((within(row).getByRole("button", { name: `Approve ${job!.name}` }) as HTMLButtonElement).disabled).toBe(false));
    await user.click(within(row).getByRole("button", { name: `Approve ${job!.name}` }));
    expect((await screen.findByRole("alert")).textContent).toContain("cannot be turned off");
    expect((await api.job(job!.job_id)).approval).toBe("pending");
  });

  it("does not offer it while the administrator requires the approval", async () => {
    const api = setup();
    api.policyForcesAgentApproval = true;
    const { jobs: [job] } = api.submitScriptFromCommandLine("claude-code");
    const row = (await screen.findByText(job!.name, { selector: "a" })).closest("tr")!;
    await screen.findByLabelText("The script agent_check.py");
    expect(within(row).queryByRole("checkbox", { name: "Don't ask again for scripts from my agents" })).toBeNull();
  });
});

describe("the approval limit for scripts from the command line", () => {
  it("saves Every script from the command line needs approval with the limits", async () => {
    const api = setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("checkbox", { name: "Every script from the command line needs approval" }));
    await user.click(screen.getByRole("button", { name: "Save the limits" }));
    await waitFor(async () => expect((await api.settings()).approval.scripts_from_cli).toBe(true));
  });
});
