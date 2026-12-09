// Approve and Reject for a job waiting for approval, wherever the job is shown: the job page, the
// job lists and the notification bell. Reject asks once more, because it cancels the job. Each
// decision reads the job, the lists and the approvals again. A script job is approved only where its
// whole script is shown above the buttons (scriptShown); elsewhere a link opens its job page to read it.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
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

/**
 * Whether the approval of this job offers "Don't ask again for scripts from my agents": for a script that an
 * agent submitted while the approval of agent scripts is on. It is never offered while the administrator's
 * policy requires that approval (ServiceOut.scripts.agent_script_approval "forced_by_policy").
 */
export function useAgentOptOut(job: Pick<JobOut, "kind" | "actor">): boolean {
  const api = useApi();
  const agentScript = job.kind === "script" && job.actor !== null;
  const service = useQuery({ queryKey: ["service"], queryFn: () => api.service(), enabled: agentScript });
  return agentScript && service.data?.scripts.agent_script_approval === "on";
}

export function AgentOptOut({ checked, onChange, disabled }: { checked: boolean; onChange: (checked: boolean) => void;
  disabled?: boolean }) {
  return (
    <label className="flex items-center gap-1.5 text-sm">
      <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} />
      Don't ask again for scripts from my agents
    </label>
  );
}

/** The keys an approval changes: the job and its lists, and the scripts setting when the approval turned it off. */
export const APPROVAL_KEYS = ["approvals", "job", "jobs", "set", "sets", "service", "settings"] as const;

export function ApprovalActions({ job, size = "sm", className, scriptShown = false }: { job: JobOut; size?: "sm" | "default";
  className?: string; scriptShown?: boolean }) {
  const api = useApi();
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const [stopAsking, setStopAsking] = useState(false);
  const isScript = job.kind === "script";
  const script = useJobScript(job.job_id, isScript && scriptShown);
  const offer = useAgentOptOut(job);
  const settled = () => {
    for (const key of APPROVAL_KEYS) void client.invalidateQueries({ queryKey: [key] });
  };
  const approve = useMutation({ mutationFn: () => (offer && stopAsking
    ? api.approve(job.job_id, { stop_asking_for_agent_scripts: true }) : api.approve(job.job_id)), onSettled: settled });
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
        {offer && scriptShown && <AgentOptOut checked={stopAsking} onChange={setStopAsking} disabled={busy} />}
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
