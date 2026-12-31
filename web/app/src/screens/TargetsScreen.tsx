// Compute targets and their queues (spec section 4, Scheduling): each target's connection
// state, its concurrency limit and run windows, and its queue, which the researcher reorders
// with buttons or with Alt+Up and Alt+Down. Each target is one TargetPanel; an SSH or Slurm target
// (Plan 3) adds its connection, automation host and engine image as a section of that panel
// (RemoteTargets.tsx). The form that adds a target opens above the list, and the setup of a new
// cluster takes the form's place, so the researcher finds its login prompt without scrolling.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState, type FormEvent } from "react";
import { Facts, Field, Hint, Panel, PanelHead } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import type { JobOut, TargetOut } from "../api/types";
import { JOB_PAGE_SIZE } from "../api/port";
import { useApi } from "../app/api-context";
import { holdText, jobCalculation, jobStatusText } from "../format/labels";
import { formatLocal } from "../format/time";
import { targetView } from "../live/connection";
import { useLink } from "../live/LiveProvider";
import { windowProblem, WINDOW_FORM } from "../schedule/windows";
import { ErrorNote, StateBadge, StatusBadge } from "../ui/Badges";
import { CONNECTION_ICON } from "../ui/icons";
import { Pager } from "../ui/Pager";
import { RowTable } from "../ui/RowTable";
import { AddTarget } from "./AddTarget";
import { ClusterSetupPanel } from "./ClusterSetup";
import { GuardWarning, RemotePanel } from "./RemoteTargets";

/** What a queued job waits for, in words: its holds' messages, or its state when nothing holds it. */
export function waitsFor(job: JobOut): string {
  return holdTexts(job).join("; ") || jobStatusText(job);
}

/** The holds of a job in words; the dependency hold names the jobs it waits for, not their IDs. */
export function holdTexts(job: JobOut): string[] {
  return job.holds.map((h) => holdText(job, h));
}

function Queue({ target }: { target: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const [offset, setOffset] = useState(0);
  const queued = useQuery({ queryKey: ["jobs", { target, state: "queued", order: "queue", offset }], placeholderData: keepPreviousData,
    queryFn: () => api.jobs({ target, state: ["queued"], order: "queue", limit: JOB_PAGE_SIZE, offset }) });
  const move = useMutation({ mutationFn: (v: { job: string; before?: string; after?: string }) =>
    api.move(v.job, { before: v.before ?? null, after: v.after ?? null, to: null }) });
  // The service lists the queue in the scheduler's own order (order=queue).
  const rows = queued.data?.items ?? [];
  const shift = (job: JobOut, up: boolean) => {
    const i = rows.findIndex((r) => r.job_id === job.job_id);
    const neighbour = rows[up ? i - 1 : i + 1];
    if (neighbour) move.mutate(up ? { job: job.job_id, before: neighbour.job_id } : { job: job.job_id, after: neighbour.job_id });
  };
  return (
    <>
      <RowTable rows={rows} rowKey={(j) => j.job_id} label={`Queue of target ${target}`}
        empty="No job is queued on this target."
        rowHref={(j) => `#/jobs/${j.job_id}`}
        onOpen={(j) => void navigate({ to: "/jobs/$jobId", params: { jobId: j.job_id } })}
        onKey={(j, e) => {
          if (e.altKey && (e.key === "ArrowUp" || e.key === "ArrowDown")) { shift(j, e.key === "ArrowUp"); return true; }
          return false;
        }}
        columns={[
          { header: "Order", cell: (j) => offset + rows.indexOf(j) + 1, className: "num" },
          { header: "Molecule", cell: (j) => j.name, fullText: (j) => j.name, className: "w-1/4" },
          { header: "Calculation", cell: (j) => jobCalculation(j), fullText: jobCalculation, className: "w-1/4" },
          { header: "Priority", cell: (j) => j.priority, className: "num" },
          { header: "Waits for", cell: (j) => <><StateBadge job={j} /> <span className="ml-1">{holdTexts(j).join("; ")}</span></>,
            fullText: waitsFor, className: "w-1/4" },
          { header: "Start time", cell: (j) => j.not_before ? formatLocal(j.not_before) : "as soon as possible" },
          { header: "Move", cell: (j) => (
            <span className="inline-flex gap-1.5">
              <Button type="button" size="sm" variant="outline" onClick={() => shift(j, true)} aria-label={`Move ${j.name} up`}>Up</Button>
              <Button type="button" size="sm" variant="outline" onClick={() => shift(j, false)} aria-label={`Move ${j.name} down`}>Down</Button>
            </span>) },
        ]} />
      <Pager page={queued.data} noun="queued jobs" label={`Pages of the queue of target ${target}`} onOffset={setOffset} />
      <ErrorNote error={move.error} />
    </>
  );
}

function TargetSettings({ t }: { t: TargetOut }) {
  const api = useApi();
  const client = useQueryClient();
  const [max, setMax] = useState(String(t.config.max_concurrent ?? 1));
  // A Slurm cluster allocates its own GPUs, so only other targets share a GPU between jobs.
  const sharesGpus = t.config.kind !== "slurm";
  const [perGpu, setPerGpu] = useState(String(t.config.jobs_per_gpu ?? 1));
  const [windows, setWindows] = useState((t.config.run_windows ?? []).join("\n"));
  const [gpuMemory, setGpuMemory] = useState(t.config.gpu_memory_gb == null ? "" : String(t.config.gpu_memory_gb));
  const lines = windows.split("\n").map((w) => w.trim()).filter(Boolean);
  const problems = lines.map(windowProblem).filter((p): p is string => p !== null);
  const gb = gpuMemory.trim();
  if (gb !== "" && !(/^\d+(\.\d+)?$/.test(gb) && Number(gb) >= 0.25 && Number(gb) <= 1024)) {
    problems.push("Give the GPU memory per job in GB, from 0.25 to 1024, or leave it empty for the default.");
  }
  const save = useMutation({ mutationFn: () => api.patchTarget(t.name, { max_concurrent: Number(max), run_windows: lines,
      ...(sharesGpus ? { jobs_per_gpu: Number(perGpu) } : {}),
      ...(gb === "" ? { clear: ["gpu_memory_gb" as const] } : { gpu_memory_gb: Number(gb) }) }),
    onSuccess: () => void client.invalidateQueries({ queryKey: ["targets"] }) });
  const perGpuValid = !sharesGpus || (/^\d+$/.test(perGpu) && Number(perGpu) >= 1 && Number(perGpu) <= 16);
  const valid = /^\d+$/.test(max) && Number(max) >= 1 && Number(max) <= 64 && perGpuValid && problems.length === 0;
  const submit = (e: FormEvent) => { e.preventDefault(); if (valid) save.mutate(); };
  return (
    <form onSubmit={submit} aria-label={`Settings of target ${t.name}`}>
      <Field label="Jobs at once (1 to 64)">
        <Input className="w-24" value={max} onChange={(e) => setMax(e.target.value)} inputMode="numeric" /></Field>
      {sharesGpus && <Field label="GPU jobs per GPU (1 to 16)" hint="With more than 1, several small GPU jobs share one GPU; each still counts towards the jobs at once.">
        <Input className="w-24" value={perGpu} onChange={(e) => setPerGpu(e.target.value)} inputMode="numeric" /></Field>}
      <Field label="Run windows, one per line" hint={<>Jobs start only inside a window, in this computer's local time; a running job is not
          stopped when its window closes. Leave empty to start jobs at any time. Form: {WINDOW_FORM}.</>}>
        <Textarea className="font-mono" rows={3} value={windows} onChange={(e) => setWindows(e.target.value)}
          placeholder="mon-fri 20:00-07:00" /></Field>
      <Field label="GPU memory per job, in GB" hint={<>A GPU job on this target uses at most this much of its GPU&apos;s memory. Leave it
          empty for the default: {t.config.kind === "local-docker"
            ? "the GPU's memory less 2 GB or a quarter of it, whichever is more, so the desktop keeps room"
            : "90% of the GPU's memory"}.</>}>
        <Input className="w-24" value={gpuMemory} onChange={(e) => setGpuMemory(e.target.value)} inputMode="decimal"
          placeholder="default" /></Field>
      {problems.map((p) => <Hint key={p} className="text-error" role="alert">{p}</Hint>)}
      <div className="mt-3 flex items-center gap-3">
        <Button variant="outline" disabled={!valid || save.isPending}>Save target {t.name}</Button>
        {save.isSuccess && <Hint as="span" role="status"> Saved.</Hint>}
      </div>
      <ErrorNote error={save.error} />
    </form>
  );
}

/** One compute target: its connection state, its queue and its settings. */
function TargetPanel({ t }: { t: TargetOut }) {
  const { link, lastHeard } = useLink();
  const view = targetView(t, link, lastHeard);
  const Glyph = CONNECTION_ICON[view.icon];
  return (
    <Panel aria-labelledby={`target-${t.name}`}>
      <PanelHead className="mb-1">
        <h2 id={`target-${t.name}`} className="m-0">Target {t.name}</h2>
        <StatusBadge tone={view.tone} icon={<Glyph aria-hidden="true" className="size-3.5" />}>{view.label}</StatusBadge>
      </PanelHead>
      <p className="mb-3 text-text2">{view.tooltip}</p>
      <GuardWarning name={t.name} host={t.config.remote?.automation?.host ?? t.config.remote?.host ?? ""} guard={t.automation_guard} />
      {t.connection && <RemotePanel t={t} />}
      {/* The queue takes the panel's full width, so its columns stay readable; the settings follow. */}
      <section aria-labelledby={`queue-${t.name}`}><h3 id={`queue-${t.name}`} className="mb-2 font-semibold">Queue</h3><Queue target={t.name} /></section>
      <section aria-labelledby={`settings-${t.name}`} className="mt-5 max-w-2xl"><h3 id={`settings-${t.name}`} className="mb-2 font-semibold">Settings</h3><TargetSettings t={t} /></section>
    </Panel>
  );
}

export function TargetsScreen() {
  const api = useApi();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const service = useQuery({ queryKey: ["service"], queryFn: () => api.service() });
  const setups = useQuery({ queryKey: ["cluster-setups"], queryFn: () => api.clusterSetups() });
  const [adding, setAdding] = useState(false);
  return (
    <>
      <Panel aria-labelledby="service-title">
        <PanelHead>
          <h1 id="service-title">Targets and queues</h1>
          <Button type="button" variant="outline" aria-expanded={adding} onClick={() => setAdding(!adding)}>{adding ? "Close the form" : "Add a target"}</Button>
        </PanelHead>
        {service.data && (
          <Facts>
            <dt>Workbench service</dt><dd>version {service.data.version}, at {service.data.url}, started {formatLocal(service.data.started_at)}</dd>
            <dt>Sleep</dt><dd>{service.data.sleep}</dd>
            <dt>Notifications</dt><dd>{service.data.notifications}</dd>
            {service.data.storage_problem && <><dt>Storage</dt><dd className="text-error">{service.data.storage_problem}</dd></>}
          </Facts>
        )}
        <ErrorNote error={targets.error ?? service.error} />
      </Panel>
      {(setups.data ?? []).map((s) => <ClusterSetupPanel key={s.name} name={s.name} />)}
      {adding && <AddTarget onStarted={() => setAdding(false)} />}
      {(targets.data ?? []).map((t) => <TargetPanel key={t.name} t={t} />)}
    </>
  );
}
