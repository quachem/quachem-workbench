// A set of script jobs: one row per job and one column per label its scripts reported, energies first (in
// hartree) and then values. Script results never enter the energy ranking of a set of calculations, because
// the workbench cannot tell what a script's energy means.
import { Link } from "@tanstack/react-router";
import type { JobOut, ScriptResultOut } from "../api/types";
import { StateBadge } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

export interface ScriptColumn { kind: "energy" | "value"; label: string; header: string }

/** The columns for the reported labels of the results, in the order they first appear: every energy label, then
 *  every value label. A value's unit joins its header when the first result that reports it names one. */
export function scriptSetColumns(results: readonly (ScriptResultOut | undefined)[]): ScriptColumn[] {
  const energies = new Map<string, ScriptColumn>();
  const values = new Map<string, ScriptColumn>();
  for (const out of results) {
    for (const e of out?.result.reported.energies ?? []) {
      if (!energies.has(e.label)) energies.set(e.label, { kind: "energy", label: e.label, header: `${e.label} (hartree)` });
    }
    for (const v of out?.result.reported.values ?? []) {
      if (!values.has(v.label)) values.set(v.label, { kind: "value", label: v.label, header: v.unit ? `${v.label} (${v.unit})` : v.label });
    }
  }
  return [...energies.values(), ...values.values()];
}

function cell(out: ScriptResultOut | undefined, c: ScriptColumn): string {
  if (!out) return "";
  if (c.kind === "energy") {
    const e = out.result.reported.energies.find((x) => x.label === c.label);
    return e ? e.energy_hartree.toFixed(10) : "";
  }
  const v = out.result.reported.values.find((x) => x.label === c.label);
  return v ? String(v.value) : "";
}

export function ScriptSetTable({ jobs, results }: { jobs: readonly JobOut[]; results: readonly (ScriptResultOut | undefined)[] }) {
  const columns = scriptSetColumns(results);
  return (
    <TableScroll>
      <table className="rows" aria-label="Reported values of the set's scripts">
        <thead><tr><th>Job</th><th>State</th>{columns.map((c) => <th key={`${c.kind}:${c.label}`} className={c.kind === "energy" ? "num" : undefined}>{c.header}</th>)}</tr></thead>
        <tbody>{jobs.map((j, i) => (
          <tr key={j.job_id}>
            <td><Link to="/jobs/$jobId" params={{ jobId: j.job_id }}>{j.name}</Link></td>
            <td><StateBadge job={j} /></td>
            {columns.map((c) => <td key={`${c.kind}:${c.label}`} className={c.kind === "energy" ? "num" : undefined}>{cell(results[i], c)}</td>)}
          </tr>
        ))}</tbody>
      </table>
    </TableScroll>
  );
}
