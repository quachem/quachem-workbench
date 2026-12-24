// The Scan tab of a relaxed scan: the energy at each point relative to the lowest converged point,
// the guess the scan gives for a transition-state search, and a button that starts that search.
import { useMutation } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { useState } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { JobOut, ResultOut } from "../api/types";
import { useApi } from "../app/api-context";
import { HARTREE_TO_KJ_PER_MOL } from "../chem/units";
import { ErrorNote, Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

type Scan = NonNullable<ResultOut["result"]["scan"]>;

const UNIT = { angstrom: "Å", degree: "°" } as const;
const W = 520;
const H = 220;
const PAD = { left: 56, right: 12, top: 28, bottom: 36 }; // the unit is written above the plot

export function coordinateName(c: Scan["coordinates"][number]): string {
  return c.kind === "distance" ? `distance ${c.atoms.join("–")}` : `${c.kind} ${c.atoms.join("–")}`;
}

/** Each point's energy relative to the lowest converged point, in kJ/mol, or null. */
export function relativeEnergies(scan: Scan): (number | null)[] {
  const converged = scan.points.filter((p) => p.converged && p.energy_hartree !== null).map((p) => p.energy_hartree!);
  const lowest = converged.length ? Math.min(...converged) : null;
  return scan.points.map((p) => (p.energy_hartree === null || lowest === null ? null : (p.energy_hartree - lowest) * HARTREE_TO_KJ_PER_MOL));
}

/** A one-coordinate scan's energy profile with the guess marked. */
function ScanChart({ scan, energies }: { scan: Scan; energies: (number | null)[] }) {
  const rows = scan.points.map((p, i) => ({ x: p.targets[0]!, y: energies[i], guess: i === scan.guess_point }))
    .filter((r) => r.y !== null) as { x: number; y: number; guess: boolean }[];
  if (rows.length < 2) return null;
  rows.sort((a, b) => a.x - b.x);
  const [x0, x1] = [rows[0]!.x, rows[rows.length - 1]!.x];
  const y1 = Math.max(...rows.map((r) => r.y), 1e-9);
  const x = (v: number) => PAD.left + ((v - x0) / (x1 - x0 || 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => H - PAD.bottom - (v / y1) * (H - PAD.top - PAD.bottom);
  const c = scan.coordinates[0]!;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`Energy along the ${coordinateName(c)}`} className="w-full max-w-[520px]">
      <path d={rows.map((r, i) => `${i ? "L" : "M"}${x(r.x).toFixed(1)},${y(r.y).toFixed(1)}`).join(" ")} fill="none" className="stroke-brand" strokeWidth={2} />
      {rows.map((r) => <circle key={r.x} cx={x(r.x)} cy={y(r.y)} r={r.guess ? 6 : 3} className={r.guess ? "fill-brand" : "fill-foreground"} />)}
      <text x={PAD.left} y={H - 8} className="fill-muted-foreground text-[11px]">{x0.toFixed(2)} {UNIT[c.unit]}</text>
      <text x={W - PAD.right} y={H - 8} textAnchor="end" className="fill-muted-foreground text-[11px]">{x1.toFixed(2)} {UNIT[c.unit]}</text>
      <text x={PAD.left - 6} y={y(y1) + 4} textAnchor="end" className="fill-muted-foreground text-[11px]">{y1.toFixed(0)}</text>
      <text x={12} y={14} className="fill-muted-foreground text-[11px]">kJ/mol</text>
    </svg>
  );
}

export function ScanView({ job, out }: { job: JobOut; out: ResultOut }) {
  const api = useApi();
  const navigate = useNavigate();
  const scan = out.result.scan!;
  const energies = relativeEnergies(scan);
  const [chosen, setChosen] = useState<number | null>(scan.guess_point ?? null);
  const search = useMutation({ mutationFn: () => api.tsFromScan(job.job_id, { point: chosen, irc: true, priority: 0 }),
    onSuccess: (sub) => void navigate({ to: "/jobs/$jobId", params: { jobId: sub.jobs[0]!.job_id } }) });
  return (
    <div className="grid gap-3">
      <p>{scan.coordinates.map((c) => `${coordinateName(c)} from ${c.values[0]} to ${c.values[c.values.length - 1]} ${UNIT[c.unit]} in ${c.values.length} points`).join("; ")}.</p>
      {scan.guess_warning && <Marking as="p" tone="warning" role="note">{scan.guess_warning}</Marking>}
      {scan.coordinates.length === 1 && <ScanChart scan={scan} energies={energies} />}
      <TableScroll>
        <table className="rows" aria-label="The points of the scan">
          <thead><tr><th>Point</th>{scan.coordinates.map((c) => <th key={coordinateName(c)} className="num">{coordinateName(c)} ({UNIT[c.unit]})</th>)}
            <th className="num">Energy (kJ/mol)</th><th>Converged</th><th>Guess</th></tr></thead>
          <tbody>
            {scan.points.map((p, i) => (
              <tr key={p.grid_index.join(",")} aria-selected={chosen === i}>
                <td>{i + 1}</td>
                {p.targets.map((t, k) => <td key={k} className="num">{(p.achieved?.[k] ?? t).toFixed(3)}</td>)}
                <td className="num">{energies[i] === null ? "—" : energies[i]!.toFixed(1)}</td>
                <td>{p.converged ? "Yes" : "No"}</td>
                <td>
                  <input type="radio" name="scan-guess" aria-label={`Use point ${i + 1} as the guess`} disabled={!p.converged}
                    checked={chosen === i} onChange={() => setChosen(i)} />
                  {i === scan.guess_point ? " the scan's guess" : ""}
                  {scan.saddle_points.includes(i) && i !== scan.guess_point ? " a saddle point" : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
      <div>
        <Button type="button" disabled={chosen === null || search.isPending} onClick={() => search.mutate()}>
          Search for a transition state from point {chosen === null ? "…" : chosen + 1}
        </Button>
        <Hint>The new job runs at this scan's method and basis set, starts from the chosen point's structure and follows the IRC.</Hint>
        <ErrorNote error={search.error} />
      </div>
    </div>
  );
}
