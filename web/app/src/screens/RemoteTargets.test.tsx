import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench, podMessage } from "../api/mock/mockApi";
import type { TargetOut } from "../api/types";
import { ApiProvider } from "../app/api-context";
import { AddRemoteTarget, AutomationSection, DELAYED_HANDOVER_CAVEATS, emptyRemote, ExternalSteps, GUIDE_URL, supportRequestText, GuardWarning, remoteProblems, RemotePanel, toConfig } from "./RemoteTargets";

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
    await user.type(screen.getByLabelText("Name"), "cluster-b");
    await user.type(screen.getByLabelText("Host"), "login.example.org");
    await user.type(screen.getByLabelText("Your user name there"), "you");
    await user.type(screen.getByLabelText("The workbench's folder there"), "/home/you/qcw");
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

  it("builds the target settings the service takes, with the cluster's own software by default", () => {
    const config = toConfig({ ...emptyRemote("slurm"), name: "hpc", host: "hpc.example.org", username: "clg_x",
      remote_root: "/home/clg_x/qcw", partition: "compute", modules: "python/3.12.4 scipy-stack", delayed_handover: "at_start" });
    expect([config.kind, config.cpus_per_job, config.remote?.runtime, config.remote?.modules, config.remote?.environment,
      config.remote?.slurm?.partition, config.remote?.slurm?.delayed_handover]).toEqual(
      ["slurm", 8, "cluster", ["python/3.12.4", "scipy-stack"], null, "compute", "at_start"]);
  });

  it("asks for 16G per job unless the memory is changed or left empty", () => {
    const base = { ...emptyRemote("slurm"), name: "hpc", host: "hpc.example.org", username: "clg_x", remote_root: "/home/clg_x/qcw" };
    expect(toConfig(base).remote?.slurm?.mem_per_job).toBe("16G");
    expect(toConfig({ ...base, mem_per_job: "32G" }).remote?.slurm?.mem_per_job).toBe("32G");
    expect(toConfig({ ...base, mem_per_job: " " }).remote?.slurm?.mem_per_job).toBeNull();
  });

  it("names a memory per job that sbatch would not take", () => {
    expect(remoteProblems({ ...emptyRemote("slurm"), name: "hpc", host: "hpc.example.org", username: "clg_x",
      remote_root: "/home/clg_x/qcw", mem_per_job: "16 GB" })).toEqual([
      "Write the memory per job as sbatch --mem does, for example 16G, or leave it empty."]);
  });

  it("offers the cluster's own software first and the engine image with Apptainer or Pyxis for a Slurm target", async () => {
    const api = new MockWorkbench();
    const create = vi.spyOn(api, "createTarget");
    const user = userEvent.setup();
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <AddRemoteTarget framed /></QueryClientProvider></ApiProvider>);
    const runtime = screen.getByRole("group", { name: "How jobs run" });
    const radios = within(runtime).getAllByRole("radio");
    expect(radios.map((r) => r.closest("label")?.textContent?.split(/Jobs load|For a/)[0])).toEqual([
      "The cluster's own software (recommended)",
      "Use the Quachem engine image (needs Apptainer or enroot), with Apptainer",
      "Use the Quachem engine image, with Pyxis and enroot"]);
    expect((radios[0] as HTMLInputElement).checked).toBe(true);
    await user.click(within(runtime).getByRole("radio", { name: /Pyxis and enroot/ }));
    await user.type(screen.getByLabelText("Name"), "pyxis");
    await user.type(screen.getByLabelText("Host"), "login.example.org");
    await user.type(screen.getByLabelText("Your user name there"), "you");
    await user.type(screen.getByLabelText("The workbench's folder there"), "/home/you/qcw");
    await user.click(screen.getByRole("button", { name: "Add target" }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create.mock.calls[0]?.[0].remote?.runtime).toBe("enroot");
  });

  it("offers the engine image variants and sends the choice", async () => {
    const api = new MockWorkbench();
    const create = vi.spyOn(api, "createTarget");
    const user = userEvent.setup();
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}>
      <AddRemoteTarget framed /></QueryClientProvider></ApiProvider>);
    expect(screen.queryByRole("group", { name: "Engine image" })).toBeNull();
    await user.click(screen.getByRole("radio", { name: /with Apptainer/ }));
    const image = screen.getByRole("group", { name: "Engine image" });
    expect(within(image).getAllByRole("radio").map((r) => (r as HTMLInputElement).checked)).toEqual([true, false, false, false, false]);
    await user.click(within(image).getByRole("radio", { name: /CPU with add-ons/ }));
    await user.type(screen.getByLabelText("Name"), "hpc2");
    await user.type(screen.getByLabelText("Host"), "login.example.org");
    await user.type(screen.getByLabelText("Your user name there"), "you");
    await user.type(screen.getByLabelText("The workbench's folder there"), "/home/you/qcw");
    await user.click(screen.getByRole("button", { name: "Add target" }));
    await waitFor(() => expect(create).toHaveBeenCalled());
    expect(create.mock.calls[0]?.[0].remote?.image_variant).toBe("cpu-full");
  });

  it("offers the workstation's own software, Docker and Apptainer for a workstation", async () => {
    const user = userEvent.setup();
    render(<ApiProvider api={new MockWorkbench()}><QueryClientProvider client={new QueryClient()}>
      <AddRemoteTarget framed /></QueryClientProvider></ApiProvider>);
    await user.click(screen.getByRole("radio", { name: "Linux workstation over SSH" }));
    const runtime = screen.getByRole("group", { name: "How jobs run" });
    expect(within(runtime).getAllByRole("radio").map((r) => r.closest("label")?.textContent?.split("Jobs load")[0]))
      .toEqual(["The workstation's own Python and PySCF", "The Quachem engine image with Docker",
        "The Quachem engine image with Apptainer"]);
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

  it("warns about a Slurm target whose jobs ask for no memory and names the command that sets it", async () => {
    const target = await hpc({});
    const slurm = { ...target.config.remote!.slurm!, mem_per_job: null };
    panel({ ...target, config: { ...target.config, remote: { ...target.config.remote!, slurm } } });
    const note = screen.getByRole("status");
    expect(note.textContent).toBe(
      "Jobs on this target ask Slurm for no memory, so each gets the cluster's default, which can be as little as " +
      "500 MB. Run qcw targets set hpc --mem 16G to set it.");
    expect(within(note).getByText("qcw targets set hpc --mem 16G").tagName).toBe("CODE");
  });

  it("shows the memory per job of a Slurm target without a warning", async () => {
    panel(await hpc({}));
    expect(screen.getByText("16G")).toBeTruthy();
    expect(screen.queryByText(/ask Slurm for no memory/)).toBeNull();
  });
});

describe("an outdated automation guard", () => {
  const guard = { installed_version: 1, required_version: 3, outdated: true,
    message: "The automation host robot.hpc.example of target hpc refused a command of this workbench." };

  it("names the host, says what the workbench cannot read, and names the button before the command", () => {
    render(<GuardWarning name="hpc" host="robot.hpc.example" guard={guard} />);
    const note = screen.getByRole("status");
    expect(note.textContent).toBe(
      "The guard script on robot.hpc.example is outdated, so the workbench cannot read progress or which jobs ran " +
      "out of memory there. Connect, then choose Install the guard script in the Automation host section, or run " +
      "qcw targets automation guard hpc.");
    expect(within(note).getByText("qcw targets automation guard hpc").tagName).toBe("CODE");
  });

  it("names only the out-of-memory reason for a guard of version 2", () => {
    render(<GuardWarning name="hpc" host="robot.hpc.example" guard={{ ...guard, installed_version: 2 }} />);
    expect(screen.getByRole("status").textContent).toContain("cannot read which jobs ran out of memory there.");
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
      guard_version: null, guard_path: "/g", key_path: "/k", public_key: "ssh-ed25519 AAAA" }} />);
    expect(screen.getByText(line)).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Copy the authorized_keys line" }));
    await vi.waitFor(() => expect(writeText).toHaveBeenCalledWith(line));
    const guide = screen.getByRole("link", { name: "automation host setup guide" });
    expect([guide.getAttribute("href"), guide.getAttribute("target")]).toEqual([GUIDE_URL, "_blank"]);
  });
});

describe("the request to the cluster's support", () => {
  const target = { name: "hpc", config: { remote: { host: "login.example.org", username: "u", remote_root: "/home/u/qcw",
    automation: { host: "robot.example.org", source_addresses: ["203.0.113.*"] } } } } as unknown as TargetOut;
  const key = 'restrict,from="203.0.113.*",command="/home/u/qcw/bin/qcw-remote-guard /home/u/qcw u" ssh-ed25519 AAAAtest';
  const setup = { authorized_keys_line: key, fingerprint: "f", guard_installed: true, guard_version: 2, guard_path: "/g", key_path: "/k", public_key: "ssh-ed25519 AAAAtest" };

  it("is the guide's text with the researcher's host, folder, user name, addresses and key line filled in", () => {
    expect(supportRequestText(target, setup)).toBe("I would like access to robot.example.org for unattended job management by Quachem Workbench, an open-source quantum-chemistry workbench (https://github.com/quachem/quachem-workbench). It runs on my workstation at 203.0.113.*, which has a fixed public address, and uses the Python SSH library asyncssh. The key below carries restrict, from=\"203.0.113.*\" and command=\"/home/u/qcw/bin/qcw-remote-guard /home/u/qcw u\". I attach qcw-remote-guard, a POSIX sh script that runs only the following commands and refuses every other one. To copy a job's input in, it runs mkdir -p and tar -xf - -C on a job folder /home/u/qcw/jobs/<job id>. To copy a job's results out, it runs tar -cf - -C /home/u/qcw/jobs/<job id> output qcw-state. To submit a job, it runs sbatch --parsable /home/u/qcw/jobs/<job id>/job.sh, or sbatch --parsable --begin=now+<seconds> /home/u/qcw/jobs/<job id>/job.sh for a job with a later start time. To follow my jobs, it runs squeue -u u -h -o %i:%j:%T:%r, sacct -j <ids> -n -P -o JobID,JobName,State,ExitCode,Reason (also with -X) and scontrol -o show job <id>. To change a waiting job, it runs scontrol update JobId=<id> StartTime=now, scontrol update JobId=<id> StartTime=now+<seconds> and scontrol update JobId=<id> Nice=<0 to 10000>. To cancel a job, it runs scancel <id>. To show a running job's progress, it runs tail -c +<byte offset> /home/u/qcw/jobs/<job id>/output/progress.jsonl. Alliance's Slurm wrapper does not allow tar or sacct, which is why I ask you to accept this script. The workbench checks my jobs no more often than every two minutes. Jobs and requests that carry an agent's actor label never use the automation node, and I run agents only with their label set. Public key: restrict,from=\"203.0.113.*\",command=\"/home/u/qcw/bin/qcw-remote-guard /home/u/qcw u\" ssh-ed25519 AAAAtest");
  });

  it("leaves the host and the addresses as blanks to fill in when the researcher has entered none", () => {
    const bare = { config: { remote: { username: "u", remote_root: "/home/u/qcw", automation: null } } } as unknown as TargetOut;
    const text = supportRequestText(bare, setup);
    expect([text.includes("access to robot.<cluster> for"), text.includes("It runs on my workstation at <address or range>,")]).toEqual([true, true]);
  });
});

describe("the automation host buttons report what they did", () => {
  const outcome = () => screen.findByRole("status", { name: "Result of the last action" });

  async function section() {
    const base = (await new MockWorkbench().targets()).find((x) => x.name === "hpc")!;
    const target: TargetOut = { ...base, config: { ...base.config, remote: { ...base.config.remote!, host: "127.0.0.1",
      automation: { host: "robot.hpc.example", port: 22, username: null, identity_file: "/k", source_addresses: ["127.0.0.1"], address_family: "any" } } },
      connection: { ...base.connection!, interactive: "open", automation: "idle", summary: "connected" } };
    const api = new MockWorkbench();
    render(<ApiProvider api={api}><QueryClientProvider client={new QueryClient()}><AutomationSection t={target} /></QueryClientProvider></ApiProvider>);
    return { api, target };
  }

  it("says the guard version it installed", async () => {
    const { api } = await section();
    vi.spyOn(api, "installGuard").mockResolvedValue({ authorized_keys_line: "l", fingerprint: "f", guard_installed: true,
      guard_version: 2, guard_path: "/g", key_path: "/k", public_key: "p" });
    fireEvent.click(screen.getByRole("button", { name: "Install the guard script" }));
    expect((await outcome()).textContent).toBe("Guard version 2 installed on 127.0.0.1.");
    expect(screen.getByRole("heading", { name: /Ask the cluster/ })).toBeTruthy();
  });

  it("says the automation host answered", async () => {
    const { api, target } = await section();
    vi.spyOn(api, "checkAutomation").mockResolvedValue({ ...target, connection: { ...target.connection!, automation: "open",
      automation_check: { started_at: "2026-11-27T10:00:00Z", finished_at: "2026-11-27T10:00:02Z", ok: true, error: null } } });
    fireEvent.click(screen.getByRole("button", { name: "Check the automation host" }));
    expect((await outcome()).textContent).toBe("The automation host robot.hpc.example answered.");
  });

  it("waits for this check's own outcome, not an earlier open session or an earlier outcome", async () => {
    const { api, target } = await section();
    const earlier = { started_at: "2026-11-27T09:00:00Z", finished_at: "2026-11-27T09:00:02Z", ok: true, error: null };
    const running = { started_at: "2026-11-27T10:00:00Z", finished_at: null, ok: null, error: null };
    const open = { ...target, connection: { ...target.connection!, automation: "open" as const } };
    vi.spyOn(api, "checkAutomation").mockResolvedValue({ ...open, connection: { ...open.connection, automation_check: running } });
    const poll = vi.spyOn(api, "targets")
      .mockResolvedValueOnce([{ ...open, connection: { ...open.connection, automation_check: earlier } }])
      .mockResolvedValue([{ ...open, connection: { ...open.connection, automation_check: { ...running, finished_at: "2026-11-27T10:00:04Z", ok: false,
        error: "squeue failed." } } }]);
    fireEvent.click(screen.getByRole("button", { name: "Check the automation host" }));
    expect((await screen.findByText(/did not answer/, {}, { timeout: 4000 })).textContent).toBe("The automation host robot.hpc.example did not answer: squeue failed.");
    expect(poll).toHaveBeenCalledTimes(2);
  });

  it("gives the reason when the automation host does not answer", async () => {
    const { api, target } = await section();
    vi.spyOn(api, "checkAutomation").mockResolvedValue({ ...target, connection: { ...target.connection!, automation: "failed",
      automation_check: { started_at: "2026-11-27T10:00:00Z", finished_at: "2026-11-27T10:00:02Z", ok: false, error: "The key was refused." } } });
    fireEvent.click(screen.getByRole("button", { name: "Check the automation host" }));
    expect((await outcome()).textContent).toBe("The automation host robot.hpc.example did not answer: The key was refused.");
  });
});
