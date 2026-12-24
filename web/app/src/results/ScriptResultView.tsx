// A script job's page below its facts: the tabs Reported values, Files, Log, Script and Provenance. Every
// view of a script's result carries the trust label "Computed by your script" and the job's unvalidated
// notes, because the workbench has checked none of what the script computed.
import { useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { useState } from "react";
import { Facts, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { JobOut, Molecule, ReportedStructure, ScriptResultOut } from "../api/types";
import { useApi } from "../app/api-context";
import { moleculeXyz } from "../chem/export";
import { formatHartree, formatRelative, HARTREE_TO_KJ_PER_MOL } from "../chem/units";
import { fileSize } from "../format/size";
import { formatLocal } from "../format/time";
import { StructureSlot } from "../structure/StructureSlot";
import { emptyMolecule } from "../submit/draft";
import { handToNewJob } from "../submit/handoff";
import { ErrorNote, Marking, StubNotice } from "../ui/Badges";
import { downloadBlob } from "../ui/download";
import { ScriptReview, timeLimitText } from "../ui/ScriptReview";
import { Tabs } from "../ui/Tabs";
import { UnvalidatedNotes } from "../ui/UnvalidatedNotes";
import { RunsIn } from "./ResultPanels";
import { TableScroll } from "../ui/TableScroll";

export const TRUST_LABEL: ScriptResultOut["trust_label"] = "Computed by your script";

/** The trust label and the unvalidated notes, as the service words them, over every view of a script's result. */
export function TrustLabel({ notes = [] }: { notes?: readonly string[] }) {
  return (
    <>
      <Marking as="p" tone="review" role="note" data-testid="trust-label" className="font-medium">{TRUST_LABEL}</Marking>
      <UnvalidatedNotes notes={notes.map((note) => ({ key: note, note }))} />
    </>
  );
}

// The elements version 1 computes, in order (core/elements.py).
const ELEMENTS = ["H", "He", "Li", "Be", "B", "C", "N", "O", "F", "Ne", "Na", "Mg", "Al", "Si", "P", "S", "Cl", "Ar", "K",
  "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga", "Ge", "As", "Se", "Br", "Kr", "Rb", "Sr", "Y", "Zr",
  "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn", "Sb", "Te", "I", "Xe", "Cs", "Ba", "La", "Ce", "Pr", "Nd", "Pm",
  "Sm", "Eu", "Gd", "Tb", "Dy", "Ho", "Er", "Tm", "Yb", "Lu", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg", "Tl", "Pb",
  "Bi", "Po", "At", "Rn"];

/**
 * Every reason a preset job cannot start from a structure the script reported, in the order the service's
 * ReportedStructure.molecule() checks them (core/molecule.py, v1_problems); empty when it can.
 */
export function structureProblems(s: Pick<ReportedStructure, "elements" | "coordinates_angstrom" | "charge" | "multiplicity">): string[] {
  if (s.elements.length === 0) return ["a molecule needs at least one atom"];
  if (s.elements.length !== s.coordinates_angstrom.length) {
    return [`${s.elements.length} elements but ${s.coordinates_angstrom.length} coordinate rows`];
  }
  const problems: string[] = [];
  if (!s.coordinates_angstrom.every((row) => row.every(Number.isFinite))) problems.push("coordinates must be finite numbers");
  for (const symbol of new Set(s.elements)) if (!ELEMENTS.includes(symbol)) problems.push(`unknown element '${symbol}'`);
  if (s.multiplicity !== 1) problems.push("open-shell molecules (multiplicity other than 1) are outside version 1");
  if (s.elements.every((e) => ELEMENTS.includes(e))) {
    const electrons = s.elements.reduce((sum, e) => sum + ELEMENTS.indexOf(e) + 1, 0) - s.charge;
    if (electrons % 2 !== 0) problems.push(`an odd number of electrons (${electrons}) cannot be closed-shell; check the charge`);
  }
  return problems;
}

function asMolecule(s: ReportedStructure): Molecule {
  return { schema_version: 1, name: s.label, elements: s.elements, coordinates_angstrom: s.coordinates_angstrom, charge: s.charge,
    multiplicity: s.multiplicity };
}

function ReportedStructureView({ job, structure }: { job: JobOut; structure: ReportedStructure }) {
  const navigate = useNavigate();
  const problems = structureProblems(structure);
  const molecule = asMolecule(structure);
  const use = () => {
    handToNewJob({ ...emptyMolecule(), name: structure.label, kind: "xyz", text: moleculeXyz(molecule, structure.label),
      charge: String(structure.charge), origin: `The structure "${structure.label}" that the script of ${job.name} reported.` });
    void navigate({ to: "/submit", search: { project: job.project_id } });
  };
  return (
    <figure className="m-0">
      <figcaption className="mb-1 font-medium">{structure.label}</figcaption>
      {problems.length === 0 && <StructureSlot molecule={molecule} label={`${structure.label}, reported by the script of ${job.name}`} />}
      {problems.length === 0
        ? <Button type="button" variant="outline" className="mt-2" onClick={use}>Use in a new job</Button>
        : <Hint role="note">A new job cannot start from this structure: {problems.join("; ")}.</Hint>}
    </figure>
  );
}

function ReportedValues({ job, out }: { job: JobOut; out: ScriptResultOut }) {
  const { energies, values, structures } = out.result.reported;
  if (energies.length + values.length + structures.length === 0) return <p className="text-muted-foreground">The script reported no values.</p>;
  const lowest = Math.min(...energies.map((e) => e.energy_hartree));
  return (
    <>
      {energies.length > 0 && (
        <TableScroll>
          <table className="rows" aria-label="Reported energies">
            <thead><tr><th>Label</th><th>Method</th><th className="num">Energy (hartree)</th><th className="num">Relative to the lowest (kJ/mol)</th></tr></thead>
            <tbody>{energies.map((e, i) => (
              <tr key={`${e.label}-${i}`}><td>{e.label}</td><td>{e.method ?? "not stated"}</td>
                <td className="num">{formatHartree(e.energy_hartree).replace(" hartree", "")}</td>
                <td className="num">{formatRelative((e.energy_hartree - lowest) * HARTREE_TO_KJ_PER_MOL, "kJ/mol").replace(" kJ/mol", "")}</td></tr>
            ))}</tbody>
          </table>
        </TableScroll>
      )}
      {values.length > 0 && (
        <TableScroll>
          <table className="rows mt-4" aria-label="Reported values">
            <thead><tr><th>Label</th><th>Value</th><th>Unit</th></tr></thead>
            <tbody>{values.map((v, i) => <tr key={`${v.label}-${i}`}><td>{v.label}</td><td>{String(v.value)}</td><td>{v.unit ?? ""}</td></tr>)}</tbody>
          </table>
        </TableScroll>
      )}
      {structures.length > 0 && (
        <div className="mt-4 grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
          {structures.map((s, i) => <ReportedStructureView key={`${s.label}-${i}`} job={job} structure={s} />)}
        </div>
      )}
    </>
  );
}

function FilesView({ job }: { job: JobOut }) {
  const api = useApi();
  const files = useQuery({ queryKey: ["job-files", job.job_id], queryFn: () => api.jobFiles(job.job_id) });
  const [failed, setFailed] = useState<unknown>(null);
  const download = (path: string) => api.jobFile(job.job_id, path)
    .then((blob) => downloadBlob(path.split("/").pop()!, blob), setFailed);
  if (files.error) return <ErrorNote error={files.error} />;
  if (!files.data) return <p role="status" className="text-muted-foreground">Reading the list of files...</p>;
  return (
    <>
      <TableScroll>
        <table className="rows" aria-label="Files the script wrote">
          <thead><tr><th>File</th><th className="num">Size</th><th>SHA-256</th><th><span className="sr-only">Download</span></th></tr></thead>
          <tbody>{files.data.files.map((f) => (
            <tr key={f.path}><td className="mono">{f.path}</td><td className="num">{fileSize(f.bytes)}</td>
              <td className="mono text-xs break-all">{f.sha256}</td>
              <td><Button type="button" size="sm" variant="outline" aria-label={`Download ${f.path}`} onClick={() => void download(f.path)}>
                <Download />Download</Button></td></tr>
          ))}</tbody>
        </table>
      </TableScroll>
      <ErrorNote error={failed} />
    </>
  );
}

export const LOG_LINES = 2000;

function blobText(blob: Blob): Promise<string> {
  if (typeof blob.text === "function") return blob.text();
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error);
    reader.readAsText(blob);
  });
}

function LogView({ job }: { job: JobOut }) {
  const api = useApi();
  const [all, setAll] = useState(false);
  const log = useQuery({ queryKey: ["script-log", job.job_id], queryFn: () => api.jobFile(job.job_id, "script.log").then(blobText) });
  if (log.error) return <ErrorNote error={log.error} />;
  if (log.data === undefined) return <p role="status" className="text-muted-foreground">Reading the log...</p>;
  if (log.data === "") return <p className="text-muted-foreground">The script printed nothing.</p>;
  const lines = log.data.replace(/\n$/, "").split("\n");
  const cut = !all && lines.length > LOG_LINES;
  return (
    <>
      <Hint>The script's printed output, script.log{cut ? `: the last ${LOG_LINES} of ${lines.length} lines` : ""}.</Hint>
      {cut && <Button type="button" variant="outline" size="sm" className="my-2" onClick={() => setAll(true)}>Show all</Button>}
      <pre aria-label="The script's log" tabIndex={0} className="mono max-h-[36rem] overflow-auto rounded-md border border-border bg-head p-2 text-xs">
        {(cut ? lines.slice(-LOG_LINES) : lines).join("\n")}</pre>
    </>
  );
}

function ProvenanceView({ out }: { out: ScriptResultOut }) {
  const p = out.result.provenance;
  const packages = Object.entries(p.python_packages);
  return (
    <Facts>
      <dt>Workbench</dt><dd>{p.workbench_version}</dd>
      <RunsIn p={{ image: p.image, environment: p.environment, engine_variant: null }} />
      {p.network === "host" && <><dt>Network</dt><dd>Ran as an ordinary cluster job, with the cluster's network.</dd></>}
      <dt>Engine</dt><dd>{Object.entries(p.engine_versions).map(([k, v]) => `${k} ${v}`).join(", ") || "not recorded"}</dd>
      <dt>Python</dt><dd>{p.python_version || "not recorded"}</dd>
      <dt>Python packages</dt>
      <dd>{packages.length === 0 ? "not recorded" : (
        <details><summary>{packages.length} packages</summary>
          <ul className="mono m-0 list-none p-0 text-xs">{packages.map(([k, v]) => <li key={k}>{k} {v}</li>)}</ul></details>
      )}</dd>
      <dt>Script</dt><dd><span className="mono">{p.script.name}</span>, {fileSize(p.script.bytes)}, SHA-256 <span className="mono break-all">{p.script.sha256}</span></dd>
      <dt>Input files</dt><dd>{p.inputs.length === 0 ? "None" : p.inputs.map((i) => `${i.name} (${fileSize(i.bytes)}, SHA-256 ${i.sha256})`).join("; ")}</dd>
      <dt>Device</dt><dd>{p.device === "gpu" ? `GPU${p.gpu ? `: ${p.gpu.name}` : ""}${p.gpu_mode === "synchronous" ? ", synchronous mode" : ""}` : p.device === "cpu" ? "CPU" : "not recorded"}</dd>
      {p.memory && <><dt>Memory</dt><dd>{p.memory.limit_mb} MB limit ({p.memory.source})</dd></>}
      <dt>Time limit</dt><dd>{timeLimitText(p.time_limit_minutes)}</dd>
      <dt>Network</dt><dd>None: the script ran without network access</dd>
      {p.molecule_hash && <><dt>Molecule hash</dt><dd className="mono break-all">{p.molecule_hash}</dd></>}
      <dt>Target</dt><dd>{p.target}</dd>
      <dt>Submitted from</dt><dd>{p.route === "cli" ? "the command line" : "the interface"}{p.actor ? ` by ${p.actor}` : ""}</dd>
      {p.engine_patches.length > 0 && <><dt>Engine patches</dt><dd>{p.engine_patches.map((e) => e.name).join(", ")}</dd></>}
      <dt>Ran</dt><dd>{formatLocal(p.started_at)} to {formatLocal(p.finished_at)}</dd>
    </Facts>
  );
}

function FailureNote({ out }: { out: ScriptResultOut }) {
  const failure = out.result.failure;
  if (out.result.status !== "failed" || !failure) return null;
  const code = failure.exit_code ?? out.result.exit_code;
  return (
    <Marking tone="error" role="alert">
      <strong>The script failed: {failure.message}</strong>
      {code !== null && code !== undefined && <p>Exit code {code}</p>}
      {failure.log_tail.length > 0 && <>
        <p>The end of its log:</p>
        <pre aria-label="The end of the script's log" className="mono mt-1 max-h-64 overflow-auto rounded-md bg-surface p-2 text-xs text-foreground">{failure.log_tail.join("\n")}</pre>
      </>}
    </Marking>
  );
}

type ScriptTab = "values" | "files" | "log" | "script" | "provenance";

/** A script job's views: only the Script tab until the job has a result, then all five. The job page shows the
 *  trust label under the job's title and passes `labelled` false; anywhere else the view shows it itself. */
export function ScriptResultView({ job, out, labelled = true }: { job: JobOut; out: ScriptResultOut | undefined;
  labelled?: boolean }) {
  const [tab, setTab] = useState<ScriptTab>("values");
  const tabs: { id: ScriptTab; label: string }[] = out
    ? [{ id: "values", label: "Reported values" }, { id: "files", label: "Files" }, { id: "log", label: "Log" },
      { id: "script", label: "Script" }, { id: "provenance", label: "Provenance" }]
    : [{ id: "script", label: "Script" }];
  const shown = tabs.some((t) => t.id === tab) ? tab : tabs[0]!.id;
  return (
    <div>
      <Tabs tabs={tabs} current={shown} onChange={setTab} />
      <Panel aria-label="Result" className="rounded-t-none border-t-0">
        {out && <>
          {out.stand_in && <StubNotice />}
          {labelled && <TrustLabel notes={out.unvalidated_notes} />}
          <FailureNote out={out} />
          {out.result.warnings.length > 0 && (
            <Marking as="ul" tone="warning" role="note" className="list-disc pl-8">{out.result.warnings.map((w) => <li key={w}>{w}</li>)}</Marking>
          )}
        </>}
        <div role="tabpanel" id={`panel-${shown}`} aria-labelledby={`tab-${shown}`}>
          {shown === "values" && out && <ReportedValues job={job} out={out} />}
          {shown === "files" && <FilesView job={job} />}
          {shown === "log" && <LogView job={job} />}
          {shown === "script" && <ScriptReview jobId={job.job_id} />}
          {shown === "provenance" && out && <ProvenanceView out={out} />}
        </div>
      </Panel>
    </div>
  );
}
