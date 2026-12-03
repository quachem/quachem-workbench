// Approve and Reject for a job waiting for approval, wherever the job is shown: the job page, the
// job lists and the notification bell. Reject asks once more, because it cancels the job. Each
// decision reads the job, the lists and the approvals again.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { JobOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "./Badges";

/** Whether the job waits for the researcher's approval. */
export const awaitsApproval = (job: JobOut) => job.approval === "pending";

export function ApprovalActions({ job, size = "sm", className }: { job: JobOut; size?: "sm" | "default"; className?: string }) {
  const api = useApi();
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const settled = () => {
    for (const key of ["approvals", "job", "jobs", "set", "sets"]) void client.invalidateQueries({ queryKey: [key] });
  };
  const approve = useMutation({ mutationFn: () => api.approve(job.job_id), onSettled: settled });
  const reject = useMutation({ mutationFn: () => api.reject(job.job_id), onSettled: settled });
  const busy = approve.isPending || reject.isPending;
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <div className="flex flex-wrap items-center gap-1.5">
        <Button type="button" size={size} onClick={() => approve.mutate()} disabled={busy} aria-label={`Approve ${job.name}`}>Approve</Button>
        {confirm ? (
          <>
            <Button type="button" size={size} variant="destructive" autoFocus disabled={busy} onClick={() => reject.mutate()}
              aria-label={`Reject and cancel ${job.name}`}>Reject and cancel</Button>
            <Button type="button" size={size} variant="outline" onClick={() => setConfirm(false)}>Keep</Button>
          </>
        ) : <Button type="button" size={size} variant="destructive" onClick={() => setConfirm(true)} aria-label={`Reject ${job.name}`}>Reject</Button>}
      </div>
      <ErrorNote error={approve.error ?? reject.error} />
    </div>
  );
}
