// New job (spec section 2, jobs 1 to 3; molecule input and scheduling in section 4). Molecules
// come in as SMILES or XYZ text, a structure file, a sketch or a PubChem name lookup; the service
// builds 3D structures with RDKit. The method list and its caveat notes come from the service.
import { useMutation, useQueries, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { lazy, Suspense, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { Plus } from "lucide-react";
import { Field, Hint, Panel } from "@/components/app/layout";
import { DateTimePicker } from "@/components/ui/date-time-picker";
import { Button } from "@/components/ui/button";
import { OptionCard } from "@/components/ui/option-card";
import { SegmentedControl } from "@/components/ui/segmented-control";
import { Input } from "@/components/ui/input";
import { SelectBox, SelectBoxItem, SelectSeparator } from "@/components/ui/select";
import { useApi } from "../app/api-context";
import { TASK_LABEL } from "../format/labels";
import { fromLocalInput } from "../format/time";
import { draftProblems, emptyMolecule, emptyScript, moleculeProblem, toNmrSetSubmission, toReactionSubmission, toSubmission, withPurpose, type Draft,
  type DraftMolecule } from "../submit/draft";
import { NO_NMR, NO_UV_VIS, type Task } from "../submit/jobInput";
import { NmrStep } from "../submit/NmrStep";
import { ErrorNote, Marking } from "../ui/Badges";
import { AddTargetDialog } from "./AddTargetDialog";
import { NewProjectDialog } from "../submit/NewProjectDialog";
import { AfterPicker } from "../submit/AfterPicker";
import { MethodPicker } from "../submit/MethodPicker";
import { UvVisStep } from "../submit/UvVisStep";
import { ScanStep, TsStep } from "../submit/TsScanStep";
import { DEFAULT_SCAN, DEFAULT_TS } from "../submit/jobInput";
import { ReactionStep } from "../submit/ReactionStep";
import { ScriptStep } from "../submit/ScriptStep";
import { ProteinJobForm } from "../submit/ProteinJobForm";
import { takeHandedCrystal } from "../submit/crystalHandoff";
import { crystalFromRecord } from "../submit/periodicInput";
import { clearHandedSystem, handedSystem } from "../submit/proteinHandoff";
import { clearHandedScript, handedScript } from "../submit/scriptHandoff";
import { MoleculeList } from "../submit/MoleculeList";
import { LookupNotice } from "../submit/MoleculeSources";
import { MoleculeRow } from "../submit/MoleculeRow";
import { clearHandedStructure, handedPurpose, handedStructure, type Purpose } from "../submit/handoff";
import { provisionalTotal, summaryLines, targetLabel } from "../submit/summary";
import { useUnvalidatedNotes } from "../submit/unvalidated";
import { UnvalidatedNotes } from "../ui/UnvalidatedNotes";
import { REASON_MESSAGE } from "../api/port";

// The form for crystals loads when the researcher chooses it, so the form for molecules does not carry it.
const CrystalJobForm = lazy(() => import("../submit/CrystalJobForm").then((m) => ({ default: m.CrystalJobForm })));

export { targetLabel };

const TASK_HELP: Record<Task, string> = {
  "single-point": "The energy, dipole moment and orbital energies at the given structure.",
  opt: "Find the nearest minimum-energy structure.",
  freq: "Vibrational frequencies and IR intensities at the given structure, which should already be optimised with the same method.",
  "opt-freq": "Optimise, then compute frequencies, the IR spectrum and, at a minimum, thermochemistry. Use this to check a structure by IR or rank isomers.",
  ts: "Search for the transition state near your structure, check it has one imaginary frequency, and follow the reaction path to both ends.",
  scan: "Optimise the structure at a series of values of a bond length, angle or dihedral, to find a guess for a transition state.",
};

/** A numbered section of the form: a panel whose heading carries the step's number. */
function Section({ n, title, id, children }: { n: number; title: string; id: string; children: ReactNode }) {
  return (
    <Panel aria-labelledby={id} className="mb-0 @container">
      <h2 id={id} className="mb-3 flex items-center gap-2">
        <span aria-hidden="true" className="inline-flex size-6 shrink-0 items-center justify-center rounded-full bg-brand-tint text-xs font-semibold text-brand">{n}</span>
        {title}</h2>
      {children}
    </Panel>
  );
}

/** Scrolls to the first provisional defaults panel on the form and opens its list. */
function showProvisionalDefaults() {
  const panel = document.querySelector<HTMLElement>("[data-provisional-defaults]");
  if (!panel) return;
  const details = panel.querySelector("details");
  if (details) details.open = true;
  panel.scrollIntoView({ block: "center", behavior: "smooth" });
  panel.querySelector<HTMLElement>("summary")?.focus({ preventScroll: true });
}

/** The Project list's last item, which opens the New project dialog instead of choosing a project. */
const NEW_PROJECT = "__new-project__";

export function SubmitScreen({ project }: { project?: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.projects() });
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  // A structure handed over by another screen (handoff.ts) is the first molecule; it is cleared
  // once the form holds it.
  // A script handed over by a finished job's Export tab opens the form on "Your script" with it.
  const [handed] = useState(() => handedScript());
  const [d, setD] = useState<Draft>(() => withPurpose({ project: project ?? "", molecules: [handedStructure() ?? emptyMolecule()], task: "opt-freq",
    method: null, basis: null, uvVis: NO_UV_VIS, mode: handed ? "script" : "preset", script: handed ?? emptyScript(), target: "", device: "auto", startAt: null,
    priority: "0", after: [], setName: "" }, 0, handedPurpose()));
  useEffect(() => { clearHandedStructure(); clearHandedScript(); clearHandedSystem(); }, []);
  // A prepared protein handed over by a preparation's job page opens the protein form with it.
  const [system] = useState(() => handedSystem());
  // A crystal handed over by a periodic result, or by the 3D editor when a molecule's structure has a lattice.
  const [handedCrystal, setHandedCrystal] = useState(() => takeHandedCrystal());
  const [kind, setKind] = useState<"molecules" | "protein" | "crystal">(system !== null ? "protein" : handedCrystal !== null ? "crystal" : "molecules");
  const [startText, setStartText] = useState("");
  // One molecule per row, or all the molecules of a job set as a list. Both edit the same draft.
  const [listMode, setListMode] = useState(false);
  const [listProblems, setListProblems] = useState<string[]>([]);
  const [basisProblem, setBasisProblem] = useState<string | null>(null);
  const [uvBasisProblem, setUvBasisProblem] = useState<string | null>(null);
  const [listLines, setListLines] = useState<number[]>([]); // the list's line of each molecule written in it
  const [tried, setTried] = useState(false);
  const [addingTarget, setAddingTarget] = useState(false);
  const [addingProject, setAddingProject] = useState(false);
  const methods = useQuery({ queryKey: ["methods"], queryFn: () => api.methods(), staleTime: Infinity });
  const service = useQuery({ queryKey: ["service"], queryFn: () => api.service() });
  const script = d.mode === "script";
  // While script jobs are switched off, the service refuses a script, so the form says why in place of Submit.
  const scriptsOff = script ? service.data?.scripts.script_jobs : undefined;
  const scriptsOffText = scriptsOff === "off_by_policy" ? "The administrator of this computer switched script jobs off."
    : scriptsOff === "off" ? REASON_MESSAGE.script_jobs_off : null;
  // Scheduling is folded away until one of its settings holds a value.
  const scheduled = startText !== "" || (d.priority.trim() !== "" && d.priority.trim() !== "0") || d.after.length > 0;
  const [schedulingOpen, setSchedulingOpen] = useState(scheduled);
  useEffect(() => { if (scheduled) setSchedulingOpen(true); }, [scheduled]);
  // After one row is replaced by several, the focus moves to the first new row's Name field.
  const [focusRow, setFocusRow] = useState<number | null>(null);
  useEffect(() => {
    if (focusRow === null) return;
    document.querySelector<HTMLInputElement>(`[data-molecule-name="${focusRow}"]`)?.focus();
    setFocusRow(null);
  }, [focusRow]);
  const chosen = d.project || projects.data?.[0]?.project_id || "";
  // The stub target writes stand-in results within seconds, so a demonstration starts there.
  const target = d.target || (targets.data?.find((t) => t.config.kind === "stub") ?? targets.data?.[0])?.name || "local";
  const draft = { ...d, project: chosen, target, startAt: startText ? fromLocalInput(startText) : null };
  const submit = useMutation({ mutationFn: () => {
    const reaction = toReactionSubmission(draft);
    if (reaction) return api.submitReactionSet(reaction);
    const nmrSet = toNmrSetSubmission(draft);
    return nmrSet ? api.submitNmrSet(nmrSet) : api.submit(toSubmission(draft));
  },
    onSuccess: (out) => void navigate(out.set_id
      ? { to: "/sets/$setId", params: { setId: out.set_id } }
      : { to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }) });
  // The list shows its own problems beside its text, so the summary below the form leaves them out.
  // The SMILES field checks its string as the researcher types and explains a mistake under the
  // field (SmilesField, query key ["smiles-check", text]). The form reads the same answers, so it
  // does not send a string the field has already explained, and the service never refuses it again
  // in its own words.
  const smilesChecks = useQueries({ queries: (listMode ? [] : d.molecules).map((m) => {
    const text = m.kind === "smiles" ? m.text.trim() : "";
    return { queryKey: ["smiles-check", text], queryFn: ({ signal }: { signal: AbortSignal }) => api.checkSmiles(text, signal),
      enabled: false, staleTime: Infinity, retry: false };
  }) });
  const smilesProblems = smilesChecks.flatMap((c, i) => {
    const m = d.molecules[i];
    return m?.kind === "smiles" && m.text.trim() !== "" && !m.text.includes(".") && c.data && !c.data.ok && c.data.problems.length > 0
      ? [`Molecule ${i + 1}: the SMILES string has a mistake, which its SMILES field explains.`] : [];
  });
  const formProblems = [...draftProblems(draft), ...smilesProblems];
  const problems = [...formProblems, ...(listMode ? listProblems : []), ...(basisProblem && !script ? [basisProblem] : []),
    ...(d.uvVis?.enabled && uvBasisProblem && !script ? [uvBasisProblem] : [])];
  // A refusal that names a molecule is shown under that molecule.
  const refused = submit.error ? moleculeProblem(d, (submit.error as Error).message) : null;
  const send = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (problems.length === 0 && scriptsOffText === null) submit.mutate();
  };
  // A structure from the 3D editor can come with its purpose, which sets the task, as for a structure another screen hands over.
  const [scanMarks, setScanMarks] = useState(0);
  const setMolecule = (i: number, m: DraftMolecule, purpose?: Purpose) => {
    if (submit.error) submit.reset();
    setD(withPurpose({ ...d, molecules: d.molecules.map((x, j) => j === i ? m : x) }, i, purpose));
    if (purpose?.task === "scan") setScanMarks(scanMarks + 1); // the scan's fields start again from the marked coordinate
  };
  const isFrequencyTask = d.task === "freq" || d.task === "opt-freq";
  const provisional = methods.data ? provisionalTotal(draft, methods.data) : 0;
  const unvalidated = useUnvalidatedNotes(draft);
  const kindSwitch = (
    <SegmentedControl label="What the job is for" name="job-kind" className="mb-3" value={kind}
      options={[{ value: "molecules", label: "Molecules" }, { value: "crystal", label: "Crystal or slab" }, { value: "protein", label: "Protein (QM/MM)" }] as const} onChange={setKind} />);
  const projectField = (
    <Field label="Project" className="max-w-md">
      <SelectBox value={chosen} onValueChange={(value) => {
        if (value === NEW_PROJECT) setAddingProject(true);
        else setD({ ...d, project: value, after: [] });
      }}>
        {(projects.data ?? []).map((p) => <SelectBoxItem key={p.project_id} value={p.project_id}>{p.name}</SelectBoxItem>)}
        <SelectSeparator />
        <SelectBoxItem value={NEW_PROJECT}>New project…</SelectBoxItem>
      </SelectBox></Field>);
  // Outside the forms, so that the dialog's own form never submits the job.
  const newProject = addingProject && <NewProjectDialog onClose={() => setAddingProject(false)}
    onCreated={(p) => { setD((cur) => ({ ...cur, project: p.project_id, after: [] })); setAddingProject(false); }} />;
  if (kind === "crystal") {
    return (<>
      <h1 className="mb-3">New job</h1>
      {kindSwitch}
      <Suspense fallback={<p>Loading the form for crystals…</p>}>
        <CrystalJobForm project={chosen} projectField={projectField} handed={handedCrystal} /></Suspense>
      {newProject}
    </>);
  }
  if (kind === "protein") {
    return (<>
      <h1 className="mb-3">New job</h1>
      {kindSwitch}
      <ProteinJobForm project={chosen} projectField={projectField} handed={system} />
      {newProject}
    </>);
  }
  return (
    <>
    <form onSubmit={send} aria-labelledby="submit-title" noValidate className="@container">
      <h1 id="submit-title" className="mb-3">New job</h1>
      {kindSwitch}
      {/* Wide: the numbered sections, with the summary beside them in view. Narrow: the summary follows the sections. */}
      <div className="grid items-start gap-4 @min-[1100px]:grid-cols-[minmax(0,1fr)_300px]">
        <div className="flex min-w-0 flex-col gap-4">
          <Section n={1} title="Molecules" id="submit-molecules">
            {script && <Hint className="mt-0 mb-2">Optional for a script: each molecule becomes one job, and the script reads its structure.</Hint>}
            {projectField}
            <SegmentedControl label="How to enter the molecules" name="molecule-mode" className="my-2" value={listMode}
              options={[{ value: false, label: "One molecule per row" }, { value: true, label: "List of molecules" }]}
              onChange={(list) => {
                setListMode(list);
                // Back to rows, the form always shows at least one row to fill in.
                if (!list && d.molecules.length === 0) setD({ ...d, molecules: [emptyMolecule()] });
              }} />
            {listMode
              ? <Hint>Name lookup is available in the One molecule per row mode.</Hint>
              : <LookupNotice id="lookup-notice" />}
            {listMode ? (
              <MoleculeList molecules={d.molecules} onChange={(molecules) => { if (submit.error) submit.reset(); setD((cur) => ({ ...cur, molecules })); }}
                onProblems={setListProblems} onLines={setListLines} />
            ) : d.molecules.map((m, i) => (
              <MoleculeRow key={i} m={m} index={i} noticeId="lookup-notice" onChange={(x, purpose) => setMolecule(i, x, purpose)}
                problem={refused?.index === i ? refused.reason : undefined}
                onCrystal={(record, name) => { setHandedCrystal(crystalFromRecord(record, name)); setKind("crystal"); }}
                onReplace={(ms) => { setD({ ...d, molecules: [...d.molecules.slice(0, i), ...ms, ...d.molecules.slice(i + 1)] }); setFocusRow(i); }}
                onRemove={d.molecules.length > 1 ? () => setD({ ...d, molecules: d.molecules.filter((_, j) => j !== i) }) : undefined} />
            ))}
            {!listMode && <Button type="button" variant="outline" onClick={() => setD({ ...d, molecules: [...d.molecules, emptyMolecule()] })}><Plus aria-hidden="true" /> Add another molecule</Button>}
            {d.molecules.length > 1 && (
              <Field label="Job set name" hint="The molecules become one job set, so that their energies can be compared." className="max-w-md">
                <Input value={d.setName} onChange={(e) => setD({ ...d, setName: e.target.value })} placeholder="for example, C2H4O isomers" /></Field>
            )}
          </Section>

          <Section n={2} title="Calculation" id="submit-calculation">
            <SegmentedControl label="What the job runs" name="calculation-mode" className="mb-3" value={d.mode ?? "preset"}
              options={[{ value: "preset", label: "Preset" }, { value: "reaction", label: "Reaction barrier" }, { value: "script", label: "Your script" }]}
              onChange={(mode) => { if (submit.error) submit.reset(); setD({ ...d, mode, ...(mode === "reaction" ? { task: "ts" as const } : {}) }); }} />
            {script ? (
              <ScriptStep value={d.script ?? emptyScript()} onChange={(s) => { if (submit.error) submit.reset(); setD((cur) => ({ ...cur, script: s })); }} />
            ) : (<>
              {d.mode === "reaction" ? <ReactionStep molecules={d.molecules} onChange={(molecules) => setD({ ...d, molecules })} /> :
              <fieldset className="m-0 min-w-0 border-0 p-0">
                <legend className="mb-1.5 font-medium">Task</legend>
                <div className="grid gap-2 @min-[640px]:grid-cols-2">
                  {(Object.keys(TASK_HELP) as Task[]).map((t) => (
                    <OptionCard key={t} name="task" title={TASK_LABEL[t]} description={TASK_HELP[t]}
                      checked={d.task === t} onChange={() => setD({ ...d, task: t })} />
                  ))}
                </div>
              </fieldset>}
              <MethodPicker method={d.method} basis={d.basis} task={d.task} device={d.device} molecules={d.molecules}
                onChange={(v) => setD({ ...d, ...v })} onBasisProblem={setBasisProblem} />
              {d.task === "ts" && <TsStep value={d.ts ?? DEFAULT_TS} onChange={(ts) => setD({ ...d, ts })} />}
              {d.task === "scan" && <ScanStep key={scanMarks} value={d.scan ?? DEFAULT_SCAN} molecules={d.molecules} onChange={(scan) => setD({ ...d, scan })} />}
            </>)}
          </Section>

          {!script && d.task !== "ts" && d.task !== "scan" && (
            <Section n={3} title="Spectra" id="submit-spectra">
              {isFrequencyTask && <p className="mt-0 mb-3 text-muted-foreground">Frequency tasks include the IR spectrum.</p>}
              <UvVisStep value={d.uvVis ?? NO_UV_VIS} molecules={d.molecules} onChange={(uvVis) => setD({ ...d, uvVis })}
                onBasisProblem={setUvBasisProblem} />
              <NmrStep value={d.nmr ?? NO_NMR} onChange={(nmr) => setD({ ...d, nmr })} />
            </Section>
          )}

          <Section n={script || d.task === "ts" || d.task === "scan" ? 3 : 4} title="Where and when" id="submit-where">
            <div className="grid gap-x-6 @min-[640px]:grid-cols-2">
              <div>
                <Field label="Target">
                  <SelectBox value={target} onValueChange={(value) => setD({ ...d, target: value })}>
                    {targets.data
                      ? targets.data.map((t) => <SelectBoxItem key={t.name} value={t.name}>{targetLabel(t)}</SelectBoxItem>)
                      : <SelectBoxItem value="local">local</SelectBoxItem>}
                  </SelectBox></Field>
                <Button type="button" variant="outline" size="sm" onClick={() => setAddingTarget(true)}>Add a target</Button>
              </div>
              {/* A script names its device under Your script. */}
              {!script && <Field label="Device" hint="Automatic uses the GPU when it can run the method, otherwise the CPU.">
                <SelectBox value={d.device} onValueChange={(value) => setD({ ...d, device: value as Draft["device"] })}>
                  <SelectBoxItem value="auto">Automatic</SelectBoxItem>
                  <SelectBoxItem value="cpu">CPU</SelectBoxItem><SelectBoxItem value="gpu">GPU</SelectBoxItem>
                </SelectBox></Field>}
            </div>
            <details className="mt-4 border-t border-border pt-3" open={schedulingOpen} onToggle={(e) => setSchedulingOpen(e.currentTarget.open)}>
              <summary className="w-fit font-medium">Scheduling</summary>
              <Hint className="mt-1">Start time, priority and jobs to wait for. Left alone, the job starts as soon as the target can run it.</Hint>
              <div className="grid gap-x-6 @min-[640px]:grid-cols-2">
                <Field label="Start" hint="Choose As soon as possible to start as soon as the target has a free slot and its run window is open.">
                  <DateTimePicker value={startText} onChange={setStartText} placeholder="As soon as possible" noneLabel="As soon as possible" /></Field>
                <Field label="Priority" hint="Higher numbers start first within a target's queue.">
                  <Input value={d.priority} onChange={(e) => setD({ ...d, priority: e.target.value })} inputMode="numeric" className="w-24" /></Field>
              </div>
              <AfterPicker project={chosen} value={d.after} onChange={(after) => setD({ ...d, after })} />
            </details>
          </Section>
        </div>

        <Panel aria-labelledby="submit-summary" className="mb-0 @min-[1100px]:sticky @min-[1100px]:top-0">
          <h2 id="submit-summary">This job</h2>
          <ul className="my-2 flex list-none flex-col divide-y divide-dashed divide-border p-0 [&>li]:py-1.5">
            {summaryLines(draft, methods.data, targets.data).map((line) => <li key={line}>{line}</li>)}
          </ul>
          {provisional > 0 && (
            <p className="my-2 flex items-baseline gap-2 text-xs text-muted-foreground">
              <span aria-hidden="true" className="inline-block size-2 shrink-0 translate-y-[-1px] rounded-full bg-dot-warning" />
              <button type="button" className="cursor-pointer border-0 bg-transparent p-0 text-left text-xs text-current underline underline-offset-2"
                onClick={showProvisionalDefaults}>{provisional === 1 ? "1 setting uses a provisional default" : `${provisional} settings use provisional defaults`}</button>
            </p>
          )}
          <UnvalidatedNotes notes={unvalidated} compact />
          {tried && formProblems.length > 0 && (
            <Marking as="ul" tone="error" role="alert" className="list-disc pl-8">{formProblems.map((p) => <li key={p}>{p}</li>)}</Marking>
          )}
          {refused ? <Marking as="p" tone="error" role="alert">{listMode ? (listLines[refused.index] !== undefined ? `Line ${listLines[refused.index]} of the list has a problem.`
                : `Molecule ${refused.index + 1}, a 3D structure kept below the list, has a problem.`)
              : `Molecule ${refused.index + 1} has a problem; see the message under its ${d.molecules[refused.index]?.kind === "xyz" ? "XYZ structure" : "SMILES field"}.`}</Marking>
            : <ErrorNote error={submit.error} />}
          <div className="mt-3 border-t border-border pt-3">
            {scriptsOffText !== null
              ? <Marking as="p" tone="warning" role="status">{scriptsOffText}</Marking>
              : <Button className="w-full" disabled={submit.isPending}>Submit</Button>}</div>
        </Panel>
      </div>
    </form>
    {newProject}
    {addingTarget && <AddTargetDialog onClose={() => setAddingTarget(false)} onAdded={(name) => setD((cur) => ({ ...cur, target: name }))} />}
    </>
  );
}
