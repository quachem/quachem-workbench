import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { Plus } from "lucide-react";
import { useState, type KeyboardEvent } from "react";
import { Facts, Fieldset, Panel, PanelActions, PanelHead } from "@/components/app/layout";
import { DateTimePicker } from "@/components/ui/date-time-picker";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { JobOut, TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { useRememberProject } from "../app/current-project";
import { Breadcrumbs } from "../ui/Breadcrumbs";
import { jobCalculation, STATE_LABEL, submittedBy } from "../format/labels";
import { formatLocal, fromLocalInput, toLocalInput } from "../format/time";
import { ExportPanel, ProvenancePanel, ResultSummaryPanel, StructurePanel } from "../results/ResultPanels";
import { isStub } from "../chem/stub";
import { OptimisationSteps } from "../results/OptimisationSteps";
import { SpectrumView } from "../results/SpectrumView";
import { UvVisView } from "../results/UvVisView";
import { ErrorNote, HoldList, LastChecked, Marking, ProvisionalNote, StateBadge, StateConfirmation, StubNotice } from "../ui/Badges";
import { ApprovalActions, awaitsApproval } from "../ui/ApprovalActions";
import { ConfirmDialog } from "../ui/Dialog";
import { ProgressPanel } from "../ui/Progress";
import { useNow } from "../ui/useNow";
import { useSettingLabels } from "../ui/useSettingLabels";

/** The host a remote target reaches, or the target's name while the target list is not read yet. */
function remoteHost(target: string, targets: TargetOut[] | undefined): string {
  return targets?.find((t) => t.name === target)?.config.remote?.host ?? target;
}

const APPROVAL_TEXT: Record<JobOut["approval"], string> = { not_required: "Not needed", pending: "Waiting for your approval",
  approved: "Approved", rejected: "Rejected" };

/** The reasons the job waits or waited: its submission's reasons that hold it, then its own, as qcw activity names them. */
function approvalReasons(j: JobOut): string {
  const reasons = [...new Set([...j.submission_reasons, ...j.approval_reasons])];
  return reasons.length ? `: ${reasons.join("; ")}` : "";
}

type Tab = "summary" | "structure" | "spectrum" | "uvvis" | "export" | "provenance";

function Tabs({ tabs, current, onChange }: { tabs: { id: Tab; label: string }[]; current: Tab;
  onChange: (t: Tab) => void }) {
  const keyDown = (e: KeyboardEvent, index: number) => {
    const next = e.key === "ArrowRight" ? index + 1 : e.key === "ArrowLeft" ? index - 1 : null;
    if (next === null) return;
    const tab = tabs[(next + tabs.length) % tabs.length]!;
    onChange(tab.id);
    document.getElementById(`tab-${tab.id}`)?.focus();
  };
  return (
    // Folder tabs on the result card's top edge, sticky so the views stay in reach while the researcher
    // scrolls through a long result. The row's bottom border is the card's top edge; the selected tab takes
    // the card's surface and covers that border, so it joins the card, and the others stay recessed. The page colour behind them keeps the
    // content from showing through, and its shadow in the page colour covers the scroll area's top padding.
    <div role="tablist" className="sticky top-0 z-10 flex flex-wrap gap-1 border-b border-border bg-background pt-1 shadow-[0_-1.5rem_0_0_var(--background)]" aria-label="Result views">
      {tabs.map((t, i) => (
        <button key={t.id} id={`tab-${t.id}`} role="tab" type="button" aria-selected={t.id === current}
          aria-controls={`panel-${t.id}`} tabIndex={t.id === current ? 0 : -1}
          className="relative -mb-px h-9 shrink-0 rounded-t-lg rounded-b-none border border-border bg-head px-3.5 text-muted-foreground shadow-field hover:text-foreground aria-selected:border-b-surface aria-selected:bg-surface aria-selected:font-semibold aria-selected:text-foreground aria-selected:shadow-none"
          onClick={() => onChange(t.id)} onKeyDown={(e) => keyDown(e, i)}>{t.label}</button>
      ))}
    </div>
  );
}

function Schedule({ job }: { job: JobOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [when, setWhen] = useState(job.not_before ? toLocalInput(job.not_before) : "");
  const [priority, setPriority] = useState(String(job.priority));
  const done = (j: JobOut) => client.setQueryData(["job", j.job_id], j);
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.reschedule(job.job_id, v), onSuccess: done });
  const prio = useMutation({ mutationFn: (p: number) => api.setPriority(job.job_id, p), onSuccess: done });
  const move = useMutation({ mutationFn: (to: "top" | "bottom") => api.move(job.job_id, { to }), onSuccess: done });
  const error = reschedule.error ?? prio.error ?? move.error;
  return (
    <Fieldset legend="Schedule">
      <div className="flex flex-wrap items-end gap-2">
        <label className="flex items-center gap-2"><span className="shrink-0">Start at</span> <DateTimePicker value={when} onChange={(v) => { setWhen(v); if (v === "" && job.not_before !== null) reschedule.mutate(null); }} placeholder="As soon as possible" noneLabel="As soon as possible" /></label>
        <Button type="button" variant="outline" disabled={when === ""} onClick={() => reschedule.mutate(fromLocalInput(when))}>Set start time</Button>
        <Button type="button" variant="outline" disabled={job.not_before === null} onClick={() => { setWhen(""); reschedule.mutate(null); }}>Start as soon as possible</Button>
      </div>
      <div className="mt-2 flex flex-wrap items-end gap-2">
        <label className="flex items-center gap-2">Priority <Input type="number" className="w-24" value={priority} onChange={(e) => setPriority(e.target.value)} /></label>
        <Button type="button" variant="outline" onClick={() => prio.mutate(Number(priority))}>Set priority</Button>
        <Button type="button" variant="outline" onClick={() => move.mutate("top")}>Move to the top of the queue</Button>
        <Button type="button" variant="outline" onClick={() => move.mutate("bottom")}>Move to the bottom</Button>
      </div>
      <ErrorNote error={error} />
    </Fieldset>
  );
}

/** The job's states in order, as a compact vertical timeline: a dot at each step on a line down the side. */
function History({ job }: { job: JobOut }) {
  const last = job.history.length - 1;
  return (
    <ol aria-label="History" className="m-0 list-none p-0">
      {job.history.map((h, i) => (
        <li key={`${h.state}-${h.at}`} className="relative flex flex-wrap items-baseline gap-x-3 pb-1.5 pl-5 last:pb-0">
          {i < last && <span aria-hidden="true" className="absolute top-[0.6rem] -bottom-[0.45rem] left-[3px] w-px bg-input/70" />}
          <span aria-hidden="true" className={`absolute top-[0.45rem] left-0 size-[7px] rounded-full ${i === last ? "bg-brand" : "bg-input"}`} />
          <span className="min-w-[5.5rem] text-foreground">{STATE_LABEL[h.state]}</span>
          <span className="text-muted-foreground tabular-nums">{formatLocal(h.at)}</span>
        </li>
      ))}
    </ol>
  );
}

/**
 * A job's page, built afresh for each job: the schedule fields, the open tab, a pending confirmation and
 * the IR tab's measured peaks belong to one job, so following a link to another job never shows or saves
 * them there.
 */
export function JobPage({ jobId }: { jobId: string }) {
  return <JobScreen key={jobId} jobId={jobId} />;
}

export function JobScreen({ jobId }: { jobId: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const now = useNow();
  const labels = useSettingLabels();
  const [tab, setTab] = useState<Tab>("summary");
  // The modes the Summary tab's "Show this mode" link asks the IR tab to highlight.
  const [highlightModes, setHighlightModes] = useState<number[]>([]);
  const showModes = (modes: number[]) => { setHighlightModes(modes); setTab("spectrum"); };
  const [confirmCancel, setConfirmCancel] = useState(false);
  const job = useQuery({ queryKey: ["job", jobId], queryFn: () => api.job(jobId) });
  const j = job.data;
  // The host's name for a job on a remote target; the target list is read only for such a job.
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets(), enabled: !!j?.remote_folder });
  useRememberProject(j?.project_id);
  const result = useQuery({ queryKey: ["result", jobId], queryFn: () => api.result(jobId),
    enabled: j?.state === "finished" && j.result_available });
  const cancel = useMutation({ mutationFn: () => api.cancel(jobId) });
  const rerun = useMutation({ mutationFn: () => api.rerun(jobId),
    onSuccess: (out) => void navigate({ to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }) });
  if (job.error) return <ErrorNote error={job.error} />;
  if (!j) return <p>Loading the job...</p>;
  const out = result.data;
  const tabs: { id: Tab; label: string }[] = [{ id: "summary", label: "Summary" }];
  if (out?.result.final_molecule) tabs.push({ id: "structure", label: "Structure" });
  if (out?.result.vibrations) tabs.push({ id: "spectrum", label: "IR spectrum" });
  if (out?.result.excited_states) tabs.push({ id: "uvvis", label: "UV-Vis spectrum" });
  if (out && (out.summary.status === "completed" || out.summary.ground_state_kept)) tabs.push({ id: "export", label: "Export" });
  if (out) tabs.push({ id: "provenance", label: "Provenance" });
  const shown = tabs.some((t) => t.id === tab) ? tab : "summary";
  const crumbs = [{ label: "Projects", to: "#/projects" }, { label: j.project_name, to: `#/projects/${j.project_id}` },
    ...(j.set_id && j.set_name ? [{ label: j.set_name, to: `#/sets/${j.set_id}` }] : []), { label: j.name }];
  return (
    <>
      <Breadcrumbs items={crumbs} />
      <Panel aria-labelledby="job-title">
        <PanelHead>
          <h1 id="job-title" className="mr-1">{j.name}</h1>
          <StateBadge job={j} />
          <LastChecked job={j} now={now} labelled />
          <PanelActions>
            {awaitsApproval(j) && <ApprovalActions job={j} size="default" />}
            {!["finished", "failed", "cancelled"].includes(j.state) && !awaitsApproval(j) &&
              <Button type="button" variant="destructive" onClick={() => setConfirmCancel(true)}>Cancel the job</Button>}
            <Button type="button" variant="outline" onClick={() => rerun.mutate()}>Run again</Button>
            <Button asChild variant="outline"><Link to="/submit" search={{ project: j.project_id }}><Plus />New job in this project</Link></Button>
          </PanelActions>
        </PanelHead>
        {confirmCancel && (
          <ConfirmDialog title="Cancel this job?"
            body="The job stops, and any result it has not written is lost. A job that has not started is removed from the queue."
            confirm="Cancel the job" cancel="Keep the job" onConfirm={() => cancel.mutate()} onClose={() => setConfirmCancel(false)} />
        )}
        <StateConfirmation job={j} />
        <HoldList job={j} />
        <ProgressPanel job={j} />
        {j.late_start && <Marking as="p" tone="warning" role="note">Started late: scheduled for {formatLocal(j.late_start.scheduled_for)}; {j.late_start.reason}.</Marking>}
        {j.failure && <Marking as="p" tone="error" role="alert">{j.failure.message}{j.failure.dependency_id && <> (<Link to="/jobs/$jobId" params={{ jobId: j.failure.dependency_id }}>open that job</Link>)</>}</Marking>}
        {j.set_id && j.set_name && (
          <p className="mb-2"><Link to="/sets/$setId" params={{ setId: j.set_id }}>Part of job set: {j.set_name}</Link></p>
        )}
        <Facts>
          <dt>Calculation</dt><dd>{jobCalculation(j)}</dd>
          <dt>Target</dt><dd>{j.target}</dd>
          <dt>Submitted</dt><dd>{formatLocal(j.created_at)}; {submittedBy(j)}</dd>
          {j.approval !== "not_required" && <><dt>Approval</dt><dd>{APPROVAL_TEXT[j.approval]}{approvalReasons(j)}</dd></>}
          {j.depends_on.length > 0 && <><dt>Starts after</dt><dd>{j.depends_on.map((id, i) => <span key={id}>{i > 0 && ", "}<Link to="/jobs/$jobId" params={{ jobId: id }}>{j.depends_on_names[i] ?? id}</Link></span>)}</dd></>}
          {j.not_before && <><dt>Start time</dt><dd>{formatLocal(j.not_before)}</dd></>}
          {j.rerun_of && <><dt>Re-run of</dt><dd><Link to="/jobs/$jobId" params={{ jobId: j.rerun_of }}>{j.rerun_of}</Link></dd></>}
          <dt>History</dt><dd><History job={j} /></dd>
          <dt>Job folder</dt><dd className="mono break-all">{j.bundle_dir}</dd>
          {j.remote_folder && <><dt>Job folder on {remoteHost(j.target, targets.data)}</dt><dd className="mono break-all">{j.remote_folder}</dd></>}
        </Facts>
        <ProvisionalNote keys={j.provisional_defaults} onOpenProvenance={tabs.some((t) => t.id === "provenance") ? () => setTab("provenance") : undefined} />
        {j.state === "queued" && <Schedule job={j} />}
        <ErrorNote error={cancel.error ?? rerun.error} />
      </Panel>
      {out && (
        <div>
          <Tabs tabs={tabs} current={shown} onChange={setTab} />
          <Panel aria-label="Result" className="rounded-t-none border-t-0">
            {isStub(out) && <StubNotice />}
            <div role="tabpanel" id={`panel-${shown}`} aria-labelledby={`tab-${shown}`}>
              {shown === "summary" && <><ResultSummaryPanel out={out} onShowMode={out.result.vibrations ? showModes : undefined} /><OptimisationSteps result={out.result} /></>}
              {shown === "structure" && <StructurePanel job={j} out={out} />}
              {shown === "spectrum" && <SpectrumView job={j} out={out} highlightModes={highlightModes} />}
              {shown === "uvvis" && <UvVisView job={j} out={out} />}
              {shown === "export" && <ExportPanel job={j} out={out} labels={labels} />}
              {shown === "provenance" && <ProvenancePanel job={j} out={out} labels={labels} />}
            </div>
          </Panel>
        </div>
      )}
      <ErrorNote error={result.error} />
    </>
  );
}
