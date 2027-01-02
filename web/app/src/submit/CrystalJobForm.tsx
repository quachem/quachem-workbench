// New job for crystals and slabs. A crystal comes from a file (CIF, POSCAR, extended XYZ or a
// structure record) or from the 3D editor. The service reads the job input as a submission would
// (POST /periodic/check), so the form shows the cell, the k-mesh and every refusal before the
// researcher submits.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Box, Upload } from "lucide-react";
import { useRef, useState, type FormEvent, type ReactNode } from "react";
import type { EditorSessionIn, StructureIn } from "@qcw/editor";
import { Field, Fieldset, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { OptionCard } from "@/components/ui/option-card";
import { SelectBox, SelectBoxItem } from "@/components/ui/select";
import { ApiError } from "../api/port";
import type { PeriodicSummaryOut } from "../api/types";
import { useApi } from "../app/api-context";
import { EditorDialog } from "../editor/EditorDialog";
import { PERIODIC_TASK_LABEL } from "../format/labels";
import { meshText, momentsText } from "../results/periodic";
import { ErrorNote, Marking } from "../ui/Badges";
import { adsorbateShown, crystalFromFile, crystalFromRecord, EMPTY_PERIODIC, isCrystalFile, isMagnetic, isSeries, OPTIONS, ordersOffered, periodicProblems, periodicSubmission,
  type BandGapMethod, type DraftCrystal, type DraftTask, type EosAtoms, type PeriodicDraft } from "./periodicInput";
import { ElasticSummary } from "./ElasticSummary";
import { EosSummary } from "./EosSummary";
import { defaultRealTarget, realTargets, targetLabel } from "./summary";

export const PERIODIC_NOTE = "Periodic DFT is unvalidated. Please check your work.";
export const MAGNETIC_NOTE = "Magnetic crystals are unvalidated. Please check your work.";
const METALS_NOTE = "Metals are unvalidated. Please check your work.";
const PROVISIONAL = "provisional default";
const MAX_CRYSTAL_BYTES = 5 * 1024 * 1024;

const TASK_HELP: Record<DraftTask, string> = {
  "single-point": "The energy, band gap and density of states at the given structure.",
  "relax-atoms": "Move the atoms to their nearest minimum in a fixed cell. Fixed atoms stay where they are.",
  "relax-cell": "Relax the atoms and the cell together at zero pressure.",
  "equation-of-state": "The equilibrium volume and bulk modulus, from one job at each of several volumes. Start from a relaxed crystal.",
  "elastic-constants": "The elastic constants, moduli and mechanical stability, from 8 to 24 jobs with the cell strained. Start from a relaxed crystal.",
};

const TASK_TITLE: Record<DraftTask, string> = { ...PERIODIC_TASK_LABEL, "equation-of-state": "Equation of state", "elastic-constants": "Elastic constants" };

function startText(m: NonNullable<PeriodicSummaryOut["magnetism"]>): string {
  return `Starting moments: ${momentsText(m.elements, m.atom_moments)}. ${m.total_moment_rule === "fixed"
    ? `The total moment stays at ${m.total_moment} Bohr magnetons, because the job has no smearing.` : "The total moment is free."}`;
}

function MagnetismFields({ d, change }: { d: PeriodicDraft; change: (part: Partial<PeriodicDraft>) => void }) {
  const setPattern = (i: number, part: Partial<PeriodicDraft["patterns"][number]>) => change({ patterns: d.patterns.map((p, j) => (j === i ? { ...p, ...part } : p)) });
  return (
    <Fieldset legend="Starting moments" className="bg-background/40">
      <Field label="Moments (Bohr magnetons)" hint="By element, such as Ni 2, or one number for each atom in the order of the file, such as 2, -2, 0, 0. Without smearing the total moment stays at their sum.">
        <Input value={d.moments} onChange={(e) => change({ moments: e.target.value })} placeholder="Ni 2" className="max-w-md" /></Field>
      {ordersOffered(d) && <label className="my-2 flex items-center gap-2"><input type="checkbox" checked={d.compareOrders} onChange={(e) => change({ compareOrders: e.target.checked })} />
        Compare magnetic orders by energy, with one job for each</label>}
      {ordersOffered(d) && d.compareOrders && <>
        <Hint>The workbench runs the non-magnetic order, the ferromagnetic order and each pattern you add. An antiferromagnetic pattern needs a cell that holds atoms of both directions.</Hint>
        {d.patterns.map((p, i) => (
          <div key={i} className="grid items-end gap-x-4 @min-[640px]:grid-cols-[1fr_2fr_auto]">
            <Field label={`Pattern ${i + 1}: name`}><Input value={p.name} maxLength={100} onChange={(e) => setPattern(i, { name: e.target.value })} placeholder="antiferromagnetic" /></Field>
            <Field label={`Pattern ${i + 1}: moment of each atom`}><Input value={p.moments} onChange={(e) => setPattern(i, { moments: e.target.value })} placeholder="2, -2, 0, 0" /></Field>
            <Button type="button" variant="outline" className="mb-3" onClick={() => change({ patterns: d.patterns.filter((_, j) => j !== i) })}>Remove pattern {i + 1}</Button>
          </div>))}
        <Button type="button" variant="outline" onClick={() => change({ patterns: [...d.patterns, { name: "", moments: "" }] })}>Add a pattern</Button>
      </>}
    </Fieldset>
  );
}

export function CrystalJobForm({ project, projectField, handed }: { project: string; projectField?: ReactNode; handed?: DraftCrystal | null }) {
  const api = useApi();
  const navigate = useNavigate();
  const targets = useQuery({ queryKey: ["targets"], queryFn: () => api.targets() });
  const [d, setD] = useState<PeriodicDraft>({ ...EMPTY_PERIODIC, crystals: handed ? [handed] : [] });
  const [target, setTarget] = useState("");
  const [setName, setSetName] = useState("");
  const [fileProblem, setFileProblem] = useState<string | null>(null);
  const [tried, setTried] = useState(false);
  // The crystal open in the 3D editor: its index, or the number of crystals for a new one.
  const [editing, setEditing] = useState<{ index: number; open: EditorSessionIn } | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const change = (part: Partial<PeriodicDraft>) => { submit.reset(); setD((cur) => ({ ...cur, ...part })); };
  const setCrystal = (i: number, part: Partial<DraftCrystal>) => change({ crystals: d.crystals.map((c, j) => (j === i ? { ...c, ...part } : c)) });

  // The stub engine writes no periodic results, so its targets are not offered.
  const usable = realTargets(targets.data);
  const chosenTarget = target || defaultRealTarget(targets.data);
  const own = periodicProblems(d);
  const body = own.length === 0 ? periodicSubmission(d) : null;
  const check = useQuery({ queryKey: ["periodic-check", body, chosenTarget], queryFn: () => api.checkPeriodic({ ...body!, target: chosenTarget }), enabled: body !== null, retry: false,
    placeholderData: (previous) => previous });
  const jobs = body && check.data ? check.data.jobs : [];
  const refusal = body && !check.isPlaceholderData ? check.data?.problem ?? null : null;
  const problems = [...own, ...(refusal ? [refusal] : [])];
  const submit = useMutation({
    mutationFn: () => api.submit({ project, ...body!, target: chosenTarget, priority: 0, ...(setName.trim() ? { set_name: setName.trim() } : {}) }),
    onSuccess: (out) => void navigate(out.set_id ? { to: "/sets/$setId", params: { setId: out.set_id } }
      : { to: "/jobs/$jobId", params: { jobId: out.jobs[0]!.job_id } }),
  });
  const send = (e: FormEvent) => {
    e.preventDefault();
    setTried(true);
    if (body && !refusal && !check.isPlaceholderData && check.data) submit.mutate();
  };
  const addFiles = async (list: FileList | null) => {
    setFileProblem(null);
    const added: DraftCrystal[] = [];
    for (const f of [...(list ?? [])]) {
      if (!isCrystalFile(f.name)) { setFileProblem(`${f.name}: choose a CIF, POSCAR, extended XYZ or structure record (.json) file.`); continue; }
      if (f.size > MAX_CRYSTAL_BYTES) { setFileProblem(`${f.name} is larger than 5 MB, more than a crystal file needs.`); continue; }
      added.push(crystalFromFile(f.name, await f.text()));
    }
    if (added.length > 0) change({ crystals: [...d.crystals, ...added] });
    if (picker.current) picker.current.value = "";
  };
  const edit = (i: number) => {
    const c = d.crystals[i];
    setEditing({ index: i, open: !c ? { structures: [] } : c.record ? { structures: [{ ...c.record, name: c.name, name_chosen: true } as StructureIn] }
      : { file: { name: c.file!.name, text: c.file!.text } } });
  };
  const several = jobs.length > 1;
  const eos = d.task === "equation-of-state";
  const elastic = d.task === "elastic-constants";
  const compares = ordersOffered(d) && d.compareOrders;
  return (
    <form onSubmit={send} aria-labelledby="crystal-title" noValidate className="@container">
      <div className="grid items-start gap-4 @min-[1100px]:grid-cols-[minmax(0,1fr)_300px]">
        <div className="flex min-w-0 flex-col gap-4">
          <Panel aria-labelledby="crystal-title" className="mb-0">
            <h2 id="crystal-title" className="mb-3">Crystals and slabs</h2>
            {projectField}
            {d.crystals.map((c, i) => (
              <Fieldset key={i} legend={`Crystal ${i + 1}`} className="bg-background/40">
                <Hint className="mt-0">From {c.source}</Hint>
                <Field label="Name"><Input value={c.name} maxLength={200} onChange={(e) => setCrystal(i, { name: e.target.value })} /></Field>
                <label className="my-2 flex items-center gap-2"><input type="checkbox" checked={c.slab} onChange={(e) => setCrystal(i, { slab: e.target.checked })} />
                  A slab, with its vacuum along c</label>
                {d.task === "relax-atoms" && <Field label="Fixed atoms" hint={c.file ? "Numbers or ranges, such as 1-4, 9. Left empty, the atoms a POSCAR file fixes stay fixed."
                  : "Numbers or ranges, such as 1-4, 9. A group named fixed in the 3D editor fills this in."}>
                  <Input value={c.fixed} onChange={(e) => setCrystal(i, { fixed: e.target.value })} placeholder="none" className="max-w-xs" /></Field>}
                {adsorbateShown(d, c) && <Field label="Adsorbate atoms (for an adsorption energy)" hint="With atoms here, the workbench runs three jobs with the same settings: the slab with its adsorbate, the slab alone and the adsorbate alone in the same cell. A group named adsorbate in the 3D editor fills this in.">
                  <Input value={c.adsorbate} onChange={(e) => setCrystal(i, { adsorbate: e.target.value })} placeholder="none" className="max-w-xs" /></Field>}
                <div className="mt-2 flex flex-wrap gap-2">
                  <Button type="button" variant="outline" onClick={() => edit(i)}>Open in the 3D editor</Button>
                  <Button type="button" variant="outline" onClick={() => change({ crystals: d.crystals.filter((_, j) => j !== i) })}>Remove crystal {i + 1}</Button>
                </div>
              </Fieldset>))}
            <input ref={picker} type="file" multiple accept=".cif,.vasp,.poscar,.extxyz,.json,POSCAR,CONTCAR" className="hidden" tabIndex={-1}
              aria-label="Read crystal files" onChange={(e) => void addFiles(e.target.files)} />
            <div className="my-2 flex flex-wrap gap-2">
              <Button type="button" variant="source" onClick={() => picker.current?.click()}><Upload aria-hidden="true" /> Choose crystal files</Button>
              <Button type="button" variant="source" onClick={() => edit(d.crystals.length)}><Box aria-hidden="true" /> Build in the 3D editor</Button>
            </div>
            <Hint>CIF, POSCAR and extended XYZ files, with every site fully occupied. Several crystals make a job set, which compares crystals of one compound.</Hint>
            {fileProblem && <Marking as="p" tone="error" role="alert">{fileProblem}</Marking>}
          </Panel>

          <Panel aria-labelledby="crystal-calculation" className="mb-0">
            <h2 id="crystal-calculation" className="mb-3">Calculation</h2>
            <fieldset className="m-0 min-w-0 border-0 p-0"><legend className="mb-1.5 font-medium">Task</legend>
              <div className="grid gap-2 @min-[640px]:grid-cols-2">{(Object.keys(TASK_HELP) as DraftTask[]).map((t) => (
                <OptionCard key={t} name="periodic-task" title={TASK_TITLE[t]} description={TASK_HELP[t]} checked={d.task === t} onChange={() => change({ task: t })} />))}</div>
            </fieldset>
            {eos && <div className="mt-3 grid gap-x-6 @min-[640px]:grid-cols-3">
              <Field label="Volume range (± %)" hint={`6% is the ${PROVISIONAL}: from 94% to 106% of the crystal's own volume.`}>
                <Input value={d.eosRange} onChange={(e) => change({ eosRange: e.target.value })} inputMode="decimal" className="w-24" /></Field>
              <Field label="Number of volumes" hint={`7 is the ${PROVISIONAL}. Each volume is one job.`}>
                <Input value={d.eosPoints} onChange={(e) => change({ eosPoints: e.target.value })} inputMode="numeric" className="w-24" /></Field>
              <Field label="Atoms at each volume" hint="Automatic relaxes the atoms when the crystal's symmetry leaves them free to move.">
                <SelectBox value={d.eosAtoms} onValueChange={(v) => change({ eosAtoms: v as EosAtoms })}>
                  <SelectBoxItem value="auto">Automatic</SelectBoxItem><SelectBoxItem value="relax">Relax in the fixed cell</SelectBoxItem>
                  <SelectBoxItem value="hold">Keep in place</SelectBoxItem></SelectBox></Field>
            </div>}
            {elastic && <div className="mt-3">
              <Field label="Largest strain (± %)" hint={`1% is the ${PROVISIONAL}: each direction gets strains of −1%, −0.5%, 0.5% and 1%, and the atoms relax in every strained cell.`}>
                <Input value={d.elasticStrain} onChange={(e) => change({ elasticStrain: e.target.value })} inputMode="decimal" className="w-24" /></Field>
            </div>}
            <div className="mt-3 grid gap-x-6 @min-[640px]:grid-cols-2">
              <Field label="Method" hint={`PBE-D3(BJ) is the ${PROVISIONAL}.`}>
                <SelectBox value={d.method} onValueChange={(method) => change({ method })}>
                  {OPTIONS.methods.filter((m) => !m.hybrid).map((m) => <SelectBoxItem key={m.name} value={m.name}>{m.display}</SelectBoxItem>)}</SelectBox></Field>
              <Field label="Basis set" hint={`DZVP-MOLOPT-SR-GTH is the ${PROVISIONAL}, with GTH pseudopotentials.`}>
                <SelectBox value={d.basis} onValueChange={(basis) => change({ basis })}>
                  {OPTIONS.basisSets.map((b) => <SelectBoxItem key={b.name} value={b.name}>{b.display}</SelectBoxItem>)}</SelectBox></Field>
              <Field label="k-point density (Å)" hint={`25 Å is the ${PROVISIONAL}. A higher value gives a denser k-mesh.`}>
                <Input value={d.density} onChange={(e) => change({ density: e.target.value })} inputMode="decimal" className="w-24" /></Field>
            </div>
            <label className="my-2 flex items-center gap-2"><input type="checkbox" checked={d.smearing} onChange={(e) => change({ smearing: e.target.checked })} />
              Smear the occupations, which a metal needs (Fermi-Dirac, 0.27 eV, a {PROVISIONAL})</label>
            {!elastic && <label className="my-2 flex items-center gap-2"><input type="checkbox" checked={d.magnetic} onChange={(e) => change({ magnetic: e.target.checked })} />
              Give the atoms starting moments, for a magnetic crystal</label>}
            {isMagnetic(d) && <MagnetismFields d={d} change={change} />}
            {!isSeries(d.task) && <><label className="my-2 flex items-center gap-2"><input type="checkbox" checked={d.bands} onChange={(e) => change({ bands: e.target.checked })} />
              Compute the band structure along the standard path</label>
            <div className="grid gap-x-6 @min-[640px]:grid-cols-2">
              <Field label="Band gap with a hybrid functional" hint="A second calculation at the final structure. PBE gaps underestimate measured gaps.">
                <SelectBox value={d.bandGap} onValueChange={(v) => change({ bandGap: v as BandGapMethod })}>
                  <SelectBoxItem value="none">None</SelectBoxItem>
                  {OPTIONS.methods.filter((m) => m.hybrid).map((m) => <SelectBoxItem key={m.name} value={m.name}>{m.display}</SelectBoxItem>)}</SelectBox></Field>
              {d.bandGap !== "none" && <Field label="k-point density of the hybrid (Å)" hint={`12.5 Å is the ${PROVISIONAL}. The cost grows with the square of the number of k-points.`}>
                <Input value={d.bandGapDensity} onChange={(e) => change({ bandGapDensity: e.target.value })} inputMode="decimal" className="w-24" /></Field>}
            </div></>}
          </Panel>

          <Panel aria-labelledby="crystal-where" className="mb-0">
            <h2 id="crystal-where" className="mb-3">Where</h2>
            <div className="grid gap-x-6 @min-[640px]:grid-cols-2">
              <Field label="Target" hint="The target needs the full engine image (cpu-full or gpu-full).">
                <SelectBox value={chosenTarget} onValueChange={setTarget}>
                  {usable.map((t) => <SelectBoxItem key={t.name} value={t.name}>{targetLabel(t)}</SelectBoxItem>)}</SelectBox></Field>
              <Field label="Device" hint="Automatic uses the GPU when the target has one and the crystal is enabled on it, otherwise the CPU.">
                <SelectBox value={d.device} onValueChange={(v) => change({ device: v as PeriodicDraft["device"] })}>
                  <SelectBoxItem value="auto">Automatic</SelectBoxItem><SelectBoxItem value="cpu">CPU</SelectBoxItem><SelectBoxItem value="gpu">GPU</SelectBoxItem></SelectBox></Field>
              {several && <Field label="Job set name"><Input value={setName} onChange={(e) => setSetName(e.target.value)} maxLength={200} placeholder={eos ? "for example, silicon equation of state" : elastic ? "for example, silicon elastic constants" : compares ? "for example, NiO magnetic orders" : "for example, SiO2 polymorphs"} /></Field>}
            </div>
          </Panel>
        </div>

        <Panel aria-labelledby="crystal-summary" className="mb-0 @min-[1100px]:sticky @min-[1100px]:top-0">
          <h2 id="crystal-summary">{several ? `${jobs.length} jobs` : "This job"}</h2>
          {jobs.length === 0 && own.length > 0 && <Hint>Add a crystal to see its cell and k-mesh.</Hint>}
          {check.isLoading && <Hint role="status">Reading the crystal...</Hint>}
          {check.data?.equation_of_state && jobs.length > 0 && <EosSummary plan={check.data.equation_of_state} jobs={jobs} />}
          {check.data?.elastic_constants && jobs.length > 0 && <ElasticSummary plan={check.data.elastic_constants} jobs={jobs} />}
          {check.data?.equation_of_state && jobs[0]?.magnetism && <Hint>{startText(jobs[0].magnetism)}</Hint>}
          {!check.data?.equation_of_state && !check.data?.elastic_constants && jobs.map((j, i) => (
            <ul key={i} data-testid="periodic-job" className="my-2 flex list-none flex-col divide-y divide-dashed divide-border border-b border-border p-0 pb-1 [&>li]:py-1">
              <li className="font-medium">{j.name ?? j.reduced_formula}</li>
              <li>{j.slab ? "Slab" : "Crystal"} of {j.atoms} atom{j.atoms === 1 ? "" : "s"} ({j.formula}){j.fixed_atoms > 0 ? `, ${j.fixed_atoms} fixed` : ""}</li>
              <li>a, b, c: {[j.lattice.a_angstrom, j.lattice.b_angstrom, j.lattice.c_angstrom].map((x) => x.toFixed(3)).join(", ")} Å</li>
              <li>{PERIODIC_TASK_LABEL[j.task]}, {j.method_display}</li>
              <li data-testid="kmesh">k-mesh: {meshText(j.kmesh)}{j.kmesh_capped ? ", limited to 12 along a direction" : ""}</li>
              {j.magnetism && <li data-testid="starting-moments">{startText(j.magnetism)}</li>}
              {j.bands && <li>Band structure</li>}
              {j.band_gap_display && <li>Band gap: {j.band_gap_display}</li>}
              <li data-testid="pw-mesh">Plane-wave mesh: {meshText(j.size.pw_mesh)}, set by {j.size.set_by}{j.size.gpu_pw_mesh ? `, or ${meshText(j.size.gpu_pw_mesh)} on a GPU` : ""}</li>
              {j.size.warning && <li><Marking as="p" tone="warning" role="note" className="my-1">{j.size.warning}</Marking></li>}
            </ul>))}
          <Marking as="p" tone="warning" role="note">{PERIODIC_NOTE}</Marking>
          {isMagnetic(d) && <Marking as="p" tone="warning" role="note">{MAGNETIC_NOTE}</Marking>}
          {d.smearing && <Marking as="p" tone="warning" role="note">{METALS_NOTE}</Marking>}
          {(tried || d.crystals.length > 0) && problems.length > 0 && (
            <Marking as="ul" tone="error" role="alert" className="list-disc pl-8">{problems.map((p) => <li key={p}>{p}</li>)}</Marking>)}
          <ErrorNote error={check.error instanceof ApiError || check.error ? check.error : submit.error} />
          <div className="mt-3 border-t border-border pt-3"><Button className="w-full" disabled={submit.isPending || (tried && problems.length > 0)}>Submit</Button></div>
        </Panel>
      </div>
      {editing && <EditorDialog open={editing.open} onClose={() => setEditing(null)}
        onUse={() => undefined}
        onUseCrystal={(record, name) => {
          const at = editing.index;
          const edited = crystalFromRecord(record, name);
          setEditing(null);
          change({ crystals: at < d.crystals.length ? d.crystals.map((c, j) => (j === at ? edited : c)) : [...d.crystals, edited] });
        }} />}
    </form>
  );
}

