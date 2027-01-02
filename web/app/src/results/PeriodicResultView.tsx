// The job page of a periodic job, below the job's facts: the labels, the energy, the lattice and
// the band gap; the structure with its cell; the bands; the density of states; the relaxation;
// the files; and the provenance.
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { useState } from "react";
import type { StructureIn } from "@qcw/editor";
import { Facts, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { JobOut, Molecule, PeriodicResultOut, PeriodicStructure, ResolvedSetting, StructureRecord } from "../api/types";
import { useApi } from "../app/api-context";
import { STUB_ENGINE_KEY } from "../chem/stub";
import { EditorDialog } from "../editor/EditorDialog";
import { formatDuration, formatLocal } from "../format/time";
import { StructureSlot } from "../structure/StructureSlot";
import { handCrystalToNewJob } from "../submit/crystalHandoff";
import { crystalFromRecord, OPTIONS } from "../submit/periodicInput";
import { ErrorNote, Marking, StubNotice } from "../ui/Badges";
import { CopyBlock } from "../ui/CopyBlock";
import { downloadText } from "../ui/download";
import { PaperDownload } from "../ui/PaperDownload";
import { TableScroll } from "../ui/TableScroll";
import { Tabs } from "../ui/Tabs";
import { plainSetting, type SettingLabels } from "../format/labels";
import { gapText, largestStress, meshText, momentText } from "./periodic";
import { BandsChart, DosChart } from "./PeriodicCharts";

type Tab = "summary" | "structure" | "bands" | "dos" | "relaxation" | "export" | "provenance";
const display = (method: string) => OPTIONS.methods.find((m) => m.name === method)?.display ?? method;
/** The functional of a method without its dispersion correction, which moves no band. */
const functional = (method: string) => display(method).split("-D3")[0]!;

/** The structure as the record the 3D editor opens, with its fixed atoms as the group fixed. */
export function recordOf(s: PeriodicStructure): StructureRecord {
  return { schema_version: 2, name: s.name ?? null, elements: s.elements, coordinates_angstrom: s.coordinates_angstrom, charge: s.charge ?? 0,
    multiplicity: s.multiplicity ?? 1, bonds: null, parent_hash: s.parent_hash ?? null, lattice: s.lattice_vectors_angstrom, pbc: s.periodic,
    ...(s.fixed_atoms?.length ? { groups: { fixed: s.fixed_atoms } } : {}) } as StructureRecord;
}

function FileButton({ children, name, get }: { children: string; name: string; get: () => Promise<string> }) {
  const read = useMutation({ mutationFn: get, onSuccess: (text) => downloadText(name, text) });
  return (<>
    <Button type="button" variant="outline" disabled={read.isPending} onClick={() => read.mutate()}><Download aria-hidden="true" />{children}</Button>
    <ErrorNote error={read.error} /></>);
}

function Lattice({ out }: { out: PeriodicResultOut }) {
  const r = out.result;
  const first = r.relaxation_trajectory?.[0]?.lattice;
  const last = r.lattice;
  if (!last) return null;
  const relaxed = r.provenance.task === "relax-cell" && first;
  const rows: [string, keyof typeof last, number][] = [["a (Å)", "a_angstrom", 4], ["b (Å)", "b_angstrom", 4], ["c (Å)", "c_angstrom", 4],
    ["α (°)", "alpha_degrees", 2], ["β (°)", "beta_degrees", 2], ["γ (°)", "gamma_degrees", 2], ["Volume (Å³)", "volume_angstrom3", 3]];
  return (
    <TableScroll className="max-w-xl"><table className="rows mb-3" aria-label="Lattice">
      <thead><tr><th scope="col">Lattice</th>{relaxed && <th scope="col" className="num">At the start</th>}<th scope="col" className="num">{relaxed ? "Relaxed" : "Value"}</th></tr></thead>
      <tbody>{rows.map(([label, key, digits]) => (
        <tr key={key}><td>{label}</td>{relaxed && <td className="num mono">{first[key].toFixed(digits)}</td>}
          <td className="num mono">{last[key].toFixed(digits)}</td></tr>))}</tbody>
    </table></TableScroll>
  );
}

function Summary({ out }: { out: PeriodicResultOut }) {
  const r = out.result;
  const p = r.provenance;
  const stress = largestStress(r);
  const group = r.space_group_final ?? r.space_group_initial;
  const method = p.settings.method!.value as string;
  const steps = r.relaxation_trajectory?.length ?? 0;
  const m = r.magnetism;
  return (<>
    <Facts>
      {r.energy_hartree != null && <><dt>{p.smearing ? "Free energy" : "Energy"}</dt><dd><span className="mono">{r.energy_hartree.toFixed(8)}</span> hartree per cell
        {r.energy_per_atom_ev != null && <> ({r.energy_per_atom_ev.toFixed(4)} eV per atom)</>}</dd></>}
      {r.band_edges && <><dt>{functional(method)} band gap</dt><dd data-testid="gap">{gapText(r.band_edges)}, on the k-mesh</dd></>}
      {m?.spin_up_edges && <><dt>Gap of the spin-up bands</dt><dd data-testid="gap-up">{gapText(m.spin_up_edges)}</dd></>}
      {m?.spin_down_edges && <><dt>Gap of the spin-down bands</dt><dd data-testid="gap-down">{gapText(m.spin_down_edges)}</dd></>}
      {m?.order && <><dt>Started as</dt><dd>{m.order}</dd></>}
      {m && <><dt>Total moment</dt><dd data-testid="total-moment">{momentText(m.total_moment, 3)} Bohr magnetons per cell, {m.total_moment_rule === "fixed" ? "fixed by the starting moments" : "free"}</dd></>}
      {r.band_gap_step && <><dt>{display(r.band_gap_step.method)} band gap</dt><dd data-testid="hybrid-gap">{gapText(r.band_gap_step.band_edges)}, on
        a {meshText(r.band_gap_step.settings.kmesh!.value as number[])} k-mesh</dd></>}
      {r.fermi_level_ev != null && <><dt>Fermi level</dt><dd>{r.fermi_level_ev.toFixed(3)} eV</dd></>}
      {group && <><dt>Space group</dt><dd>{group.symbol} ({group.number}){r.space_group_initial && r.space_group_final && r.space_group_initial.number !== r.space_group_final.number
        ? `; ${r.space_group_initial.symbol} at the start` : ""}</dd></>}
      {r.density_g_per_cm3 != null && r.phase === "periodic-solid" && <><dt>Density</dt><dd>{r.density_g_per_cm3.toFixed(3)} g/cm³</dd></>}
      {stress !== null && <><dt>Largest stress component</dt><dd>{stress.toFixed(2)} GPa</dd></>}
      {steps > 0 && <><dt>Relaxation</dt><dd>{r.relaxation_converged ? "converged" : "did not converge"} after {steps} step{steps === 1 ? "" : "s"}</dd></>}
      <dt>k-mesh</dt><dd>{meshText(p.kmesh)}</dd>
    </Facts>
    <Lattice out={out} />
    {m && r.final_structure && (
      <TableScroll className="max-w-xl"><table className="rows mb-3" data-testid="atom-moments">
        <caption className="text-left">Atom moments (Bohr magnetons)</caption>
        <thead><tr><th className="num">Atom</th><th>Element</th><th className="num">At the start</th><th className="num">Final</th>
          {r.band_gap_step?.magnetism && <th className="num">{display(r.band_gap_step.method)}</th>}</tr></thead>
        <tbody>{m.atom_moments.map((x, i) => <tr key={i}><td className="num">{i + 1}</td><td>{r.final_structure!.elements[i]}</td>
          <td className="num mono">{momentText(m.starting_moments[i]!)}</td><td className="num mono">{momentText(x, 3)}</td>
          {r.band_gap_step?.magnetism && <td className="num mono">{momentText(r.band_gap_step.magnetism.atom_moments[i]!, 3)}</td>}</tr>)}</tbody></table></TableScroll>)}
    {r.mulliken_charges && r.final_structure && (
      <details className="mb-2"><summary className="w-fit font-medium">Mulliken charges</summary>
        <TableScroll><table className="rows mt-1"><thead><tr><th className="num">Atom</th><th>Element</th><th className="num">Charge (e)</th></tr></thead>
          <tbody>{r.mulliken_charges.map((q, i) => <tr key={i}><td className="num">{i + 1}</td><td>{r.final_structure!.elements[i]}</td>
            <td className="num mono">{q.toFixed(3).replace(/^-0\.000$/, "0.000")}</td></tr>)}</tbody></table></TableScroll></details>)}
  </>);
}

function Structure({ job, structure }: { job: JobOut; structure: PeriodicStructure }) {
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(min(340px,100%),1fr))] gap-4">
      <div>
        <StructureSlot molecule={{ elements: structure.elements, coordinates_angstrom: structure.coordinates_angstrom } as Molecule}
          lattice={structure.lattice_vectors_angstrom} label={`Unit cell of ${job.name}`} />
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" onClick={() => setEditing(true)}>Edit as a new crystal</Button>
          <Hint>The workbench opens New job with the edited crystal and leaves this result unchanged.</Hint>
        </div>
        {editing && <EditorDialog open={{ structures: [{ ...recordOf(structure), name: structure.name ?? job.name, name_chosen: true } as StructureIn] }}
          onClose={() => setEditing(false)} onUse={() => undefined}
          onUseCrystal={(record, name) => { setEditing(false); handCrystalToNewJob(crystalFromRecord(record, name ?? job.name));
            void navigate({ to: "/submit", search: { project: job.project_id } }); }} />}
      </div>
      <TableScroll className="self-start"><table className="rows" aria-label="Coordinates in ångström">
        <thead><tr><th className="num">Atom</th><th>Element</th><th className="num">x (Å)</th><th className="num">y (Å)</th><th className="num">z (Å)</th></tr></thead>
        <tbody>{structure.elements.map((e, i) => (
          <tr key={i}><td className="num">{i + 1}</td><td>{e}{structure.fixed_atoms?.includes(i) ? " (fixed)" : ""}</td>
            {structure.coordinates_angstrom[i]!.map((c, k) => <td key={k} className="num mono">{c.toFixed(5)}</td>)}</tr>))}</tbody>
      </table></TableScroll>
    </div>
  );
}

function Relaxation({ out }: { out: PeriodicResultOut }) {
  const steps = out.result.relaxation_trajectory ?? [];
  const cell = out.result.provenance.task === "relax-cell";
  return (
    <TableScroll><table className="rows">
      <thead><tr><th className="num">Step</th><th className="num">Energy (hartree)</th><th className="num">Largest force (eV/Å)</th>
        {cell && <><th className="num">Largest stress (GPa)</th><th className="num">Volume (Å³)</th></>}</tr></thead>
      <tbody>{steps.map((s) => (
        <tr key={s.step}><td className="num">{s.step}</td><td className="num mono">{s.energy_hartree.toFixed(8)}</td>
          <td className="num mono">{s.max_force_ev_per_angstrom.toFixed(4)}</td>
          {cell && <><td className="num mono">{s.max_stress_gpa?.toFixed(3) ?? ""}</td><td className="num mono">{s.lattice.volume_angstrom3.toFixed(3)}</td></>}</tr>))}</tbody>
    </table></TableScroll>
  );
}

function Export({ job, out }: { job: JobOut; out: PeriodicResultOut }) {
  const api = useApi();
  const r = out.result;
  return (<>
    {r.status === "completed" && <div className="my-2 flex flex-wrap items-center gap-2">
      <PaperDownload fetchLink={() => api.jobPaper(job.job_id)}>Download for a paper (ZIP)</PaperDownload>
      <Hint>The structure (CIF and POSCAR), the summary, the curves (CSV), the full result (JSON) and the methods paragraph with its references.</Hint></div>}
    <div className="my-2 flex flex-wrap gap-2">
      {r.final_structure && <>
        <FileButton name={`${job.name}.cif`} get={() => api.jobCrystal(job.job_id, "cif")}>CIF</FileButton>
        <FileButton name={`${job.name}.vasp`} get={() => api.jobCrystal(job.job_id, "poscar")}>POSCAR</FileButton>
        <FileButton name={`${job.name}.extxyz`} get={() => api.jobCrystal(job.job_id, "extxyz")}>Extended XYZ</FileButton></>}
      {r.dos && <FileButton name={`${job.name}-dos.csv`} get={() => api.jobCurve(job.job_id, "dos")}>Density of states (CSV)</FileButton>}
      {r.bands && <FileButton name={`${job.name}-bands.csv`} get={() => api.jobCurve(job.job_id, "bands")}>Bands (CSV)</FileButton>}
    </div>
    {out.methods_paragraph && <>
      <h3 className="mt-5 mb-2">Methods paragraph</h3>
      <CopyBlock label="methods paragraph" text={out.methods_paragraph} className="methods rounded-md bg-head px-3 py-2 leading-relaxed">{out.methods_paragraph}</CopyBlock>
    </>}
    {out.citations.length > 0 && <>
      <h3 className="mt-5 mb-2">References</h3>
      <CopyBlock as="ol" label="references" text={out.citations.map((c, i) => `${i + 1}. ${c.full}`).join("\n")} className="list-decimal pl-5">
        {out.citations.map((c) => <li key={c.key}>{c.full}</li>)}</CopyBlock></>}
  </>);
}

const ORIGIN = { user: "set in the input", default: "the workbench's default", method: "set by the method" } as const;

function Settings({ title, settings, labels }: { title: string; settings: Record<string, ResolvedSetting>; labels: SettingLabels }) {
  return (<><h2 className="mt-4">{title}</h2>
    <TableScroll><table className="rows"><thead><tr><th>Setting</th><th>Value</th><th>Origin</th><th>Source</th></tr></thead>
      <tbody>{Object.entries(settings).sort(([a], [b]) => a.localeCompare(b)).map(([key, s]) => (
        <tr key={key}><td>{plainSetting(key, labels)}</td><td className="mono break-words">{JSON.stringify(s.value)}</td>
          <td>{ORIGIN[s.origin]}{s.provisional ? ", provisional" : ""}</td><td>{s.source}</td></tr>))}</tbody></table></TableScroll></>);
}

function Provenance({ out, labels }: { out: PeriodicResultOut; labels: SettingLabels }) {
  const p = out.result.provenance;
  return (<>
    <Facts>
      <dt>Workbench</dt><dd>{p.workbench_version}</dd>
      <dt>Engine</dt><dd>{Object.entries(p.engine_versions).map(([k, v]) => `${k} ${v}`).join(", ")}</dd>
      <dt>{p.image ? "Engine image" : "Environment"}</dt><dd className="break-all">{p.image ? `${p.image.reference} (${p.image.digest})` : p.environment?.path}</dd>
      <dt>Device</dt><dd>{p.device ?? "none"}{p.device_reason ? ` (${p.device_reason})` : ""}</dd>
      <dt>Pseudopotential and basis</dt><dd>{p.pseudopotential}, {p.basis}</dd>
      <dt>Density fitting</dt><dd>{p.density_fitting ?? "none"}{p.pw_mesh ? ` on a ${meshText(p.pw_mesh)} plane-wave mesh` : ""}</dd>
      {p.density_fitting_correction && <><dt>Density fitting correction</dt><dd>{p.density_fitting_correction}</dd></>}
      {p.dropped_basis_functions != null && <><dt>Dropped basis functions</dt><dd>{p.dropped_basis_functions}</dd></>}
      <dt>Input structure</dt><dd className="mono break-all">{p.structure_hash}</dd>
      <dt>Ran</dt><dd>{formatLocal(p.started_at)} to {formatLocal(p.finished_at)} ({formatDuration(p.started_at, p.finished_at)})</dd>
    </Facts>
    <Settings title="Resolved settings" settings={p.settings} labels={labels} />
    {p.settings_band_gap && <Settings title="Band-gap step" settings={p.settings_band_gap} labels={labels} />}
  </>);
}

export function PeriodicResultView({ job, out, labels }: { job: JobOut; out: PeriodicResultOut | undefined; labels: SettingLabels }) {
  const [tab, setTab] = useState<Tab>("summary");
  if (!out) return null;
  const r = out.result;
  const tabs: { id: Tab; label: string }[] = [{ id: "summary", label: "Summary" }];
  if (r.final_structure) tabs.push({ id: "structure", label: "Structure" });
  if (r.bands) tabs.push({ id: "bands", label: "Bands" });
  if (r.dos) tabs.push({ id: "dos", label: "Density of states" });
  if (r.relaxation_trajectory?.length) tabs.push({ id: "relaxation", label: "Relaxation" });
  if (r.final_structure) tabs.push({ id: "export", label: "Export" });
  tabs.push({ id: "provenance", label: "Provenance" });
  const shown = tabs.some((t) => t.id === tab) ? tab : "summary";
  const method = functional(r.provenance.settings.method!.value as string);
  const vbm = r.band_edges?.vbm_ev ?? 0;
  const [phase, ...notes] = out.labels;
  // The job's own notes are above this panel, so a sentence that is there is not said twice.
  const said = new Set([...job.unvalidated.map((u) => u.note)]);
  // The sentence about the functional's band gaps goes with the views that show a gap.
  const showsGap = shown === "summary" || shown === "bands" || shown === "dos";
  return (
    <div>
      <Tabs tabs={tabs} current={shown} onChange={setTab} />
      <Panel aria-label="Result" className="rounded-t-none border-t-0">
        {STUB_ENGINE_KEY in r.provenance.engine_versions && <StubNotice />}
        <p className="mb-2 font-medium" data-testid="phase">{phase}</p>
        {r.failure && <Marking as="p" tone="error" role="alert">{r.failure.message} {r.failure.suggestions?.join(" ")}</Marking>}
        {[...notes, ...(r.warnings ?? []), ...(r.provenance.device_warning ? [r.provenance.device_warning] : [])].filter((n) => !said.has(n) && (showsGap || !n.includes(" band gaps ")))
          .map((n) => <Marking key={n} as="p" tone="warning" role="note">{n}</Marking>)}
        <div role="tabpanel" id={`panel-${shown}`} aria-labelledby={`tab-${shown}`}>
          {shown === "summary" && <Summary out={out} />}
          {shown === "structure" && <Structure job={job} structure={r.final_structure!} />}
          {shown === "bands" && <BandsChart bands={r.bands!} vbm={vbm} method={method} />}
          {shown === "dos" && <DosChart dos={r.dos!} vbm={vbm} method={method} />}
          {shown === "relaxation" && <Relaxation out={out} />}
          {shown === "export" && <Export job={job} out={out} />}
          {shown === "provenance" && <Provenance out={out} labels={labels} />}
        </div>
      </Panel>
    </div>
  );
}
