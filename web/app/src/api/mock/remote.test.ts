import { describe, expect, it } from "vitest";
import type { LiveEvent } from "../port";
import { DEMO_DEVICE_URL, MockWorkbench } from "./mockApi";

function setup() {
  const clock = { t: Date.parse("2026-11-25T10:00:00Z"), now() { return this.t; } };
  const api = new MockWorkbench({ clock });
  const events: LiveEvent[] = [];
  api.subscribe((e) => events.push(e));
  return { api, events };
}

async function hpc(api: MockWorkbench) {
  return (await api.targets()).find((t) => t.name === "hpc")!;
}

describe("the mock's remote target", () => {
  it("starts disconnected and says what happens next", async () => {
    const { api } = setup();
    const target = await hpc(api);
    expect(target.connection?.summary).toBe("disconnected");
    expect(target.connection?.message).toBe("Not connected to hpc.example.org. Jobs keep " +
      "running there and show their last known state; connect to update them.");
  });

  it("logs in through a host-key prompt, a password prompt and a Duo prompt", async () => {
    const { api, events } = setup();
    await api.connectTarget("hpc");
    const kinds: string[] = [];
    for (let i = 0; i < 3; i++) {
      const [prompt] = await api.authPrompts();
      kinds.push(prompt!.kind + ":" + (prompt!.fields[0]?.text ?? ""));
      await api.answerPrompt(prompt!.prompt_id, prompt!.kind === "host_key"
        ? { accept_host_key: true } : { responses: ["demo"] });
    }
    expect(kinds).toEqual(["host_key:", "keyboard_interactive:Password: ",
      "keyboard_interactive:Passcode or option (1-1): "]);
    expect((await hpc(api)).connection?.summary).toBe("connected");
    expect(events.filter((e) => e.kind === "target").length).toBeGreaterThanOrEqual(4);
  });

  it("refuses an answer with the wrong number of fields", async () => {
    const { api } = setup();
    await api.connectTarget("hpc");
    const [hostKey] = await api.authPrompts();
    await api.answerPrompt(hostKey!.prompt_id, { accept_host_key: true });
    const [password] = await api.authPrompts();
    await expect(api.answerPrompt(password!.prompt_id, { responses: ["a", "b"] }))
      .rejects.toMatchObject({ status: 422 });
  });

  it("refusing the host key leaves the target disconnected with the reason", async () => {
    const { api } = setup();
    await api.connectTarget("hpc");
    const [hostKey] = await api.authPrompts();
    await api.answerPrompt(hostKey!.prompt_id, { accept_host_key: false });
    const c = (await hpc(api)).connection!;
    expect([c.summary, c.last_error]).toEqual(["disconnected", "You did not trust the host " +
      "key of hpc.example.org, so the workbench did not connect."]);
  });
});

describe("the mock's CILogon sign-in, as on a university cluster", () => {
  async function signIn(api: MockWorkbench, capacity: "granted" | "waiting" | "none") {
    api.demoLoginFlow("hpc", "cilogon", capacity);
    await api.connectTarget("hpc");
    const [hostKey] = await api.authPrompts();
    await api.answerPrompt(hostKey!.prompt_id, { accept_host_key: true });
    const [device] = await api.authPrompts();
    return device!;
  }

  it("asks for the device-code sign-in with its cilogon.org URL and no field", async () => {
    const { api } = setup();
    const device = await signIn(api, "granted");
    expect([device.kind, device.fields, device.device_url]).toEqual(["keyboard_interactive", [], DEMO_DEVICE_URL]);
    await api.answerPrompt(device.prompt_id, { responses: [] });
    expect((await hpc(api)).connection?.summary).toBe("connected");
  });

  it("waits for login pod capacity until Slurm finds room", async () => {
    const { api } = setup();
    const device = await signIn(api, "waiting");
    await api.answerPrompt(device.prompt_id, { responses: [] });
    const waiting = (await hpc(api)).connection!;
    expect([waiting.summary, waiting.login_pod]).toEqual(["waiting_for_capacity", "waiting"]);
    api.demoPodCapacity("hpc", "granted");
    expect((await hpc(api)).connection?.summary).toBe("connected");
  });

  it("ends with a retryable no-capacity error that never blames the sign-in", async () => {
    const { api } = setup();
    const device = await signIn(api, "none");
    await api.answerPrompt(device.prompt_id, { responses: [] });
    const c = (await hpc(api)).connection!;
    expect([c.summary, c.login_pod, c.last_error]).toEqual(["disconnected", "unavailable",
      "Your sign-in to hpc.example.org worked, but there is no login pod capacity now: no capacity " +
      "is available in Slurm partition 'login' (Slurm reason: Resources). This is not a problem with " +
      "your password or code. Connect again in a few minutes."]);
  });
});

describe("the mock's engine image of a new target", () => {
  it("is stand_in for the stub engine and missing for the real engine without an image", async () => {
    const { api } = setup();
    expect((await hpc(api)).image?.state).toBe("stand_in");
    await api.createTarget({ name: "real", kind: "slurm", engine: "real", max_concurrent: 2, cpus_per_job: 8,
      gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024,
      remote: (await hpc(api)).config.remote! });
    const real = (await api.targets()).find((t) => t.name === "real")!;
    expect([real.image?.state, real.image?.message]).toEqual(["missing",
      "No engine image yet. Build one with: qcw targets image build real"]);
  });
});

describe("the mock's engine image builds", () => {
  it("refuses a second build while one runs, and cancels it", async () => {
    const { api } = setup();
    await api.patchTarget("hpc", {});
    await api.createTarget({ name: "real", kind: "slurm", engine: "real", max_concurrent: 2, cpus_per_job: 8,
      gpu_devices: null, jobs_per_gpu: 1, run_windows: [], min_free_disk_mb: 1024,
      remote: (await hpc(api)).config.remote! });
    expect((await api.buildImage("real", { image: null, variant: "auto" })).image?.build_job).toBe("4242");
    await expect(api.buildImage("real", { image: null, variant: "auto" })).rejects.toMatchObject({ status: 409 });
    const cancelled = await api.cancelImageBuild("real");
    expect([cancelled.image?.state, cancelled.image?.message]).toEqual(["cancelled",
      "You cancelled the image build (Slurm job 4242) on hpc.example.org."]);
  });
});
