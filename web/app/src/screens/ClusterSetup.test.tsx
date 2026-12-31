import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiProvider } from "../app/api-context";
import { LiveProvider } from "../live/LiveProvider";
import { ClusterSetupPanel, StartClusterSetup } from "./ClusterSetup";

async function openPanel() {
  const api = new MockWorkbench();
  await api.startClusterSetup({ name: "new", host: "new.example.org", port: 22, username: "alex", use_agent: true, use_ssh_config: true });
  for (const answer of [{ accept_host_key: true }, { responses: ["demo"] }, { responses: ["1"] }]) {
    await api.answerPrompt((await api.authPrompts())[0]!.prompt_id, answer);
  }
  const onSaved = vi.fn();
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><LiveProvider api={api}>
    <ClusterSetupPanel name="new" onSaved={onSaved} /></LiveProvider></QueryClientProvider></ApiProvider>);
  await screen.findByRole("heading", { name: "Proposed settings" });
  return { api, onSaved, user: userEvent.setup() };
}

async function choose(user: ReturnType<typeof userEvent.setup>, label: string, option: RegExp) {
  await user.click(screen.getByRole("combobox", { name: label }));
  await user.click(await screen.findByRole("option", { name: option }));
}

describe("setting up a cluster from its address", () => {
  it("sends the address and login and passes the new setup's name on", async () => {
    const api = new MockWorkbench();
    const start = vi.spyOn(api, "startClusterSetup");
    const onStarted = vi.fn();
    const user = userEvent.setup();
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <StartClusterSetup framed onStarted={onStarted} /></QueryClientProvider></ApiProvider>);
    await user.type(screen.getByLabelText("Name"), "new");
    await user.type(screen.getByLabelText("Address"), "new.example.org");
    await user.type(screen.getByLabelText("Your user name there"), "alex");
    await user.click(screen.getByRole("button", { name: "Connect and look" }));
    await waitFor(() => expect(onStarted).toHaveBeenCalledWith("new"));
    expect(start).toHaveBeenCalledWith(expect.objectContaining({ host: "new.example.org", username: "alex", port: 22 }));
  });

  it("sends an address that starts with https as the cluster's website, without SSH settings to fill in", async () => {
    const api = new MockWorkbench();
    const start = vi.spyOn(api, "startClusterSetup");
    const user = userEvent.setup();
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <StartClusterSetup framed /></QueryClientProvider></ApiProvider>);
    await user.type(screen.getByLabelText("Name"), "new");
    await user.type(screen.getByLabelText("Address"), "https://ondemand.example.org");
    await user.type(screen.getByLabelText("Your user name there"), "alex");
    expect(screen.queryByLabelText("Port")).toBeNull();
    await user.click(screen.getByRole("button", { name: "Connect and look" }));
    await waitFor(() => expect(start).toHaveBeenCalled());
    expect(start.mock.calls[0]![0]).toMatchObject({ portal_url: "https://ondemand.example.org", username: "alex" });
    expect(start.mock.calls[0]![0]).not.toHaveProperty("host");
  });

  it("does not save or test the cluster until the account to charge is chosen", async () => {
    const { api, onSaved, user } = await openPanel();
    expect((screen.getByRole("button", { name: "Save this cluster" }) as HTMLButtonElement).disabled).toBe(true);
    expect((screen.getByRole("button", { name: "Show the test job" }) as HTMLButtonElement).disabled).toBe(true);
    await choose(user, "Account to charge", /rrg-lee/);
    await user.click(screen.getByRole("button", { name: "Save this cluster" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalled());
    const target = (await api.targets()).find((t) => t.name === "new")!;
    expect(target.config.remote!.slurm!.account).toBe("rrg-lee");
  });

  it("shows the time limit and GPUs that follow from the chosen partition", async () => {
    const { user } = await openPanel();
    await choose(user, "Partition", /^gpu/);
    await waitFor(() => expect((screen.getByLabelText("Time limit per job") as HTMLInputElement).value).toBe("12:00:00"));
    expect((screen.getByLabelText("GPUs per job") as HTMLInputElement).value).toBe("1");
  });

  it("submits the test job only from the script on screen, and hides the script when a setting changes", async () => {
    const { api, user } = await openPanel();
    const submit = vi.spyOn(api, "submitClusterTest");
    await choose(user, "Account to charge", /def-lee/);
    await user.click(screen.getByRole("button", { name: "Show the test job" }));
    await screen.findByText(/--account=def-lee/);
    await choose(user, "Account to charge", /rrg-lee/);
    expect(screen.queryByRole("button", { name: "Submit the test job" })).toBeNull();
    await user.click(screen.getByRole("button", { name: "Show the test job" }));
    await screen.findByText(/--account=rrg-lee/);
    expect(submit).not.toHaveBeenCalled();
    await user.click(screen.getByRole("button", { name: "Submit the test job" }));
    await screen.findByText("Slurm accepted the test job, and it waits to start.");
    expect(submit.mock.calls[0]![1].settings).toEqual({ account: "rrg-lee" });
  });

  it("puts the next settings to try into the proposal after a refusal", async () => {
    const { api, user } = await openPanel();
    api.endClusterTest("new", { state: "refused", message: "Slurm did not accept this account with this partition.",
      slurm_message: "Invalid account", alternative: { text: "Try account rrg-lee.", changes: { account: "rrg-lee" } } });
    await user.click(await screen.findByRole("button", { name: "Try account rrg-lee." }));
    expect(within(screen.getByRole("combobox", { name: "Account to charge" })).getByText("rrg-lee")).toBeTruthy();
    expect(screen.getByText("Text for the cluster's support")).toBeTruthy();
  });
});
