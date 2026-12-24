// The job pages of QM/MM jobs and protein preparations, below the job's facts. A QM/MM result shows
// its recorded warnings first (the metal note and the minimised-structure warning), then the energy
// and its parts, the boundary, the optimisation and the provenance. A preparation shows each
// titratable residue's pKa and state, the chain breaks and the warnings, and hands the prepared
// system to New job.
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { useState } from "react";
import { Facts, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { JobOut, PreparationResultOut, QmmmEnergies, QmmmResultOut } from "../api/types";
import { useApi } from "../app/api-context";
import { formatHartree, HARTREE_TO_KJ_PER_MOL } from "../chem/units";
import { formatLocal } from "../format/time";
import { handSystemToNewJob } from "../submit/proteinHandoff";
import { ErrorNote, Marking } from "../ui/Badges";
import { downloadText } from "../ui/download";
import { Tabs } from "../ui/Tabs";
import { TableScroll } from "../ui/TableScroll";

/** The parts of a QM/MM energy, in the order the result lists them, with the plain name of each. */
export const ENERGY_PARTS: { key: keyof QmmmEnergies; label: string; indent?: boolean }[] = [
  { key: "total_hartree", label: "Total energy" },
  { key: "embedded_quantum_hartree", label: "Quantum region in the field of the classical charges" },
  { key: "classical_hartree", label: "Classical (MM) energy" },
  { key: "classical_environment_hartree", label: "Classical environment", indent: true },
  { key: "quantum_classical_lj_hartree", label: "Quantum-classical Lennard-Jones contact", indent: true },
  { key: "boundary_bonded_hartree", label: "Bonded terms across the boundary", indent: true },
];

function DownloadSystem({ jobId, filename }: { jobId: string; filename: string }) {
  const api = useApi();
  const get = useMutation({ mutationFn: () => api.jobSystem(jobId),
    onSuccess: (system) => downloadText(filename, JSON.stringify(system, null, 1), "application/json") });
  return (<>
    <Button type="button" variant="outline" onClick={() => get.mutate()} disabled={get.isPending}>
      <Download aria-hidden="true" />Download the system (ProteinSystem JSON)</Button>
    <ErrorNote error={get.error} />
  </>);
}

type QmmmTab = "energies" | "optimisation" | "provenance";

export function QmmmResultView({ job, out }: { job: JobOut; out: QmmmResultOut | undefined }) {
  const [tab, setTab] = useState<QmmmTab>("energies");
  if (!out) return null;
  const r = out.result;
  const p = r.provenance;
  const tabs: { id: QmmmTab; label: string }[] = [{ id: "energies", label: "Energies" }];
  if (r.optimisation_trajectory.length > 0) tabs.push({ id: "optimisation", label: "Optimisation" });
  tabs.push({ id: "provenance", label: "Provenance" });
  const shown = tabs.some((t) => t.id === tab) ? tab : "energies";
  return (
    <div>
      {r.warnings.map((w) => <Marking key={w} as="p" tone="warning" role="note" data-testid="qmmm-warning">{w}</Marking>)}
      <Tabs tabs={tabs} current={shown} onChange={setTab} />
      <Panel aria-label="Result" className="rounded-t-none border-t-0">
        <div role="tabpanel" id={`panel-${shown}`} aria-labelledby={`tab-${shown}`}>
          {r.failure && <Marking as="p" tone="error" role="alert">{r.failure.message}</Marking>}
          {shown === "energies" && (<>
            {r.energies ? (
              <TableScroll>
                <table className="mb-3">
                  <thead><tr><th scope="col">Part</th><th scope="col" className="text-right">Hartree</th><th scope="col" className="text-right">kJ/mol</th></tr></thead>
                  <tbody>{ENERGY_PARTS.map(({ key, label, indent }) => {
                    const value = r.energies![key] as number;
                    return (<tr key={key} data-testid={`energy-${key}`}>
                      <th scope="row" className={indent ? "pl-6 font-normal" : "font-medium"}>{label}</th>
                      <td className="mono text-right">{value.toFixed(8)}</td>
                      <td className="mono text-right">{(value * HARTREE_TO_KJ_PER_MOL).toFixed(3)}</td></tr>);
                  })}</tbody>
                </table>
              </TableScroll>) : <p>The job ended before its energy was computed.</p>}
            <Hint>Compare energies only between jobs with the same partition hash: the same system, quantum atoms, boundary scheme and fixed atoms. Each structure is one snapshot of its environment.</Hint>
            <Facts>
              <dt>Quantum region</dt><dd>{p.quantum_atoms.length} atoms, charge {p.charge}, multiplicity {p.multiplicity}</dd>
              <dt>Boundary</dt><dd>{p.boundary_bonds.length} cut bonds capped with hydrogen link atoms; {p.boundary_scheme === "rcd" ? "RCD" : "Z1"} boundary charges</dd>
              <dt>Movable atoms</dt><dd>{p.movable_atoms.length}</dd>
              {r.orbitals && <><dt>Frontier orbitals</dt><dd>HOMO {formatHartree(r.orbitals.homo_hartree)}{r.orbitals.lumo_hartree !== null ? `, LUMO ${formatHartree(r.orbitals.lumo_hartree)}` : ""}</dd></>}
              <dt>Partition hash</dt><dd className="mono break-all">{r.partition_hash}</dd>
            </Facts>
            {r.status === "completed" && <DownloadSystem jobId={job.job_id} filename={`${job.name}.system.json`} />}
          </>)}
          {shown === "optimisation" && (
            <TableScroll>
              <table>
                <thead><tr><th scope="col">Step</th><th scope="col" className="text-right">Energy (hartree)</th><th scope="col" className="text-right">Largest gradient (hartree/bohr)</th></tr></thead>
                <tbody>{r.optimisation_trajectory.map((s) => (
                  <tr key={s.step}><td>{s.step}</td><td className="mono text-right">{s.energy_hartree.toFixed(8)}</td>
                    <td className="mono text-right">{s.max_gradient_hartree_per_bohr.toExponential(2)}</td></tr>))}</tbody>
              </table>
            </TableScroll>
          )}
          {shown === "provenance" && (
            <Facts>
              <dt>Force field</dt><dd>{p.force_field}; {p.force_field_files.map((f) => `${f.name} (SHA-256 ${f.sha256.slice(0, 12)})`).join(", ")}</dd>
              <dt>OpenMM</dt><dd>{p.openmm_version ?? "unknown"} on its {p.openmm_platform ?? "unknown"} platform</dd>
              <dt>System</dt><dd className="mono break-all">{p.system_hash}</dd>
              <dt>Link atoms</dt><dd>at {p.link_ratio} of each cut bond</dd>
              <dt>Device</dt><dd>{p.device ?? "none"}{p.device_reason ? ` (${p.device_reason})` : ""}</dd>
              <dt>Ran</dt><dd>{formatLocal(p.started_at)} to {formatLocal(p.finished_at)}</dd>
            </Facts>
          )}
        </div>
      </Panel>
    </div>
  );
}

export function PreparationResultView({ job, out }: { job: JobOut; out: PreparationResultOut | undefined }) {
  const api = useApi();
  const navigate = useNavigate();
  const start = useMutation({ mutationFn: () => api.jobSystem(job.job_id),
    onSuccess: (system) => { handSystemToNewJob(system); void navigate({ to: "/submit", search: { project: job.project_id } }); } });
  if (!out) return null;
  const r = out.result;
  return (
    <Panel aria-label="Result">
      {r.failure && <Marking as="p" tone="error" role="alert">{r.failure.message}</Marking>}
      {r.warnings.map((w) => <Marking key={w} as="p" tone="warning" role="note">{w}</Marking>)}
      {r.atom_count !== null && <p>The prepared system has {r.atom_count} atoms, with {r.water_count} waters within 8 Å of the protein.</p>}
      {r.protonation.length > 0 && (
        <TableScroll>
          <table className="mb-3">
            <caption className="text-left font-medium">Protonation at pH {r.provenance.request.ph}</caption>
            <thead><tr><th scope="col">Residue</th><th scope="col" className="text-right">pKa</th><th scope="col">State</th><th scope="col">Chosen by</th></tr></thead>
            <tbody>{r.protonation.map((e) => (
              <tr key={`${e.chain}${e.residue_number}`} data-testid="pka-row"><td>{e.residue} {e.chain}{e.residue_number}</td>
                <td className="mono text-right">{e.pka === null ? "none" : e.pka.toFixed(2)}</td><td>{e.state}</td>
                <td>{e.source === "propka" ? "PROPKA" : "you"}</td></tr>))}</tbody>
          </table>
        </TableScroll>)}
      {r.status === "completed" && (
        <div className="flex flex-wrap gap-2">
          <DownloadSystem jobId={job.job_id} filename={`${job.name.replace(/^prepare /, "")}.system.json`} />
          <Button type="button" onClick={() => start.mutate()} disabled={start.isPending}>Start QM/MM from this structure</Button>
        </div>)}
      <ErrorNote error={start.error} />
    </Panel>
  );
}
