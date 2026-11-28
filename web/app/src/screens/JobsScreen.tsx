import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useEffect, useState } from "react";
import type { JobOut, JobState } from "../api/types";
import { useApi } from "../app/api-context";
import { STATE_LABEL, submittedBy, TASK_LABEL } from "../format/labels";
import { formatLocal } from "../format/time";
import { useNow } from "../ui/useNow";
import { JOB_PAGE_SIZE } from "../api/port";
import { Confirmed, ErrorNote, StateBadge } from "../ui/Badges";
import { Pager } from "../ui/Pager";
import { ProgressLine } from "../ui/Progress";
import { RowTable, type Column } from "../ui/RowTable";

/** How long the search box waits after a keystroke before it asks the service. */
export const SEARCH_DELAY_MS = 300;

const STATES: JobState[] = ["queued", "submitted", "running", "finished", "failed", "cancelled"];

export function JobTable({ jobs, label }: { jobs: JobOut[]; label: string }) {
  const navigate = useNavigate();
  const now = useNow();
  const columns: Column<JobOut>[] = [
    { header: "Molecule", cell: (j) => j.name, fullText: (j) => j.name, className: "w-1/5" },
    { header: "Calculation", cell: (j) => <>{TASK_LABEL[j.task]}, <span className="font-mono text-xs">{j.method}/{j.basis}</span></>,
      fullText: (j) => `${TASK_LABEL[j.task]}, ${j.method}/${j.basis}`, className: "w-2/5" },
    { header: "State", cell: (j) => <><StateBadge job={j} /><ProgressLine job={j} /></> },
    { header: "Confirmed", cell: (j) => <Confirmed job={j} now={now} /> },
    { header: "Target", cell: (j) => j.target },
    { header: "Submitted", cell: (j) => <span className="text-muted-foreground" title={submittedBy(j)}>{formatLocal(j.created_at)}{j.route === "cli" ? " (command line)" : ""}</span> },
  ];
  return <RowTable rows={jobs} columns={columns} rowKey={(j) => j.job_id} label={label}
    empty="No jobs match." rowHref={(j) => `#/jobs/${j.job_id}`} onOpen={(j) => void navigate({ to: "/jobs/$jobId", params: { jobId: j.job_id } })} />;
}

export function JobsScreen() {
  const api = useApi();
  const [states, setStates] = useState<JobState[]>([]);
  const [text, setText] = useState("");
  const [offset, setOffset] = useState(0);
  // The service searches every job, so the text goes to it after a short pause in typing.
  const [search, setSearch] = useState("");
  useEffect(() => {
    const trimmed = text.trim().slice(0, 200);
    if (trimmed === search) return;
    const timer = setTimeout(() => { setOffset(0); setSearch(trimmed); }, SEARCH_DELAY_MS);
    return () => clearTimeout(timer);
  }, [text, search]);
  // Job events refetch the current page (LIST_KEYS in LiveProvider matches the "jobs" prefix), so
  // a researcher on page 2 keeps page 2 while new jobs arrive at the top of page 1.
  const jobs = useQuery({ queryKey: ["jobs", { states, search, offset }], placeholderData: keepPreviousData,
    queryFn: () => api.jobs({ ...(states.length ? { state: states } : {}),
      ...(search !== "" ? { q: search } : {}), limit: JOB_PAGE_SIZE, offset }) });
  const toggle = (s: JobState) => {
    setOffset(0);
    setStates((cur) => cur.includes(s) ? cur.filter((x) => x !== s) : [...cur, s]);
  };
  const total = jobs.data?.total;
  return (
    <section aria-labelledby="jobs-title" className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <h1 id="jobs-title">Jobs</h1>
        {/* The total; the pager below says which of them this page shows. */}
        {total !== undefined && <span className="text-muted-foreground">{total === 1 ? "1 job" : `${total} jobs`}</span>}
        <div className="flex-1" />
        <label className="flex h-8 w-72 items-center gap-1.5 rounded-md border border-input bg-surface px-2.5 text-muted-foreground focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ring">
          <Search aria-hidden="true" className="size-3.5 shrink-0" />
          <span className="sr-only">Search</span>
          <input id="job-search" type="search" value={text} onChange={(e) => setText(e.target.value)}
            placeholder="molecule, formula such as CH4O, or job ID"
            className="w-full min-w-0 border-0 bg-transparent p-0 text-foreground outline-none placeholder:text-muted-foreground" />
        </label>
        <Button asChild><Link to="/submit">New job</Link></Button>
      </div>
      <fieldset className="flex flex-wrap items-center gap-2">
        <legend className="float-left mr-2 text-[11px] font-semibold tracking-[0.04em] text-head-foreground uppercase">Show states</legend>
        {STATES.map((s) => (
          <label key={s} className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-full border border-input bg-surface px-2.5 text-xs text-text2 has-[:checked]:border-brand has-[:checked]:bg-brand-tint has-[:checked]:text-brand">
            <input type="checkbox" className="size-3.5" checked={states.includes(s)} onChange={() => toggle(s)} /> {STATE_LABEL[s]}
          </label>
        ))}
      </fieldset>
      <ErrorNote error={jobs.error} />
      <JobTable jobs={jobs.data?.items ?? []} label="Jobs" />
      <Pager page={jobs.data} noun="jobs" label="Pages of jobs" onOffset={setOffset} />
    </section>
  );
}
