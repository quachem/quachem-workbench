import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useEffect, useState } from "react";
import type { JobState } from "../api/types";
import { useApi } from "../app/api-context";
import { STATE_LABEL } from "../format/labels";
import { JOB_PAGE_SIZE } from "../api/port";
import { ErrorNote } from "../ui/Badges";
import { Pager } from "../ui/Pager";
import { JobList } from "./JobList";

/** How long the search box waits after a keystroke before it asks the service. */
export const SEARCH_DELAY_MS = 300;

const STATES: JobState[] = ["queued", "submitted", "running", "finished", "failed", "cancelled"];

/** The Jobs list's empty message: none at all, or none that match the states or search chosen. */
export function emptyJobsText(filtered: boolean): string {
  return filtered ? "No jobs match these states or this search." : "No jobs yet. Choose New job to start one.";
}

/** The count beside the title: each job set counts once, as its row does. */
export function entriesText(total: number): string {
  return `${total} ${total === 1 ? "job or job set" : "jobs and job sets"}`;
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
  // One entry per job outside a set and one per job set (GET /job-entries), so a set is never
  // split across two pages.
  const jobs = useQuery({ queryKey: ["jobs", "entries", { states, search, offset }], placeholderData: keepPreviousData,
    queryFn: () => api.jobEntries({ ...(states.length ? { state: states } : {}),
      ...(search !== "" ? { q: search } : {}), limit: JOB_PAGE_SIZE, offset }) });
  const filtered = states.length > 0 || search !== "";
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
        {total !== undefined && <span className="text-muted-foreground">{entriesText(total)}</span>}
        <div className="flex-1" />
        <label className="flex h-9 w-72 items-center gap-2 rounded-md border border-input bg-field px-3 text-muted-foreground shadow-field transition-colors hover:border-muted-foreground focus-within:border-brand focus-within:bg-surface focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-ring">
          <Search aria-hidden="true" className="size-3.5 shrink-0" />
          <span className="sr-only">Search</span>
          <input id="job-search" type="search" value={text} onChange={(e) => setText(e.target.value)}
            placeholder="Molecule, formula or job ID"
            className="w-full min-w-0 border-0 bg-transparent p-0 text-foreground outline-none placeholder:text-muted-foreground" />
        </label>
        <Button asChild><Link to="/submit">New job</Link></Button>
      </div>
      <fieldset className="flex flex-wrap items-center gap-2">
        <legend className="eyebrow float-left mr-2">Show states</legend>
        {STATES.map((s) => (
          <label key={s} className="inline-flex h-7 cursor-pointer items-center gap-1.5 rounded-full border border-border bg-button px-2.5 text-xs font-medium text-text2 shadow-control transition-colors hover:bg-button-hover has-[:checked]:border-brand has-[:checked]:bg-brand-tint has-[:checked]:text-brand has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ring">
            <input type="checkbox" className="size-3.5" checked={states.includes(s)} onChange={() => toggle(s)} /> {STATE_LABEL[s]}
          </label>
        ))}
      </fieldset>
      <ErrorNote error={jobs.error} />
      <JobList entries={jobs.data?.items ?? []} label="Jobs" empty={emptyJobsText(filtered)} expandFirst={filtered} />
      <Pager page={jobs.data} noun="jobs and job sets" label="Pages of jobs" onOffset={setOffset} />
    </section>
  );
}
