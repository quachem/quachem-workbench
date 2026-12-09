import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { Facts, Field, Fieldset, Hint, Panel, PanelForm } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import type { NotificationSettings, ScriptSwitchesOut, ServiceOut, Settings } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote, Marking } from "../ui/Badges";
import { AppearanceSettings } from "./AppearanceSettings";
import { Licences } from "./Licences";
import { StartMode } from "./StartMode";

const KINDS: { kind: NonNullable<NotificationSettings["kinds"]>[number]; label: string }[] = [
  { kind: "job_finished", label: "A job finished" }, { kind: "job_failed", label: "A job failed" },
  { kind: "job_cancelled", label: "A job was cancelled" }, { kind: "set_ended", label: "A job set ended" },
  { kind: "approval_needed", label: "A job waits for approval" },
];

const START_MODE: Record<NonNullable<Settings["start_mode"]>, string> = {
  none: "The service starts when a command or this window needs it.",
  login: "The service starts when you log in.",
  boot: "The service starts when the computer starts, before anyone logs in.",
};

function SettingsForm({ s, defaultRoot }: { s: Settings; defaultRoot: string }) {
  const api = useApi();
  const client = useQueryClient();
  const n = s.notifications!;
  const [image, setImage] = useState(s.engine_image ?? "");
  const [root, setRoot] = useState(s.projects_root ?? "");
  const [desktop, setDesktop] = useState(n.desktop ?? true);
  const [kinds, setKinds] = useState(n.kinds ?? []);
  const [email, setEmail] = useState(n.email ?? null);
  const [password, setPassword] = useState("");
  const [lookup, setLookup] = useState(s.name_lookup ?? true);
  const [port, setPort] = useState(String(s.port));
  const [portChanged, setPortChanged] = useState(false);
  const portValid = /^\d{1,5}$/.test(port.trim()) && Number(port) >= 1 && Number(port) <= 65535;
  // The event boxes decide nothing while both routes are off, so they are disabled with the reason.
  const routesOff = !desktop && email === null;
  const save = useMutation({ mutationFn: () => {
    setPortChanged(port.trim() !== String(s.port));
    return api.patchSettings({ engine_image: image.trim() || null, port: Number(port),
      projects_root: root.trim() || null, notifications: { desktop, kinds, email }, name_lookup: lookup });
  },
  onSuccess: (next) => client.setQueryData(["settings"], next) });
  const keep = useMutation({ mutationFn: () => api.setEmailPassword(password), onSuccess: () => setPassword("") });
  const submit = (e: FormEvent) => { e.preventDefault(); save.mutate(); };
  const toggle = (k: (typeof kinds)[number]) => setKinds(kinds.includes(k) ? kinds.filter((x) => x !== k) : [...kinds, k]);
  return (
    <PanelForm onSubmit={submit} aria-labelledby="settings-title">
      <h1 id="settings-title">Settings</h1>
      <Field label="Engine image">
        <Input className="font-mono" value={image} onChange={(e) => setImage(e.target.value)} /></Field>
      <Field label="Folder for new projects">
        <Input className="font-mono" value={root} onChange={(e) => setRoot(e.target.value)} placeholder={defaultRoot === "" ? "" : `${defaultRoot} (the default)`} /></Field>
      <Fieldset legend="Molecule name lookup">
        <label className="flex items-center gap-2"><input type="checkbox" checked={lookup} onChange={(e) => setLookup(e.target.checked)} /> Look molecule
          names up in PubChem</label>
        <Hint data-testid="lookup-notice">{lookup
          ? "On: when you choose Look up in PubChem on the new-job form, the name you typed is sent to PubChem (NCBI, the " +
            "US National Library of Medicine) over HTTPS. Nothing else is sent: no SMILES string, sketch, structure " +
            "file, project name or job ID."
          : "Off: no molecule name is sent to PubChem, and the lookup on the new-job form is unavailable."}
          {" "}Turn this off for unpublished or restricted work. SMILES strings, sketches and structure files stay on this
          computer either way. The choice applies when you save the settings.</Hint>
      </Fieldset>
      <Fieldset legend="Notifications">
        <label className="flex items-center gap-2"><input type="checkbox" checked={desktop} onChange={(e) => setDesktop(e.target.checked)} /> Desktop notifications</label>
        <Hint className="mt-2">Notify me when:</Hint>
        {routesOff && <Hint>Turn on desktop notifications or email to choose events.</Hint>}
        {KINDS.map((k) => <label key={k.kind} className="flex items-center gap-2"><input type="checkbox" checked={kinds.includes(k.kind)} disabled={routesOff} onChange={() => toggle(k.kind)} /> {k.label}</label>)}
        <label className="mt-2 flex items-center gap-2"><input type="checkbox" checked={email !== null}
          onChange={(e) => setEmail(e.target.checked ? { smtp_host: "", smtp_port: 587, security: "starttls", username: "",
            from_address: "", to_address: "", include_names: false } : null)} /> Email as well</label>
        {email && (
          <div className="grid grid-cols-[repeat(auto-fit,minmax(240px,1fr))] gap-x-4">
            <Field label="SMTP server"><Input value={email.smtp_host} onChange={(e) => setEmail({ ...email, smtp_host: e.target.value })} /></Field>
            <Field label="Port"><Input className="w-24" value={String(email.smtp_port)} inputMode="numeric" onChange={(e) => setEmail({ ...email, smtp_port: Number(e.target.value) })} /></Field>
            <Field label="Security"><SelectBox value={email.security} onValueChange={(value) => setEmail({ ...email, security: value as "starttls" | "ssl" })}>
              <SelectBoxItem value="starttls">STARTTLS</SelectBoxItem><SelectBoxItem value="ssl">TLS from the start</SelectBoxItem></SelectBox></Field>
            <Field label="User name"><Input value={email.username} onChange={(e) => setEmail({ ...email, username: e.target.value })} /></Field>
            <Field label="From"><Input value={email.from_address} onChange={(e) => setEmail({ ...email, from_address: e.target.value })} /></Field>
            <Field label="To"><Input value={email.to_address} onChange={(e) => setEmail({ ...email, to_address: e.target.value })} /></Field>
            <label className="col-span-full my-2 flex items-center gap-2"><input type="checkbox" checked={email.include_names ?? false}
              onChange={(e) => setEmail({ ...email, include_names: e.target.checked })} /> Include molecule and job-set names</label>
            <Hint className="col-span-full">By default an email names only the kind of event and the project and job IDs. Some
              institutions restrict sending unpublished compound names by email.</Hint>
          </div>
        )}
      </Fieldset>
      <Field label="Service port">
        <Input className="w-28 font-mono" value={port} inputMode="numeric" onChange={(e) => setPort(e.target.value)} aria-invalid={!portValid} /></Field>
      <Hint>{portValid ? "A changed port applies when the workbench service restarts." : "Enter a port from 1 to 65535."}
        {" "}Start: {START_MODE[s.start_mode ?? "none"]} The service section below changes it.</Hint>
      <div className="mt-4 flex items-center gap-3 border-t border-border pt-4">
        <Button disabled={save.isPending || !portValid}>Save the settings</Button>
        {save.isSuccess && <Hint as="span" role="status"> Saved.{portChanged &&
          " The new port applies when the workbench service restarts; run qcw service restart, or stop and start qcw start."}</Hint>}
      </div>
      <ErrorNote error={save.error} />
      {n.email && (
        <Fieldset legend="Email password">
          <Hint>The service keeps the password in the system keyring; it is never written to a file.</Hint>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2">Password <Input type="password" className="w-56" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
            <Button type="button" variant="outline" disabled={password === "" || keep.isPending} onClick={() => keep.mutate()}>Keep the password</Button>
            {keep.isSuccess && <Hint as="span" role="status"> Kept in the keyring.</Hint>}
          </div>
          <ErrorNote error={keep.error} />
        </Fieldset>
      )}
    </PanelForm>
  );
}

/** A switch: a checkbox with the switch role, its label and a sentence under it. */
function Switch({ label, checked, disabled, onChange, children }: { label: string; checked: boolean; disabled: boolean;
  onChange: (on: boolean) => void; children: React.ReactNode }) {
  return (
    <div className="mt-2">
      <label className="flex items-center gap-2 font-medium"><input type="checkbox" role="switch" checked={checked} disabled={disabled}
        onChange={(e) => onChange(e.target.checked)} /> {label}</label>
      <Hint className="mt-0.5 ml-6">{children}</Hint>
    </div>
  );
}

/** Script jobs and the approval of the scripts agents submit (ServiceOut.scripts). The administrator's policy file can
 *  switch script jobs off or require the approval, and then the switch is disabled with the reason. */
function ScriptSettings({ scripts }: { scripts: ScriptSwitchesOut }) {
  const api = useApi();
  const client = useQueryClient();
  const saved = (next: ScriptSwitchesOut) => {
    client.setQueryData<ServiceOut>(["service"], (s) => (s ? { ...s, scripts: next } : s));
    void client.invalidateQueries({ queryKey: ["settings"] });
  };
  const jobs = useMutation({ mutationFn: (on: boolean) => api.setScriptJobs(on), onSuccess: saved });
  const approval = useMutation({ mutationFn: (on: boolean) => api.setAgentScriptApproval(on), onSuccess: saved });
  const jobsByPolicy = scripts.script_jobs === "off_by_policy";
  const approvalByPolicy = scripts.agent_script_approval === "forced_by_policy";
  return (
    <Panel aria-labelledby="script-settings-title">
      <h2 id="script-settings-title">Script jobs</h2>
      {scripts.policy_problem && <Marking as="p" tone="warning" role="note">The administrator's policy file could not be
        used, so the workbench applies every restriction it can make: {scripts.policy_problem}</Marking>}
      <Switch label="Script jobs" checked={scripts.script_jobs === "on"} disabled={jobsByPolicy || jobs.isPending}
        onChange={(on) => jobs.mutate(on)}>
        {jobsByPolicy ? "Switched off on this computer by its administrator." : "Lets you run your own PySCF scripts as jobs."}
      </Switch>
      <ErrorNote error={jobs.error} />
      <Switch label="Ask me to approve scripts my agents submit" checked={scripts.agent_script_approval !== "off"}
        disabled={approvalByPolicy || approval.isPending} onChange={(on) => approval.mutate(on)}>
        {approvalByPolicy ? "Required on this computer by its administrator."
          : "A script that an agent submits with an actor label waits until you have read and approved it. When this is off, such a script runs without waiting, and its job records that it ran without approval."}
      </Switch>
      <ErrorNote error={approval.error} />
    </Panel>
  );
}

export function SettingsScreen() {
  const api = useApi();
  const settings = useQuery({ queryKey: ["settings"], queryFn: () => api.settings() });
  const service = useQuery({ queryKey: ["service"], queryFn: () => api.service() });
  const rebuild = useMutation({ mutationFn: () => api.rebuildIndex() });
  return (
    <>
      <ErrorNote error={settings.error} />
      {settings.data && <SettingsForm s={settings.data} defaultRoot={service.data?.default_projects_folder ?? ""} />}
      {/* After the form, whose heading is the page's title; it works whether or not the service answers. */}
      <AppearanceSettings />
      {service.data && <ScriptSettings scripts={service.data.scripts} />}
      {service.data && (
        <Panel aria-labelledby="service-settings-title">
          <h2 id="service-settings-title">The workbench service</h2>
          {service.data.rebuilding_index && (
            <Marking as="p" tone="warning" role="status" data-testid="rebuilding-index">
              The service is rebuilding its job index after an unclean stop. Until it finishes, the window
              can show this page but not jobs or projects; no job is lost.
            </Marking>
          )}
          <Facts>
            <dt>Sleep</dt><dd>{service.data.sleep}.</dd>
            <dt>Notifications</dt><dd>{service.data.notifications}</dd>
            <dt>Address</dt><dd className="mono">{service.data.url}</dd>
          </Facts>
          <StartMode />
        </Panel>
      )}
      <Panel aria-labelledby="index-title">
        <h2 id="index-title">Search index</h2>
        <Hint>The search index is rebuilt from the project folders; rebuilding loses no data.</Hint>
        <Button type="button" variant="outline" className="mt-2" onClick={() => rebuild.mutate()} disabled={rebuild.isPending}>Rebuild the index</Button>
        {rebuild.data && <p role="status" className="mt-2">Found {rebuild.data.projects} projects, {rebuild.data.jobs} jobs and {rebuild.data.sets} job sets{rebuild.data.problems.length ? `; problems: ${rebuild.data.problems.join("; ")}` : "."}</p>}
        <ErrorNote error={rebuild.error} />
      </Panel>
      <Licences />
    </>
  );
}
