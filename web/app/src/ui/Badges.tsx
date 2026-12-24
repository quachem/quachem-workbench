import { cva } from "class-variance-authority";
import { FlaskConical, TriangleAlert } from "lucide-react";
import type { HTMLAttributes, ReactNode } from "react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { JobOut } from "../api/types";
import { formatAgo, formatLocal } from "../format/time";
import { finishedNotMinimum, GAS_PHASE, holdSentence, isExpectedSaddle, jobStatusText, notMinimumCause, notMinimumLabel, NOT_MINIMUM_HELP,
  NOT_MINIMUM_STATE_HELP, plainSetting, STATE_HELP } from "../format/labels";
import { useLink } from "../live/LiveProvider";
import { STUB_NOTICE } from "../chem/stub";
import { useSettingLabelState } from "./useSettingLabels";

export type StatusTone = "ok" | "busy" | "idle" | "warning" | "error" | "review" | "standin";

export const toneVariants = cva("", { variants: { tone: {
  ok: "bg-ok-bg text-ok", busy: "bg-busy-bg text-busy", idle: "bg-idle-bg text-idle",
  warning: "bg-warning-bg text-warning", error: "bg-error-bg text-error", review: "bg-review-bg text-review",
  standin: "bg-standin-bg text-standin",
} satisfies Record<StatusTone, string> } });

const STATE_TONE: Record<JobOut["state"], StatusTone> = { queued: "idle", submitted: "busy", running: "busy",
  finished: "ok", failed: "error", cancelled: "idle" };

export function jobTone(job: JobOut): StatusTone {
  if (job.state === "finished" && job.outcome === "failed") return "error";
  if (finishedNotMinimum(job)) return "error";
  if (job.state === "queued" && job.holds.some((h) => h.code === "awaiting_approval")) return "review";
  return STATE_TONE[job.state];
}

export function StatusBadge({ tone, title, icon, children, "data-testid": testId }: {
  tone: StatusTone; title?: string; icon?: ReactNode; children: ReactNode; "data-testid"?: string;
}) {
  return (
    <Badge data-tone={tone} data-testid={testId} title={title}
      className={cn("h-[22px] gap-1.5 rounded-full border-transparent max-sm:h-auto max-sm:rounded-xl max-sm:min-h-[22px] max-sm:shrink max-sm:whitespace-normal px-2.5 text-xs font-medium ring-1 ring-current/15 ring-inset", toneVariants({ tone }))}>
      {icon ?? <span aria-hidden="true" className="size-1.5 rounded-full bg-current" />}{children}
    </Badge>
  );
}

export function StateBadge({ job }: { job: JobOut }) {
  const help = finishedNotMinimum(job) && job.task !== "ts" ? NOT_MINIMUM_STATE_HELP : STATE_HELP[job.state];
  return <StatusBadge tone={jobTone(job)} title={help} data-testid="state-badge">{jobStatusText(job)}</StatusBadge>;
}

/** A tinted box for a marking the researcher must see: stand-in data, not a minimum, errors, cautions.
 *  A link inside takes the marking's own tone, underlined, so it stays on the text-on-fill pairs that
 *  tokens.test.ts checks (the accent on some tone fills falls just below 4.5:1). */
export function Marking({ as: As = "div", tone, role, className, children, ...rest }: {
  as?: "div" | "p" | "ul"; tone: StatusTone; role?: "note" | "status" | "alert"; className?: string; children: ReactNode;
} & Omit<HTMLAttributes<HTMLElement>, "role">) {
  return (
    <As role={role} className={cn("my-2 rounded-lg border border-current/25 px-3.5 py-2.5 [&_p]:mt-1 [&_p]:text-foreground [&_a]:text-current [&_a]:underline", toneVariants({ tone }), className)}
      {...rest}>{children}</As>
  );
}

const ENDED: readonly JobOut["state"][] = ["finished", "failed", "cancelled"];

/** "10:42" on the current day, "2026-11-24 10:42" before it, local time. */
function sinceTime(iso: string, now: number): string {
  const d = new Date(iso);
  const today = new Date(now);
  const sameDay = d.getFullYear() === today.getFullYear() && d.getMonth() === today.getMonth() &&
    d.getDate() === today.getDate();
  return sameDay ? formatLocal(iso).slice(11) : formatLocal(iso);
}

/** When the workbench last checked the job's state: "just now" or "2 min ago". It reads "checking"
 *  while the service has not yet confirmed the state and the target is not known to be unreachable,
 *  and "not checked since 10:42", in the warning tone, when the target or the service cannot be
 *  reached, so the state shown is the last known one. `labelled` starts the text with "last checked"
 *  where no column heading names it. */
export function LastChecked({ job, now, labelled = false }: { job: JobOut; now: number; labelled?: boolean }) {
  const { link } = useLink();
  const ended = ENDED.includes(job.state);
  const checking = link === "open" && !ended && job.confirmation === "checking";
  const stale = !checking && (!job.confirmed_current || (link !== "open" && !ended));
  return (
    <span className={cn("inline-flex items-center gap-1 text-xs", stale ? "font-semibold text-warning" : "text-muted-foreground")}
      title={`Last checked ${formatLocal(job.last_confirmed_at)}`}>
      {stale && <TriangleAlert aria-hidden="true" className="size-3.5" />}
      {stale ? `not checked since ${sinceTime(job.last_confirmed_at, now)}`
        : `${checking ? "checking, " : labelled ? "last checked " : ""}${formatAgo(job.last_confirmed_at, now)}`}
    </span>
  );
}

/** The note on a job page whose state is not confirmed. While the service is still checking the
 *  job's target it says so, and it names the target as unreachable only when the service reports
 *  that (spec section 3: the display says what happens next). */
export function StateConfirmation({ job }: { job: JobOut }) {
  const { link } = useLink();
  if (ENDED.includes(job.state) || (job.confirmation === "current" && link === "open")) return null;
  if (link === "open" && job.confirmation === "checking") {
    const next = job.state === "queued" ? "the job starts when the check ends" : "the state shown updates when the check ends";
    return (
      <Marking as="p" tone="idle" role="status">
        Checking target {job.target}; {next}.{job.unconfirmed_reason && <> {job.unconfirmed_reason}</>} Last confirmed {formatLocal(job.last_confirmed_at)}.
      </Marking>
    );
  }
  return (
    <Marking as="p" tone="warning" role="status">
      This is the last known state, confirmed {formatLocal(job.last_confirmed_at)}.{" "}
      {link !== "open" ? "The window cannot reach the workbench service; start it with qcw service start, and the state updates when it answers."
        : <>Target {job.target} cannot be reached right now; see <a href="#/targets">Targets and queues</a>. The job keeps running and is never marked failed because of this.</>}
    </Marking>
  );
}

/**
 * The box on a result that is not a minimum: the cause, the advice, and a link that opens the IR tab
 * with the imaginary modes' rows highlighted. Without the frequencies (a result with no frequency
 * analysis) it names only the count.
 */
export function NotMinimum({ count, task, frequencies, residualGradient, onShowMode }: {
  count: number | null; task?: string | null; frequencies?: readonly number[]; residualGradient?: { is_stationary: boolean };
  onShowMode?: (modes: number[]) => void;
}) {
  const imaginaryModes = (frequencies ?? []).flatMap((f, i) => f < 0 ? [i + 1] : []);
  const label = frequencies && residualGradient
    ? notMinimumLabel(count, task, notMinimumCause({ imaginary: frequencies.filter((f) => f < 0), gradientAbove: !residualGradient.is_stationary }))
    : notMinimumLabel(count, task);
  if (isExpectedSaddle(task, count) && residualGradient?.is_stationary !== false) {
    return <Marking tone="ok" role="note" data-testid="expected-saddle">{label.charAt(0).toUpperCase() + label.slice(1)}. The Transition state tab shows the mode and the reaction path.</Marking>;
  }
  return (
    <Marking tone="error" role="note" data-testid="not-minimum">
      <strong>{label}</strong>
      {task !== "ts" && <p>{NOT_MINIMUM_HELP}</p>}
      {onShowMode && imaginaryModes.length > 0 && (
        <p><button type="button" className="cursor-pointer border-0 bg-transparent p-0 text-error underline"
          onClick={() => onShowMode(imaginaryModes)}>{imaginaryModes.length === 1 ? "Show this mode in the IR tab" : "Show these modes in the IR tab"}</button></p>
      )}
    </Marking>
  );
}

/** The settings a job left at their provisional defaults, by their plain names. `onOpenProvenance`
 *  adds a link to the job's Provenance tab, which lists each setting with its source. */
/** "1 setting is provisional, …" or "N settings are provisional, …". */
export function provisionalSummary(n: number): string {
  return n === 1 ? "1 setting is provisional, pending a chemist's review." : `${n} settings are provisional, pending a chemist's review.`;
}

/** A job's settings left at provisional defaults: one quiet line, with the names behind a disclosure. */
export function ProvisionalNote({ keys, onOpenProvenance }: { keys: readonly string[]; onOpenProvenance?: () => void }) {
  const { labels, pending, failed } = useSettingLabelState();
  // The names come from the service's method list: the note waits for it rather than showing raw keys, and
  // when the list cannot be read it names only the settings it has a plain name for.
  const named = failed ? keys.filter((k) => k in labels) : keys;
  if (pending || named.length === 0) return null;
  const names = named.map((k) => plainSetting(k, labels));
  return (
    <div data-provisional-note className="my-2 text-xs text-muted-foreground">
      <p className="m-0 flex flex-wrap items-baseline gap-x-2">
        <span aria-hidden="true" className="inline-block size-2 shrink-0 translate-y-[-1px] rounded-full bg-dot-warning" />
        <span>{provisionalSummary(keys.length)}</span>
        {onOpenProvenance && <button type="button" className="cursor-pointer border-0 bg-transparent p-0 text-xs text-brand underline underline-offset-2"
          onClick={onOpenProvenance}>See sources in Provenance</button>}
      </p>
      <details className="mt-1">
        <summary className="w-fit text-text2 underline underline-offset-2">Show them</summary>
        <p className="mt-1 mb-0" data-testid="provisional-names">{names.map((n, i) => i === 0 ? n.charAt(0).toUpperCase() + n.slice(1) : n).join(", ")}.</p>
      </details>
    </div>
  );
}

export function GasPhaseNote() {
  return <p className="my-1 text-xs text-muted-foreground">{GAS_PHASE}</p>;
}

export function HoldList({ job }: { job: JobOut }) {
  if (job.holds.length === 0) return null;
  return (
    <ul className="my-2 list-disc pl-5" aria-label="Why the job waits">
      {job.holds.map((h) => (
        <li key={h.code}>{holdSentence(job, h)}</li>
      ))}
    </ul>
  );
}

/** The label on every result from the stub engine (spec: stand-in data is never reported). */
export function StubNotice() {
  return (
    <Marking as="p" tone="standin" role="note" data-testid="stub-notice" className="flex items-center gap-2 font-medium">
      <FlaskConical aria-hidden="true" className="size-4 shrink-0" /><strong>{STUB_NOTICE}</strong>
    </Marking>
  );
}

export function ErrorNote({ error }: { error: unknown }) {
  if (!error) return null;
  return <Marking as="p" tone="error" role="alert">{(error as Error).message}</Marking>;
}
