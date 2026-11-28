// The grouped Jobs list: one row per job outside a set and one row per job set. A set's name opens
// the set's comparison page, its chevron shows its jobs indented below it, each opening its job,
// and its state reads as one line such as "2 of 3 finished".
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import type { JobEntry, JobOut, SetSummaryOut } from "../api/types";
import { setStateText, submittedFrom, TASK_LABEL } from "../format/labels";
import { formatLocal } from "../format/time";
import { LastChecked, StateBadge, StatusBadge, type StatusTone } from "../ui/Badges";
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

/** One calculation for a set whose jobs share it; otherwise the number of different ones. */
function setCalculation(s: SetSummaryOut): string {
  const kinds = [...new Set(s.members.map((j) => `${TASK_LABEL[j.task]}, ${j.method}/${j.basis}`))];
  return kinds.length === 1 ? kinds[0]! : `${kinds.length} calculations`;
}

function jobCalculation(j: JobOut) {
  return <>{TASK_LABEL[j.task]}, <span className="font-mono text-xs">{j.method}/{j.basis}</span></>;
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
  const navigate = useNavigate();
  const now = useNow();
  // The researcher's own choice for a set wins over expandFirst.
  const [choice, setChoice] = useState<ReadonlyMap<string, boolean>>(new Map());
  const isOpen = (setId: string) => choice.get(setId) ?? expandFirst;
  const rows: ListRow[] = [];
  for (const e of entries) {
    if (e.job) rows.push({ kind: "job", job: e.job, level: 1 });
    else if (e.set) {
      rows.push({ kind: "set", set: e.set });
      if (isOpen(e.set.set_id)) for (const job of e.set.members) rows.push({ kind: "job", job, level: 2 });
    }
  }
  const columns: Column<ListRow>[] = [
    { header: "Molecule", className: "w-1/5",
      cell: (r) => (r.kind === "set" ? r.set.name : r.job.name),
      fullText: (r) => (r.kind === "set" ? r.set.name : r.job.name) },
    { header: "Calculation", className: "w-2/5",
      cell: (r) => (r.kind === "set" ? setCalculation(r.set) : jobCalculation(r.job)),
      fullText: (r) => (r.kind === "set" ? setCalculation(r.set) : `${TASK_LABEL[r.job.task]}, ${r.job.method}/${r.job.basis}`) },
    { header: "State", cell: (r) => (r.kind === "set"
      ? <StatusBadge tone={setTone(r.set)} data-testid="set-state">{setStateText(r.set)}</StatusBadge>
      : <><StateBadge job={r.job} /><ProgressLine job={r.job} /></>) },
    { header: "Last checked", cell: (r) => (r.kind === "set" ? null : <LastChecked job={r.job} now={now} />) },
    { header: "Target", cell: (r) => (r.kind === "set" ? [...new Set(r.set.members.map((j) => j.target))].join(", ") : r.job.target) },
    { header: "Submitted", cell: (r) => (r.kind === "set" ? submitted(r.set.created_at, r.set.members[0])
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
