import { describe, expect, it } from "vitest";
import type { TargetOut } from "../api/types";
import { serviceView, targetView } from "./connection";

const local: TargetOut = { name: "local", available: true, unavailable_reason: null, running: 1,
  queued: 2, checked_at: "2026-11-24T20:00:00", checking: false, config: { name: "local", kind: "local-docker", max_concurrent: 1, cpus_per_job: null,
    gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024, engine: "real", remote: null },
  connection: null, image: null, automation_guard: null };
const at = new Date(2026, 10, 24, 20, 5, 9).getTime();

describe("the connection-state display", () => {
  it("gives every state its own icon and label, so that colour is never the only signal", () => {
    const views = [serviceView("open", at), serviceView("connecting", null),
      serviceView("retrying", at), serviceView("signed-out", at), targetView(local, "open", at),
      targetView({ ...local, running: 0 }, "open", at), targetView({ ...local, available: false }, "open", at),
      targetView(local, "retrying", at)];
    expect(views.every((v) => v.label.length > 0 && v.tooltip.length > 0)).toBe(true);
    // Each tone always comes with the same icon shape, and no two states share a label.
    const iconsByTone = new Map<string, Set<string>>();
    for (const v of views) iconsByTone.set(v.tone, (iconsByTone.get(v.tone) ?? new Set()).add(v.icon));
    expect(Object.fromEntries([...iconsByTone].map(([tone, icons]) => [tone, [...icons].sort()])))
      .toEqual({ ok: ["check"], busy: ["sync"], warning: ["alert", "sync"], error: ["cross", "key"] });
    expect(new Set(views.map((v) => v.label)).size).toBe(views.length);
  });

  it("says that jobs keep running while the link to the service is down", () => {
    expect(serviceView("retrying", at, at).tooltip).toBe("The window lost its link to the workbench " +
      "service and retries every few seconds. Jobs keep running, and no job is marked failed " +
      "because of this. The states shown were last confirmed at 20:05:09. If the service " +
      "stopped, start it with qcw service start.");
  });

  it("says that a target has not been checked yet, and never that it is available", () => {
    const view = targetView({ ...local, available: null, running: 0, queued: 2, checked_at: null }, "open", at);
    expect([view.tone, view.icon, view.label]).toEqual(["warning", "alert", "Not checked yet"]);
    expect(view.tooltip).toBe("The workbench has not yet checked whether target local can start jobs. " +
      "Queued jobs wait for the check, and no job is marked failed because of this. " +
      "0 running and 2 queued; at most 1 at once.");
  });

  it("names the reason a target is unavailable and what happens to its jobs", () => {
    const view = targetView({ ...local, available: false,
      unavailable_reason: "Docker Desktop is not running" }, "open", at);
    expect([view.tone, view.icon, view.label]).toEqual(["error", "cross", "Unavailable"]);
    expect(view.tooltip).toBe("Docker Desktop is not running. Queued jobs wait, and running jobs " +
      "keep their last known state until the target can be reached again; no job is marked " +
      "failed because of this. 1 running and 2 queued; at most 1 at once.");
  });

  it("shows the date with the time of the last check when it was not today", () => {
    const tomorrow = at + 24 * 3600 * 1000;
    expect(serviceView("retrying", at, tomorrow).tooltip).toContain("last confirmed at 2026-11-24 20:05:09.");
    expect(targetView(local, "retrying", at, tomorrow).tooltip).toContain("from 2026-11-24 20:05:09.");
  });

  it("shows a target as unknown, with the last check, while the service cannot be reached", () => {
    expect(targetView(local, "retrying", at, at)).toMatchObject({ tone: "warning", label: "Unknown",
      tooltip: "The window cannot reach the workbench service, so the state of target local is " +
        "shown as last known, from 20:05:09." });
  });

  it("shows a target's last known state with checking and the time of the last check", () => {
    const checking = { ...local, checking: true, checked_at: new Date(2026, 10, 24, 20, 3, 0).toISOString() };
    const view = targetView(checking, "open", at, at);
    expect([view.tone, view.icon, view.label]).toEqual(["busy", "sync", "Running, checking…"]);
    expect(view.tooltip).toBe("The workbench is checking target local now. The state shown is from the check " +
      "at 20:03:00 and updates here when the check ends; no job is marked failed because of this. " +
      "Target local can start jobs. 1 running and 2 queued; at most 1 at once.");
    const down = targetView({ ...checking, available: false, unavailable_reason: "Docker Desktop is not running" },
      "open", at, at);
    expect([down.tone, down.icon, down.label]).toEqual(["error", "cross", "Unavailable, checking…"]);
    expect(down.tooltip).toContain("from the check at 20:03:00");
    expect(down.tooltip).toContain("Docker Desktop is not running. Queued jobs wait");
  });

  it("says a target that was never checked is being checked, and shows no job as failed", () => {
    const view = targetView({ ...local, checking: true, checked_at: null }, "open", at, at);
    expect([view.tone, view.icon, view.label]).toEqual(["busy", "sync", "Checking…"]);
    expect(view.tooltip).toBe("The workbench has not yet had an answer from target local and is checking it " +
      "now. The state shown here updates when the check ends. Queued jobs wait, and no job is marked failed " +
      "because of this.");
  });

  it("shows a target as unknown while the service link is down, even when a check was under way", () => {
    expect(targetView({ ...local, checking: true }, "retrying", at, at).label).toBe("Unknown");
  });

  it("tells a signed-out browser to run qcw open", () => {
    expect(serviceView("signed-out", null).tooltip).toMatch(/Run qcw open in a terminal/);
  });
});

function remote(summary: NonNullable<TargetOut["connection"]>["summary"]): TargetOut {
  return {
    name: "hpc", available: true, unavailable_reason: null, running: 1, queued: 0,
    checked_at: "2026-11-25T10:00:00Z", checking: false,
    config: { name: "hpc", kind: "slurm", engine: "stub", max_concurrent: 4, cpus_per_job: 8,
      gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024, remote: null },
    image: null, automation_guard: null,
    connection: { interactive: "closed", automation: "not_configured", summary, message: "M.",
      connected_since: null, last_error: null, automation_error: null,
      last_checked_at: "2026-11-25T10:00:00Z", next_check_at: null, waiting_prompts: 0,
      facts: null, host_key_fingerprints: [], login_pod: null },
  };
}

describe("remote targets in the connection-state display", () => {
  it.each([
    ["connected", "ok", "check", "Connected"],
    ["automation_only", "warning", "sync", "Automation host only"],
    ["connecting", "busy", "sync", "Connecting"],
    ["waiting_for_you", "warning", "key", "Login needed"],
    ["waiting_for_capacity", "busy", "sync", "Waiting for login pod capacity"],
    ["disconnected", "error", "cross", "Disconnected"],
  ] as const)("a %s target shows the %s tone, the %s icon and the label %s", (summary, tone, icon, label) => {
    const view = targetView(remote(summary), "open", null);
    expect([view.tone, view.icon, view.label]).toEqual([tone, icon, label]);
  });

  it("puts the service's message and the last check time in the tooltip", () => {
    const view = targetView(remote("disconnected"), "open", null);
    expect(view.tooltip.startsWith("M. Jobs were last checked at ")).toBe(true);
    expect(view.tooltip.endsWith("If the connection drops, your jobs keep running there; the workbench checks them again when it reconnects.")).toBe(true);
  });

  it("shows a target that has never connected as Disconnected at once, even before its first check", () => {
    const fresh = { ...remote("disconnected"), available: null, checked_at: null, checking: true };
    const view = targetView(fresh, "open", null);
    expect([view.tone, view.label]).toEqual(["error", "Disconnected"]);
  });

  it("adds one sentence about an outdated guard script to the tooltip, naming the automation host", () => {
    const base = remote("automation_only");
    const outdated: TargetOut = { ...base, config: { ...base.config, remote: { host: "login.hpc.example",
      automation: { host: "robot.hpc.example" } } as unknown as NonNullable<TargetOut["config"]["remote"]> },
      automation_guard: { installed_version: 1, required_version: 2, outdated: true, message: "M." } };
    const view = targetView(outdated, "open", null);
    expect(view.tooltip).toContain("The guard script on robot.hpc.example is outdated, so the workbench cannot read progress there; see Targets and queues.");
    expect(targetView(base, "open", null).tooltip).not.toContain("guard script");
  });
});

describe("the demonstration target's chip", () => {
  it("reads Target stub · stand-in values and says the results are stand-in values", () => {
    const stub = { ...local, name: "stub", running: 0, config: { ...local.config, name: "stub", kind: "stub" as const } };
    const view = targetView(stub, "open", Date.parse("2026-11-24T20:00:00Z"));
    expect([view.name, view.label]).toEqual(["Target stub", "stand-in values"]);
    expect(view.tooltip).toMatch(/^This service runs with the demonstration target, whose results are stand-in values\. /);
  });
});
