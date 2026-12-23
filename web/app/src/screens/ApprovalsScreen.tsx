// Jobs from the command line that exceed the researcher's limits wait here (spec section 4,
// "Approval for compute"), grouped by the submission that sent them: each job names its own reason,
// the submission's reason is shown once above its jobs, and one button approves every job of the
// submission that still waits. Only a browser session can approve, reject or change the limits;
// the service refuses the command line's token for these operations. A script job's whole script and
// its input files are shown above its row, so the researcher reads what will run before approving it.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Fragment, useEffect, useState, type FormEvent } from "react";
import { Field, Hint, Panel, PanelForm } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { ApprovalLimits, JobOut } from "../api/types";
import { useApi } from "../app/api-context";
import { jobCalculation } from "../format/labels";
import { formatLocal } from "../format/time";
import { ErrorNote } from "../ui/Badges";
import { ScriptReview } from "../ui/ScriptReview";
import { useJobScript } from "../ui/useJobScript";
import { AgentOptOut, APPROVAL_KEYS, useAgentOptOut } from "../ui/ApprovalActions";
import { UnvalidatedNotes } from "../ui/UnvalidatedNotes";
import { TableScroll } from "../ui/TableScroll";

// A refused decision (the job ended or was cancelled while it waited) removes the row, so the
// refusal is reported by the page, which stays mounted, and the list is read again.
function Waiting({ job, onRefused }: { job: JobOut; onRefused: (error: unknown) => void }) {
  const api = useApi();
  const client = useQueryClient();
  const [confirm, setConfirm] = useState(false);
  const [stopAsking, setStopAsking] = useState(false);
  const offer = useAgentOptOut(job);
  // Approving with "Don't ask again" changes the scripts setting as well.
  const settled = () => { for (const key of APPROVAL_KEYS) void client.invalidateQueries({ queryKey: [key] }); };
  const approve = useMutation({ mutationFn: () => (offer && stopAsking
    ? api.approve(job.job_id, { stop_asking_for_agent_scripts: true }) : api.approve(job.job_id)), onSuccess: settled,
    onError: (e) => { onRefused(e); settled(); } });
  const reject = useMutation({ mutationFn: () => api.reject(job.job_id), onSuccess: settled,
    onError: (e) => { onRefused(e); settled(); } });
  // A script job's Approve waits until its script has been read for the row above it.
  const script = useJobScript(job.job_id, job.kind === "script");
  return (
    <tr>
      <td><Link to="/jobs/$jobId" params={{ jobId: job.job_id }}>{job.name}</Link></td>
      <td>{jobCalculation(job)}<UnvalidatedNotes notes={job.unvalidated} compact /></td>
      <td>{job.target}</td>
      <td>{job.actor ?? "not labelled"}</td>
      <td>{formatLocal(job.created_at)}</td>
      <td>{job.approval_reasons.length > 0 ? job.approval_reasons.join("; ") : "the submission's reason above"}</td>
      {/* Wide enough for Approve, Reject and cancel and Keep on one line; they wrap only in a narrower window. */}
      <td className="min-w-[18.5rem]">
        <div className="flex flex-wrap items-center gap-1.5">
          <Button type="button" size="sm" onClick={() => approve.mutate()}
            disabled={approve.isPending || (job.kind === "script" && !script.data)} aria-label={`Approve ${job.name}`}>Approve</Button>
          {offer && <AgentOptOut checked={stopAsking} onChange={setStopAsking} disabled={approve.isPending} />}
          {confirm ? (
            <>
              <Button type="button" size="sm" variant="destructive" onClick={() => reject.mutate()} autoFocus
                aria-label={`Reject and cancel ${job.name}`}>Reject and cancel</Button>
              <Button type="button" size="sm" variant="outline" onClick={() => setConfirm(false)}>Keep</Button>
            </>
          ) : <Button type="button" size="sm" variant="destructive" onClick={() => setConfirm(true)} aria-label={`Reject ${job.name}`}>Reject</Button>}
        </div>
      </td>
    </tr>
  );
}

function Limits({ limits }: { limits: ApprovalLimits }) {
  const api = useApi();
  const client = useQueryClient();
  const [jobs, setJobs] = useState(String(limits.max_jobs_per_submission));
  const [atoms, setAtoms] = useState(String(limits.max_atoms));
  const [targets, setTargets] = useState((limits.targets_requiring_approval ?? []).join(", "));
  const [scripts, setScripts] = useState(limits.scripts_from_cli ?? false);
  useEffect(() => {
    setScripts(limits.scripts_from_cli ?? false);
    setJobs(String(limits.max_jobs_per_submission));
    setAtoms(String(limits.max_atoms));
    setTargets((limits.targets_requiring_approval ?? []).join(", "));
  }, [limits]);
  const save = useMutation({ mutationFn: () => api.setApprovalLimits({ max_jobs_per_submission: Number(jobs),
    max_atoms: Number(atoms), targets_requiring_approval: targets.split(",").map((t) => t.trim()).filter(Boolean),
    scripts_from_cli: scripts }),
  onSuccess: (s) => client.setQueryData(["settings"], s) });
  const valid = /^\d+$/.test(jobs) && Number(jobs) >= 1 && /^\d+$/.test(atoms) && Number(atoms) >= 1;
  const submit = (e: FormEvent) => { e.preventDefault(); if (valid) save.mutate(); };
  return (
    <PanelForm onSubmit={submit} aria-labelledby="limits-title">
      <h2 id="limits-title">Approval limits</h2>
      <Hint>When a job submitted from the command line, for example by an agent, goes over these limits, the
        workbench holds it here until you approve it. The workbench never holds a job you submit in this window.
        You can set these limits to catch mistakes, such as an agent submitting a far larger batch than you meant.
        Any program that runs under your account can change the settings file, so a program that sets out to get
        round the limits can do so. The workbench counts a job's atoms as a stand-in for its cost until it can
        estimate run times.</Hint>
      <Field label="Most jobs in one submission">
        <Input className="w-24" value={jobs} onChange={(e) => setJobs(e.target.value)} inputMode="numeric" /></Field>
      <Field label="Most atoms in one molecule">
        <Input className="w-24" value={atoms} onChange={(e) => setAtoms(e.target.value)} inputMode="numeric" /></Field>
      <Field label="Targets whose jobs always wait (comma-separated)">
        <Input value={targets} onChange={(e) => setTargets(e.target.value)} /></Field>
      <label className="mt-2 flex items-center gap-2"><input type="checkbox" checked={scripts} onChange={(e) => setScripts(e.target.checked)} />
        Every script from the command line needs approval</label>
      <Hint>A script that an agent submits waits for your approval whatever this says, unless you turned that off in Settings.</Hint>
      {!valid && <Hint className="text-error">Both limits must be whole numbers of at least 1.</Hint>}
      <div className="mt-3 flex items-center gap-3">
        <Button variant="outline" disabled={!valid || save.isPending}>Save the limits</Button>
        {save.isSuccess && <Hint as="span" role="status"> Saved.</Hint>}
      </div>
      <ErrorNote error={save.error} />
    </PanelForm>
  );
}

/** The waiting jobs by submission, in the order the list gives them. */
function bySubmission(jobs: readonly JobOut[]): JobOut[][] {
  const groups = new Map<string, JobOut[]>();
  for (const j of jobs) {
    const key = j.submission_id ?? j.job_id;
    groups.set(key, [...(groups.get(key) ?? []), j]);
  }
  return [...groups.values()];
}

function Submission({ jobs, onRefused }: { jobs: JobOut[]; onRefused: (error: unknown) => void }) {
  const api = useApi();
  const client = useQueryClient();
  const first = jobs[0]!;
  // The jobs of one submission share its route and actor, so the first job tells whether an agent sent scripts.
  const offer = useAgentOptOut(first);
  const [stopAsking, setStopAsking] = useState(false);
  const settled = () => { for (const key of APPROVAL_KEYS) void client.invalidateQueries({ queryKey: [key] }); };
  const approveAll = useMutation({ mutationFn: () => (offer && stopAsking
    ? api.approveSubmission(first.submission_id!, { stop_asking_for_agent_scripts: true }) : api.approveSubmission(first.submission_id!)),
  onSuccess: settled, onError: (e) => { onRefused(e); settled(); } });
  // Each script is shown once, above the first job of the submission that runs it.
  const runs = new Map<string, { first: string; count: number }>();
  for (const j of jobs) {
    if (!j.script) continue;
    const seen = runs.get(j.script.sha256);
    runs.set(j.script.sha256, seen ? { ...seen, count: seen.count + 1 } : { first: j.job_id, count: 1 });
  }
  const together = first.submission_id !== null && (jobs.length > 1 || first.submission_reasons.length > 0);
  return (
    <>
      {together && (
        <tr className="bg-head">
          <td colSpan={7}>
            <div className="flex flex-wrap items-center gap-3">
              <span>{jobs.length === 1 ? "1 job" : `${jobs.length} jobs`} from one submission
                {first.submission_reasons.length > 0 && <>; the submission waits because {first.submission_reasons.join("; ")}</>}.</span>
              {jobs.length > 1 && <Button type="button" size="sm" onClick={() => approveAll.mutate()} disabled={approveAll.isPending}>
                Approve all {jobs.length} from this submission</Button>}
              {jobs.length > 1 && offer && <AgentOptOut checked={stopAsking} onChange={setStopAsking} disabled={approveAll.isPending} />}
            </div>
          </td>
        </tr>
      )}
      {jobs.map((j) => (
        <Fragment key={j.job_id}>
          {j.kind === "script" && j.script && runs.get(j.script.sha256)?.first === j.job_id && (
            <tr><td colSpan={7}>
              {runs.get(j.script.sha256)!.count > 1 && <Hint className="mt-0">The {runs.get(j.script.sha256)!.count} jobs below run this script.</Hint>}
              <ScriptReview jobId={j.job_id} />
            </td></tr>
          )}
          <Waiting job={j} onRefused={onRefused} />
        </Fragment>
      ))}
    </>
  );
}

export function ApprovalsScreen() {
  const api = useApi();
  const waiting = useQuery({ queryKey: ["approvals"], queryFn: () => api.approvals() });
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  const [refusal, setRefusal] = useState<unknown>(null);
  return (
    <>
      <Panel aria-labelledby="approvals-title">
        <h1 id="approvals-title" className="mb-3">Jobs waiting for approval</h1>
        <ErrorNote error={waiting.error} />
        <ErrorNote error={refusal} />
        {waiting.data && waiting.data.length === 0 && <p className="text-muted-foreground">No job is waiting for approval.</p>}
        {waiting.data && waiting.data.length > 0 && (
          <TableScroll>
            <table className="rows" aria-label="Jobs waiting for approval">
              <thead><tr><th>Molecule</th><th>Calculation</th><th>Target</th><th>Submitted by</th><th>Submitted</th><th>Why it waits</th><th>Decision</th></tr></thead>
              <tbody>{bySubmission(waiting.data).map((g) => <Submission key={g[0]!.job_id} jobs={g} onRefused={setRefusal} />)}</tbody>
            </table>
          </TableScroll>
        )}
      </Panel>
      {settings.data && <Limits limits={settings.data.approval!} />}
    </>
  );
}
