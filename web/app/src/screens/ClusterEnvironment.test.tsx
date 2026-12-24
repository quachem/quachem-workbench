import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DEMO_SETUP_COMMANDS, DEMO_UV_SETUP_COMMANDS, MockWorkbench, remoteSettings, slurmSettings } from "../api/mock/mockApi";
import type { TargetOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { ClusterEnvironment, HOW_IT_RUNS, SETUP_CHOICES, SETUP_QUESTION } from "./ClusterEnvironment";

/** A connected real-engine Slurm target with runtime cluster on the mock, checked once. */
async function connected(): Promise<{ api: MockWorkbench; target: TargetOut }> {
  const api = new MockWorkbench();
  await api.createTarget({ name: "cluster", kind: "slurm", engine: "real", max_concurrent: 2, cpus_per_job: 8,
    gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024,
    remote: remoteSettings("cluster.example.org", "clg_demo", slurmSettings()) });
  await api.connectTarget("cluster");
  for (const answer of [{ accept_host_key: true }, { responses: ["demo"] }, { responses: ["1"] }]) {
    const [prompt] = await api.authPrompts();
    if (prompt) await api.answerPrompt(prompt.prompt_id, answer);
  }
  return { api, target: await api.checkEnvironment("cluster") };
}

function show(api: MockWorkbench, target: TargetOut) {
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <ClusterEnvironment t={target} /></QueryClientProvider></ApiProvider>);
}

describe("the cluster software of a target", () => {
  it("asks in the developer's words before it sets up the environment", async () => {
    const { api, target } = await connected();
    show(api, target);
    expect(screen.getByText(SETUP_QUESTION).textContent).toBe(
      "Quachem would like to launch these modules in your home folder on the cluster. Do you want that? You can also run them manually.");
    expect(screen.getAllByRole("status")[0]!.textContent).toBe("/home/clg_demo/quachem/env does not exist yet.");
  });

  it("runs the setup over the login when the researcher says yes", async () => {
    const { api, target } = await connected();
    const setup = vi.spyOn(api, "setupEnvironment");
    show(api, target);
    await userEvent.setup().click(screen.getByRole("button", { name: "Yes" }));
    await waitFor(() => expect(setup).toHaveBeenCalledWith("cluster"));
  });

  it("shows the exact commands with the terminal instructions", async () => {
    const { api, target } = await connected();
    show(api, target);
    await userEvent.setup().click(screen.getByText("Show the commands"));
    expect(screen.getByText(/open a terminal on the cluster with/).textContent).toBe(
      "To run them yourself, open a terminal on the cluster with ssh clg_demo@cluster.example.org, paste these commands, then click Check again.");
    expect(screen.getByText(DEMO_SETUP_COMMANDS[0]!, { exact: false }).textContent).toBe(DEMO_SETUP_COMMANDS.join("\n"));
  });

  it("checks again when the researcher asks", async () => {
    const { api, target } = await connected();
    const check = vi.spyOn(api, "checkEnvironment");
    show(api, target);
    await userEvent.setup().click(screen.getByRole("button", { name: "Check again" }));
    await waitFor(() => expect(check).toHaveBeenCalledWith("cluster"));
  });

  it("saves an existing environment and checks it", async () => {
    const { api, target } = await connected();
    const patch = vi.spyOn(api, "patchTarget");
    const user = userEvent.setup();
    show(api, target);
    await user.click(screen.getByText("Use an existing environment"));
    const modules = screen.getByLabelText("Modules to load");
    await user.clear(modules);
    await user.type(modules, "python/3.12.4 scipy-stack");
    await user.type(screen.getByLabelText("Environment"), "/project/clg_demo/envs/pyscf");
    await user.click(screen.getByRole("radio", { name: "conda" }));
    await user.click(screen.getByRole("button", { name: "Save and check" }));
    await waitFor(() => expect(patch).toHaveBeenCalled());
    const remote = patch.mock.calls[0]![1].remote!;
    expect([remote.modules, remote.environment, remote.environment_kind]).toEqual(
      [["python/3.12.4", "scipy-stack"], "/project/clg_demo/envs/pyscf", "conda"]);
  });

  it("reads ready after the setup, with its limits and no setup offer", async () => {
    const { api } = await connected();
    const target = await api.setupEnvironment("cluster");
    show(api, target);
    expect(within(screen.getByRole("log", { name: "setup output" })).getByText(/\$ module load python\/3\.12\.4 scipy-stack/)).toBeTruthy();
    expect(screen.getAllByRole("status")[0]!.textContent).toBe("Ready: cluster software, PySCF 2.14.0.");
    expect(screen.queryByRole("button", { name: "Yes" })).toBeNull();
  });

  it("offers the cluster's packages by default and uv as the second choice, in the developer's words", async () => {
    const { api, target } = await connected();
    show(api, target);
    expect((screen.getByRole("radio", { name: /Use the cluster's packages\./ }) as HTMLInputElement).checked).toBe(true);
    expect(SETUP_CHOICES[1].hint).toBe("This downloads uv, its own Python and the engine's PySCF 2.15.1 from github.com and pypi.org into ~/quachem. You need it for r²SCAN-3c, ωB97X-3c, UV-Vis and NMR shifts when the cluster has PySCF 2.14.");
  });

  it("saves the uv choice with the rest of the remote settings", async () => {
    const { api, target } = await connected();
    const patch = vi.spyOn(api, "patchTarget");
    show(api, target);
    await userEvent.setup().click(screen.getByRole("radio", { name: /Use uv and the engine's packages\./ }));
    await waitFor(() => expect(patch).toHaveBeenCalled());
    const remote = patch.mock.calls[0]![1].remote!;
    expect([remote.setup, remote.host, remote.environment]).toEqual(["uv", "cluster.example.org", null]);
    expect((await api.targets()).find((t) => t.name === "cluster")!.environment!.setup_commands).toEqual(DEMO_UV_SETUP_COMMANDS);
  });

  it("reads not set up when the environment was made the other way", async () => {
    const { api, target } = await connected();
    await api.setupEnvironment("cluster");
    const switched = await api.patchTarget("cluster", { remote: { ...target.config.remote!, setup: "uv" } });
    show(api, switched);
    expect(screen.getAllByRole("status")[0]!.textContent).toBe(
      "/home/clg_demo/quachem/env was made from the cluster's packages. Set it up again to use uv.");
    expect(screen.getByText(SETUP_QUESTION)).toBeTruthy();
  });

  it("states the four steps of how it runs on the cluster", () => {
    expect(HOW_IT_RUNS).toHaveLength(4);
    expect(HOW_IT_RUNS[1]).toBe("It uses the cluster's own Python and PySCF modules. Everything it adds goes into one folder in your home directory, ~/quachem, and nothing is installed for other users.");
  });
});
