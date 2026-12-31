// The Scan tab of a relaxed scan: the energy at each point as a curve (one coordinate) or a grid (two),
// the structure of the chosen point, and the ways to go on from it to a transition-state search. The
// energies are the service's (GET /jobs/{id}/scan), relative to the lowest converged point.
import { useMutation, useQuery } from "@tanstack/react-query";
import { useNavigate } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { useId, useMemo, useState } from "react";
import { Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { JobOut, Molecule, ResultOut, ScanOut } from "../api/types";
import { useApi } from "../app/api-context";
import { moleculeXyz } from "../chem/export";
import type { Vec3 } from "../structure/geometry";
import { atomName, StructureSlot } from "../structure/StructureSlot";
import { emptyMolecule } from "../submit/draft";
import { handToNewJob } from "../submit/handoff";
import { ErrorNote, Marking } from "../ui/Badges";
import { niceTicks, tickLabel, useMeasuredWidth } from "../ui/chart";
import { downloadBlob } from "../ui/download";
import { TableScroll } from "../ui/TableScroll";
import { EnergyProfileChart, kjText } from "./EnergyProfileChart";

type Coordinate = ScanOut["coordinates"][number];
const UNIT = { angstrom: "Å", degree: "°" } as const;

/** A coordinate by its kind and atoms, such as "distance C1–H3". */
export function coordinateName(c: Pick<Coordinate, "kind" | "atoms">, elements: readonly string[]): string {
  return `${c.kind} ${c.atoms.map((a) => (elements[a - 1] ? atomName(elements, a - 1) : String(a))).join("–")}`;
}
const capital = (s: string) => s[0]!.toUpperCase() + s.slice(1);

/** Why a transition-state search cannot start from a point, or null. */
export function pointProblem(scan: ScanOut, chosen: number | null): string | null {
  if (chosen === null) return "Choose a point first.";
  return scan.points[chosen]!.converged ? null : "This point did not converge.";
}

const PAD = { left: 64, right: 12, top: 12, bottom: 46 };

/** Two coordinates: a cell for each point, darker for a higher energy, hatched where the point did not converge. */
function ScanGrid({ scan, elements, chosen, onChoose }: { scan: ScanOut; elements: readonly string[]; chosen: number | null; onChoose: (i: number) => void }) {
  const [box, W] = useMeasuredWidth(520, 280);
  const hatch = useId();
  const [a, b] = [scan.coordinates[0]!, scan.coordinates[1]!];
  const H = Math.min(420, Math.max(240, W * 0.75));
  const w = (W - PAD.left - PAD.right) / a.values.length;
  const h = (H - PAD.top - PAD.bottom) / b.values.length;
  // The first value is at the left and at the bottom, as on a plotted axis.
  const left = (i: number) => PAD.left + i * w;
  const top = (j: number) => H - PAD.bottom - (j + 1) * h;
  const energies = scan.points.filter((p) => p.converged && p.relative_kj_mol !== null).map((p) => p.relative_kj_mol!);
  const high = Math.max(...energies, 1e-9);
  const every = (n: number, size: number, need: number) => Math.max(1, Math.ceil(need / size), Math.ceil(n / 12));
  const middle = PAD.top + (H - PAD.top - PAD.bottom) / 2;
  const shade = (kj: number) => 0.06 + 0.84 * (kj / high);
  return (
    <div ref={box} className="spectrum my-2 max-w-2xl">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" className="cursor-pointer"
        aria-label={`Relative energy over ${coordinateName(a, elements)} and ${coordinateName(b, elements)}, from 0 to ${kjText(high)} kJ/mol. The table below gives every value.`}>
        <defs><pattern id={hatch} width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><line x1="0" x2="0" y1="0" y2="6" className="stroke-muted-foreground" strokeWidth="2" /></pattern></defs>
        {scan.points.map((p, i) => {
          const [gx, gy] = [left(p.grid_index[0]!), top(p.grid_index[1]!)];
          const shown = p.converged && p.relative_kj_mol !== null;
          return (
            <g key={i} onClick={() => onChoose(i)}>
              <title>{`Point ${i + 1}: ${shown ? `${kjText(p.relative_kj_mol!)} kJ/mol` : "did not converge"}`}</title>
              <rect x={gx} y={gy} width={w} height={h} className="fill-surface" />
              <rect x={gx} y={gy} width={w} height={h} className="fill-brand stroke-surface"
                {...(shown ? { fillOpacity: shade(p.relative_kj_mol!) } : { fill: `url(#${hatch})`, className: "stroke-surface" })} />
              {scan.saddle_points.includes(i) && <path d={`M${gx + w / 2 - 6},${gy + h / 2 - 6}l12,12m0,-12l-12,12`} className="stroke-foreground" strokeWidth={2.5} />}
            </g>
          );
        })}
        {scan.points.map((p, i) => i === chosen && <rect key={i} x={left(p.grid_index[0]!)} y={top(p.grid_index[1]!)} width={w} height={h} fill="none" className="stroke-foreground" strokeWidth={3} />)}
        {a.values.map((v, i) => i % every(a.values.length, w, 40) === 0 && <text key={i} className="tick" x={left(i) + w / 2} y={H - PAD.bottom + 17} textAnchor="middle">{tickLabel(v)}</text>)}
        {b.values.map((v, j) => j % every(b.values.length, h, 16) === 0 && <text key={j} className="tick" x={PAD.left - 7} y={top(j) + h / 2 + 4} textAnchor="end">{tickLabel(v)}</text>)}
        <text className="tick" x={(PAD.left + W - PAD.right) / 2} y={H - 7} textAnchor="middle">{`${capital(coordinateName(a, elements))} (${UNIT[a.unit]})`}</text>
        <text className="tick" x={14} y={middle} transform={`rotate(-90 14 ${middle})`} textAnchor="middle">{`${capital(coordinateName(b, elements))} (${UNIT[b.unit]})`}</text>
      </svg>
      <div className="legend">
        <span>Relative energy (kJ/mol):</span>
        {niceTicks(0, high, 4).map((t) => <span key={t}><svg width={16} height={12} aria-hidden="true"><rect width={16} height={12} className="fill-brand" fillOpacity={shade(t)} /></svg>{tickLabel(t)}</span>)}
        <span><svg width={16} height={12} aria-hidden="true"><rect width={16} height={12} fill={`url(#${hatch})`} /></svg>did not converge</span>
        {scan.saddle_points.length > 0 && <span><svg width={12} height={12} aria-hidden="true"><path d="M1,1l10,10m0,-10l-10,10" className="stroke-foreground" strokeWidth={2} /></svg>saddle point of the grid</span>}
      </div>
    </div>
  );
}

export function ScanView({ job, out }: { job: JobOut; out: ResultOut }) {
  const api = useApi();
  const details = useQuery({ queryKey: ["result", job.job_id, "scan"], queryFn: () => api.scanDetails(job.job_id) });
  if (details.error) return <ErrorNote error={details.error} />;
  if (!details.data) return <p>Loading the scan...</p>;
  return <Scan job={job} out={out} scan={details.data} />;
}

function Scan({ job, out, scan }: { job: JobOut; out: ResultOut; scan: ScanOut }) {
  const api = useApi();
  const navigate = useNavigate();
  const reason = useId();
  const [chosen, setChosen] = useState<number | null>(scan.guess_point ?? null);
  const [fileError, setFileError] = useState<unknown>(null);
  const molecule = out.result.final_molecule;
  const elements = molecule?.elements ?? [];
  const stored = out.result.scan!.points;
  const fit = useMemo(() => stored.flatMap((p) => (p.coordinates_angstrom ?? []) as unknown as Vec3[]), [stored]);
  const search = useMutation({ mutationFn: () => api.tsFromScan(job.job_id, { point: chosen, irc: true, priority: 0 }),
    onSuccess: (sub) => void navigate({ to: "/jobs/$jobId", params: { jobId: sub.jobs[0]!.job_id } }) });
  const p = chosen === null ? null : scan.points[chosen]!;
  const xyz = chosen === null ? null : stored[chosen]!.coordinates_angstrom;
  const structure = molecule && xyz ? { ...molecule, bonds: null, coordinates_angstrom: xyz } as Molecule : null;
  const problem = pointProblem(scan, chosen);
  const one = scan.coordinates.length === 1 ? scan.coordinates[0]! : null;
  const open = () => {
    if (!structure || chosen === null) return;
    const name = `${job.name}, point ${chosen + 1}`;
    handToNewJob({ ...emptyMolecule(), name, kind: "xyz", text: moleculeXyz(structure, name), charge: String(structure.charge ?? 0),
      origin: `Point ${chosen + 1} of the scan ${job.name}`, role: "ts" }, { task: "ts" });
    void navigate({ to: "/submit", search: { project: job.project_id } });
  };
  const values = (q: ScanOut["points"][number]) => scan.coordinates.map((c, k) =>
    `${coordinateName(c, elements)} ${(q.achieved?.[k] ?? q.targets[k]!).toFixed(c.unit === "degree" ? 1 : 3)}${c.unit === "degree" ? "" : " "}${UNIT[c.unit]}`).join(", ");
  return (
    <div className="grid gap-3 [&>*]:min-w-0">
      <p>{scan.coordinates.map((c, k) => `${k === 0 ? capital(coordinateName(c, elements)) : coordinateName(c, elements)} from ${c.values[0]} to ${tickLabel(c.values[c.values.length - 1]!)}${c.unit === "degree" ? "" : " "}${UNIT[c.unit]} in ${c.values.length} points`).join("; ")}. Every other coordinate was optimised at each point.</p>
      {scan.guess_warning && <Marking as="p" tone="warning" role="note">{scan.guess_warning}</Marking>}
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,340px),1fr))] gap-4">
        <div className="min-w-0">
          {one ? <>
            <EnergyProfileChart points={scan.points.map((q) => ({ x: q.targets[0]!, y: q.relative_kj_mol, converged: q.converged }))} chosen={chosen} onChoose={setChosen}
              xLabel={`${capital(coordinateName(one, elements))} (${UNIT[one.unit]})`} yLabel="Relative energy (kJ/mol)"
              label={`Energy along the ${coordinateName(one, elements)}, relative to the lowest converged point. The table below gives every value.`} />
            {scan.points.some((q) => !q.converged) && <Hint>A hollow mark is a point that did not converge. A point without an energy is only in the table.</Hint>}
          </> : <ScanGrid scan={scan} elements={elements} chosen={chosen} onChoose={setChosen} />}
          <p className="my-1" data-testid="scan-point">{p === null ? "Choose a point to see its structure." : <>Point {chosen! + 1}: {values(p)}, {p.relative_kj_mol === null ? "no energy"
            : <strong>{kjText(p.relative_kj_mol)} kJ/mol</strong>}{chosen === scan.guess_point ? ". The scan suggests this point as the guess for a transition state." : "."}</>}</p>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button type="button" disabled={problem !== null || search.isPending} aria-describedby={problem ? reason : undefined} onClick={() => search.mutate()}>Search for a transition state from this point</Button>
            <Button type="button" variant="outline" disabled={problem !== null || !structure} aria-describedby={problem ? reason : undefined} onClick={open}>Open in New job</Button>
          </div>
          {problem && <Hint id={reason}>{problem}</Hint>}
          <Hint>The search runs at this scan&apos;s method and basis set and follows the reaction path. Open in New job lets you change the settings first.</Hint>
          <ErrorNote error={search.error} />
        </div>
        {structure && <StructureSlot molecule={structure} fit={fit} label={`The structure at point ${chosen! + 1} of the scan`} />}
      </div>
      <TableScroll className="max-h-96 overflow-y-auto">
        <table className="rows" aria-label="The points of the scan">
          <thead><tr><th>Point</th>{scan.coordinates.map((c, k) => <th key={k} className="num">{capital(coordinateName(c, elements))} ({UNIT[c.unit]})</th>)}
            <th className="num">Relative energy (kJ/mol)</th><th>Converged</th><th>Note</th></tr></thead>
          <tbody>
            {scan.points.map((q, i) => (
              <tr key={i} aria-selected={chosen === i}>
                <td><label className="flex items-center gap-2"><input type="radio" name="scan-point" aria-label={`Point ${i + 1}`} checked={chosen === i} onChange={() => setChosen(i)} />{i + 1}</label></td>
                {q.targets.map((t, k) => <td key={k} className="num">{(q.achieved?.[k] ?? t).toFixed(scan.coordinates[k]!.unit === "degree" ? 1 : 3)}</td>)}
                <td className="num">{q.relative_kj_mol === null ? "—" : kjText(q.relative_kj_mol)}</td>
                <td>{q.converged ? "Yes" : "No"}</td>
                <td>{i === scan.guess_point ? "Suggested guess" : scan.saddle_points.includes(i) ? "Saddle point of the grid" : ""}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
      <div>
        <Button type="button" variant="outline" onClick={() => { setFileError(null); api.scanFile(job.job_id).then((blob) => downloadBlob(`${job.name}-scan.csv`, blob), setFileError); }}>
          <Download aria-hidden="true" />Download the scan (CSV)</Button>
        <ErrorNote error={fileError} />
      </div>
    </div>
  );
}
