// Adding and managing SSH and Slurm targets (spec section 3). The form names every problem the
// service would refuse before anything is sent; the panel connects, disconnects, sets up the
// automation host, sets up the cluster's own software (ClusterEnvironment) or builds the engine
// image, and removes the target. Login prompts are answered
// in the prompt dialog (live/LoginPrompts.tsx); nothing here holds a password.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactNode } from "react";
import { Facts, Field, Fieldset, Hint, PanelForm } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import type { WorkbenchApi } from "../api/port";
import type { AutomationSetupOut, TargetConfig, TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { formatLocal } from "../format/time";
import { ErrorNote, Marking } from "../ui/Badges";
import { CopyBlock } from "../ui/CopyBlock";
import { ClusterEnvironment } from "./ClusterEnvironment";

/** The words of DELAYED_HANDOVER_CAVEATS in jobs/targets.py (RemoteTargets.test.tsx). */
export const DELAYED_HANDOVER_CAVEATS = {
  early: "Slurm gets the job at once with its start time, so the job starts even if this computer is off or asleep then. It counts against this target's limit of jobs at once from now until it ends, so jobs submitted later may wait behind it.",
  at_start: "The workbench keeps the job and hands it to Slurm at its start time, so it takes no place in the limit of jobs at once before then. This computer must be on, awake and running the workbench at that time, or the job starts late.",
} as const;

/** DEFAULT_MEM_PER_JOB in jobs/targets.py: the provisional memory a new Slurm target's jobs ask for. */
export const DEFAULT_MEM_PER_JOB = "16G";

export interface RemoteForm {
  kind: "slurm" | "ssh";
  name: string;
  host: string;
  port: number;
  username: string;
  identity_file: string;
  remote_root: string;
  runtime: "apptainer" | "docker" | "enroot" | "cluster";
  image: string;
  image_variant: ImageVariant;
  modules: string;
  partition: string;
  account: string;
  time_limit: string;
  mem_per_job: string;
  cpus_per_job: number;
  gpus_per_job: number;
  max_concurrent: number;
  mail_user: string;
  delayed_handover: "early" | "at_start";
  stub: boolean;
  auto_reconnect: boolean;
  poll_seconds: number;
}

/** The engine image variants a remote target can use (RemoteConfig.image_variant), with their labels in the form. */
export type ImageVariant = "auto" | "cpu" | "gpu" | "cpu-full" | "gpu-full";
export const IMAGE_VARIANT_LABELS: Record<ImageVariant, string> = {
  auto: "Automatic", cpu: "CPU", gpu: "GPU", "cpu-full": "CPU with add-ons", "gpu-full": "GPU with add-ons",
};

export function emptyRemote(kind: "slurm" | "ssh"): RemoteForm {
  return { kind, name: "", host: "", port: 22, username: "", identity_file: "", remote_root: "",
    runtime: kind === "slurm" ? "cluster" : "docker", image: "", image_variant: "auto", modules: "", partition: "",
    account: "", time_limit: "24:00:00", mem_per_job: DEFAULT_MEM_PER_JOB, cpus_per_job: 8, gpus_per_job: 0,
    max_concurrent: kind === "slurm" ? 4 : 1, mail_user: "", delayed_handover: "early",
    stub: false, auto_reconnect: false, poll_seconds: 120 };
}

/** Problems the service would refuse (jobs/targets.py), named before anything is sent. */
export function remoteProblems(f: RemoteForm): string[] {
  const p: string[] = [];
  if (!/^[a-z0-9][a-z0-9_-]*$/.test(f.name)) p.push("The name uses lower-case letters, digits, - and _, and starts with a letter or digit.");
  if (!/^[A-Za-z0-9.:-]+$/.test(f.host)) p.push("The host is a name or an address, without spaces or a user part.");
  if (!Number.isInteger(f.port) || f.port < 1 || f.port > 65535) p.push("The port is a whole number from 1 to 65535; SSH uses 22.");
  if (!/^[A-Za-z_][A-Za-z0-9_.-]{0,63}$/.test(f.username)) p.push("Give your user name on the remote machine.");
  if (!/^\/(?:[A-Za-z0-9_.+-]+\/)*[A-Za-z0-9_.+-]+$/.test(f.remote_root) || f.remote_root.split("/").some((x) => x === "." || x === "..")) {
    p.push("Give the workbench's folder on the remote machine as an absolute path of plain names, for example /home/you/scratch/qcw.");
  }
  if (f.kind === "slurm" && !/^(?:\d{1,3}-\d{1,2}(?::\d{2}){0,2}|\d{1,5}(?::\d{2}){0,2})$/.test(f.time_limit)) {
    p.push("Write the time limit as sbatch does, for example 24:00:00 or 2-00:00:00.");
  }
  if (f.kind === "slurm" && f.mem_per_job.trim() !== "" && !/^\d{1,7}[KMGT]?$/.test(f.mem_per_job.trim())) {
    p.push("Write the memory per job as sbatch --mem does, for example 16G, or leave it empty.");
  }
  if (f.poll_seconds < 120) p.push("The workbench checks a remote target at most every 120 seconds.");
  if (f.kind === "slurm" && !(f.cpus_per_job >= 1)) p.push("Give the CPUs each job asks Slurm for, at least 1.");
  if (f.mail_user && !/^[A-Za-z0-9_.+-]{1,64}(?:@[A-Za-z0-9.-]{1,253})?$/.test(f.mail_user)) p.push("Give one email address or user name for Slurm's emails.");
  return p;
}

export function toConfig(f: RemoteForm): TargetConfig {
  const blank = (s: string) => (s.trim() === "" ? null : s.trim());
  const slurm = f.kind === "slurm" ? { partition: blank(f.partition), account: blank(f.account),
    time_limit: f.time_limit, mem_per_job: blank(f.mem_per_job), gpus_per_job: f.gpus_per_job,
    gpu_type: null, mail: f.mail_user ? { user: f.mail_user, types: ["END", "FAIL"] as ("END" | "FAIL")[] } : null,
    extra_directives: [], delayed_handover: f.delayed_handover } : null;
  return { name: f.name, kind: f.kind, engine: f.stub ? "stub" : "real", max_concurrent: f.max_concurrent,
    cpus_per_job: f.kind === "slurm" ? f.cpus_per_job : null, gpu_devices: null, jobs_per_gpu: 1, run_windows: [],
    min_free_disk_mb: 1024,
    remote: { connection: "ssh", host: f.host, port: f.port, username: f.username, identity_file: blank(f.identity_file),
      use_agent: true, use_ssh_config: true, remote_root: f.remote_root,
      runtime: f.runtime, image: blank(f.image), image_variant: f.image_variant,
      modules: f.modules.split(/\s+/).filter(Boolean), environment: null, environment_kind: "venv", setup: "cluster", engine_module: null, isolate_network: true,
      auto_reconnect: f.auto_reconnect, poll_seconds: f.poll_seconds, max_poll_seconds: Math.max(600, f.poll_seconds),
      command_timeout_seconds: 60, max_output_mb: 512, slurm, automation: null } };
}

function Choice({ name, checked, onChange, children }: {
  name: string; checked: boolean; onChange: () => void; children: ReactNode;
}) {
  return (
    <label className="my-1 flex items-start gap-2">
      <input type="radio" name={name} className="mt-0.5 shrink-0" checked={checked} onChange={onChange} />
      <span>{children}</span>
    </label>
  );
}

/** `onSaved` receives the created target; `framed` leaves out the form's own frame and heading, for a dialog. */
export function AddRemoteTarget({ initial, onSaved, framed }: {
  initial?: Partial<RemoteForm>; onSaved?: (t: TargetOut) => void; framed?: boolean;
} = {}) {
  const api = useApi();
  const client = useQueryClient();
  const [f, setF] = useState<RemoteForm>({ ...emptyRemote("slurm"), ...initial });
  const [tried, setTried] = useState(false);
  const save = useMutation({ mutationFn: () => api.createTarget(toConfig(f)),
    onSuccess: (t) => { void client.invalidateQueries({ queryKey: ["targets"] }); setF(emptyRemote(f.kind)); setTried(false); onSaved?.(t); } });
  const problems = remoteProblems(f);
  const set = <K extends keyof RemoteForm>(k: K, v: RemoteForm[K]) => setF({ ...f, [k]: v });
  const text = (k: keyof RemoteForm, label: string, hint?: string) => (
    <Field label={label} hint={hint}>
      <Input className="max-w-md" value={String(f[k])}
        onChange={(e) => set(k, (typeof f[k] === "number" ? Number(e.target.value) : e.target.value) as never)} />
    </Field>
  );
  const kind = (k: "slurm" | "ssh") =>
    setF({ ...emptyRemote(k), name: f.name, host: f.host, username: f.username, remote_root: f.remote_root });
  const submit = (e: FormEvent) => { e.preventDefault(); setTried(true); if (problems.length === 0) save.mutate(); };
  return (
    <Wrapper framed={framed} onSubmit={submit}>
      {!framed && <h2 id="add-remote-title">Add a remote target</h2>}
      <Fieldset legend="Kind">
        <Choice name="kind" checked={f.kind === "slurm"} onChange={() => kind("slurm")}>Slurm cluster over SSH</Choice>
        <Choice name="kind" checked={f.kind === "ssh"} onChange={() => kind("ssh")}>Linux workstation over SSH</Choice>
      </Fieldset>
      {text("name", "Name")}
      {text("host", "Host", "The machine's name or address, for example hpc.example.org.")}
      {text("port", "Port", "SSH uses 22 unless your site says otherwise.")}
      {text("username", "Your user name there")}
      {text("remote_root", "The workbench's folder there", "An absolute path, for example /home/you/scratch/qcw. Job folders go in its jobs folder, and the workbench does not delete them.")}
      {text("identity_file", "Key file (optional)", "A private key on this computer. Without one, the workbench uses your SSH agent and your usual keys. Passwords, Duo codes and sign-ins are asked in this window at each login and never stored.")}
      <Fieldset legend="How jobs run">
        <Choice name="runtime" checked={f.runtime === "cluster"} onChange={() => set("runtime", "cluster")}>
          {f.kind === "slurm" ? "The cluster's own software (recommended)" : "The workstation's own Python and PySCF"}
          <Hint as="span" className="block">Jobs load the host's Python and PySCF modules and run as ordinary {f.kind === "slurm" ? "Slurm jobs" : "processes"}. The workbench adds only its runner, in ~/quachem, and offers to set up an environment there after you connect.</Hint></Choice>
        {f.kind === "ssh" && <Choice name="runtime" checked={f.runtime === "docker"} onChange={() => set("runtime", "docker")}>The Quachem engine image with Docker</Choice>}
        <Choice name="runtime" checked={f.runtime === "apptainer"} onChange={() => set("runtime", "apptainer")}>
          {f.kind === "slurm" ? "Use the Quachem engine image (needs Apptainer or enroot), with Apptainer" : "The Quachem engine image with Apptainer"}</Choice>
        {f.kind === "slurm" && (
          <Choice name="runtime" checked={f.runtime === "enroot"} onChange={() => set("runtime", "enroot")}>
            Use the Quachem engine image, with Pyxis and enroot<Hint as="span" className="block">For a cluster that runs containers with srun --container-image instead of Apptainer.</Hint></Choice>
        )}
      </Fieldset>
      {f.runtime !== "cluster" && (
        <Fieldset legend="Engine image">
          {(Object.keys(IMAGE_VARIANT_LABELS) as ImageVariant[]).map((v) => (
            <Choice key={v} name="image_variant" checked={f.image_variant === v} onChange={() => set("image_variant", v)}>
              {IMAGE_VARIANT_LABELS[v]}
              {v === "auto" && <Hint as="span" className="block">The GPU image where the jobs ask for GPUs or the workstation has them and a GPU image exists for its architecture, and the CPU image otherwise.</Hint>}
              {v === "cpu-full" && <Hint as="span" className="block">The add-ons are the QM/MM and Materials layers.</Hint>}
            </Choice>
          ))}
        </Fieldset>
      )}
      {text("modules", "Modules to load (optional)", f.runtime === "cluster"
        ? "Leave this empty: after you connect, the workbench checks the cluster and proposes the python modules to load."
        : f.runtime === "apptainer"
          ? "For example apptainer/1.4.5; separate several with spaces."
          : "Modules your site asks you to load before a job runs; separate several with spaces.")}
      {f.kind === "slurm" && (
        <>
          {text("partition", "Partition (optional)")}
          {text("account", "Account (optional)")}
          {text("time_limit", "Time limit per job", "As sbatch writes it. 24:00:00 is the workbench's provisional default.")}
          {text("mem_per_job", "Memory per job", `As sbatch --mem writes it. ${DEFAULT_MEM_PER_JOB} is the workbench's provisional default. Leave it empty to take the cluster's default, which can be as little as 500 MB.`)}
          {text("cpus_per_job", "CPUs per job")}
          {text("gpus_per_job", "GPUs per GPU job")}
          {text("mail_user", "Slurm's own emails to (optional)", "Slurm, not the workbench, sends these when a job ends or fails.")}
          <Fieldset legend="Jobs with a later start time">
            <Choice name="handover" checked={f.delayed_handover === "early"} onChange={() => set("delayed_handover", "early")}>
              Hand them to Slurm at once (default)<Hint as="span" className="block">{DELAYED_HANDOVER_CAVEATS.early}</Hint></Choice>
            <Choice name="handover" checked={f.delayed_handover === "at_start"} onChange={() => set("delayed_handover", "at_start")}>
              Keep them here until their start time<Hint as="span" className="block">{DELAYED_HANDOVER_CAVEATS.at_start}</Hint></Choice>
          </Fieldset>
        </>
      )}
      {text("max_concurrent", "Jobs at once")}
      <label className="my-1 flex items-start gap-2">
        <input type="checkbox" className="mt-0.5 shrink-0" checked={f.auto_reconnect} onChange={(e) => set("auto_reconnect", e.target.checked)} />
        <span>Reconnect by itself after a drop
          <Hint as="span" className="block">Only for a host that accepts your key without a password or code; the workbench never answers a prompt by itself, and many clusters with MFA ask you to approve each new login.</Hint></span>
      </label>
      <label className="my-1 flex items-start gap-2">
        <input type="checkbox" className="mt-0.5 shrink-0" checked={f.stub} onChange={(e) => set("stub", e.target.checked)} />
        <span>Stub engine (demonstration: jobs only wait, and the results are stand-in values)</span>
      </label>
      {tried && problems.map((p) => <Hint key={p} className="text-error" role="alert">{p}</Hint>)}
      <div className="mt-3"><Button disabled={save.isPending}>Add target</Button></div>
      <ErrorNote error={save.error} />
    </Wrapper>
  );
}

function Wrapper({ framed, onSubmit, children }: { framed?: boolean; onSubmit: (e: FormEvent) => void; children: ReactNode }) {
  return framed
    ? <form onSubmit={onSubmit} aria-label="Add a remote target">{children}</form>
    : <PanelForm onSubmit={onSubmit} aria-labelledby="add-remote-title">{children}</PanelForm>;
}

/** The connection, automation host and engine image of one SSH or Slurm target. */
/** An automation host whose qcw-remote-guard refused a command of this workbench (TargetOut.automation_guard). */
export function GuardWarning({ name, host, guard }: { name: string; host: string; guard: TargetOut["automation_guard"] }) {
  if (!guard?.outdated) return null;
  const missing = [
    ...(guard.installed_version < 2 ? ["progress"] : []),
    "which jobs ran out of memory",
  ].join(" or ");
  return (
    <>
      <Marking as="p" tone="warning" role="status">
        The guard script on {host} is outdated, so the workbench cannot read {missing} there. Connect, then choose
        Install the guard script in the Automation host section, or run <code>qcw targets automation guard {name}</code>.
      </Marking>
      <Hint>Jobs are not affected. If the cluster&apos;s support reviewed the script, send them the new copy (docs/guides/alliance-automation-node.md).</Hint>
    </>
  );
}

export function RemotePanel({ t }: { t: TargetOut }) {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () => void client.invalidateQueries({ queryKey: ["targets"] });
  const c = t.connection!;
  const remote = t.config.remote!;
  const act = useMutation({ mutationFn: (f: () => Promise<unknown>) => f(), onSettled: refresh });
  const open = c.interactive === "open";
  const busy = c.interactive === "connecting" || c.interactive === "waiting_for_answer";
  const cluster = remote.runtime === "cluster" && t.config.engine === "real";
  const image = cluster ? null : t.image;
  const building = image?.state === "uploading" || image?.state === "building";
  const slurm = remote.slurm;
  return (
    <section aria-labelledby={`connection-${t.name}`} className="mb-4">
      <h3 id={`connection-${t.name}`} className="mb-2 font-semibold">Connection</h3>
      {c.summary === "waiting_for_capacity" && (
        <Marking as="p" tone="busy" role="status">{c.message}</Marking>
      )}
      {c.login_pod === "unavailable" && c.last_error
        ? <Marking tone="warning" role="status"><strong>No login pod capacity right now.</strong><p>{c.last_error}</p></Marking>
        : c.last_error && <Marking as="p" tone="error" role="note">Last error: {c.last_error}</Marking>}
      {slurm && !slurm.mem_per_job && (
        <Marking as="p" tone="warning" role="status">
          Jobs on this target ask Slurm for no memory, so each gets the cluster&apos;s default, which can be as little as 500 MB.
          Run <code>qcw targets set {t.name} --mem {DEFAULT_MEM_PER_JOB}</code> to set it.
        </Marking>
      )}
      <Facts>
        {remote.portal_url
          ? <><dt>Website</dt><dd>{remote.username} at {remote.portal_url}</dd></>
          : <><dt>Host</dt><dd>{remote.username}@{remote.host}, port {remote.port}</dd></>}
        <dt>Jobs last checked</dt><dd>{c.last_checked_at ? formatLocal(c.last_checked_at) : "not yet"}</dd>
        <dt>Next check</dt><dd>{c.next_check_at ? formatLocal(c.next_check_at) : "after you connect"}</dd>
        {remote.connection === "ssh" && <><dt>Trusted host key</dt><dd>{c.host_key_fingerprints.length
          ? c.host_key_fingerprints.map((fp) => <code key={fp} className="block break-all">{fp}</code>)
          : "none yet; the first login asks you to check it"}</dd></>}
        {slurm && <><dt>Memory per job</dt><dd>{slurm.mem_per_job ?? "not set"}</dd></>}
        {slurm && <><dt>Later start times</dt><dd>{slurm.delayed_handover === "early"
          ? <>Handed to Slurm at once. <span className="text-muted-foreground">{DELAYED_HANDOVER_CAVEATS.early}</span></>
          : <>Kept here until their start time. <span className="text-muted-foreground">{DELAYED_HANDOVER_CAVEATS.at_start}</span></>}</dd></>}
        {image && <><dt>Engine image</dt><dd>{image.message}{image.build_job && <> (Slurm job {image.build_job})</>}</dd></>}
        {image && image.state !== "stand_in" && <><dt>Image variant</dt><dd>
          {image.variant ? `${image.variant} (${IMAGE_VARIANT_LABELS[remote.image_variant]})` : "chosen after the first connection"}
          {image.variant_note && <span className="block text-muted-foreground">{image.variant_note}</span>}</dd></>}
        {c.facts && <><dt>Architecture</dt><dd>{c.facts.arch ?? "not reported"}{c.facts.registry_reachable === false && <span className="block text-muted-foreground">The login host could not reach ghcr.io.</span>}</dd></>}
      </Facts>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {open || busy
          ? <Button type="button" variant="outline" onClick={() => act.mutate(() => api.disconnectTarget(t.name))}>
              {c.summary === "waiting_for_capacity" ? "Stop waiting" : open ? "Disconnect" : "Cancel the login"}</Button>
          : <Button type="button" onClick={() => act.mutate(() => api.connectTarget(t.name))}>
              {c.login_pod === "unavailable" ? "Connect again" : "Connect"}</Button>}
        {c.host_key_fingerprints.length > 0 && (
          <Button type="button" variant="outline" onClick={() => act.mutate(() => api.forgetHostKey(t.name))}>Remove the trusted host key</Button>)}
        {t.config.engine === "real" && !cluster && (building
          ? <Button type="button" variant="outline" onClick={() => act.mutate(() => api.cancelImageBuild(t.name))}>Cancel the image build</Button>
          : <Button type="button" variant="outline" onClick={() => act.mutate(() => api.buildImage(t.name, { image: null, variant: "auto" }))}>
              {image?.state === "failed" || image?.state === "cancelled" ? "Build the image again" : "Put the engine image on this target"}</Button>)}
        <Button type="button" variant="destructive" onClick={() => act.mutate(() => api.deleteTarget(t.name))}>Remove target</Button>
      </div>
      {t.environment && <ClusterEnvironment t={t} />}
      {t.config.kind === "slurm" && remote.connection === "ssh" && <AutomationSection t={t} />}
      <ErrorNote error={act.error} />
    </section>
  );
}

export const GUIDE_URL = "https://github.com/quachem/quachem-workbench/blob/main/docs/guides/alliance-automation-node.md";

export const REPOSITORY = "https://github.com/quachem/quachem-workbench";
export const AUTOMATION_HOST_HINT = "robot.<cluster>";

/** The request to send to the cluster's support for an automation host: the text of the guide's
 *  "Ask support" section (docs/guides/alliance-automation-node.md), with the researcher's host,
 *  folder, user name, addresses and key line filled in and nothing else added. */
export function supportRequestText(t: TargetOut, setup: AutomationSetupOut): string {
  const remote = t.config.remote!;
  const host = remote.automation?.host || AUTOMATION_HOST_HINT;
  const addresses = remote.automation?.source_addresses ?? [];
  const sources = addresses.length ? addresses.join(" ") : "<address or range>";
  const root = remote.remote_root;
  const user = remote.username;
  const keyLine = setup.authorized_keys_line;
  return `I would like access to ${host} for unattended job management by Quachem Workbench, an open-source quantum-chemistry workbench (${REPOSITORY}). It runs on my workstation at ${sources}, which has a fixed public address, and uses the Python SSH library asyncssh. The key below carries restrict, from="${sources}" and command="${root}/bin/qcw-remote-guard ${root} ${user}". I attach qcw-remote-guard, a POSIX sh script that runs only the following commands and refuses every other one. To copy a job's input in, it runs mkdir -p and tar -xf - -C on a job folder ${root}/jobs/<job id>. To copy a job's results out, it runs tar -cf - -C ${root}/jobs/<job id> output qcw-state. To submit a job, it runs sbatch --parsable ${root}/jobs/<job id>/job.sh, or sbatch --parsable --begin=now+<seconds> ${root}/jobs/<job id>/job.sh for a job with a later start time. To follow my jobs, it runs squeue -u ${user} -h -o %i:%j:%T:%r, sacct -j <ids> -n -P -o JobID,JobName,State,ExitCode,Reason (also with -X) and scontrol -o show job <id>. To change a waiting job, it runs scontrol update JobId=<id> StartTime=now, scontrol update JobId=<id> StartTime=now+<seconds> and scontrol update JobId=<id> Nice=<0 to 10000>. To cancel a job, it runs scancel <id>. To show a running job's progress, it runs tail -c +<byte offset> ${root}/jobs/<job id>/output/progress.jsonl. Alliance's Slurm wrapper does not allow tar or sacct, which is why I ask you to accept this script. The workbench checks my jobs no more often than every two minutes. Jobs and requests that carry an agent's actor label never use the automation node, and I run agents only with their label set. Public key: ${keyLine}`;
}

/** The two steps that happen outside the workbench, as the exact text to send or run. */
export function ExternalSteps({ t, setup }: { t: TargetOut; setup: AutomationSetupOut }) {
  const request = supportRequestText(t, setup);
  return (
    <div className="mt-2">
      <p>The workbench cannot do these two steps for you. The <a href={GUIDE_URL} target="_blank" rel="noopener noreferrer">automation host setup guide</a> explains each one.</p>
      <h4 className="mt-2 font-semibold">1. Ask the cluster&apos;s support for an automation host</h4>
      <p>Send this text, and attach the script <code>{remote_guard_path(t)}</code>.
        {request.includes(AUTOMATION_HOST_HINT) && <> Replace <code>{AUTOMATION_HOST_HINT}</code> with the automation host your cluster names.</>}
        {request.includes("<address or range>") && <> Replace <code>&lt;address or range&gt;</code> with your workstation&apos;s fixed public address or range.</>}</p>
      <CopyBlock as="pre" label="support request" text={request} className="overflow-x-auto rounded-md bg-head p-2 text-xs whitespace-pre-wrap break-all">{request}</CopyBlock>
      <h4 className="mt-2 font-semibold">2. Add this line to ~/.ssh/authorized_keys on the automation host</h4>
      <CopyBlock as="pre" label="authorized_keys line" text={setup.authorized_keys_line} className="overflow-x-auto rounded-md bg-head p-2 text-xs whitespace-pre-wrap break-all">{setup.authorized_keys_line}</CopyBlock>
    </div>
  );
}

const remote_guard_path = (t: TargetOut) => `${t.config.remote!.remote_root}/bin/qcw-remote-guard`;

/** Start the check of the automation host and wait for its answer, which the service reaches in the
 *  background, then say in words what the host did. */
export async function checkAutomationHost(api: WorkbenchApi, name: string, waitMs = 1000, tries = 60): Promise<{ ok: boolean; text: string }> {
  // The service clears the last outcome when it starts this check and answers with the new one, so
  // an outcome with this check's start time is this check's, and an earlier result is never taken for it.
  let target = await api.checkAutomation(name);
  const started = target.connection?.automation_check?.started_at;
  const host = target.config.remote?.automation?.host ?? "";
  for (let i = 0; i < tries; i++) {
    const outcome = target.connection?.automation_check;
    if (outcome && outcome.started_at === started && outcome.finished_at !== null) {
      return outcome.ok
        ? { ok: true, text: `The automation host ${host} answered.` }
        : { ok: false, text: `The automation host ${host} did not answer: ${outcome.error ?? "no reason was given"}` };
    }
    await new Promise((resolve) => setTimeout(resolve, waitMs));
    target = (await api.targets()).find((x) => x.name === name) ?? target;
  }
  return { ok: false, text: "The automation host has not answered yet. The check goes on in the background, and the state of the automation host in this section shows its result." };
}

/** The automation host of a Slurm target: create its key, install the guard, check the host. */
export function AutomationSection({ t }: { t: TargetOut }) {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () => void client.invalidateQueries({ queryKey: ["targets"] });
  const remote = t.config.remote!;
  const open = t.connection!.interactive === "open";
  const [autoHost, setAutoHost] = useState(remote.automation?.host ?? "");
  const [sources, setSources] = useState((remote.automation?.source_addresses ?? []).join(" "));
  const [setup, setSetup] = useState<AutomationSetupOut | null>(null);
  // What the last button did, in words: the guard version installed, or the answer of the automation host.
  const [outcome, setOutcome] = useState<{ ok: boolean; text: string } | null>(null);
  const install = useMutation({ mutationFn: () => api.installGuard(t.name), onMutate: () => setOutcome(null),
    onSuccess: (out) => { setSetup(out); setOutcome({ ok: true, text: `Guard version ${out.guard_version} installed on ${remote.host}.` }); }, onSettled: refresh });
  const check = useMutation({ mutationFn: () => checkAutomationHost(api, t.name), onMutate: () => setOutcome(null),
    onSuccess: setOutcome, onSettled: refresh });
  const key = useMutation({ mutationFn: () => api.automationKey(t.name, { host: autoHost, port: 22, username: null,
    source_addresses: sources.split(/\s+/).filter(Boolean), address_family: "any", regenerate: false }),
    onSuccess: setSetup, onSettled: refresh });
  return (
    <details className="mt-3">
      <summary className="cursor-pointer font-medium">Automation host (unattended checks for jobs without an actor label)</summary>
      <Hint>Jobs and requests with an actor label, such as those from an agent, never use the automation host. See the guide docs/guides/alliance-automation-node.md.</Hint>
      <Field label="Automation host"><Input className="max-w-md" value={autoHost} onChange={(e) => setAutoHost(e.target.value)} /></Field>
      <Field label="Your fixed public addresses for from=, separated by spaces" hint="Each no wider than x.y.z.*, as the Alliance asks.">
        <Input className="max-w-md" value={sources} onChange={(e) => setSources(e.target.value)} /></Field>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button type="button" variant="outline" onClick={() => key.mutate()}>Create the key</Button>
        <Button type="button" variant="outline" disabled={!open} onClick={() => install.mutate()}>Install the guard script</Button>
        <Button type="button" variant="outline" disabled={check.isPending} onClick={() => check.mutate()}>Check the automation host</Button>
      </div>
      {check.isPending && <Hint role="status">Checking the automation host. A key the workbench has not seen asks for your answer first.</Hint>}
      {outcome && <Marking as="p" tone={outcome.ok ? "ok" : "warning"} role="status" aria-label="Result of the last action">{outcome.text}</Marking>}
      {setup && <ExternalSteps t={t} setup={setup} />}
      <ErrorNote error={key.error ?? install.error ?? check.error} />
    </details>
  );
}
