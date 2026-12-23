import { useMutation, useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "@tanstack/react-router";
import { Plus } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Facts, Panel, PanelActions, PanelHead } from "@/components/app/layout";
import { JobSchedule } from "@/components/job/SchedulePanel";
import { Button } from "@/components/ui/button";
import type { JobOut, TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { useRememberProject } from "../app/current-project";
import { Breadcrumbs } from "../ui/Breadcrumbs";
import { APPROVAL_SKIPPED_TEXT, jobCalculation, STATE_LABEL, submittedBy } from "../format/labels";
import { formatLocal } from "../format/time";
import { ExportPanel, ProvenancePanel, ResultSummaryPanel, StructurePanel } from "../results/ResultPanels";
import { isStub } from "../chem/stub";
import { OptimisationSteps } from "../results/OptimisationSteps";
import { SpectrumView } from "../results/SpectrumView";
import { UvVisView } from "../results/UvVisView";
import { TsView } from "../results/TsView";
import { ScanView } from "../results/ScanView";

// The NMR view loads with its tab, so a job page without shifts does not carry it (NMR plan, interface budget).
const NmrView = lazy(() => import("../results/NmrView").then((m) => ({ default: m.NmrView })));
const PeriodicResultView = lazy(() => import("../results/PeriodicResultView").then((m) => ({ default: m.PeriodicResultView })));
import { ScriptResultView, TrustLabel } from "../results/ScriptResultView";
import { PreparationResultView, QmmmResultView } from "../results/ProteinResultViews";
import { ScriptReview } from "../ui/ScriptReview";
import { ErrorNote, HoldList, LastChecked, Marking, ProvisionalNote, StateBadge, StateConfirmation, StubNotice } from "../ui/Badges";
import { ApprovalActions, awaitsApproval } from "../ui/ApprovalActions";
import { UnvalidatedNotes } from "../ui/UnvalidatedNotes";
import { ConfirmDialog } from "../ui/Dialog";
import { ProgressPanel } from "../ui/Progress";
import { useNow } from "../ui/useNow";
import { CopyBlock } from "../ui/CopyBlock";
import { useSettingLabels } from "../ui/useSettingLabels";
import { Tabs } from "../ui/Tabs";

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

type Tab = "summary" | "ts" | "scan" | "structure" | "spectrum" | "uvvis" | "nmr" | "export" | "provenance";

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

/** "View job script": the batch or launch script the workbench wrote for a remote job, read when the researcher opens it. */
function JobScriptView({ jobId }: { jobId: string }) {
  const api = useApi();
  const [open, setOpen] = useState(false);
  const script = useQuery({ queryKey: ["job-script", jobId], queryFn: () => api.remoteJobScript(jobId), enabled: open });
  return (
    <details className="mt-2" onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}>
      <summary className="cursor-pointer font-medium">View job script</summary>
      {script.data && (
        <CopyBlock as="pre" label="job script" text={script.data.text}
          className="mt-1 max-h-96 overflow-auto rounded-md bg-head p-2 text-xs whitespace-pre-wrap break-all">{script.data.text}</CopyBlock>
      )}
      {!script.data && open && !script.error && <p>Loading the job script...</p>}
      <ErrorNote error={script.error} />
    </details>
  );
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
    enabled: j?.state === "finished" && j.result_available && j.kind === "calculation" });
  const scriptResult = useQuery({ queryKey: ["result", jobId, "script"], queryFn: () => api.scriptResult(jobId),
    enabled: j?.state === "finished" && j.result_available && j.kind === "script" });
  const qmmmResult = useQuery({ queryKey: ["result", jobId, "qmmm"], queryFn: () => api.qmmmResult(jobId),
    enabled: j?.state === "finished" && j.result_available && j.kind === "qmmm" });
  const preparation = useQuery({ queryKey: ["result", jobId, "prepare-protein"], queryFn: () => api.preparationResult(jobId),
    enabled: j?.state === "finished" && j.result_available && j.kind === "prepare-protein" });
  const periodicResult = useQuery({ queryKey: ["result", jobId, "periodic"], queryFn: () => api.periodicResult(jobId),
    enabled: j?.state === "finished" && j.result_available && j.kind === "periodic" });
  // A transition state in a reaction set has its IRC ends compared on the set's page.
  const set = useQuery({ queryKey: ["set", j?.set_id], queryFn: () => api.set(j!.set_id!),
    enabled: !!j?.set_id && j.task === "ts" });
  const cancel = useMutation({ mutationFn: () => api.cancel(jobId) });
  const rerun = useMutation({ mutationFn: () => api.rerun(jobId),
    onSuccess: (out) => void navigate({ to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }) });
  if (job.error) return <ErrorNote error={job.error} />;
  if (!j) return <p>Loading the job...</p>;
  const out = result.data;
  const isScript = j.kind === "script";
  const scriptOut = isScript ? scriptResult.data : undefined;
  // A script job is approved where its whole script is shown, in the body of the page.
  const scriptApproval = isScript && awaitsApproval(j);
  const tabs: { id: Tab; label: string }[] = [{ id: "summary", label: "Summary" }];
  if (out?.result.ts_search) tabs.push({ id: "ts", label: "Transition state" });
  if (out?.result.scan) tabs.push({ id: "scan", label: "Scan" });
  if (out?.result.final_molecule) tabs.push({ id: "structure", label: "Structure" });
  if (out?.result.vibrations) tabs.push({ id: "spectrum", label: "IR spectrum" });
  if (out?.result.excited_states) tabs.push({ id: "uvvis", label: "UV-Vis spectrum" });
  if (out?.result.nmr) tabs.push({ id: "nmr", label: "NMR shifts" });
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
            {awaitsApproval(j) && !scriptApproval && <ApprovalActions job={j} size="default" />}
            {!["finished", "failed", "cancelled"].includes(j.state) && !awaitsApproval(j) &&
              <Button type="button" variant="destructive" onClick={() => setConfirmCancel(true)}>Cancel the job</Button>}
            <Button type="button" variant="outline" onClick={() => rerun.mutate()}>Run again</Button>
            <Button asChild variant="outline"><Link to="/submit" search={{ project: j.project_id }}><Plus />New job in this project</Link></Button>
          </PanelActions>
        </PanelHead>
        {isScript && <TrustLabel notes={scriptOut?.unvalidated_notes ?? j.unvalidated.map((u) => u.note)} />}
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
          {j.approval_skipped && <><dt>Approval</dt><dd data-testid="approval-skipped">{APPROVAL_SKIPPED_TEXT[j.approval_skipped]}</dd></>}
          {j.depends_on.length > 0 && <><dt>Starts after</dt><dd>{j.depends_on.map((id, i) => <span key={id}>{i > 0 && ", "}<Link to="/jobs/$jobId" params={{ jobId: id }}>{j.depends_on_names[i] ?? id}</Link></span>)}</dd></>}
          {j.not_before && <><dt>Start time</dt><dd>{formatLocal(j.not_before)}</dd></>}
          {j.rerun_of && <><dt>Re-run of</dt><dd><Link to="/jobs/$jobId" params={{ jobId: j.rerun_of }}>{j.rerun_of}</Link></dd></>}
          <dt>History</dt><dd><History job={j} /></dd>
          <dt>Job folder</dt><dd className="mono break-all">{j.bundle_dir}</dd>
          {j.remote_folder && <><dt>Job folder on {remoteHost(j.target, targets.data)}</dt><dd className="mono break-all">{j.remote_folder}</dd></>}
        </Facts>
        {j.remote_folder && <JobScriptView jobId={j.job_id} />}
        {!isScript && <UnvalidatedNotes notes={j.unvalidated} />}
        <ProvisionalNote keys={j.provisional_defaults} onOpenProvenance={tabs.some((t) => t.id === "provenance") ? () => setTab("provenance") : undefined} />
        {j.state === "queued" && <JobSchedule job={j} />}
        <ErrorNote error={cancel.error ?? rerun.error} />
        {scriptApproval && (
          <section aria-labelledby="script-approval-title" className="mt-4 border-t border-border pt-4">
            <h2 id="script-approval-title" className="mb-2">Read the script before you approve it</h2>
            <ScriptReview jobId={j.job_id} />
            <ApprovalActions job={j} size="default" scriptShown className="mt-3" />
          </section>
        )}
      </Panel>
      {isScript && !scriptApproval && <ScriptResultView job={j} out={scriptOut} labelled={false} />}
      {j.kind === "qmmm" && <QmmmResultView job={j} out={qmmmResult.data} />}
      {j.kind === "periodic" && periodicResult.data && <Suspense fallback={<p>Loading the result…</p>}>
        <PeriodicResultView job={j} out={periodicResult.data} labels={labels} /></Suspense>}
      {j.kind === "prepare-protein" && <PreparationResultView job={j} out={preparation.data} />}
      {out && (
        <div>
          <Tabs tabs={tabs} current={shown} onChange={setTab} />
          <Panel aria-label="Result" className="rounded-t-none border-t-0">
            {isStub(out) && <StubNotice />}
            <div role="tabpanel" id={`panel-${shown}`} aria-labelledby={`tab-${shown}`}>
              {shown === "summary" && <><ResultSummaryPanel out={out} onShowMode={out.result.vibrations ? showModes : undefined} /><OptimisationSteps result={out.result} /></>}
              {shown === "ts" && <TsView out={out} inReactionSet={set.data?.set_kind === "reaction"} />}
              {shown === "scan" && <ScanView job={j} out={out} />}
              {shown === "structure" && <StructurePanel job={j} out={out} />}
              {shown === "spectrum" && <SpectrumView job={j} out={out} highlightModes={highlightModes} />}
              {shown === "uvvis" && <UvVisView job={j} out={out} />}
              {shown === "nmr" && <Suspense fallback={<p>Loading the NMR view…</p>}><NmrView job={j} out={out} /></Suspense>}
              {shown === "export" && <ExportPanel job={j} out={out} labels={labels} />}
              {shown === "provenance" && <ProvenancePanel job={j} out={out} labels={labels} />}
            </div>
          </Panel>
        </div>
      )}
      <ErrorNote error={result.error ?? scriptResult.error ?? qmmmResult.error ?? preparation.error ?? periodicResult.error} />
    </>
  );
}
