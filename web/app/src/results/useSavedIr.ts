// The researcher's IR data saved with a job (GET and PUT /jobs/{job_id}/ir-annotations): read once
// when the IR tab opens, and saved again one second after the researcher's last change.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import type { IrAnnotations, IrAnnotationsIn } from "../api/types";
import { useApi } from "../app/api-context";

export const SAVE_PAUSE_MS = 1000;

export type SaveState = { kind: "idle" } | { kind: "saving" } | { kind: "saved" } | { kind: "failed"; message: string };

/** What the researcher reads about the saved IR data, or nothing before the first change. */
export function saveText(state: SaveState): string {
  switch (state.kind) {
    case "idle": return "";
    case "saving": return "Saving…";
    case "saved": return "Saved with the job";
    case "failed": return `The workbench could not save the IR data with the job: ${state.message}`;
  }
}

/**
 * Read the saved record and hand it to `onLoad` once, then save `body` whenever `schedule` is called,
 * one SAVE_PAUSE_MS after the last call.
 */
export function useSavedIr(jobId: string, onLoad: (record: IrAnnotations) => void) {
  const api = useApi();
  const saved = useQuery({ queryKey: ["ir-annotations", jobId], queryFn: () => api.irAnnotations(jobId) });
  const loaded = useRef(false);
  const [state, setState] = useState<SaveState>({ kind: "idle" });
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const save = useMutation({
    mutationFn: (body: IrAnnotationsIn) => api.saveIrAnnotations(jobId, body),
    onMutate: () => setState({ kind: "saving" }),
    onSuccess: () => setState({ kind: "saved" }),
    onError: (error) => setState({ kind: "failed", message: (error as Error).message }),
  });
  useEffect(() => {
    if (saved.data && !loaded.current) {
      loaded.current = true;
      onLoad(saved.data);
    }
  }, [saved.data, onLoad]);
  useEffect(() => () => { if (timer.current) clearTimeout(timer.current); }, []);
  const schedule = (body: IrAnnotationsIn) => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => { timer.current = null; save.mutate(body); }, SAVE_PAUSE_MS);
  };
  return { ready: saved.isSuccess, state, schedule };
}
