// The jobs and job sets a new job waits for, as a checklist (a native multi-select looks like an
// empty text box). A job set stands for all of its jobs: the service takes its ID in `after`.
// Unfinished jobs come first; jobs that finished successfully follow, and a job started after
// them starts at once.
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Fieldset, Hint } from "@/components/app/layout";
import { Input } from "@/components/ui/input";
import { SET_PAGE_SIZE } from "../api/port";
import type { JobOut, SetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { jobStatusText } from "../format/labels";

const PAGE = 100;
const UNFINISHED: JobOut["state"][] = ["queued", "submitted", "running"];

function Row({ id, checked, onToggle, name, detail, disabled }: {
  id: string; checked: boolean; onToggle: (id: string) => void; name: string; detail: string; disabled?: boolean;
}) {
  return (
    <label className="flex items-start gap-2 rounded px-1 py-0.5 hover:bg-accent">
      <input type="checkbox" className="mt-1 shrink-0" checked={checked} disabled={disabled} onChange={() => onToggle(id)} />
      <span><span>{name}</span><span className="text-muted-foreground">, {detail}</span></span>
    </label>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="mt-2">
      <h3 className="m-0 text-sm font-semibold">{title}</h3>
      {children}
    </div>
  );
}

export function AfterPicker({ project, value, onChange }: {
  project: string; value: string[]; onChange: (next: string[]) => void;
}) {
  const api = useApi();
  const [filter, setFilter] = useState("");
  const q = filter.trim() || undefined;
  const enabled = project !== "";
  const sets = useQuery({ queryKey: ["sets", project, { limit: SET_PAGE_SIZE }], enabled,
    queryFn: () => api.sets(project, { limit: SET_PAGE_SIZE }) });
  const open = useQuery({ queryKey: ["jobs", { project, after: "open", q }], enabled,
    queryFn: () => api.jobs({ project, state: UNFINISHED, q, limit: PAGE }) });
  const done = useQuery({ queryKey: ["jobs", { project, after: "finished", q }], enabled,
    queryFn: () => api.jobs({ project, state: ["finished"], q, limit: PAGE }) });
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
  const needle = filter.trim().toLowerCase();
  const shownSets: SetOut[] = (sets.data?.items ?? []).filter((s) => s.name.toLowerCase().includes(needle));
  const openSets = shownSets.filter((s) => !allCompleted(s));
  const finishedSets = shownSets.filter(allCompleted);
  const openJobs = open.data?.items ?? [];
  // A job whose calculation failed would stop the new job, so it is not offered.
  const finishedJobs = (done.data?.items ?? []).filter((j) => j.outcome !== "failed");
  const loading = sets.isPending || open.isPending || done.isPending;
  const none = shownSets.length === 0 && openJobs.length === 0 && finishedJobs.length === 0;
  const truncated = (open.data?.total ?? 0) > openJobs.length || (done.data?.total ?? 0) > (done.data?.items.length ?? 0)
    || (sets.data?.total ?? 0) > (sets.data?.items.length ?? 0);
  // A job set with a failed or cancelled job would stop the new job, so it cannot be chosen.
  const setRow = (s: SetOut) => {
    const broken = s.jobs.filter((j) => j.state === "cancelled" || j.state === "failed" || j.outcome === "failed").length;
    return <Row key={s.set_id} id={s.set_id} checked={value.includes(s.set_id)} onToggle={toggle} name={s.name} disabled={broken > 0}
      detail={`${s.jobs.filter(completed).length} of ${s.jobs.length} finished` +
        (broken > 0 ? `; ${broken} failed or cancelled, so a job waiting for this set would not start` : "")} />;
  };
  return (
    <Fieldset legend="Start after these jobs finish">
      <Hint>If one of them fails, this job does not start, and it shows which one failed. A job set stands for every job in it.</Hint>
      <label className="my-2 flex flex-col gap-1">
        <span className="font-medium">Filter the jobs and job sets</span>
        <Input className="max-w-sm" value={filter} onChange={(e) => setFilter(e.target.value)} />
      </label>
      {loading ? <Hint role="status">Loading the project&apos;s jobs.</Hint>
        : none ? <Hint role="status">{filter.trim() ? "No job or job set matches the filter." : "No jobs or job sets in this project to wait for."}</Hint>
        : (
          <div className="max-h-72 overflow-y-auto">
            {openSets.length > 0 && (
              <Section title="Job sets">{openSets.map((s) => setRow(s))}</Section>
            )}
            {openJobs.length > 0 && (
              <Section title="Jobs">
                {openJobs.map((j) => <Row key={j.job_id} id={j.job_id} checked={value.includes(j.job_id)} onToggle={toggle} name={j.name} detail={jobStatusText(j)} />)}
              </Section>
            )}
            {finishedSets.length > 0 && (
              <Section title="Finished job sets (the new job starts at once after these)">{finishedSets.map((s) => setRow(s))}</Section>
            )}
            {finishedJobs.length > 0 && (
              <Section title="Finished jobs (the new job starts at once after these)">
                {finishedJobs.map((j) => <Row key={j.job_id} id={j.job_id} checked={value.includes(j.job_id)} onToggle={toggle} name={j.name} detail={jobStatusText(j)} />)}
              </Section>
            )}
          </div>
        )}
      {truncated && <Hint>The lists show the newest jobs and job sets. Type in the filter to find an older job; older job sets are not listed.</Hint>}
    </Fieldset>
  );
}

const completed = (j: JobOut) => j.state === "finished" && j.outcome === "completed";
const allCompleted = (s: SetOut) => s.jobs.length > 0 && s.jobs.every(completed);
