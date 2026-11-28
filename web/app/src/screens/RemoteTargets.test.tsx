import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench, podMessage } from "../api/mock/mockApi";
import type { TargetOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { AddRemoteTarget, DELAYED_HANDOVER_CAVEATS, emptyRemote, ExternalSteps, GUIDE_URL, GuardWarning, remoteProblems, RemotePanel, toConfig } from "./RemoteTargets";

describe("the remote-target form", () => {
  it("names a port outside 1 to 65535 as a problem", () => {
    expect(remoteProblems({ ...emptyRemote("ssh"), name: "w", host: "h", username: "u", remote_root: "/a", port: 70000 }))
      .toContain("The port is a whole number from 1 to 65535; SSH uses 22.");
  });

  it("passes the saved target to onSaved", async () => {
    const onSaved = vi.fn();
    const user = userEvent.setup();
    render(<ApiProvider api={new MockWorkbench()}><QueryClientProvider client={new QueryClient()}>
      <AddRemoteTarget framed onSaved={onSaved} /></QueryClientProvider></ApiProvider>);
    await user.type(screen.getByLabelText(/^Name/), "cluster-b");
    await user.type(screen.getByLabelText(/^Host/), "login.example.org");
    await user.type(screen.getByLabelText(/^Your user name there/), "you");
    await user.type(screen.getByLabelText(/^The workbench's folder there/), "/home/you/qcw");
    await user.click(screen.getByRole("button", { name: "Add target" }));
    await waitFor(() => expect(onSaved).toHaveBeenCalledWith(expect.objectContaining({ name: "cluster-b" })));
    expect(screen.queryByRole("heading", { name: "Add a remote target" })).toBeNull();
  });

  it("accepts a complete Slurm target", () => {
    expect(remoteProblems({ ...emptyRemote("slurm"), name: "hpc", host: "hpc.example.org",
      username: "clg_x", remote_root: "/home/clg_x/scratch/qcw", time_limit: "24:00:00" })).toEqual([]);
  });

  it("names each problem the service would refuse", () => {
    expect(remoteProblems({ ...emptyRemote("slurm"), name: "HPC", host: "user@hpc",
      username: "", remote_root: "~/qcw", time_limit: "12h", poll_seconds: 30, cpus_per_job: 0 })).toEqual([
      "The name uses lower-case letters, digits, - and _, and starts with a letter or digit.",
      "The host is a name or an address, without spaces or a user part.",
      "Give your user name on the remote machine.",
      "Give the workbench's folder on the remote machine as an absolute path of plain names, for example /home/you/scratch/qcw.",
      "Write the time limit as sbatch does, for example 24:00:00 or 2-00:00:00.",
      "The workbench checks a remote target at most every 120 seconds.",
      "Give the CPUs each job asks Slurm for, at least 1."]);
  });

  it("states the caveat of each handover choice in the same words as the service", () => {
    expect(DELAYED_HANDOVER_CAVEATS.early).toContain("starts even if this computer is off or asleep");
    expect(DELAYED_HANDOVER_CAVEATS.at_start).toContain("must be on, awake and running the workbench");
  });

  it("builds the target settings the service takes", () => {
    const config = toConfig({ ...emptyRemote("slurm"), name: "hpc", host: "hpc.example.org", username: "clg_x",
      remote_root: "/home/clg_x/qcw", partition: "compute", modules: "apptainer/1.4.5", delayed_handover: "at_start" });
    expect([config.kind, config.cpus_per_job, config.remote?.runtime, config.remote?.modules,
      config.remote?.slurm?.partition, config.remote?.slurm?.delayed_handover]).toEqual(
      ["slurm", 8, "apptainer", ["apptainer/1.4.5"], "compute", "at_start"]);
  });
});

function panel(target: TargetOut) {
  const api = new MockWorkbench();
  const connect = vi.spyOn(api, "connectTarget");
  const disconnect = vi.spyOn(api, "disconnectTarget");
  render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
    <RemotePanel t={target} /></QueryClientProvider></ApiProvider>);
  return { connect, disconnect };
}

async function hpc(patch: Partial<NonNullable<TargetOut["connection"]>>): Promise<TargetOut> {
  const target = (await new MockWorkbench().targets()).find((t) => t.name === "hpc")!;
  return { ...target, connection: { ...target.connection!, ...patch } };
}

describe("a remote target's connection", () => {
  it("shows the wait for login pod capacity and lets the researcher stop waiting", async () => {
    const message = podMessage("hpc.example.org", "waiting");
    const { disconnect } = panel(await hpc({ interactive: "connecting", summary: "waiting_for_capacity",
      login_pod: "waiting", message }));
    expect(screen.getByRole("status").textContent).toBe(message);
    fireEvent.click(screen.getByRole("button", { name: "Stop waiting" }));
    await vi.waitFor(() => expect(disconnect).toHaveBeenCalledWith("hpc"));
  });

  it("shows no login pod capacity as a retryable state, not a failed sign-in", async () => {
    const error = podMessage("hpc.example.org", "unavailable");
    const { connect } = panel(await hpc({ login_pod: "unavailable", last_error: error }));
    expect(screen.getByText("No login pod capacity right now.")).toBeTruthy();
    expect(screen.getByText(error)).toBeTruthy();
    expect(screen.queryByText(/Last error/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Connect again" }));
    await vi.waitFor(() => expect(connect).toHaveBeenCalledWith("hpc"));
  });

  it("names the delayed-handover choice of a Slurm target with its caveat", async () => {
    panel(await hpc({}));
    expect(screen.getByText(DELAYED_HANDOVER_CAVEATS.early)).toBeTruthy();
  });
});

describe("an outdated automation guard", () => {
  const guard = { installed_version: 1, required_version: 2, outdated: true,
    message: "The automation host robot.hpc.example of target hpc refused the workbench's progress read." };

  it("names the host, the versions, the command that reinstalls the guard and the guide", () => {
    render(<GuardWarning name="hpc" host="robot.hpc.example" guard={guard} />);
    const note = screen.getByRole("status");
    expect(note.textContent).toBe(
      "The automation guard on robot.hpc.example is out of date: version 1 is installed and this " +
      "workbench needs version 2. It refused the progress read, so job progress shows only while you are " +
      "logged in; jobs are not affected. While logged in, reinstall it with qcw targets automation guard hpc " +
      "(see docs/guides/alliance-automation-node.md). If the cluster's support reviewed the script, send them the new copy.");
    expect(within(note).getByText("qcw targets automation guard hpc").tagName).toBe("CODE");
  });

  it("shows nothing while the guard is current", () => {
    const { container } = render(<GuardWarning name="hpc" host="robot.hpc.example" guard={null} />);
    expect(container.textContent).toBe("");
  });
});

describe("the steps outside the workbench", () => {
  it("shows the authorized_keys line to copy and links the guide in a new tab", async () => {
    const target = await hpc({});
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", { value: { writeText }, configurable: true });
    const line = 'restrict,from="203.0.113.*",command="/home/u/bin/qcw-remote-guard /home/u u" ssh-ed25519 AAAA';
    render(<ExternalSteps t={target} setup={{ authorized_keys_line: line, fingerprint: "f", guard_installed: false,
      guard_path: "/g", key_path: "/k", public_key: "ssh-ed25519 AAAA" }} />);
    expect(screen.getByText(line)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Copy the authorized_keys line" }));
    await vi.waitFor(() => expect(writeText).toHaveBeenCalledWith(line));
    const guide = screen.getByRole("link", { name: "automation host setup guide" });
    expect([guide.getAttribute("href"), guide.getAttribute("target")]).toEqual([GUIDE_URL, "_blank"]);
  });
});
