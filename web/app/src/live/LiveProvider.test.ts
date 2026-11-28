import { QueryClient } from "@tanstack/react-query";
import { describe, expect, it, vi } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { ApiError } from "../api/port";
import type { ProgressOut } from "../api/types";
import { applyEvent, LinkStore, watchSignedOut } from "./LiveProvider";

const STEP_12: ProgressOut = { stage: "optimisation", step: 12, energy_hartree: -154.07312,
  energy_change_hartree: -2.1e-5, max_gradient_hartree_per_bohr: 3.4e-4, rms_gradient_hartree_per_bohr: 1.9e-4,
  thresholds: { energy_hartree: 1e-6, rms_gradient_hartree_per_bohr: 3e-4, max_gradient_hartree_per_bohr: 4.5e-4,
    rms_displacement_angstrom: 1.2e-3, max_displacement_angstrom: 1.8e-3 },
  at: "2026-11-24T08:59:30Z", summary: "optimisation step 12: energy -154.0731 hartree, down 2.1e-5; max gradient 3.4e-4",
  stage_index: 1, stage_count: 4, stage_started_at: "2026-11-24T08:58:27Z", job_started_at: "2026-11-24T08:58:27Z",
  energies_hartree: [-154.07, -154.0731], measured_at: "2026-11-24T08:59:35Z" };

describe("live updates", () => {
  it("shows signed out when any action fails with HTTP 401", async () => {
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    const store = new LinkStore();
    store.set({ link: "open" });
    const stop = watchSignedOut(client, store);
    await client.fetchQuery({ queryKey: ["x"], queryFn: () => Promise.reject(new ApiError(404, "no")) }).catch(() => {});
    expect(store.get().link).toBe("open");
    await client.fetchQuery({ queryKey: ["y"], queryFn: () => Promise.reject(new ApiError(401, "no")) }).catch(() => {});
    expect(store.get().link).toBe("signed-out");
    stop();
  });

  it("puts a job event's job into the cache and refreshes the lists", async () => {
    const client = new QueryClient();
    const store = new LinkStore(() => 1000);
    const refresh = vi.fn();
    const job = await new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } })
      .job("job-tonight");
    applyEvent({ kind: "job", id: "e1:9", job }, client, store, refresh);
    expect(client.getQueryData(["job", "job-tonight"])).toEqual(job);
    expect(refresh).toHaveBeenCalledOnce();
    expect(store.get().lastHeard).toBe(1000);
  });

  it("puts a target event's target into the cached targets without refreshing the job lists", async () => {
    const client = new QueryClient();
    const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    client.setQueryData(["targets"], await mock.targets());
    const refresh = vi.fn();
    const local = (await mock.targets()).find((t) => t.name === "local");
    applyEvent({ kind: "target", id: "e1:12", target: { ...local!, checking: true } }, client, new LinkStore(), refresh);
    const cached = client.getQueryData<{ name: string; checking: boolean }[]>(["targets"])!;
    expect(cached.map((t) => [t.name, t.checking])).toEqual([["hpc", false], ["local", true], ["stub", false]]);
    expect(refresh).not.toHaveBeenCalled();
  });

  it("adds a target the cache did not hold, in name order", async () => {
    const client = new QueryClient();
    const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const all = await mock.targets();
    const [local, stub] = ["local", "stub"].map((n) => all.find((t) => t.name === n));
    client.setQueryData(["targets"], [stub!]);
    applyEvent({ kind: "target", id: "e1:13", target: local! }, client, new LinkStore(), () => {});
    expect(client.getQueryData<{ name: string }[]>(["targets"])!.map((t) => t.name)).toEqual(["local", "stub"]);
  });

  it("puts a progress event's progress into the cached job and the cached job lists without fetching them", async () => {
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    const refresh = vi.fn();
    const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const job = await mock.job("job-running");
    const page = await mock.jobs({ limit: 200, offset: 0 });
    client.setQueryData(["job", "job-running"], { ...job, progress: null });
    client.setQueryData(["jobs", { offset: 0 }], { ...page, items: page.items.map((j) => ({ ...j, progress: null })) });
    applyEvent({ kind: "progress", id: "e1:14", jobId: "job-running", progress: STEP_12 }, client, new LinkStore(), refresh);
    expect(client.getQueryData<{ progress: unknown }>(["job", "job-running"])!.progress).toEqual(STEP_12);
    const listed = client.getQueryData<{ items: { job_id: string; progress: unknown }[] }>(["jobs", { offset: 0 }])!;
    expect(listed.items.find((j) => j.job_id === "job-running")!.progress).toEqual(STEP_12);
    expect(listed.items.filter((j) => j.progress !== null)).toHaveLength(1);
    expect(refresh).not.toHaveBeenCalled();
    expect(spy).not.toHaveBeenCalled();
  });

  it("ignores a progress event for a job whose cached state has ended", async () => {
    const client = new QueryClient();
    const mock = new MockWorkbench({ clock: { now: () => Date.parse("2026-11-24T09:00:00Z") } });
    const job = await mock.job("job-water");
    client.setQueryData(["job", "job-water"], job);
    applyEvent({ kind: "progress", id: "e1:15", jobId: "job-water", progress: STEP_12 }, client, new LinkStore(), () => {});
    expect(client.getQueryData<{ progress: unknown }>(["job", "job-water"])!.progress).toBeNull();
  });

  it("refreshes everything when the service asks for a resync", () => {
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    applyEvent({ kind: "resync" }, client, new LinkStore(), () => {});
    expect(spy).toHaveBeenCalledWith();
  });

  it("refreshes everything when the link comes back, and keeps the last time it was heard", () => {
    const client = new QueryClient();
    const spy = vi.spyOn(client, "invalidateQueries");
    let now = 1000;
    const store = new LinkStore(() => now);
    applyEvent({ kind: "link", state: "open" }, client, store, () => {});
    now = 5000;
    applyEvent({ kind: "link", state: "retrying" }, client, store, () => {});
    expect(store.get()).toEqual({ link: "retrying", lastHeard: 1000 });
    applyEvent({ kind: "link", state: "open" }, client, store, () => {});
    expect(spy).toHaveBeenCalledTimes(2);
    expect(store.get()).toEqual({ link: "open", lastHeard: 5000 });
  });
});
