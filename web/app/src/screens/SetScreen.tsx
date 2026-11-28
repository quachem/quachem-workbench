// A job set and, when its jobs are isomers, their relative energies (spec section 2, job 2).
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { useState } from "react";
import { Fieldset, Hint, Panel, PanelActions, PanelHead } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import type { ResultOut } from "../api/types";
import { useApi } from "../app/api-context";
import { useRememberProject } from "../app/current-project";
import { Breadcrumbs } from "../ui/Breadcrumbs";
import { isomerTable, type IsomerInput } from "../chem/isomers";
import { downloadText } from "../ui/download";
import { formatHartree, formatRelative, fromHartree, HARTREE_TO_KJ_PER_MOL, type EnergyUnit } from "../chem/units";
import { GAS_PHASE } from "../format/labels";
import { fromLocalInput } from "../format/time";
import { ErrorNote, Marking, StateBadge, StubNotice } from "../ui/Badges";
import { ConfirmDialog } from "../ui/Dialog";
import { isStub } from "../chem/stub";
import { setEnergiesCsv } from "../chem/export";

export function SetScreen({ setId }: { setId: string }) {
  const api = useApi();
  const [unit, setUnit] = useState<EnergyUnit>("kJ/mol");
  const [when, setWhen] = useState("");
  const [confirmCancel, setConfirmCancel] = useState(false);
  const set = useQuery({ queryKey: ["set", setId], queryFn: () => api.set(setId) });
  const jobs = set.data?.jobs ?? [];
  const projectId = set.data?.project_id;
  const project = useQuery({ queryKey: ["project", projectId], queryFn: () => api.project(projectId!), enabled: !!projectId });
  useRememberProject(projectId);
  const results = useQueries({ queries: jobs.map((j) => ({ queryKey: ["result", j.job_id],
    queryFn: () => api.result(j.job_id), enabled: j.state === "finished" && j.result_available })) });
  const cancel = useMutation({ mutationFn: () => api.cancelSet(setId) });
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.rescheduleSet(setId, v) });
  if (set.error) return <ErrorNote error={set.error} />;
  const inputs: IsomerInput[] = jobs.map((j, i) => {
    const out: ResultOut | undefined = results[i]?.data;
    const done = out?.summary.status === "completed";
    return { jobId: j.job_id, name: j.name, method: j.method, basis: j.basis,
      elements: done ? out!.result.final_molecule?.elements ?? null : null,
      energy: done ? out!.summary.energy_hartree : null,
      gibbs: done ? out!.summary.thermochemistry?.gibbs_hartree ?? null : null,
      conditions: out?.summary.thermochemistry ? { temperature_k: out.summary.thermochemistry.temperature_k,
        pressure_pa: out.summary.thermochemistry.pressure_pa } : null,
      isMinimum: done ? out!.summary.is_minimum : null };
  });
  const groups = isomerTable(inputs);
  const show = (kj: number | null) => kj === null ? "" : formatRelative(fromHartree(kj / HARTREE_TO_KJ_PER_MOL, unit), unit);
  const standIn = results.some((r) => r.data && isStub(r.data));
  const csv = () => setEnergiesCsv(groups, standIn);
  return (
    <>
    <Breadcrumbs items={[{ label: "Projects", to: "#/projects" },
      ...(projectId ? [{ label: project.data?.name ?? "Project", to: `#/projects/${projectId}` }] : []),
      { label: set.data?.name ?? "Job set" }]} />
    <Panel aria-labelledby="set-title">
      <PanelHead>
        <h1 id="set-title">{set.data?.name ?? "Job set"}</h1>
        <PanelActions>
          <label className="flex items-center gap-2">Units <span className="w-32"><NativeSelect value={unit} onChange={(e) => setUnit(e.target.value as EnergyUnit)}>
            <NativeSelectOption>kJ/mol</NativeSelectOption><NativeSelectOption>kcal/mol</NativeSelectOption><NativeSelectOption>eV</NativeSelectOption></NativeSelect></span></label>
          {projectId && <Button asChild variant="outline"><Link to="/submit" search={{ project: projectId }}>New job in this project</Link></Button>}
          <Button type="button" variant="outline" onClick={() => downloadText(`${set.data?.name ?? setId}-energies.csv`, csv(), "text/csv")}>Download the table (CSV)</Button>
        </PanelActions>
      </PanelHead>
      {results.some((r) => r.data && isStub(r.data)) && <StubNotice />}
      <Hint>{GAS_PHASE} Relative energies of tautomers can change between the gas phase and solution.</Hint>
      {groups.map((g) => (
        <div key={g.level}>
          <h2>{g.level}</h2>
          {g.warnings.map((w) => <Marking as="p" key={w} tone="warning" role="note">{w}</Marking>)}
          <table className="rows" aria-label={`Relative energies, ${g.level}`}>
            <thead><tr><th>Molecule</th><th>Formula</th><th className="num">E (hartree)</th><th className="num">ΔE</th>
              <th className="num">G (hartree)</th><th className="num">ΔG</th><th>Note</th></tr></thead>
            <tbody>
              {g.rows.map((r) => (
                <tr key={r.jobId}>
                  <td><Link to="/jobs/$jobId" params={{ jobId: r.jobId }}>{r.name}</Link></td>
                  <td>{r.formula}</td>
                  <td className="num mono">{r.energy === null ? "" : formatHartree(r.energy).replace(" hartree", "")}</td>
                  <td className="num">{show(r.deltaE)}</td>
                  <td className="num mono">{r.gibbs === null ? "" : formatHartree(r.gibbs).replace(" hartree", "")}</td>
                  <td className="num">{show(r.deltaG)}</td>
                  <td className={r.note?.startsWith("NOT A MINIMUM") ? "text-error" : undefined}>{r.note}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
      <h2>Jobs</h2>
      <ul className="my-2 flex flex-col gap-1.5">{jobs.map((j) => <li key={j.job_id} className="flex items-center gap-2"><Link to="/jobs/$jobId" params={{ jobId: j.job_id }}>{j.name}</Link> <StateBadge job={j} /></li>)}</ul>
      {jobs.some((j) => j.state === "queued") && (
        <Fieldset legend="Schedule the queued jobs of this set">
          <div className="flex flex-wrap items-center gap-2">
            <label className="flex items-center gap-2">Start at <Input type="datetime-local" className="w-auto" value={when} onChange={(e) => setWhen(e.target.value)} /></label>
            <Button type="button" variant="outline" disabled={when === ""} onClick={() => reschedule.mutate(fromLocalInput(when))}>Set start time</Button>
            <Button type="button" variant="outline" onClick={() => reschedule.mutate(null)}>Start as soon as possible</Button>
          </div>
        </Fieldset>
      )}
      {jobs.some((j) => !["finished", "failed", "cancelled"].includes(j.state)) && (
        <p className="my-2"><Button type="button" variant="destructive" onClick={() => setConfirmCancel(true)}>Cancel the set</Button></p>
      )}
      {confirmCancel && (
        <ConfirmDialog title="Cancel every unfinished job in this set?"
          body="The unfinished jobs stop, and any result they have not written is lost. Jobs that have not started are removed from the queue. Finished jobs keep their results."
          confirm="Cancel the set" cancel="Keep the set" onConfirm={() => cancel.mutate()} onClose={() => setConfirmCancel(false)} />
      )}
      <ErrorNote error={cancel.error ?? reschedule.error} />
    </Panel>
    </>
  );
}
