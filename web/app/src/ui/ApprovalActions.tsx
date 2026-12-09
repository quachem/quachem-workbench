// Approve and Reject for a job waiting for approval, wherever the job is shown: the job page, the
// job lists and the notification bell. Reject asks once more, because it cancels the job. Each
// decision reads the job, the lists and the approvals again. A script job is approved only where its
// whole script is shown above the buttons (scriptShown); elsewhere a link opens its job page to read it.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import type { JobOut } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote } from "./Badges";
import { useJobScript } from "./useJobScript";

/** Whether the job waits for the researcher's approval. */
export const awaitsApproval = (job: JobOut) => job.approval === "pending";

/** The keys an approval changes: the job and its lists. */
export const APPROVAL_KEYS = ["approvals", "job", "jobs", "set", "sets"] as const;

export function ApprovalActions({ job, size = "sm", className, scriptShown = false }: { job: JobOut; size?: "sm" | "default";
  className?: string; scriptShown?: boolean }) {
  const api = useApi();
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const isScript = job.kind === "script";
  const script = useJobScript(job.job_id, isScript && scriptShown);
  const settled = () => {
    for (const key of APPROVAL_KEYS) void client.invalidateQueries({ queryKey: [key] });
  };
  const approve = useMutation({ mutationFn: () => api.approve(job.job_id), onSettled: settled });
  const reject = useMutation({ mutationFn: () => api.reject(job.job_id), onSettled: settled });
  const busy = approve.isPending || reject.isPending;
  return (
    <div className={cn("flex flex-col gap-1", className)}>
      <div className="flex flex-wrap items-center gap-1.5">
        {isScript && !scriptShown ? (
          <Button asChild size={size}><Link to="/jobs/$jobId" params={{ jobId: job.job_id }}>Read the script to approve it</Link></Button>
        ) : (
          // A script job's Approve waits until its script has been read and is shown.
          <Button type="button" size={size} onClick={() => approve.mutate()} disabled={busy || (isScript && !script.data)}
            aria-label={`Approve ${job.name}`}>Approve</Button>
        )}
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
