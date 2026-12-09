// A script job's script (GET /jobs/{job_id}/script), read once: a job's script never changes. Kept apart from
// ScriptReview so the screens that load with the interface can wait for the script without loading its view.
import { useQuery } from "@tanstack/react-query";
import { useApi } from "../app/api-context";

export function useJobScript(jobId: string, enabled = true) {
  const api = useApi();
  return useQuery({ queryKey: ["script", jobId], queryFn: () => api.jobScript(jobId), enabled, staleTime: Infinity });
}
