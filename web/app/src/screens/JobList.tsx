// The grouped Jobs list: one row per job outside a set and one row per job set. A set's name opens
// the set's comparison page, its chevron shows its jobs indented below it, each opening its job,
// and its state reads as one line such as "2 of 3 finished". The listing carries a set's jobs only
// for a search or a state filter; otherwise the jobs of an expanded set are read from its own page
// of the service (GET /sets/{set_id}) when the researcher expands it.
import { useQueries } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { useApi } from "../app/api-context";
import type { JobEntry, JobOut, SetSummaryOut } from "../api/types";
import { APPROVAL_SKIPPED_TEXT, jobCalculation, setStateText, submittedFrom } from "../format/labels";
import { formatLocal } from "../format/time";
import { LastChecked, StateBadge, StatusBadge, type StatusTone } from "../ui/Badges";
import { ApprovalActions, awaitsApproval } from "../ui/ApprovalActions";
import { ProgressLine } from "../ui/Progress";
import { RowTable, type Column } from "../ui/RowTable";
import { useNow } from "../ui/useNow";

type ListRow =
  | { kind: "job"; job: JobOut; level: 1 | 2 }
  | { kind: "set"; set: SetSummaryOut };

function setTone(s: SetSummaryOut): StatusTone {
  const c = s.state_counts;
  if (c.failed > 0 || s.not_minimum > 0) return "error";
  if (c.running > 0 || c.submitted > 0) return "busy";
  if (c.finished === s.job_count) return "ok";
  return "idle";
}

/** One calculation for a set whose jobs share it; otherwise the number of different ones. Every job
 *  of the set counts, whatever the filters show. */
export function setCalculation(s: SetSummaryOut): string {
  const [only] = s.calculations;
  return s.calculations.length === 1 && only ? jobCalculation(only)
    : `${s.calculations.length} calculations`;
}

function submitted(at: string, from: Pick<JobOut, "route" | "actor"> | undefined) {
  return <span className="text-muted-foreground">{formatLocal(at)}{from ? submittedFrom(from) : ""}</span>;
}

export function JobList({ entries, label, empty, expandFirst = false }: {
  entries: readonly JobEntry[];
  label: string;
  empty: string;
  /** Show every set's matching jobs at first, as for a search or a state filter. */
  expandFirst?: boolean;
}) {
  const api = useApi();
  const navigate = useNavigate();
  const now = useNow();
  // The researcher's own choice for a set wins over expandFirst.
  const [choice, setChoice] = useState<ReadonlyMap<string, boolean>>(new Map());
  const isOpen = (setId: string) => choice.get(setId) ?? expandFirst;
  // The jobs of each expanded set that the listing did not carry.
  const fetched = entries.flatMap((e) => (e.set && e.set.members === null && isOpen(e.set.set_id) ? [e.set.set_id] : []));
  const sets = useQueries({ queries: fetched.map((setId) => ({ queryKey: ["set", setId], queryFn: () => api.set(setId) })) });
  const jobsOf = new Map(fetched.map((setId, i) => [setId, sets[i]?.data?.jobs]));
  const rows: ListRow[] = [];
  for (const e of entries) {
    if (e.job) rows.push({ kind: "job", job: e.job, level: 1 });
    else if (e.set) {
      rows.push({ kind: "set", set: e.set });
      const members = e.set.members ?? jobsOf.get(e.set.set_id) ?? [];
      if (isOpen(e.set.set_id)) for (const job of members) rows.push({ kind: "job", job, level: 2 });
    }
  }
  const columns: Column<ListRow>[] = [
    // The molecule's name keeps room to be read beside a running job's progress line, and the
    // submission's route and actor wrap under its time.
    { header: "Molecule", className: "w-1/5 min-w-40",
      cell: (r) => (r.kind === "set" ? r.set.name : r.job.name),
      fullText: (r) => (r.kind === "set" ? r.set.name : r.job.name) },
    { header: "Calculation", className: "w-2/5",
      cell: (r) => (r.kind === "set" ? setCalculation(r.set) : jobCalculation(r.job)),
      fullText: (r) => (r.kind === "set" ? setCalculation(r.set) : jobCalculation(r.job)) },
    { header: "State", cell: (r) => (r.kind === "set"
      ? <StatusBadge tone={setTone(r.set)} data-testid="set-state">{setStateText(r.set)}</StatusBadge>
      : <><StateBadge job={r.job} /><ProgressLine job={r.job} />
        {r.job.approval_skipped && <span className="mt-1 block text-xs whitespace-normal text-muted-foreground">{APPROVAL_SKIPPED_TEXT[r.job.approval_skipped]}</span>}
        {awaitsApproval(r.job) && <ApprovalActions job={r.job} className="mt-1.5" />}</>) },
    { header: "Last checked", cell: (r) => (r.kind === "set" ? null : <LastChecked job={r.job} now={now} />) },
    { header: "Target", cell: (r) => (r.kind === "set" ? r.set.targets.join(", ") : r.job.target) },
    { header: "Submitted", className: "min-w-36 whitespace-normal", cell: (r) => (r.kind === "set" ? submitted(r.set.created_at, r.set)
      : submitted(r.job.created_at, r.job)) },
  ];
  const toggle = (setId: string) => setChoice((cur) => new Map(cur).set(setId, !isOpen(setId)));
  return (
    <RowTable rows={rows} columns={columns} label={label} empty={empty}
      rowKey={(r) => (r.kind === "set" ? `set:${r.set.set_id}` : `job:${r.job.job_id}`)}
      level={(r) => (r.kind === "set" ? 1 : r.level)}
      expandable={(r) => (r.kind !== "set" ? null : {
        open: isOpen(r.set.set_id), toggle: () => toggle(r.set.set_id),
        label: `${isOpen(r.set.set_id) ? "Hide" : "Show"} the jobs of ${r.set.name}` })}
      rowHref={(r) => (r.kind === "set" ? `#/sets/${r.set.set_id}` : `#/jobs/${r.job.job_id}`)}
      onOpen={(r) => void (r.kind === "set"
        ? navigate({ to: "/sets/$setId", params: { setId: r.set.set_id } })
        : navigate({ to: "/jobs/$jobId", params: { jobId: r.job.job_id } }))} />
  );
}
