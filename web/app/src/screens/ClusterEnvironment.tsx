// The cluster's own Python and PySCF on a target with runtime "cluster" (remote/environment.py;
// docs/decisions.md, "Cluster software on Slurm"). The section shows the last check, offers the
// setup of ~/quachem/env in the developer's words, shows its commands for a terminal, and lets the
// researcher name an environment of their own instead.
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Field, Fieldset, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import type { TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { formatLocal } from "../format/time";
import { ErrorNote, Marking } from "../ui/Badges";
import { CopyBlock } from "../ui/CopyBlock";

/** The developer's wording for the setup offer (docs/superpowers/specs/2026-12-11-cluster-software-design.md). */
export const SETUP_QUESTION = "Quachem would like to launch these modules in your home folder on the cluster. Do you want that? You can also run them manually.";

/** The two ways to set up ~/quachem/env (remote.setup), in the wording the developer approved on 2026-12-18. */
export const SETUP_CHOICES = [
  { value: "cluster", label: "Use the cluster's packages.",
    hint: "PySCF comes from the cluster's own modules or wheel collection. Most clusters expect this." },
  { value: "uv", label: "Use uv and the engine's packages.",
    hint: "This downloads uv, its own Python and the engine's PySCF 2.15.1 from github.com and pypi.org into ~/quachem. You need it for r²SCAN-3c, ωB97X-3c, UV-Vis and NMR shifts when the cluster has PySCF 2.14." },
] as const;

/** The module that the cluster's operators installed for every user (cluster-module/README.md). */
export const moduleHint = (module: string) =>
  `The cluster's operators installed ${module} for every user. Quachem adds only its job runner to your home folder.`;

/** The four steps of "How Quachem runs on your cluster", as the docs page states them. */
export const HOW_IT_RUNS = [
  "Quachem connects to the cluster over SSH as you, with your normal login.",
  "It uses the cluster's own Python and PySCF modules. Everything it adds goes into one folder in your home directory, ~/quachem, and nothing is installed for other users.",
  "For each job it writes an ordinary Slurm script, submits it with sbatch, and reads the results back when the job ends. You can open the script from the job page.",
  "Every result records the cluster's modules and package versions.",
] as const;

export function ClusterEnvironment({ t }: { t: TargetOut }) {
  const api = useApi();
  const client = useQueryClient();
  const refresh = () => void client.invalidateQueries({ queryKey: ["targets"] });
  const env = t.environment!;
  const remote = t.config.remote!;
  const open = t.connection?.interactive === "open";
  const [modules, setModules] = useState(remote.modules.join(" "));
  const [path, setPath] = useState(remote.environment ?? "");
  const [kind, setKind] = useState<"venv" | "conda">(remote.environment_kind);
  const check = useMutation({ mutationFn: () => api.checkEnvironment(t.name), onSettled: refresh });
  // The modules to offer: those the cluster lists, and the one this target already uses.
  const listed = [...env.engine_modules].reverse();
  const engineModules = remote.setup === "module" && remote.engine_module && !listed.includes(remote.engine_module)
    ? [remote.engine_module, ...listed] : listed;
  const engineModule = remote.engine_module ?? engineModules[0];
  const choose = useMutation({
    mutationFn: async (to: { setup: "cluster" | "uv" } | { setup: "module"; engine_module: string }) => {
      const saved = await api.patchTarget(t.name, { remote: { ...remote, ...to } });
      // The last check looked at the module or at ~/quachem/env, whichever was used before.
      return open && (to.setup === "module" || remote.setup === "module") ? api.checkEnvironment(t.name) : saved;
    },
    onSettled: refresh,
  });
  const setup = useMutation({ mutationFn: () => api.setupEnvironment(t.name), onSettled: refresh });
  const useOwn = useMutation({
    mutationFn: async () => {
      await api.patchTarget(t.name, { remote: { ...remote, modules: modules.split(/\s+/).filter(Boolean),
        environment: path.trim() === "" ? null : path.trim(), environment_kind: kind } });
      return api.checkEnvironment(t.name);
    },
    onSettled: refresh,
  });
  const run = env.setup;
  const running = run.state === "running";
  const offer = env.state !== "ready" && env.setup_commands.length > 0 && !running;
  return (
    <section aria-labelledby={`environment-${t.name}`} className="mt-3">
      <h4 id={`environment-${t.name}`} className="font-semibold">Cluster software</h4>
      <Marking as="p" tone={env.state === "ready" ? "ok" : env.state === "problem" ? "error" : "warning"} role="status">
        {env.message}
      </Marking>
      {env.checked_at && <Hint>Last checked {formatLocal(env.checked_at)}{env.environment && <>; environment {env.environment}</>}.</Hint>}
      {env.limits.map((limit) => <Hint key={limit}>{limit}</Hint>)}
      {remote.environment === null && (
        <Fieldset legend={engineModule ? "Where Python and PySCF come from" : "How to set up ~/quachem/env"}>
          {engineModule && (
            <label className="my-1 flex items-start gap-2">
              <input type="radio" name={`env-setup-${t.name}`} className="mt-1" checked={remote.setup === "module"}
                disabled={running || choose.isPending} onChange={() => choose.mutate({ setup: "module", engine_module: engineModule })} />
              <span><span className="font-medium">Use the cluster&apos;s Quachem module.</span> {moduleHint(engineModule)}</span>
            </label>
          )}
          {remote.setup === "module" && engineModules.length > 1 && (
            <Field label="Version">
              <SelectBox className="max-w-md" value={engineModule!} disabled={choose.isPending}
                onValueChange={(v) => choose.mutate({ setup: "module", engine_module: v })}>
                {engineModules.map((m) => <SelectBoxItem key={m} value={m}>{m}</SelectBoxItem>)}
              </SelectBox>
            </Field>
          )}
          {SETUP_CHOICES.map((choice) => (
            <label key={choice.value} className="my-1 flex items-start gap-2">
              <input type="radio" name={`env-setup-${t.name}`} className="mt-1" checked={remote.setup === choice.value}
                disabled={running || choose.isPending} onChange={() => choose.mutate({ setup: choice.value })} />
              <span><span className="font-medium">{choice.label}</span> {choice.hint}</span>
            </label>
          ))}
        </Fieldset>
      )}
      {env.setup_problem && <Marking as="p" tone="warning" role="note">{env.setup_problem}</Marking>}
      {!open && <Hint>Connect to check the cluster or to set up the environment.</Hint>}
      {offer && (
        <div className="mt-2">
          <p>{SETUP_QUESTION}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button type="button" disabled={!open || setup.isPending} onClick={() => setup.mutate()}>Yes</Button>
            <Button type="button" variant="outline" disabled={!open || check.isPending} onClick={() => check.mutate()}>Check again</Button>
          </div>
          <details className="mt-2">
            <summary className="cursor-pointer font-medium">Show the commands</summary>
            <p className="mt-1">To run them yourself, open a terminal on the cluster {remote.portal_url ? <>from {remote.portal_url}</> : <>with <code>ssh {remote.username}@{remote.host}</code></>}, paste these commands, then click Check again.</p>
            <CopyBlock as="pre" label="setup commands" text={env.setup_commands.join("\n")}
              className="overflow-x-auto rounded-md bg-head p-2 text-xs whitespace-pre-wrap break-all">{env.setup_commands.join("\n")}</CopyBlock>
          </details>
        </div>
      )}
      {env.state === "ready" && (
        <div className="mt-2"><Button type="button" variant="outline" disabled={!open || check.isPending} onClick={() => check.mutate()}>Check again</Button></div>
      )}
      {(running || run.output.length > 0) && (
        <div className="mt-2">
          <Hint role="status">{running ? "Setting up the environment over your login." : run.message}</Hint>
          <pre role="log" aria-label="setup output" className="max-h-64 overflow-auto rounded-md bg-head p-2 text-xs whitespace-pre-wrap">{run.output.join("\n")}</pre>
        </div>
      )}
      <details className="mt-2">
        <summary className="cursor-pointer font-medium">Use an existing environment</summary>
        <Field label="Modules to load" hint="Separate several with spaces, for example python/3.12.4 scipy-stack.">
          <Input className="max-w-md" value={modules} onChange={(e) => setModules(e.target.value)} /></Field>
        <Field label="Environment" hint="The absolute path of a venv or conda environment that holds PySCF. Leave it empty to use ~/quachem/env.">
          <Input className="max-w-md" value={path} onChange={(e) => setPath(e.target.value)} /></Field>
        <Fieldset legend="Kind of environment">
          <label className="my-1 flex items-start gap-2"><input type="radio" name={`env-kind-${t.name}`} checked={kind === "venv"} onChange={() => setKind("venv")} /><span>venv</span></label>
          <label className="my-1 flex items-start gap-2"><input type="radio" name={`env-kind-${t.name}`} checked={kind === "conda"} onChange={() => setKind("conda")} /><span>conda</span></label>
        </Fieldset>
        <Button type="button" variant="outline" disabled={!open || useOwn.isPending} onClick={() => useOwn.mutate()}>Save and check</Button>
      </details>
      <details className="mt-2">
        <summary className="cursor-pointer font-medium">How Quachem runs on your cluster</summary>
        <ol className="ml-5 list-decimal">{HOW_IT_RUNS.map((step) => <li key={step}>{step}</li>)}</ol>
      </details>
      <ErrorNote error={check.error ?? setup.error ?? useOwn.error ?? choose.error} />
    </section>
  );
}
