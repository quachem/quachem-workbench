// A job set and, when its jobs are isomers, which of them is most stable (spec section 2, job 2).
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Download, Plus } from "lucide-react";
import { useState } from "react";
import { Fieldset, Hint, Panel, PanelActions, PanelHead } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { useApi } from "../app/api-context";
import { useRememberProject } from "../app/current-project";
import { Breadcrumbs } from "../ui/Breadcrumbs";
import { downloadText } from "../ui/download";
import type { EnergyUnit } from "../chem/units";
import { Ranking, type RankBy } from "../sets/Ranking";
import { SetSpectra, type SetResult } from "../sets/SetSpectra";
import { SideBySide } from "../sets/SideBySide";
import { GAS_PHASE } from "../format/labels";
import { fromLocalInput } from "../format/time";
import { ErrorNote, StateBadge, StubNotice } from "../ui/Badges";
import { ConfirmDialog } from "../ui/Dialog";
import { setEnergiesCsv } from "../chem/export";

export function SetScreen({ setId }: { setId: string }) {
  const api = useApi();
  const [unit, setUnit] = useState<EnergyUnit>("kJ/mol");
  const [by, setBy] = useState<RankBy>("dG");
  const [when, setWhen] = useState("");
  const [confirmCancel, setConfirmCancel] = useState(false);
  const set = useQuery({ queryKey: ["set", setId], queryFn: () => api.set(setId) });
  const jobs = set.data?.jobs ?? [];
  const projectId = set.data?.project_id;
  const project = useQuery({ queryKey: ["project", projectId], queryFn: () => api.project(projectId!), enabled: !!projectId });
  useRememberProject(projectId);
  // The comparison is the service's (GET /sets/{set_id}/comparison); its key starts with "set", so
  // the live events that refresh the set refresh it too.
  const comparison = useQuery({ queryKey: ["set", setId, "comparison"], queryFn: () => api.setComparison(setId) });
  const outs = useQueries({ queries: jobs.map((j) => ({ queryKey: ["result", j.job_id],
    queryFn: () => api.result(j.job_id), enabled: j.state === "finished" && j.result_available })) });
  const cancel = useMutation({ mutationFn: () => api.cancelSet(setId) });
  const reschedule = useMutation({ mutationFn: (v: string | null) => api.rescheduleSet(setId, v) });
  if (set.error) return <ErrorNote error={set.error} />;
  const groups = comparison.data?.groups ?? [];
  const standIn = comparison.data?.stand_in ?? false;
  const csv = () => setEnergiesCsv(groups, standIn);
  const results: SetResult[] = jobs.flatMap((job, i) => {
    const out = outs[i]?.data;
    return out && out.summary.status === "completed" ? [{ job, out }] : [];
  });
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
          {projectId && <Button asChild variant="outline"><Link to="/submit" search={{ project: projectId }}><Plus />New job in this project</Link></Button>}
          <Button type="button" variant="outline" onClick={() => downloadText(`${set.data?.name ?? setId}-energies.csv`, csv(), "text/csv")}><Download />Download the table (CSV)</Button>
        </PanelActions>
      </PanelHead>
      {standIn && <StubNotice />}
      <ErrorNote error={comparison.error} />
      <Hint>{GAS_PHASE} Relative energies of tautomers can change between the gas phase and solution.</Hint>
      {groups.map((g) => <Ranking key={g.level} group={g} unit={unit} by={by} onBy={setBy} />)}
      <SideBySide results={results} groups={groups} unit={unit} />
      <SetSpectra setId={setId} results={results} />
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
