// The Schedule section of a queued job's page and of a job set's page. The current start time and
// priority are shown as text, and the controls beside them change those values at once: "Change"
// opens the date and time picker, the minus and plus buttons step the priority, and "top" and
// "bottom" move the job in its target's queue. A short note says while a change is being saved and
// when it has been saved, and an error from the service is shown under the rows.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Minus, Plus } from "lucide-react";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { Fieldset } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { DateTimePicker } from "@/components/ui/date-time-picker";
import { JOB_PAGE_SIZE } from "../../api/port";
import type { JobOut } from "../../api/types";
import { useApi } from "../../app/api-context";
import { fromLocalInput, toLocalInput } from "../../format/time";
import { ErrorNote } from "../../ui/Badges";
import { useNow } from "../../ui/useNow";

const ASAP = "As soon as possible";

/** "1st", "2nd", "3rd", "4th", "11th", "22nd". */
export function ordinal(n: number): string {
  const teen = n % 100 >= 11 && n % 100 <= 13;
  const suffix = teen ? "th" : ({ 1: "st", 2: "nd", 3: "rd" } as Record<number, string>)[n % 10] ?? "th";
  return `${n}${suffix}`;
}

/** "in 9 hours", "in 25 min", "in 3 days"; "due now" for a time that has passed. */
export function formatUntil(iso: string, now: number): string {
  const minutes = Math.round((Date.parse(iso) - now) / 60000);
  if (minutes <= 0) return "due now";
  if (minutes < 60) return `in ${minutes} min`;
  const hours = Math.round(minutes / 60);
  if (hours < 36) return `in ${hours} hour${hours === 1 ? "" : "s"}`;
  return `in ${Math.round(hours / 24)} days`;
}

/** "Tue 4 Dec, 02:00 (in 9 hours)" in local time, or "As soon as possible" for no start time. */
export function describeStart(iso: string | null, now: number = Date.now()): string {
  if (!iso) return ASAP;
  const d = new Date(iso);
  const day = d.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
  const time = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  return `${day}, ${time} (${formatUntil(iso, now)})`;
}

/** "Saving…" while a change is sent, then "Saved" for two seconds. */
function useSaveNote(pending: boolean, savedAt: number): string {
  const [recent, setRecent] = useState(false);
  const first = useRef(true);
  useEffect(() => {
    if (first.current) { first.current = false; return; }
    if (!savedAt) return;
    setRecent(true);
    const t = setTimeout(() => setRecent(false), 2000);
    return () => clearTimeout(t);
  }, [savedAt]);
  return pending ? "Saving…" : recent ? "Saved" : "";
}

function Row({ label, value, children }: { label: string; value: ReactNode; children: ReactNode }) {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 py-1.5">
      <span className="w-20 shrink-0 text-muted-foreground">{label}</span>
      <span className="min-w-0 font-medium text-foreground">{value}</span>
      <span className="ml-auto flex flex-wrap items-center gap-2">{children}</span>
    </div>
  );
}

function StartControl({ value, onChange, disabled }: { value: string | null; onChange: (iso: string | null) => void; disabled: boolean }) {
  return (
    <DateTimePicker value={value ? toLocalInput(value) : ""} noneLabel={ASAP} disabled={disabled}
      onChange={(v) => onChange(v === "" ? null : fromLocalInput(v))}
      trigger={<Button type="button" variant="outline" size="sm" aria-label="Change start time">Change</Button>} />
  );
}

function SaveNote({ text }: { text: string }) {
  return <p className="m-0 min-h-5 text-xs text-muted-foreground" role="status" aria-live="polite">{text}</p>;
}

/** Where the job waits in its target's queue: "3rd of 5 waiting on eureka", from GET /jobs?order=queue. */
function useQueuePlace(job: JobOut): string | null {
  const api = useApi();
  const queue = useQuery({ queryKey: ["jobs", { target: job.target, state: "queued", order: "queue", place: true }],
    queryFn: () => api.jobs({ target: job.target, state: ["queued"], order: "queue", limit: JOB_PAGE_SIZE }) });
  const items = queue.data?.items;
  const index = items?.findIndex((j) => j.job_id === job.job_id) ?? -1;
  if (!queue.data || index < 0) return null;
  return `${ordinal(index + 1)} of ${queue.data.total} waiting on ${job.target}`;
}

/** The schedule of one queued job: its start time and its priority and place in the queue. */
export function JobSchedule({ job }: { job: JobOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [savedAt, setSavedAt] = useState(0);
  const done = (j: JobOut) => {
    client.setQueryData(["job", j.job_id], j);
    void client.invalidateQueries({ queryKey: ["jobs"] });
    setSavedAt(Date.now());
  };
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.reschedule(job.job_id, v), onSuccess: done });
  const prio = useMutation({ mutationFn: (p: number) => api.setPriority(job.job_id, p), onSuccess: done });
  const move = useMutation({ mutationFn: (to: "top" | "bottom") => api.move(job.job_id, { to }), onSuccess: done });
  const pending = reschedule.isPending || prio.isPending || move.isPending;
  const note = useSaveNote(pending, savedAt);
  const place = useQueuePlace(job);
  const now = useNow(60_000);
  return (
    <Fieldset legend="Schedule">
      <Row label="Starts" value={describeStart(job.not_before, now)}>
        <StartControl value={job.not_before} disabled={pending}
          onChange={(v) => { if (v !== job.not_before) reschedule.mutate(v); }} />
      </Row>
      <Row label="Priority" value={<><span data-testid="priority-value">{job.priority}</span>
        {place && <span className="font-normal text-muted-foreground"> · {place}</span>}</>}>
        <span className="flex items-center gap-1">
          <Button type="button" variant="outline" size="icon" className="size-8" aria-label="Lower priority" disabled={pending}
            onClick={() => prio.mutate(job.priority - 1)}><Minus aria-hidden="true" /></Button>
          <Button type="button" variant="outline" size="icon" className="size-8" aria-label="Raise priority" disabled={pending}
            onClick={() => prio.mutate(job.priority + 1)}><Plus aria-hidden="true" /></Button>
        </span>
        <span className="text-sm text-muted-foreground">Move to:{" "}
          <Button type="button" variant="link" className="h-auto p-0" aria-label="Move to the top of the queue" disabled={pending}
            onClick={() => move.mutate("top")}>top</Button>{" · "}
          <Button type="button" variant="link" className="h-auto p-0" aria-label="Move to the bottom of the queue" disabled={pending}
            onClick={() => move.mutate("bottom")}>bottom</Button>
        </span>
      </Row>
      <SaveNote text={note} />
      <ErrorNote error={reschedule.error ?? prio.error ?? move.error} />
    </Fieldset>
  );
}

/** The start time of a set's queued jobs: one time when they share it, or "Differs between jobs". */
export function SetSchedule({ setId, jobs }: { setId: string; jobs: JobOut[] }) {
  const api = useApi();
  const client = useQueryClient();
  const [savedAt, setSavedAt] = useState(0);
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.rescheduleSet(setId, v),
    onSuccess: () => { void client.invalidateQueries({ queryKey: ["set", setId] }); setSavedAt(Date.now()); } });
  const note = useSaveNote(reschedule.isPending, savedAt);
  const queued = jobs.filter((j) => j.state === "queued");
  const starts = [...new Set(queued.map((j) => j.not_before))];
  const shared = starts.length === 1 ? starts[0]! : null;
  const now = useNow(60_000);
  return (
    <Fieldset legend="Schedule the queued jobs of this set">
      <Row label="Starts" value={starts.length > 1 ? "Differs between jobs" : describeStart(shared, now)}>
        <StartControl value={shared} onChange={(v) => reschedule.mutate(v)} disabled={reschedule.isPending} />
      </Row>
      <SaveNote text={note} />
      <ErrorNote error={reschedule.error} />
    </Fieldset>
  );
}
