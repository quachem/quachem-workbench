// New job (spec section 2, jobs 1 to 3; molecule input and scheduling in section 4). Molecules
// come in as SMILES or XYZ text, a structure file, a sketch or a PubChem name lookup; the service
// builds 3D structures with RDKit. The method list and its caveat notes come from the service.
import { keepPreviousData, useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useEffect, useState, type FormEvent } from "react";
import { Field, Fieldset, Hint, PanelForm } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { JOB_PAGE_SIZE } from "../api/port";
import type { TargetOut } from "../api/types";
import { useApi } from "../app/api-context";
import { TASK_LABEL } from "../format/labels";
import { fromLocalInput } from "../format/time";
import { draftProblems, emptyMolecule, moleculeProblem, toSubmission, type Draft, type DraftMolecule } from "../submit/draft";
import type { Task } from "../submit/jobInput";
import { ErrorNote, Marking } from "../ui/Badges";
import { Pager } from "../ui/Pager";
import { AddTargetDialog } from "./AddTargetDialog";
import { MethodPicker } from "../submit/MethodPicker";
import { MoleculeList } from "../submit/MoleculeList";
import { LookupNotice } from "../submit/MoleculeSources";
import { MoleculeRow } from "../submit/MoleculeRow";

const TASK_HELP: Record<Task, string> = {
  "single-point": "The energy, dipole moment and orbital energies at the given structure.",
  opt: "Find the nearest minimum-energy structure.",
  freq: "Vibrational frequencies and IR intensities at the given structure, which should already be optimised with the same method.",
  "opt-freq": "Optimise, then compute frequencies, the IR spectrum and, at a minimum, thermochemistry. Use this to check a structure by IR or rank isomers.",
};

/** A target that writes stand-in values, whatever its kind, says so in the Target list. */
export function targetLabel(t: TargetOut): string {
  return t.config.engine === "stub" || t.config.kind === "stub" ? `${t.name} (stand-in values, no calculation)` : t.name;
}

export function SubmitScreen({ project }: { project?: string }) {
  const api = useApi();
  const navigate = useNavigate();
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => api.projects() });
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const [d, setD] = useState<Draft>({ project: project ?? "", molecules: [emptyMolecule()], task: "opt-freq",
    method: null, basis: null, target: "", device: "auto", startAt: null, priority: "0", after: [], setName: "" });
  const [startText, setStartText] = useState("");
  // One molecule per row, or all the molecules of a job set as a list. Both edit the same draft.
  const [listMode, setListMode] = useState(false);
  const [listProblems, setListProblems] = useState<string[]>([]);
  const [listLines, setListLines] = useState<number[]>([]); // the list's line of each molecule written in it
  const [tried, setTried] = useState(false);
  const [addingTarget, setAddingTarget] = useState(false);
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
  const [openOffset, setOpenOffset] = useState(0);
  const open = useQuery({ queryKey: ["jobs", { project: chosen, open: true, offset: openOffset }],
    enabled: chosen !== "", placeholderData: keepPreviousData,
    queryFn: () => api.jobs({ project: chosen, state: ["queued", "submitted", "running"],
      limit: JOB_PAGE_SIZE, offset: openOffset }) });
  const submit = useMutation({ mutationFn: () => api.submit(toSubmission(draft)),
    onSuccess: (out) => void navigate(out.set_id
      ? { to: "/sets/$setId", params: { setId: out.set_id } }
      : { to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }) });
  // The list shows its own problems beside its text, so the summary below the form leaves them out.
  const formProblems = draftProblems(draft);
  const problems = [...formProblems, ...(listMode ? listProblems : [])];
  // A refusal that names a molecule is shown under that molecule.
  const refused = submit.error ? moleculeProblem(d, (submit.error as Error).message) : null;
  const send = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (problems.length === 0) submit.mutate();
  };
  const setMolecule = (i: number, m: DraftMolecule) => { if (submit.error) submit.reset(); setD({ ...d, molecules: d.molecules.map((x, j) => j === i ? m : x) }); };
  return (
    <>
    <PanelForm onSubmit={send} aria-labelledby="submit-title" noValidate>
      <h1 id="submit-title" className="mb-3">New job</h1>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
        <div>
          <Field label="Project">
            <NativeSelect value={chosen} onChange={(e) => { setOpenOffset(0); setD({ ...d, project: e.target.value }); }}>
              {(projects.data ?? []).map((p) => <NativeSelectOption key={p.project_id} value={p.project_id}>{p.name}</NativeSelectOption>)}
            </NativeSelect></Field>
          <div className="my-2 inline-flex rounded-md border border-input p-0.5" role="radiogroup" aria-label="How to enter the molecules">
            {([[false, "One molecule per row"], [true, "List of molecules"]] as const).map(([list, label]) => (
              <label key={label} className="flex h-7 items-center gap-1.5 rounded px-2.5 has-[:checked]:bg-brand-tint has-[:checked]:font-medium has-[:checked]:text-brand">
                <input type="radio" name="molecule-mode" checked={listMode === list}
                  onChange={() => {
                    setListMode(list);
                    // Back to rows, the form always shows at least one row to fill in.
                    if (!list && d.molecules.length === 0) setD({ ...d, molecules: [emptyMolecule()] });
                  }} /> {label}</label>
            ))}
          </div>
          {listMode
            ? <Hint>Name lookup is available in the One molecule per row mode.</Hint>
            : <LookupNotice id="lookup-notice" />}
          {listMode ? (
            <MoleculeList molecules={d.molecules} onChange={(molecules) => { if (submit.error) submit.reset(); setD((cur) => ({ ...cur, molecules })); }}
              onProblems={setListProblems} onLines={setListLines} />
          ) : d.molecules.map((m, i) => (
            <MoleculeRow key={i} m={m} index={i} noticeId="lookup-notice" onChange={(x) => setMolecule(i, x)}
              problem={refused?.index === i ? refused.reason : undefined}
              onReplace={(ms) => { setD({ ...d, molecules: [...d.molecules.slice(0, i), ...ms, ...d.molecules.slice(i + 1)] }); setFocusRow(i); }}
              onRemove={d.molecules.length > 1 ? () => setD({ ...d, molecules: d.molecules.filter((_, j) => j !== i) }) : undefined} />
          ))}
          {!listMode && <Button type="button" variant="outline" onClick={() => setD({ ...d, molecules: [...d.molecules, emptyMolecule()] })}>Add another molecule</Button>}
          {d.molecules.length > 1 && (
            <Field label="Job set name" hint="The molecules become one job set, so that their energies can be compared.">
              <Input value={d.setName} onChange={(e) => setD({ ...d, setName: e.target.value })} placeholder="for example, C2H4O isomers" /></Field>
          )}
        </div>
        <div>
          <Fieldset legend="Calculation">
            {(Object.keys(TASK_LABEL) as Task[]).map((t) => (
              <label key={t} className="my-1.5 flex items-start gap-2 rounded-md border border-border p-2.5 has-[:checked]:border-brand has-[:checked]:bg-brand-tint">
                <input type="radio" name="task" className="mt-0.5 shrink-0" checked={d.task === t} onChange={() => setD({ ...d, task: t })} />
                <span><strong>{TASK_LABEL[t]}</strong><br /><Hint as="span">{TASK_HELP[t]}</Hint></span>
              </label>
            ))}
            <MethodPicker method={d.method} basis={d.basis} task={d.task} device={d.device}
              onChange={(v) => setD({ ...d, ...v })} />
          </Fieldset>
          <Fieldset legend="Where and when">
            <Field label="Target">
              <NativeSelect value={target} onChange={(e) => setD({ ...d, target: e.target.value })}>
                {targets.data
                  ? targets.data.map((t) => <NativeSelectOption key={t.name} value={t.name}>{targetLabel(t)}</NativeSelectOption>)
                  : <NativeSelectOption value="local">local</NativeSelectOption>}
              </NativeSelect></Field>
            <Button type="button" variant="outline" size="sm" className="mb-2" onClick={() => setAddingTarget(true)}>Add a target</Button>
            <Field label="Device">
              <NativeSelect value={d.device} onChange={(e) => setD({ ...d, device: e.target.value as Draft["device"] })}>
                <NativeSelectOption value="auto">Automatic: the GPU when it can run the method, otherwise the CPU</NativeSelectOption>
                <NativeSelectOption value="cpu">CPU</NativeSelectOption><NativeSelectOption value="gpu">GPU</NativeSelectOption>
              </NativeSelect></Field>
            <Field label="Start" hint="Leave empty to start as soon as the target has a free slot and its run window is open.">
              <Input type="datetime-local" className="w-auto" value={startText} onChange={(e) => setStartText(e.target.value)} /></Field>
            <Field label="Priority" hint="Higher numbers start first within a target's queue.">
              <Input value={d.priority} onChange={(e) => setD({ ...d, priority: e.target.value })} inputMode="numeric" className="w-24" /></Field>
            <Field label="Start after these jobs finish" hint="If one of them fails, this job does not start, and it shows which one failed.">
              <select multiple value={d.after} size={Math.min(6, Math.max(2, open.data?.items.length ?? 2))}
                className="w-full rounded-md border border-input bg-surface p-1"
                onChange={(e) => setD({ ...d, after: [...e.target.selectedOptions].map((o) => o.value) })}>
                {(open.data?.items ?? []).map((j) => <option key={j.job_id} value={j.job_id}>{j.name} ({j.state})</option>)}
              </select></Field>
            <Pager page={open.data} noun="open jobs" label="Pages of open jobs" onOffset={setOpenOffset} />
          </Fieldset>
        </div>
      </div>
      {tried && formProblems.length > 0 && (
        <Marking as="ul" tone="error" role="alert" className="list-disc pl-8">{formProblems.map((p) => <li key={p}>{p}</li>)}</Marking>
      )}
      {refused ? <Marking as="p" tone="error" role="alert">{listMode ? (listLines[refused.index] !== undefined ? `Line ${listLines[refused.index]} of the list has a problem.`
            : `Molecule ${refused.index + 1}, a 3D structure kept below the list, has a problem.`)
          : `Molecule ${refused.index + 1} has a problem; see its SMILES field.`}</Marking>
        : <ErrorNote error={submit.error} />}
      <div className="mt-4 flex items-center gap-3 border-t border-border pt-4"><Button disabled={submit.isPending}>Submit</Button></div>
    </PanelForm>
    {/* Outside the form, so that the dialog's own form never submits the job. */}
    {addingTarget && <AddTargetDialog onClose={() => setAddingTarget(false)} onAdded={(name) => setD((cur) => ({ ...cur, target: name }))} />}
    </>
  );
}
