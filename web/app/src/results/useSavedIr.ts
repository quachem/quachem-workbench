// The researcher's IR data saved with a job (GET and PUT /jobs/{job_id}/ir-annotations). The record
// is read fresh when the IR tab opens, and a change is saved one second after the researcher's last
// edit, when the tab closes, and when the page is hidden, so no edit is dropped. Each save names the
// version it was based on; when another window or the command line saved in between, the service
// refuses it (409) and the tab shows the saved version instead.
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError } from "../api/port";
import type { WorkbenchApi } from "../api/port";
import type { IrAnnotations, IrAnnotationsIn, NmrAnnotationsIn, NmrAnnotationsOut, UvVisAnnotations, UvVisAnnotationsIn } from "../api/types";
import { useApi } from "../app/api-context";

export const SAVE_PAUSE_MS = 1000;

export type SaveState = { kind: "idle" } | { kind: "saving" } | { kind: "saved" } | { kind: "conflict" }
  | { kind: "failed"; message: string };

/** What the researcher reads about the saved data (IR data by default), or nothing before the first change. */
export function saveText(state: SaveState, noun = "IR data"): string {
  switch (state.kind) {
    case "idle": return "";
    case "saving": return "Saving…";
    case "saved": return "Saved with the job";
    case "conflict": return `Another window or the command line changed the ${noun} saved with this job, so the ` +
      "workbench shows the saved version. Repeat your change if you still want it.";
    case "failed": return `The workbench could not save the ${noun} with the job: ${state.message}`;
  }
}

export type IrChange = Omit<IrAnnotationsIn, "base_updated_at">;
export type UvVisChange = Omit<UvVisAnnotationsIn, "base_updated_at">;

/** The routes of one kind of saved record: the IR data and the UV-Vis data are read and saved the same way. */
interface RecordRoutes<R, C> {
  key: string;
  read: (api: WorkbenchApi, jobId: string) => Promise<R>;
  save: (api: WorkbenchApi, jobId: string, change: C, base: string | null, keepalive: boolean) => Promise<R>;
}

const IR_ROUTES: RecordRoutes<IrAnnotations, IrChange> = { key: "ir-annotations",
  read: (api, id) => api.irAnnotations(id),
  save: (api, id, change, base, keepalive) => api.saveIrAnnotations(id, { ...change, base_updated_at: base }, { keepalive }) };

const UV_VIS_ROUTES: RecordRoutes<UvVisAnnotations, UvVisChange> = { key: "uv-vis-annotations",
  read: (api, id) => api.uvVisAnnotations(id),
  save: (api, id, change, base, keepalive) => api.saveUvVisAnnotations(id, { ...change, base_updated_at: base }, { keepalive }) };

export type NmrChange = Omit<NmrAnnotationsIn, "base_updated_at">;

const NMR_ROUTES: RecordRoutes<NmrAnnotationsOut, NmrChange> = { key: "nmr-annotations",
  read: (api, id) => api.jobNmrAnnotations(id),
  save: (api, id, change, base) => api.saveJobNmrAnnotations(id, { ...change, base_updated_at: base }) };

/** The same for the NMR data (GET and PUT /jobs/{job_id}/nmr-annotations). */
export function useSavedNmr(jobId: string, apply: (record: NmrAnnotationsOut) => void) {
  return useSavedRecord(NMR_ROUTES, jobId, apply);
}

/**
 * Read the saved record once it is fetched after the tab opens and hand it to `apply`; save the
 * changes passed to `schedule`. `ready` is true once the record is read, or could not be read
 * (`readError` says why).
 */
export function useSavedIr(jobId: string, apply: (record: IrAnnotations) => void) {
  return useSavedRecord(IR_ROUTES, jobId, apply);
}

/** The same for the UV-Vis data (GET and PUT /jobs/{job_id}/uv-vis-annotations). */
export function useSavedUvVis(jobId: string, apply: (record: UvVisAnnotations) => void) {
  return useSavedRecord(UV_VIS_ROUTES, jobId, apply);
}

function useSavedRecord<R extends { updated_at?: string | null }, C>(routes: RecordRoutes<R, C>, jobId: string, apply: (record: R) => void) {
  const api = useApi();
  const client = useQueryClient();
  const saved = useQuery({ queryKey: [routes.key, jobId], queryFn: () => routes.read(api, jobId),
    refetchOnMount: "always", retry: false });
  const fresh = saved.isFetchedAfterMount;
  const applied = useRef(false);
  const base = useRef<string | null>(null);
  const pending = useRef<C | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const chain = useRef<Promise<void>>(Promise.resolve());
  const mounted = useRef(true);
  const applyRef = useRef(apply);
  applyRef.current = apply;
  const [state, setState] = useState<SaveState>({ kind: "idle" });

  useEffect(() => {
    if (fresh && saved.data && !applied.current) {
      applied.current = true;
      base.current = saved.data.updated_at ?? null;
      applyRef.current(saved.data);
    }
  }, [fresh, saved.data]);

  /** Send the pending change after any save already on its way, so each save names the version before it. */
  const flush = useCallback((keepalive = false) => {
    if (timer.current) { clearTimeout(timer.current); timer.current = null; }
    const change = pending.current;
    if (change === null) return;
    pending.current = null;
    const show = (s: SaveState) => { if (mounted.current) setState(s); };
    chain.current = chain.current.then(async () => {
      show({ kind: "saving" });
      try {
        const record = await routes.save(api, jobId, change, base.current, keepalive);
        base.current = record.updated_at ?? null;
        client.setQueryData([routes.key, jobId], record);
        show({ kind: "saved" });
      } catch (error) {
        if (error instanceof ApiError && error.status === 409) {
          const record = await routes.read(api, jobId).catch(() => null);
          if (record) {
            base.current = record.updated_at ?? null;
            client.setQueryData([routes.key, jobId], record);
            if (mounted.current) applyRef.current(record);
          }
          show({ kind: "conflict" });
        } else {
          show({ kind: "failed", message: (error as Error).message });
        }
      }
    });
  }, [api, client, jobId, routes]);

  useEffect(() => {
    mounted.current = true;
    const hide = () => flush(true);
    window.addEventListener("pagehide", hide);
    return () => {
      window.removeEventListener("pagehide", hide);
      mounted.current = false;
      flush(true); // the tab closes or the job changes: save what is pending now
    };
  }, [flush]);

  const schedule = (change: C) => {
    pending.current = change;
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => flush(), SAVE_PAUSE_MS);
  };
  const ready = fresh && (saved.isSuccess || saved.isError);
  return { ready, readError: saved.isError ? (saved.error as Error).message : null, state, schedule };
}
