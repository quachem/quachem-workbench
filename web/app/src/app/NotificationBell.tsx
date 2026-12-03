// The bell in the top bar (its list on the non-modal Popover): how many things wait for the researcher (login prompts of remote
// targets and jobs waiting for approval), each answerable from the list the bell opens. The bell
// shakes once and its count pulses when a new item arrives, and nudges about every 30 seconds
// while items wait; theme.css leaves the motion out under prefers-reduced-motion.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Bell } from "lucide-react";
import { forwardRef, useEffect, useRef, useState, type ComponentProps } from "react";
import { Button } from "@/components/ui/button";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";
import { cn } from "@/lib/utils";
import type { JobOut } from "../api/types";
import { useApi } from "./api-context";
import { ErrorNote } from "../ui/Badges";
import { PromptList, useWaitingPrompts } from "../live/LoginPrompts";

export const NUDGE_MS = 30_000;

/** The bell button alone: the count badge, and `ring`, which restarts the shake and pulse each time it changes.
 *  It passes other props and its ref to the button, so a PopoverTrigger can use it as its child. */
export const BellButton = forwardRef<HTMLButtonElement, { count: number; ring?: number } & ComponentProps<"button">>(
  function BellButton({ count, ring = 0, ...props }, ref) {
    const label = count === 0 ? "Nothing waits for you" : `${count} ${count === 1 ? "item waits" : "items wait"} for you`;
    return (
      <Button ref={ref} type="button" variant="outline" size="icon" className="relative size-8 rounded-full" aria-label={label} title={label} {...props}>
        <Bell key={`bell-${ring}`} aria-hidden="true" className={cn(ring > 0 && count > 0 && "qcw-bell-shake")} />
        {count > 0 && (
          <span key={`badge-${ring}`} aria-hidden="true" className={cn("absolute -top-1 -right-1 min-w-4 rounded-full bg-review px-1 text-center font-mono text-[10px] leading-4 font-semibold text-surface",
            ring > 0 && "qcw-badge-pulse")}>{count}</span>
        )}
      </Button>
    );
  });

/** Restarts the bell's motion when the count rises, and every NUDGE_MS while anything waits. */
export function useRing(count: number): number {
  const [ring, setRing] = useState(0);
  const last = useRef(count);
  useEffect(() => {
    if (count > last.current) setRing((r) => r + 1);
    last.current = count;
  }, [count]);
  useEffect(() => {
    if (count === 0) return;
    const timer = setInterval(() => setRing((r) => r + 1), NUDGE_MS);
    return () => clearInterval(timer);
  }, [count]);
  return ring;
}

function ApprovalItem({ job }: { job: JobOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const settled = () => void client.invalidateQueries({ queryKey: ["approvals"] });
  const approve = useMutation({ mutationFn: () => api.approve(job.job_id), onSettled: settled });
  const reject = useMutation({ mutationFn: () => api.reject(job.job_id), onSettled: settled });
  const reasons = [...new Set([...job.submission_reasons, ...job.approval_reasons])];
  return (
    <li className="border-t border-dashed border-border py-2.5 first:border-t-0">
      <p className="m-0 font-medium"><Link to="/jobs/$jobId" params={{ jobId: job.job_id }}>{job.name}</Link>
        <span className="font-normal text-muted-foreground"> on {job.target}</span></p>
      {reasons.length > 0 && <p className="my-0.5 text-xs text-muted-foreground">{reasons.join("; ")}</p>}
      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
        <Button type="button" size="sm" onClick={() => approve.mutate()} disabled={approve.isPending} aria-label={`Approve ${job.name}`}>Approve</Button>
        {confirm ? (
          <>
            <Button type="button" size="sm" variant="destructive" autoFocus onClick={() => reject.mutate()}
              aria-label={`Reject and cancel ${job.name}`}>Reject and cancel</Button>
            <Button type="button" size="sm" variant="outline" onClick={() => setConfirm(false)}>Keep</Button>
          </>
        ) : <Button type="button" size="sm" variant="destructive" onClick={() => setConfirm(true)} aria-label={`Reject ${job.name}`}>Reject</Button>}
      </div>
      <ErrorNote error={approve.error ?? reject.error} />
    </li>
  );
}

/** The bell with its list, on the non-modal Popover: Escape, a click outside and the bell again close it. */
export function NotificationBell() {
  const api = useApi();
  const { prompts, onAnswer, onCancel, error } = useWaitingPrompts();
  const approvals = useQuery({ queryKey: ["approvals"], queryFn: () => api.approvals() });
  const jobs = approvals.data ?? [];
  const count = prompts.length + jobs.length;
  const ring = useRing(count);
  const [open, setOpen] = useState(false);
  return (
    <Popover open={open} onOpenChange={setOpen}>
      <PopoverTrigger asChild><BellButton count={count} ring={ring} /></PopoverTrigger>
      <PopoverContent align="end" aria-label="Waiting for you"
        className="max-h-[min(80vh,40rem)] w-[min(92vw,26rem)] overflow-y-auto">
          {count === 0 && <p className="m-0 text-muted-foreground">Nothing waits for you.</p>}
          {prompts.length > 0 && (
            <section aria-label="Logins">
              <p className="eyebrow mt-0 mb-2">Logins</p>
              <PromptList prompts={prompts} onAnswer={onAnswer} onCancel={onCancel} />
              <ErrorNote error={error} />
            </section>
          )}
          {jobs.length > 0 && (
            <section aria-label="Approvals" className={cn(prompts.length > 0 && "mt-3")}>
              <p className="eyebrow mt-0 mb-1">Jobs waiting for approval</p>
              <ul className="m-0 list-none p-0">{jobs.map((j) => <ApprovalItem key={j.job_id} job={j} />)}</ul>
              <Link to="/approvals" className="text-xs" onClick={() => setOpen(false)}>Open Approvals</Link>
            </section>
          )}
      </PopoverContent>
    </Popover>
  );
}
