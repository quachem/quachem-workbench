// The result of one job: its summary with the chemistry markings, the export for a paper
// (spec section 2, job 3) and its provenance (spec section 4).
import { Download } from "lucide-react";
import type { JobOut, Provenance, ResultOut } from "../api/types";
import { Facts, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import { CopyBlock } from "../ui/CopyBlock";
import { moleculeXyz, resultSummaryText } from "../chem/export";
import { downloadText } from "../ui/download";
import { dipoleMagnitude, formatHartree, fromHartree } from "../chem/units";
import { plainSetting, type SettingLabels } from "../format/labels";
import { formatDuration, formatLocal } from "../format/time";
import { GasPhaseNote, Marking, NotMinimum } from "../ui/Badges";
import { isStub } from "../chem/stub";
import { StructureSlot } from "../structure/StructureSlot";
import { useApi } from "../app/api-context";
import { PaperDownload } from "../ui/PaperDownload";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import type { StructureIn } from "@qcw/editor";
import { editedOrigin, EditorDialog, type EditedStructure } from "../editor/EditorDialog";
import { repeatFiles } from "../editor/startFile";
import { emptyMolecule, withEditedStructure } from "../submit/draft";
import { handToNewJob } from "../submit/handoff";
import { TableScroll } from "../ui/TableScroll";
import { SavedScript } from "./SavedScript";

/** `onShowMode` opens the IR tab with the given modes' rows highlighted. */
export function ResultSummaryPanel({ out, onShowMode }: { out: ResultOut; onShowMode?: (modes: number[]) => void }) {
  const s = out.summary;
  const r = out.result;
  const failure = s.status === "failed" ? s.failure : null;
  const banner = failure && (
    <Marking tone="error" role="alert">
      {/* gpu_unavailable: CUDA refused the GPU before any calculation ran (runner/run.py). */}
      <strong>{s.ground_state_kept ? `The ${s.failed_step ?? "UV-Vis"} step failed` : failure.reason === "gpu_unavailable" ? "The job stopped before the calculation started" : "The calculation failed"}: {failure.message}</strong>
      {s.ground_state_kept && <p>The ground-state calculation finished, so its results are shown below.</p>}
      {failure.last_energy_hartree != null && <p>Last energy: {formatHartree(failure.last_energy_hartree)}</p>}
      {failure.suggestions && failure.suggestions.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-foreground">{failure.suggestions.map((x) => <li key={x}>{x}</li>)}</ul>
      )}
    </Marking>
  );
  if (failure && !s.ground_state_kept) return banner;
  return (
    <>
      {banner}
      <GasPhaseNote />
      {s.is_minimum === false && <NotMinimum count={s.imaginary_count} task={r.provenance.task} frequencies={r.vibrations?.frequencies_cm1}
        residualGradient={r.vibrations?.residual_gradient} onShowMode={onShowMode} />}
      {s.warnings.map((w) => <Marking as="p" key={w} tone="warning" role="note">{w}</Marking>)}
      <dl className="my-3 grid grid-cols-[repeat(auto-fill,minmax(13rem,1fr))] gap-x-4 gap-y-3">
        {s.energy_hartree !== null && <div><dt className="text-[11px] text-muted-foreground">Electronic energy</dt><dd className="m-0 font-mono text-[15px] font-medium text-foreground">{formatHartree(s.energy_hartree)}</dd></div>}
        {s.is_minimum === true && <div><dt className="text-[11px] text-muted-foreground">Stationary point</dt><dd className="m-0">A minimum: no imaginary frequencies, residual gradient below the thresholds</dd></div>}
        {r.dipole_debye && <div><dt className="text-[11px] text-muted-foreground">Dipole moment</dt><dd className="m-0">{dipoleMagnitude(r.dipole_debye).toFixed(4)} D about the centre of mass
          <span className="block text-xs text-muted-foreground">x {r.dipole_debye[0].toFixed(4)}, y {r.dipole_debye[1].toFixed(4)}, z {r.dipole_debye[2].toFixed(4)} D</span></dd></div>}
        {r.orbitals && <div><dt className="text-[11px] text-muted-foreground">HOMO</dt><dd className="m-0">{r.orbitals.homo_hartree.toFixed(6)} hartree ({fromHartree(r.orbitals.homo_hartree, "eV").toFixed(3)} eV)</dd></div>}
        {r.orbitals?.lumo_hartree != null && <div><dt className="text-[11px] text-muted-foreground">LUMO</dt><dd className="m-0">{r.orbitals.lumo_hartree.toFixed(6)} hartree ({fromHartree(r.orbitals.lumo_hartree, "eV").toFixed(3)} eV)</dd></div>}
        {r.orbitals?.lumo_hartree != null && <div><dt className="text-[11px] text-muted-foreground">HOMO-LUMO gap</dt><dd className="m-0">{fromHartree(r.orbitals.lumo_hartree - r.orbitals.homo_hartree, "eV").toFixed(3)} eV</dd></div>}
        {s.thermochemistry && out.result.vibrations?.is_minimum === true && (
          <>
            <div><dt className="text-[11px] text-muted-foreground">Conditions</dt><dd className="m-0">{s.thermochemistry.temperature_k} K, {s.thermochemistry.pressure_pa} Pa; point group {s.thermochemistry.point_group}, symmetry number {s.thermochemistry.symmetry_number}</dd></div>
            <div><dt className="text-[11px] text-muted-foreground">Zero-point energy</dt><dd className="m-0 font-mono text-[15px] font-medium text-foreground">{formatHartree(s.thermochemistry.zpe_hartree)}<span className="block font-sans text-xs font-normal text-muted-foreground"> (a correction to E)</span></dd></div>
            <div><dt className="text-[11px] text-muted-foreground">Enthalpy H</dt><dd className="m-0 font-mono text-[15px] font-medium text-foreground">{formatHartree(s.thermochemistry.enthalpy_hartree)}<span className="block font-sans text-xs font-normal text-muted-foreground"> (absolute, includes E)</span></dd></div>
            <div><dt className="text-[11px] text-muted-foreground">Gibbs energy G</dt><dd className="m-0 font-mono text-[15px] font-medium text-foreground">{formatHartree(s.thermochemistry.gibbs_hartree)}<span className="block font-sans text-xs font-normal text-muted-foreground"> (absolute, includes E)</span></dd></div>
          </>
        )}
        <div><dt className="text-[11px] text-muted-foreground">Device</dt><dd className="m-0">{s.device === "gpu" ? "GPU" : s.device === "cpu" ? "CPU" : "none"}</dd></div>
      </dl>
    </>
  );
}

export function ExportPanel({ job, out, labels = {} }: { job: JobOut; out: ResultOut; labels?: SettingLabels }) {
  const s = out.summary;
  const molecule = out.result.final_molecule;
  const text = resultSummaryText(job, out, labels);
  const api = useApi();
  return (
    <>
      <GasPhaseNote />
      {s.ground_state_kept && <Marking as="p" tone="warning" role="note">The {s.failed_step ?? "UV-Vis"} step of this job failed. The downloads below hold its ground-state results, which are complete.</Marking>}
      <div className="my-2">
        <PaperDownload fetchLink={() => api.jobPaper(job.job_id)}>Download for a paper (ZIP)</PaperDownload>
        <Hint>One ZIP with the structure, the summary, the full result, the frequencies scaled by the factor
          saved on the IR tab, your measured peaks,{out.script_refusal === null && " the PySCF script,"} the methods paragraph with its references, and a README
          that says what each file holds.</Hint>
      </div>
      {s.methods_paragraph && (
        <>
          <h2>Methods paragraph</h2>
          <CopyBlock label="methods paragraph" text={s.methods_paragraph} testId="methods-paragraph"
            className="methods rounded-md bg-head px-3 py-2 leading-relaxed">{s.methods_paragraph}</CopyBlock>
          {!isStub(out) && s.citations.length > 0 && (
            <>
              <h2>References</h2>
              <CopyBlock as="ol" label="references" text={s.citations.map((c, i) => `${i + 1}. ${c.full}`).join("\n")}
                className="list-decimal pl-5">{s.citations.map((c) => <li key={c.key}>{c.full}</li>)}</CopyBlock>
            </>
          )}
        </>
      )}
      <h2>Files</h2>
      <div className="flex flex-wrap gap-2">
        {molecule && <Button type="button" variant="outline" onClick={() => downloadText(`${job.name}.xyz`,
          moleculeXyz(molecule, `${job.name} ${job.method}/${job.basis} job ${job.job_id} (gas phase)`, isStub(out)))}>
          <Download />Download the structure (XYZ)</Button>}
        <Button type="button" variant="outline" onClick={() => downloadText(`${job.name}-summary.txt`, text)}><Download />Download the summary (text)</Button>
        <Button type="button" variant="outline" onClick={() => downloadText(`${job.name}-result.json`,
          JSON.stringify(out, null, 2) + "\n", "application/json")}><Download />Download the full result (JSON)</Button>
      </div>
      <SavedScript job={job} refusal={out.script_refusal} />
      <h2>Summary</h2>
      <CopyBlock as="pre" label="summary" text={text} className="mono overflow-auto rounded-md bg-head p-3 whitespace-pre-wrap">{text}</CopyBlock>
    </>
  );
}

export function StructurePanel({ job, out }: { job: JobOut; out: ResultOut }) {
  const navigate = useNavigate();
  const [editing, setEditing] = useState(false);
  const m = out.result.final_molecule;
  if (!m) return <p className="text-muted-foreground">This result has no structure.</p>;
  const which = job.task === "opt" || job.task === "opt-freq" ? "optimised" : "final";
  // The edited structure becomes the first molecule of a new job in the same project; this
  // result stays as it is.
  const useEdited = (edited: EditedStructure) => {
    setEditing(false);
    const origin = `${editedOrigin(edited.log).replace(/\.$/, "")}, starting from the ${which} structure of ${job.name}.`;
    handToNewJob(withEditedStructure({ ...emptyMolecule(), name: job.name }, { ...edited, name: edited.name ?? job.name }, origin), edited.purpose ?? null);
    void navigate({ to: "/submit", search: { project: job.project_id } });
  };
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
      <div>
        <StructureSlot molecule={m} label={`${which[0]!.toUpperCase()}${which.slice(1)} structure of ${job.name}`} />
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <Button type="button" variant="outline" onClick={() => setEditing(true)}>Edit as a new structure</Button>
          <Hint>The workbench opens New job with the edited structure and leaves this result unchanged.</Hint>
        </div>
        {editing && <EditorDialog open={{ structures: [{ ...m, name: m.name ?? job.name, name_chosen: false } as StructureIn] }} onClose={() => setEditing(false)} onUse={useEdited} />}
      </div>
      <TableScroll className="self-start">
        <table className="rows" aria-label="Coordinates in ångström">
          <thead><tr><th className="num">Atom</th><th>Element</th><th className="num">x (Å)</th><th className="num">y (Å)</th><th className="num">z (Å)</th></tr></thead>
          <tbody>
            {m.elements.map((e, i) => (
              <tr key={i}><td className="num">{i + 1}</td><td>{e}</td>
                {m.coordinates_angstrom[i]!.map((c, k) => <td key={k} className="num mono">{c.toFixed(5)}</td>)}</tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
    </div>
  );
}

const ORIGIN_TEXT = { user: "set in the input", default: "the workbench's default", method: "set by the method" } as const;

type EditHistory = NonNullable<ResultOut["result"]["provenance"]["edit"]>;

/** The input structure's history in the 3D editor, which the service keeps with the job: the
 *  structure the editor started from and the commands. At submission the service checked the
 *  log's first and last hash lines against that structure and the job's atoms and coordinates;
 *  it did not run the commands. The files and the command repeat them. */
function EditHistoryFacts({ edit, jobCharge }: { edit: EditHistory; jobCharge: number | null }) {
  const block = "mono max-h-80 overflow-auto rounded-md bg-head p-3 whitespace-pre-wrap";
  const start = repeatFiles(edit);
  return (
    <>
      <h2>Edited in the 3D editor</h2>
      <Hint>When the job was submitted, the workbench checked that the command log starts on the starting structure below
        and ends on this job's input atoms and coordinates with charge {edit.end_charge}. The workbench did not run the
        commands at submission. To repeat them, save {start.name} and edits.log below into one folder and run{" "}
        <span className="mono">{start.command}</span> there.</Hint>
      {!start.hasBondOrders && (
        <Hint>This job keeps its starting structure as XYZ text, which has no bond orders. When the commands are
          repeated on it, every bond is single, so a command that reads bond orders, such as addh, can end on another
          structure.</Hint>
      )}
      {jobCharge !== null && jobCharge !== edit.end_charge && (
        <Hint>The edits ended with charge {edit.end_charge}, and the job's input sets charge {jobCharge}.</Hint>
      )}
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="outline" onClick={() => downloadText(start.name, start.text,
          start.hasBondOrders ? "application/json" : "text/plain")}><Download />Save {start.name}</Button>
        <Button type="button" variant="outline" onClick={() => downloadText("edits.log", edit.log)}><Download />Save edits.log</Button>
      </div>
      <h3>Command log</h3>
      <CopyBlock as="pre" label="command log" text={edit.log} testId="edit-log" className={block}>{edit.log}</CopyBlock>
      <h3>Starting structure (charge {edit.start_charge})</h3>
      <CopyBlock as="pre" label="starting structure" text={start.text} testId="edit-start" className={block}>{start.text}</CopyBlock>
    </>
  );
}

/** Where a result ran: the engine image and its digest, or the cluster's own environment. */
export function RunsIn({ p }: { p: Pick<Provenance, "image" | "environment" | "engine_variant"> }) {
  if (p.image) {
    return <><dt>Container image</dt><dd className="mono">{p.image.reference} ({p.image.digest}){p.engine_variant ? `, ${p.engine_variant} variant` : ""}</dd></>;
  }
  const env = p.environment;
  if (!env) return null;
  return (
    <>
      <dt>Cluster software</dt>
      <dd>
        <span className="mono break-all">{env.path}</span> ({env.kind}){env.python_version ? `, Python ${env.python_version}` : ""}
        {env.modules.length > 0 && <span className="block">Modules: <span className="mono">{env.modules.join(" ")}</span></span>}
        {env.python && <span className="block">Interpreter: <span className="mono break-all">{env.python}</span></span>}
        {Object.keys(env.packages ?? {}).length > 0 && (
          <details><summary>{Object.keys(env.packages ?? {}).length} packages</summary>
            <ul className="mono text-xs">{Object.entries(env.packages ?? {}).map(([k, v]) => <li key={k}>{k} {v}</li>)}</ul></details>
        )}
      </dd>
    </>
  );
}

/** Each engine package with its version, and the commit of a package installed from a
 * repository, whose version alone does not identify it (shortened to 12 characters). */
export function engineText(versions: Record<string, string>,
                           commits: Record<string, string> = {}): string {
  return Object.entries(versions).map(([k, v]) => {
    const commit = commits[k];
    return commit ? `${k} ${v} (commit ${commit === "unknown" ? "unknown" : commit.slice(0, 12)})`
      : `${k} ${v}`;
  }).join(", ");
}

export function ProvenancePanel({ job, out, labels = {} }: { job: JobOut; out: ResultOut; labels?: SettingLabels }) {
  const p = out.result.provenance;
  return (
    <>
      <Facts>
        <dt>Workbench</dt><dd>{p.workbench_version}</dd>
        <dt>Engine</dt><dd>{engineText(p.engine_versions, p.engine_commits)}</dd>
        <RunsIn p={p} />
        <dt>Device</dt><dd>{p.device ?? "none"}{p.gpu ? `: ${p.gpu.name}, driver ${p.gpu.driver_version}` : ""}{p.gpu_mode === "synchronous" ? ", synchronous kernel launches" : ""}</dd>
        <dt>Target</dt><dd>{p.target}</dd>
        <dt>Route</dt><dd>{p.route === "cli" ? "command line" : "interface"}{p.actor ? `, actor ${p.actor}` : ""}</dd>
        <dt>Input molecule</dt><dd className="mono">{p.molecule_hash}</dd>
        <dt>Ran</dt><dd>{formatLocal(p.started_at)} to {formatLocal(p.finished_at)} ({formatDuration(p.started_at, p.finished_at)})</dd>
        <dt>Job</dt><dd className="mono">{job.job_id}; result {out.result.result_id}</dd>
      </Facts>
      {p.edit && <EditHistoryFacts edit={p.edit} jobCharge={out.result.final_molecule?.charge ?? null} />}
      <h2>Resolved settings</h2>
      <TableScroll>
        <table className="rows">
          <thead><tr><th>Setting</th><th>Value</th><th>Origin</th><th>Source</th></tr></thead>
          <tbody>
            {[...Object.entries(p.settings).map(([key, s]) => ({ key, s, where: "in the input", input: key })),
              ...Object.entries(p.settings_uv_vis ?? {}).map(([key, s]) => ({ key: `uv_vis.${key}`, s, where: "in [calculation.uv_vis]", input: key }))]
              .sort((a, b) => a.key.localeCompare(b.key)).map(({ key, s, where, input }) => (
              <tr key={key}><td>{plainSetting(key, labels)}<span className="block font-mono text-xs text-muted-foreground">{input} {where}</span></td>
                <td className="mono break-all">{JSON.stringify(s.value)}</td>
                <td>{ORIGIN_TEXT[s.origin]}{s.provisional ? ", provisional" : ""}</td><td>{s.source}</td></tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
    </>
  );
}
