// Setting up a Slurm cluster from its address: a form for the address and login, then one panel
// with the sign-in, what the workbench found, the proposed settings with their reasons, the short
// test job and the text for the cluster's support. The service decides every proposed value
// (remote/proposal.py); this file keeps only the changes the researcher makes to them.
import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Facts, Field, Hint, Panel, PanelForm } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import type { AuthAnswerIn, ClusterSettings, ClusterSetupOut, SettingOut, TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { formatLocal } from "../format/time";
import { PromptList } from "../live/LoginPrompts";
import { useClaimPrompts } from "../live/prompt-host";
import { ErrorNote, Marking } from "../ui/Badges";
import { CopyBlock } from "../ui/CopyBlock";

type Value = string | number | null;
type Changes = Record<string, Value>;

const NUMBERS = ["cpus_per_job", "gpus_per_job", "max_concurrent"];
const MENUS = ["account", "partition", "qos", "setup"];
const CHECK_WORDS = { waiting: "waiting", running: "looking", known: "found", unknown: "unknown" } as const;

const EMPTY = { name: "", host: "", username: "", port: "22", identity_file: "" };

/** True for the address of a cluster's Open OnDemand website, where the researcher signs in with a browser. */
const isWebsite = (address: string) => /^https?:\/\//i.test(address.trim());

/** The address and login of a new cluster. */
export function StartClusterSetup({ onStarted, framed }: { onStarted?: (name: string) => void; framed?: boolean }) {
  const api = useApi();
  const client = useQueryClient();
  const [f, setF] = useState(EMPTY);
  const website = isWebsite(f.host);
  const start = useMutation({
    mutationFn: () => api.startClusterSetup({ name: f.name.trim(), ...(website ? { portal_url: f.host.trim() } : { host: f.host.trim() }), username: f.username.trim(), port: Number(f.port),
      identity_file: f.identity_file.trim() || null, use_agent: true, use_ssh_config: true }),
    onSuccess: (s) => {
      client.setQueryData<ClusterSetupOut[]>(["cluster-setups"], (old) => [...(old ?? []).filter((x) => x.name !== s.name), s]);
      void client.invalidateQueries({ queryKey: ["cluster-setups"] });
      setF(EMPTY);
      onStarted?.(s.name);
    },
  });
  const text = (k: keyof typeof f, label: string, hint?: string, required = true) => (
    <Field label={label} hint={hint}>
      <Input className="max-w-md" required={required} value={f[k]} onChange={(e) => setF({ ...f, [k]: e.target.value })} />
    </Field>
  );
  const submit = (e: FormEvent) => { e.preventDefault(); start.mutate(); };
  const fields = (
    <>
      <Hint>The workbench signs in as you, looks at the cluster with commands that only read, and proposes the settings.</Hint>
      {text("name", "Name", "A short name for the cluster in the workbench: lower-case letters, digits, - and _.")}
      {text("host", "Address", "The address you use with ssh, for example hpc.example.org, or the address of the cluster's Open OnDemand website, which starts with https://.")}
      {website && <Hint role="status">A browser window will open at this website for you to sign in as usual. The workbench never sees your password.</Hint>}
      {text("username", "Your user name there")}
      {!website && <details className="my-2">
        <summary className="cursor-pointer text-sm">Port and key file</summary>
        {text("port", "Port", "SSH uses 22 unless your site says otherwise.")}
        {text("identity_file", "Key file (optional)", "A private key on this computer. Without one, the workbench uses your SSH agent and your usual keys.", false)}
      </details>}
      <div className="mt-3"><Button disabled={start.isPending}>Connect and look</Button></div>
      <ErrorNote error={start.error} />
    </>
  );
  return framed
    ? <form onSubmit={submit} aria-label="Set up a cluster from its address">{fields}</form>
    : <PanelForm onSubmit={submit} aria-label="Set up a cluster from its address">{fields}</PanelForm>;
}

/** One cluster that is being set up, from its sign-in to its saved settings. */
export function ClusterSetupPanel({ name, onSaved, onStopped, framed }: {
  name: string; onSaved?: (t: TargetOut) => void; onStopped?: () => void; framed?: boolean;
}) {
  const api = useApi();
  const setups = useQuery({ queryKey: ["cluster-setups"], queryFn: () => api.clusterSetups() });
  const s = setups.data?.find((x) => x.name === name);
  if (!s) return <ErrorNote error={setups.error} />;
  const body = <SetupBody s={s} onSaved={onSaved} onStopped={onStopped} />;
  return framed ? <section aria-label={`Set up ${name}`}>{body}</section>
    : <Panel aria-label={`Set up ${name}`}><h2>{name}: being set up</h2>{body}</Panel>;
}

function SetupBody({ s, onSaved, onStopped }: { s: ClusterSetupOut; onSaved?: (t: TargetOut) => void; onStopped?: () => void }) {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () => {
    for (const key of ["cluster-setups", "auth-prompts", "targets"]) void client.invalidateQueries({ queryKey: [key] });
  };
  const act = useMutation({ mutationFn: (f: () => Promise<unknown>) => f(), onSettled: refresh });
  const c = s.connection;
  const open = c.interactive === "open";
  const busy = c.interactive === "connecting" || c.interactive === "waiting_for_answer";
  return (
    <>
      <Facts><dt>Cluster</dt><dd>{s.portal_url ? `${s.username} at ${s.portal_url}` : `${s.username}@${s.host}, port ${s.port}`}</dd></Facts>
      {!open && <Marking as="p" tone={busy ? "busy" : "warning"} role="status">{c.message}</Marking>}
      {c.last_error && <Marking as="p" tone="error" role="note">Last error: {c.last_error}</Marking>}
      <Prompts name={s.name} waiting={c.waiting_prompts > 0} />
      {s.checking && <Marking as="p" tone="busy" role="status">Looking at the cluster: {s.checks.find((x) => x.state === "running")?.label ?? "starting"}.</Marking>}
      {s.proposal && <Proposal key={s.checked_at} s={s} onSaved={onSaved} />}
      {(s.checking || s.checked_at) && <Checks s={s} />}
      <div className="mt-3 flex flex-wrap gap-2">
        {!open && !busy && <Button type="button" disabled={act.isPending} onClick={() => act.mutate(() => api.connectClusterSetup(s.name))}>Connect again</Button>}
        {open && <Button type="button" variant="outline" disabled={s.checking || act.isPending} onClick={() => act.mutate(() => api.checkClusterSetup(s.name))}>Look again</Button>}
        <Button type="button" variant="outline" disabled={act.isPending} onClick={() => act.mutate(() => api.cancelClusterSetup(s.name).then(onStopped))}>Stop setting up this cluster</Button>
      </div>
      <ErrorNote error={act.error} />
    </>
  );
}

/** The login prompts of this cluster, answered here; the prompt dialog leaves them out. */
function Prompts({ name, waiting }: { name: string; waiting: boolean }) {
  const api = useApi();
  const client = useQueryClient();
  useClaimPrompts(name);
  const prompts = useQuery({ queryKey: ["auth-prompts"], queryFn: () => api.authPrompts(), enabled: waiting,
    refetchInterval: waiting ? 2000 : false });
  const done = () => {
    void client.invalidateQueries({ queryKey: ["auth-prompts"] });
    void client.invalidateQueries({ queryKey: ["cluster-setups"] });
  };
  const answer = useMutation({ mutationFn: (v: { id: string; body: AuthAnswerIn }) => api.answerPrompt(v.id, v.body), onSettled: done });
  const cancel = useMutation({ mutationFn: (id: string) => api.cancelPrompt(id), onSettled: done });
  const mine = waiting ? (prompts.data ?? []).filter((p) => p.target === name) : [];
  return (
    <>
      {mine.length > 0 && <PromptList prompts={mine} onAnswer={(id, body) => answer.mutateAsync({ id, body })} onCancel={(id) => cancel.mutateAsync(id)} />}
      <ErrorNote error={answer.error ?? cancel.error} />
    </>
  );
}

function Checks({ s }: { s: ClusterSetupOut }) {
  return (
    <details className="my-3">
      <summary className="cursor-pointer font-medium">What the workbench checked</summary>
      <Facts>
        {s.checks.map((x) => [
          <dt key={x.id}>{x.label}</dt>,
          <dd key={`${x.id}-state`}>{CHECK_WORDS[x.state]}{x.source && ` (${x.source})`}
            {x.state === "unknown" && x.reason && <Hint as="span" className="block">{x.reason}{x.optional && " The proposal does not need it."}</Hint>}</dd>,
        ])}
      </Facts>
    </details>
  );
}

const inChanges = (changes: Changes, key: string) => Object.prototype.hasOwnProperty.call(changes, key);

function Proposal({ s, onSaved }: { s: ClusterSetupOut; onSaved?: (t: TargetOut) => void }) {
  const api = useApi();
  const client = useQueryClient();
  const [changes, setChanges] = useState<Changes>({});
  const deciding = Object.fromEntries(["account", "partition"].filter((k) => inChanges(changes, k)).map((k) => [k, changes[k]])) as ClusterSettings;
  const asked = Object.keys(deciding).length > 0;
  const followed = useQuery({ queryKey: ["cluster-proposal", s.name, s.checked_at, deciding],
    queryFn: () => api.proposeClusterSettings(s.name, deciding), enabled: asked, placeholderData: keepPreviousData, retry: false });
  const proposal = (asked ? followed.data : undefined) ?? s.proposal!;
  const settings = changes as ClusterSettings;
  const waiting = proposal.settings.filter((x) => x.needs_choice && !inChanges(changes, x.key));
  const change = (more: Changes) => setChanges((old) => ({ ...old, ...more }));
  const accept = useMutation({ mutationFn: () => api.acceptClusterSetup(s.name, settings), onSuccess: (t) => {
    onSaved?.(t);
    for (const key of ["targets", "cluster-setups"]) void client.invalidateQueries({ queryKey: [key] });
  } });
  return (
    <section aria-label="Proposed settings" className="my-3">
      <h3 className="mb-1 font-semibold">Proposed settings</h3>
      {proposal.missing.map((m) => <Marking key={m} as="p" tone="warning" role="status">{m}</Marking>)}
      {proposal.notes.map((n) => <Hint key={n}>{n}</Hint>)}
      {proposal.settings.map((x) => <Setting key={x.key} setting={x} changes={changes} onChange={change} />)}
      <ErrorNote error={followed.error} />
      {waiting.length > 0 && <Hint role="status">Choose first: {waiting.map((x) => x.label).join(", ")}.</Hint>}
      <TestJob key={JSON.stringify(changes)} s={s} settings={settings} disabled={waiting.length > 0} />
      <TestResult s={s} onUse={change} />
      <div className="mt-3"><Button type="button" disabled={waiting.length > 0 || accept.isPending} onClick={() => accept.mutate()}>Save this cluster</Button></div>
      <ErrorNote error={accept.error} />
    </section>
  );
}

function Setting({ setting: x, changes, onChange }: { setting: SettingOut; changes: Changes; onChange: (more: Changes) => void }) {
  const changed = inChanges(changes, x.key);
  const value = (changed ? changes[x.key] : x.value) ?? null;
  const hint = changed && value !== x.value ? "You chose this value." : x.reason;
  if (MENUS.includes(x.key) && x.options.length > 0) {
    // A menu item's value is the option's JSON, so "no partition" (null) is one of the choices.
    const chosen = x.needs_choice && !changed ? "" : JSON.stringify(value);
    return (
      <Field label={x.label} hint={hint}>
        <SelectBox className="max-w-md" value={chosen} placeholder="Choose one" onValueChange={(v) => {
          const option = x.options.find((o) => JSON.stringify(o.value) === v)!;
          onChange({ ...option.also, [x.key]: option.value });
        }}>
          {x.options.map((o) => <SelectBoxItem key={JSON.stringify(o.value)} value={JSON.stringify(o.value)}>{o.label}</SelectBoxItem>)}
        </SelectBox>
      </Field>
    );
  }
  const number = NUMBERS.includes(x.key);
  return (
    <div>
      <Field label={x.label} hint={hint}>
        <Input className="max-w-md" type={number ? "number" : "text"} min={number ? 0 : undefined} value={value === null ? "" : String(value)}
          onChange={(e) => onChange({ [x.key]: e.target.value === "" ? null : number ? Number(e.target.value) : e.target.value })} />
      </Field>
      {x.options.filter((o) => o.value !== value).map((o) => (
        <Button key={JSON.stringify(o.value)} type="button" variant="outline" size="sm" className="mr-2 mb-1"
          onClick={() => onChange({ ...o.also, [x.key]: o.value } as Changes)}>{o.label}</Button>
      ))}
    </div>
  );
}

/** The test job's script, shown before it can be submitted. A changed setting mounts this again,
 *  so the button always submits the script on screen. */
function TestJob({ s, settings, disabled }: { s: ClusterSetupOut; settings: ClusterSettings; disabled: boolean }) {
  const api = useApi();
  const client = useQueryClient();
  const under = s.test.state === "waiting" || s.test.state === "running";
  const show = useMutation({ mutationFn: () => api.clusterTestScript(s.name, settings) });
  const submit = useMutation({ mutationFn: (sha: string) => api.submitClusterTest(s.name, { settings, script_sha256: sha }),
    onSuccess: () => show.reset(), onSettled: () => void client.invalidateQueries({ queryKey: ["cluster-setups"] }) });
  return (
    <div className="mt-3">
      <Hint>A short test job (1 CPU, 2 minutes) shows whether a job runs with these settings and what the compute node has.</Hint>
      {show.data ? (
        <>
          <p>This is the whole job. It writes its output to <code>{show.data.folder}</code>.</p>
          <CopyBlock as="pre" label="test job script" text={show.data.script} className="max-h-80 overflow-auto rounded-md bg-head p-2 text-xs">{show.data.script}</CopyBlock>
          <Button type="button" variant="outline" disabled={submit.isPending || under} onClick={() => submit.mutate(show.data.sha256)}>Submit the test job</Button>
        </>
      ) : <Button type="button" variant="outline" disabled={disabled || under || show.isPending} onClick={() => show.mutate()}>Show the test job</Button>}
      <ErrorNote error={show.error ?? submit.error} />
    </div>
  );
}

function TestResult({ s, onUse }: { s: ClusterSetupOut; onUse: (changes: Changes) => void }) {
  const t = s.test;
  if (t.state === "none") return s.report ? <Report text={s.report} /> : null;
  const tone = t.state === "passed" ? "ok" : t.state === "waiting" || t.state === "running" ? "busy" : "warning";
  return (
    <section aria-label="Test job" className="my-3">
      <Marking as="p" tone={tone} role="status">{t.message}</Marking>
      {t.next_check_at && <Hint>The workbench checks the job at most every two minutes, next at {formatLocal(t.next_check_at)}.</Hint>}
      {[...t.findings, ...t.missing].length > 0 && <ul className="my-2 list-disc pl-5">{[...t.findings, ...t.missing].map((x) => <li key={x}>{x}</li>)}</ul>}
      {t.slurm_message && <p className="text-sm">Slurm&apos;s message: <code>{t.slurm_message}</code></p>}
      {t.alternative && <Button type="button" variant="outline" onClick={() => onUse(t.alternative!.changes)}>{t.alternative.text}</Button>}
      {s.report && <Report text={s.report} />}
    </section>
  );
}

function Report({ text }: { text: string }) {
  return (
    <details className="my-3">
      <summary className="cursor-pointer font-medium">Text for the cluster&apos;s support</summary>
      <Hint>Read it before you send it. It leaves out your user name, home folder and addresses.</Hint>
      <CopyBlock as="pre" label="support text" text={text} className="rounded-md bg-head p-2 text-xs whitespace-pre-wrap">{text}</CopyBlock>
    </details>
  );
}
