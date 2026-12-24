// The Transition state tab of a ts job: whether the structure is a first-order saddle point, the
// imaginary mode animated in the 3D view, the search's steps, and the IRC path with a slider that
// shows each point's structure and its energy relative to the saddle point.
import { Pause, Play } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Facts, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { Molecule, ResultOut } from "../api/types";
import { modeFrame } from "../chem/reaction";
import { HARTREE_TO_KJ_PER_MOL } from "../chem/units";
import { StructureSlot } from "../structure/StructureSlot";
import { Marking } from "../ui/Badges";
import { TableScroll } from "../ui/TableScroll";

type Result = ResultOut["result"];
type Vec3 = [number, number, number];

const FRAMES = 20;
const FRAME_MS = 60;
const POINT_LABEL: Record<string, string> = {
  "first-order saddle": "a first-order saddle point, so it is a transition state",
  "higher-order saddle": "a higher-order saddle point, so it is not a transition state",
  minimum: "a minimum, so the search did not reach a saddle point",
  "not stationary": "not a stationary point",
};
export const STANDALONE_NOTE = "This transition state is not part of a reaction set, so its IRC ends were not compared with a reactant and a product.";

/** The imaginary mode as a looping animation of the structure. */
function ModeAnimation({ molecule, mode, label }: { molecule: Molecule; mode: Vec3[]; label: string }) {
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(true);
  useEffect(() => {
    if (!playing) return;
    const id = setInterval(() => setFrame((f) => (f + 1) % FRAMES), FRAME_MS);
    return () => clearInterval(id);
  }, [playing]);
  const shown = useMemo(() => ({ ...molecule, bonds: null,
    coordinates_angstrom: modeFrame(molecule.coordinates_angstrom as unknown as Vec3[], mode, frame, FRAMES) as unknown as Molecule["coordinates_angstrom"] }),
  [molecule, mode, frame]);
  return (
    <div>
      <StructureSlot molecule={shown} label={label} />
      <Button type="button" variant="outline" className="mt-2" onClick={() => setPlaying((p) => !p)}>
        {playing ? <><Pause />Pause the mode</> : <><Play />Play the mode</>}
      </Button>
    </div>
  );
}

/** A point of the IRC path in the order of the chart: backward end, saddle point, forward end. */
type PathPoint = { s: number; kj: number; coords: Vec3[]; direction: string };

function pathPoints(result: Result): PathPoint[] {
  const irc = result.irc;
  const saddle = result.energy_hartree;
  if (!irc || saddle === null || saddle === undefined) return [];
  const toPoint = (p: (typeof irc.points)[number], sign: number): PathPoint => ({ s: sign * p.path_bohr_amu,
    kj: (p.energy_hartree - saddle) * HARTREE_TO_KJ_PER_MOL, coords: p.coordinates_angstrom as unknown as Vec3[],
    direction: p.direction });
  const backward = irc.points.filter((p) => p.direction === "backward").map((p) => toPoint(p, -1)).reverse();
  const forward = irc.points.filter((p) => p.direction === "forward").map((p) => toPoint(p, 1));
  return [...backward, ...forward.slice(backward.length ? 1 : 0)];
}

const W = 520;
const H = 220;
const PAD = { left: 56, right: 12, top: 28, bottom: 36 }; // the unit is written above the plot

/** The IRC energy profile with the chosen point marked. */
function IrcChart({ points, chosen }: { points: PathPoint[]; chosen: number }) {
  const xs = points.map((p) => p.s);
  const ys = points.map((p) => p.kj);
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  const [y0, y1] = [Math.min(...ys, 0), Math.max(...ys, 0)];
  const x = (v: number) => PAD.left + ((v - x0) / (x1 - x0 || 1)) * (W - PAD.left - PAD.right);
  const y = (v: number) => H - PAD.bottom - ((v - y0) / (y1 - y0 || 1)) * (H - PAD.top - PAD.bottom);
  const line = points.map((p, i) => `${i ? "L" : "M"}${x(p.s).toFixed(1)},${y(p.kj).toFixed(1)}`).join(" ");
  const c = points[chosen]!;
  return (
    <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Energy along the IRC relative to the saddle point" className="w-full max-w-[520px]">
      <line x1={PAD.left} x2={W - PAD.right} y1={y(0)} y2={y(0)} className="stroke-border" strokeDasharray="3 3" />
      <path d={line} fill="none" className="stroke-brand" strokeWidth={2} />
      <circle cx={x(c.s)} cy={y(c.kj)} r={5} className="fill-brand" />
      <text x={PAD.left} y={H - 8} className="fill-muted-foreground text-[11px]">backward end</text>
      <text x={W - PAD.right} y={H - 8} textAnchor="end" className="fill-muted-foreground text-[11px]">forward end</text>
      <text x={PAD.left - 6} y={y(y1) + 4} textAnchor="end" className="fill-muted-foreground text-[11px]">{y1.toFixed(0)}</text>
      <text x={PAD.left - 6} y={y(y0) + 4} textAnchor="end" className="fill-muted-foreground text-[11px]">{y0.toFixed(0)}</text>
      <text x={12} y={14} className="fill-muted-foreground text-[11px]">kJ/mol</text>
    </svg>
  );
}

function IrcPath({ result }: { result: Result }) {
  const points = useMemo(() => pathPoints(result), [result]);
  const saddleIndex = Math.max(0, points.findIndex((p) => p.s === 0));
  const [chosen, setChosen] = useState(saddleIndex);
  const molecule = result.final_molecule!;
  if (points.length < 2) return null;
  const p = points[Math.min(chosen, points.length - 1)]!;
  const shown = { ...molecule, bonds: null, coordinates_angstrom: p.coords as unknown as Molecule["coordinates_angstrom"] };
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(340px,1fr))] gap-4">
      <div>
        <IrcChart points={points} chosen={chosen} />
        <label className="mt-2 block">
          <span className="text-sm">Point on the reaction path</span>
          <input type="range" min={0} max={points.length - 1} value={chosen} className="w-full"
            onChange={(e) => setChosen(Number(e.target.value))} aria-valuetext={`${p.kj.toFixed(1)} kJ/mol`} />
        </label>
        <Hint>{p.s === 0 ? "The saddle point" : `${p.direction === "forward" ? "Forward" : "Backward"} direction`}, {p.kj.toFixed(1)} kJ/mol relative to the saddle point, {Math.abs(p.s).toFixed(2)} bohr amu^½ from it.</Hint>
      </div>
      <StructureSlot molecule={shown} label="The structure at the chosen point of the reaction path" />
    </div>
  );
}

export function TsView({ out, inReactionSet = false }: { out: ResultOut; inReactionSet?: boolean }) {
  const r = out.result;
  const vib = r.vibrations;
  const search = r.ts_search;
  const irc = r.irc;
  const imaginary = vib?.frequencies_cm1.filter((f) => f < 0) ?? [];
  const saddle = r.energy_hartree;
  const relative = (e: number | null | undefined) =>
    e === null || e === undefined || saddle === null || saddle === undefined ? "not optimised" : `${((e - saddle) * HARTREE_TO_KJ_PER_MOL).toFixed(1)} kJ/mol`;
  const firstOrder = vib?.stationary_point === "first-order saddle";
  return (
    <div className="grid gap-4">
      <Facts>
        <dt>Structure</dt>
        <dd>{vib ? `The final structure is ${POINT_LABEL[vib.stationary_point] ?? vib.stationary_point}.` : "The search did not reach a structure with frequencies."}</dd>
        {imaginary.length > 0 && <><dt>Imaginary {imaginary.length === 1 ? "frequency" : "frequencies"}</dt>
          <dd>{imaginary.map((f) => `${(-f).toFixed(1)}i cm⁻¹`).join(", ")}</dd></>}
        {search && <><dt>Search</dt>
          <dd>{search.trajectory.length} steps{search.restarts ? `, ${search.restarts} restart(s) with a new Hessian` : ""}; the starting structure had {search.guess_imaginary_count} imaginary {search.guess_imaginary_count === 1 ? "frequency" : "frequencies"}.</dd></>}
      </Facts>
      {firstOrder && vib?.normal_modes && r.final_molecule && (
        <section aria-labelledby="ts-mode">
          <h2 id="ts-mode" className="mb-1">The imaginary mode</h2>
          <Hint>The atoms move along the mode that leads down to the reactant on one side and the product on the other.</Hint>
          <ModeAnimation molecule={r.final_molecule} mode={vib.normal_modes[0] as unknown as Vec3[]}
            label={`The imaginary mode of ${(-imaginary[0]!).toFixed(1)}i cm⁻¹, animated`} />
        </section>
      )}
      <section aria-labelledby="ts-irc">
        <h2 id="ts-irc" className="mb-1">Reaction path (IRC)</h2>
        {!irc && <p>The IRC was not followed, so the connection to a reactant and a product was not checked.</p>}
        {irc?.problem && <Marking as="p" tone="warning" role="note">{irc.problem}</Marking>}
        {irc && <IrcPath result={r} />}
        {irc && (
          <TableScroll>
            <table className="rows mt-3" aria-label="The ends of the IRC">
              <thead><tr><th>End</th><th>Fragments</th><th className="num">Energy relative to the saddle point</th><th>Note</th></tr></thead>
              <tbody>
                {irc.ends.map((e) => (
                  <tr key={e.direction}>
                    <td>{e.direction === "forward" ? "Forward" : "Backward"}</td>
                    <td>{e.fragments.join(" + ") || "—"}</td>
                    <td className="num">{relative(e.optimised_energy_hartree)}</td>
                    <td>{e.problem ?? ""}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TableScroll>
        )}
        {irc && !inReactionSet && <Hint className="mt-2">{STANDALONE_NOTE}</Hint>}
      </section>
    </div>
  );
}
