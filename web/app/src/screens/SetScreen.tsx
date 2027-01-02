// A job set and, when its jobs are isomers, which of them is most stable (spec section 2, job 2). A set of
// script jobs shows what its scripts reported in one table instead, and has no energy ranking.
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Download, Plus } from "lucide-react";
import { lazy, Suspense, useState } from "react";
import { Hint, Panel, PanelActions, PanelHead } from "@/components/app/layout";
import { SetSchedule } from "@/components/job/SchedulePanel";
import { Button } from "@/components/ui/button";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import { useApi } from "../app/api-context";
import { useRememberProject } from "../app/current-project";
import { Breadcrumbs } from "../ui/Breadcrumbs";
import { downloadText } from "../ui/download";
import type { EnergyUnit } from "../chem/units";
import { Ranking, type RankBy } from "../sets/Ranking";
import { NmrSetView } from "../sets/NmrSetView";
import { SetSpectra, type SetResult } from "../sets/SetSpectra";
import { SideBySide } from "../sets/SideBySide";
import { ScriptSetTable } from "../sets/ScriptSetTable";
import { QmmmComparisonPanel } from "../sets/QmmmComparison";
import { PeriodicComparisonPanel } from "../sets/PeriodicComparison";
import { ElasticConstantsExport, ElasticConstantsPanel } from "../sets/ElasticConstants";
import { EquationOfStateExport, EquationOfStatePanel } from "../sets/EquationOfState";
import { MagneticOrdersExport, MagneticOrdersPanel } from "../sets/MagneticOrders";
import { SetMethods } from "../sets/SetMethods";
import { UnvalidatedNotes } from "../ui/UnvalidatedNotes";
import { TrustLabel } from "../results/ScriptResultView";
import { GAS_PHASE } from "../format/labels";
import { ErrorNote, StateBadge, StubNotice } from "../ui/Badges";
import { ConfirmDialog } from "../ui/Dialog";
import { resultSummaryText, setEnergiesCsv, structuresXyz } from "../chem/export";
import { PaperDownload } from "../ui/PaperDownload";

// The barrier view loads with the page of a reaction set, so other sets do not carry it.
const ReactionSetView = lazy(() => import("../sets/ReactionSetView").then((m) => ({ default: m.ReactionSetView })));

export function SetScreen({ setId }: { setId: string }) {
  const api = useApi();
  const [unit, setUnit] = useState<EnergyUnit>("kJ/mol");
  const [by, setBy] = useState<RankBy>("dG");
  const [confirmCancel, setConfirmCancel] = useState(false);
  const set = useQuery({ queryKey: ["set", setId], queryFn: () => api.set(setId) });
  const jobs = set.data?.jobs ?? [];
  const projectId = set.data?.project_id;
  const project = useQuery({ queryKey: ["project", projectId], queryFn: () => api.project(projectId!), enabled: !!projectId });
  useRememberProject(projectId);
  // The comparison is the service's (GET /sets/{set_id}/comparison); its key starts with "set", so
  // the live events that refresh the set refresh it too.
  const isScripts = set.data?.kind === "script";
  const comparison = useQuery({ queryKey: ["set", setId, "comparison"], queryFn: () => api.setComparison(setId),
    enabled: set.data?.kind === "calculation" || set.data?.kind === "qmmm" || set.data?.kind === "periodic" });
  const isPeriodic = set.data?.kind === "periodic";
  const isEos = set.data?.set_kind === "equation-of-state";
  const isElastic = set.data?.set_kind === "elastic-constants";
  const isOrders = set.data?.set_kind === "magnetic-orders";
  const isQmmm = set.data?.kind === "qmmm";
  const scriptOuts = useQueries({ queries: jobs.map((j) => ({ queryKey: ["result", j.job_id, "script"],
    queryFn: () => api.scriptResult(j.job_id), enabled: j.state === "finished" && j.result_available && j.kind === "script" })) });
  const outs = useQueries({ queries: jobs.map((j) => ({ queryKey: ["result", j.job_id],
    queryFn: () => api.result(j.job_id), enabled: j.state === "finished" && j.result_available && j.kind === "calculation" })) });
  const cancel = useMutation({ mutationFn: () => api.cancelSet(setId) });
  if (set.error) return <ErrorNote error={set.error} />;
  const groups = comparison.data?.groups ?? [];
  const standIn = comparison.data?.stand_in ?? false;
  const csv = () => setEnergiesCsv(groups, standIn);
  const name = set.data?.name ?? setId;
  const results: SetResult[] = jobs.flatMap((job, i) => {
    const out = outs[i]?.data;
    // A job whose UV-Vis step failed keeps its ground-state results, so its structure and IR
    // spectrum are shown; the comparison leaves its energy out.
    return out && (out.summary.status === "completed" || out.summary.ground_state_kept) ? [{ job, out }] : [];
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
          {!isScripts && !isEos && !isElastic && !isOrders && <label className="flex items-center gap-2">Units <span className="w-32"><SelectBox value={unit} onValueChange={(value) => setUnit(value as EnergyUnit)}>
            <SelectBoxItem value="kJ/mol">kJ/mol</SelectBoxItem><SelectBoxItem value="kcal/mol">kcal/mol</SelectBoxItem><SelectBoxItem value="eV">eV</SelectBoxItem></SelectBox></span></label>}
          {projectId && <Button asChild variant="outline"><Link to="/submit" search={{ project: projectId }}><Plus />New job in this project</Link></Button>}
        </PanelActions>
      </PanelHead>
      {standIn && <StubNotice />}
      <ErrorNote error={comparison.error} />
      {isPeriodic && <UnvalidatedNotes notes={[...new Map(jobs.flatMap((j) => j.unvalidated).map((n) => [n.key, n])).values()]} />}
      {isScripts ? <>
        <TrustLabel notes={[...new Set(scriptOuts.flatMap((q) => q.data?.unvalidated_notes ?? []))]} />
        {scriptOuts.some((q) => q.data?.stand_in) && <StubNotice />}
        <ScriptSetTable jobs={jobs} results={scriptOuts.map((q) => q.data)} />
      </> : isQmmm || isPeriodic ? null : <Hint>{GAS_PHASE} Relative energies of tautomers can change between the gas phase and solution.</Hint>}
    </Panel>
    {isQmmm && <QmmmComparisonPanel comparison={comparison.data?.qmmm} />}
    {isEos && <><EquationOfStatePanel comparison={comparison.data} /><EquationOfStateExport setId={setId} name={name} comparison={comparison.data} /></>}
    {isElastic && <><ElasticConstantsPanel comparison={comparison.data} /><ElasticConstantsExport setId={setId} name={name} comparison={comparison.data} /></>}
    {isOrders && <><MagneticOrdersPanel comparison={comparison.data} /><MagneticOrdersExport setId={setId} name={name} comparison={comparison.data} /></>}
    {isPeriodic && !isEos && !isElastic && !isOrders && <PeriodicComparisonPanel comparison={comparison.data?.periodic} unit={unit} />}
    {set.data?.set_kind === "reaction" && <Suspense fallback={<p>Loading the barrier...</p>}>
      <ReactionSetView setId={setId} name={name} jobs={jobs} standIn={standIn} /></Suspense>}
    {!isScripts && !isQmmm && !isPeriodic && <>
    {set.data?.set_kind !== "reaction" && groups.map((g) => <Ranking key={g.level} group={g} unit={unit} by={by} onBy={setBy} />)}
    <SideBySide results={results} groups={groups} unit={unit} />
    <NmrSetView setId={setId} />
    <SetSpectra setId={setId} results={results} />
    <Panel aria-labelledby="set-export-title">
      <h2 id="set-export-title" className="mb-1">Export</h2>
      <Hint className="mb-3">One ZIP with a folder per molecule (structure, summary, full result, frequencies and measured peaks),
        every structure in one XYZ file, the energy table, the predicted spectra on one grid, and one methods
        paragraph for the whole set with its references.</Hint>
      <div className="my-2 flex flex-wrap gap-2">
        <PaperDownload fetchLink={() => api.setPaper(setId)}>Download for a paper (ZIP)</PaperDownload>
      </div>
      <SetMethods comparison={comparison.data} />
      <h3 className="mt-5 mb-2">Other downloads</h3>
      <div className="my-2 flex flex-wrap gap-2">
        <Button type="button" variant="outline" disabled={results.length === 0} onClick={() => downloadText(`${name}-structures.xyz`,
          structuresXyz(results))}><Download />Download every structure (XYZ)</Button>
        <Button type="button" variant="outline" disabled={results.length === 0} onClick={() => downloadText(`${name}-summaries.txt`,
          results.map(({ job, out }) => resultSummaryText(job, out)).join("\n"))}><Download />Download the summaries (text)</Button>
        <Button type="button" variant="outline" disabled={results.length === 0} onClick={() => downloadText(`${name}-results.json`,
          JSON.stringify(results.map(({ out }) => out), null, 2) + "\n", "application/json")}><Download />Download the full results (JSON)</Button>
        <Button type="button" variant="outline" onClick={() => downloadText(`${name}-energies.csv`, csv(), "text/csv")}><Download />Download the energy table (CSV)</Button>
      </div>
    </Panel>
    </>}
    <Panel aria-labelledby="set-jobs-title">
      <h2 id="set-jobs-title" className="mb-2">Jobs</h2>
      <ul className="my-2 flex flex-col gap-1.5">{jobs.map((j) => <li key={j.job_id} className="flex items-center gap-2"><Link to="/jobs/$jobId" params={{ jobId: j.job_id }}>{j.name}</Link> <StateBadge job={j} /></li>)}</ul>
      {jobs.some((j) => j.state === "queued") && (
        <SetSchedule setId={setId} jobs={jobs} />
      )}
      {jobs.some((j) => !["finished", "failed", "cancelled"].includes(j.state)) && (
        <p className="my-2"><Button type="button" variant="destructive" onClick={() => setConfirmCancel(true)}>Cancel the set</Button></p>
      )}
      {confirmCancel && (
        <ConfirmDialog title="Cancel every unfinished job in this set?"
          body="The unfinished jobs stop, and any result they have not written is lost. Jobs that have not started are removed from the queue. Finished jobs keep their results."
          confirm="Cancel the set" cancel="Keep the set" onConfirm={() => cancel.mutate()} onClose={() => setConfirmCancel(false)} />
      )}
      <ErrorNote error={cancel.error} />
    </Panel>
    </>
  );
}
