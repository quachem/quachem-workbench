// Keeps every screen current: job events from the service update the cached job at once and
// refresh the lists that contain it; a resync request, or a link that comes back, refreshes
// everything, so a screen never keeps showing a state the service has moved past.
import { useQueryClient, type QueryClient } from "@tanstack/react-query";
import { createContext, useContext, useEffect, useMemo, useSyncExternalStore, type ReactNode } from "react";
import { ApiError, type LiveEvent, type WorkbenchApi } from "../api/port";
import type { ClusterSetupOut, JobEntry, JobOut, TargetOut } from "../api/types";
import type { ServiceLink } from "./connection";

export interface LinkSnapshot {
  link: ServiceLink;
  /** When the window last heard from the service (ms since 1970), or null before the first time. */
  lastHeard: number | null;
}

export class LinkStore {
  private snapshot: LinkSnapshot = { link: "connecting", lastHeard: null };
  private listeners = new Set<() => void>();
  constructor(private readonly now: () => number = Date.now) {}
  get = (): LinkSnapshot => this.snapshot;
  subscribe = (listener: () => void): (() => void) => {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  };
  set(next: Partial<LinkSnapshot>): void {
    this.snapshot = { ...this.snapshot, ...next };
    for (const l of this.listeners) l();
  }
  heard(): void {
    this.set({ lastHeard: this.now() });
  }
}

const ENDED: readonly JobOut["state"][] = ["finished", "failed", "cancelled"];

/** Lists whose contents change when any job changes. */
export const LIST_KEYS = [["jobs"], ["approvals"], ["targets"], ["sets"], ["set"], ["service"], ["projects"], ["project"]] as const;

export function applyEvent(event: LiveEvent, client: QueryClient, store: LinkStore,
                           refreshLists: () => void): void {
  if (event.kind === "link") {
    const wasOpen = store.get().link === "open";
    store.set({ link: event.state });
    if (event.state === "open") {
      store.heard();
      if (!wasOpen) void client.invalidateQueries();
    }
    return;
  }
  store.heard();
  if (event.kind === "heard") return;
  if (event.kind === "resync") {
    void client.invalidateQueries();
    return;
  }
  if (event.kind === "target") {
    // The service pushes a target when its state changes or a check ends; put it into the
    // cached list at once, keeping the list in the service's order (by name).
    client.setQueryData<TargetOut[]>(["targets"], (cached) => {
      if (cached === undefined) return cached;
      const others = cached.filter((t) => t.name !== event.target.name);
      return [...others, event.target].sort((a, b) => a.name.localeCompare(b.name));
    });
    void client.invalidateQueries({ queryKey: ["service"] });
    // A target event follows every change of a remote login, so its prompts are read again.
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    return;
  }
  if (event.kind === "cluster-setup") {
    client.setQueryData<ClusterSetupOut[]>(["cluster-setups"], (cached) => cached &&
      [...cached.filter((s) => s.name !== event.setup.name), event.setup].sort((a, b) => a.name.localeCompare(b.name)));
    void client.invalidateQueries({ queryKey: ["cluster-setups"] });
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    return;
  }
  if (event.kind === "project") {
    // A rename changes the project's name on its jobs and job sets, so each cached job is read again.
    client.setQueryData(["project", event.project.project_id], event.project);
    void client.invalidateQueries({ queryKey: ["job"] });
    refreshLists();
    return;
  }
  if (event.kind === "progress") {
    // The job's own fields have not changed, so the cached job and every cached list that
    // holds it take the new progress in place, with no request to the service.
    const withProgress = (job: JobOut): JobOut =>
      job.job_id !== event.jobId || ENDED.includes(job.state) ? job : { ...job, progress: event.progress };
    // An item of the grouped list (GET /job-entries) holds a job or a set with its member jobs.
    // Both carry a kind, so an entry is told apart by its job field.
    const item = (x: JobOut | JobEntry): JobOut | JobEntry => !("job" in x) ? withProgress(x)
      : { ...x, job: x.job && withProgress(x.job), set: x.set && { ...x.set, members: x.set.members && x.set.members.map(withProgress) } };
    client.setQueryData<JobOut>(["job", event.jobId], (cached) => cached && withProgress(cached));
    for (const key of [["jobs"], ["set"]]) {
      client.setQueriesData<{ items?: (JobOut | JobEntry)[]; jobs?: JobOut[] }>({ queryKey: key }, (cached) =>
        cached?.items ? { ...cached, items: cached.items.map(item) }
          : cached?.jobs ? { ...cached, jobs: cached.jobs.map(withProgress) } : cached);
    }
    return;
  }
  client.setQueryData(["job", event.job.job_id], event.job);
  if (event.job.result_available) void client.invalidateQueries({ queryKey: ["result", event.job.job_id] });
  refreshLists();
}

/**
 * The service refuses a request from a browser it does not know with HTTP 401. When any query or
 * action fails that way, the connection shows "signed out", so the header never says Live while
 * actions fail. Returns a function that stops watching.
 */
export function watchSignedOut(client: QueryClient, store: LinkStore): () => void {
  const check = (error: unknown) => {
    if (error instanceof ApiError && error.status === 401 && store.get().link !== "signed-out") {
      store.set({ link: "signed-out" });
    }
  };
  const stopQueries = client.getQueryCache().subscribe((e) => {
    if (e.type === "updated" && e.action.type === "error") check(e.action.error);
  });
  const stopMutations = client.getMutationCache().subscribe((e) => {
    if (e.type === "updated" && e.action.type === "error") check(e.action.error);
  });
  return () => { stopQueries(); stopMutations(); };
}

const LinkContext = createContext<LinkStore | null>(null);

export function LiveProvider({ api, children, store }: { api: WorkbenchApi; children: ReactNode;
  store?: LinkStore }) {
  const client = useQueryClient();
  const links = useMemo(() => store ?? new LinkStore(), [store]);
  useEffect(() => {
    let pending: ReturnType<typeof setTimeout> | null = null;
    const refreshLists = () => {
      if (pending !== null) return;
      pending = setTimeout(() => {
        pending = null;
        for (const key of LIST_KEYS) void client.invalidateQueries({ queryKey: [...key] });
      }, 200);
    };
    const stop = api.subscribe((event) => applyEvent(event, client, links, refreshLists));
    const stopAuth = watchSignedOut(client, links);
    return () => {
      stop();
      stopAuth();
      if (pending !== null) clearTimeout(pending);
    };
  }, [api, client, links]);
  return <LinkContext.Provider value={links}>{children}</LinkContext.Provider>;
}

export function useLink(): LinkSnapshot {
  const store = useContext(LinkContext);
  if (store === null) throw new Error("useLink needs a LiveProvider");
  return useSyncExternalStore(store.subscribe, store.get);
}
