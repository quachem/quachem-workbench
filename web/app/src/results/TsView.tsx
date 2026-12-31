// The Transition state tab of a ts job: which kind of stationary point the search found, the
// imaginary mode animated, the search's steps, and the reaction path (IRC) with each point's
// structure and both ends. The energies and the classification are the service's (GET /jobs/{id}/ts);
// the structures are the result's.
import { useQueries, useQuery } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";
import { Download } from "lucide-react";
import { lazy, Suspense, useMemo, useState } from "react";
import { Facts, Hint } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { JobOut, Molecule, ResultOut, TsOut } from "../api/types";
import { useApi } from "../app/api-context";
import type { Vec3 } from "../structure/geometry";
import { atomName, StructureSlot } from "../structure/StructureSlot";
import { ErrorNote, Marking } from "../ui/Badges";
import { downloadBlob } from "../ui/download";
import { TableScroll } from "../ui/TableScroll";
import { EnergyProfileChart, kjText } from "./EnergyProfileChart";
import { ModeAnimation } from "./ModeAnimation";
import { OptimisationSteps } from "./OptimisationSteps";

const AssembleReactionDialog = lazy(() => import("../sets/AssembleReactionDialog").then((m) => ({ default: m.AssembleReactionDialog })));

type Irc = NonNullable<TsOut["irc"]>;
type PathPoint = Irc["points"][number];

const imaginaryText = (cm1: number) => `${Math.abs(cm1).toFixed(1)}i cm⁻¹`;

/** The tab's first heading: what the search found, in words. Only a first-order saddle point is called one. */
export function pointHeading(ts: TsOut): string {
  switch (ts.stationary_point) {
    case "first-order saddle":
      return `First-order saddle point: one imaginary frequency, ${imaginaryText(ts.imaginary_cm1!)}`;
    case "higher-order saddle": return "Higher-order saddle point: more than one imaginary frequency";
    case "minimum": return "Minimum: no imaginary frequency";
    case "not stationary": return "Not a stationary point";
    default: return "No frequencies were computed";
  }
}

const NOT_A_TS: Record<string, string> = {
  minimum: "The search ended at a minimum, so it did not find a saddle point. Start again from a structure closer to the middle of the reaction, or from the highest point of a relaxed scan.",
  "not stationary": "The forces on the atoms are too large for a stationary point, so the frequencies do not classify this structure. Search again from this structure.",
  none: "The search did not reach a structure with frequencies, so the workbench cannot say what kind of point it is.",
};

/** The path in the order of the chart: the backward end, the saddle point once, the forward end. */
export function pathOrder(points: readonly PathPoint[]): PathPoint[] {
  const backward = points.filter((p) => p.direction === "backward").reverse();
  const forward = points.filter((p) => p.direction === "forward");
  return [...backward, ...forward.slice(backward.length ? 1 : 0)];
}

/** The bonds one end has and the other lacks, named by atom, such as "C1–H3". */
export function bondsOnlyIn(end: Irc["ends"][number], other: Irc["ends"][number] | undefined, elements: readonly string[]): string[] {
  const key = ([a, b]: readonly number[]) => (a! < b! ? `${a}-${b}` : `${b}-${a}`);
  const has = new Set((other?.bonds ?? []).map(key));
  return end.bonds.filter((b) => !has.has(key(b))).map(([a, b]) => `${atomName(elements, a!)}–${atomName(elements, b!)}`);
}

const side = (direction: string) => (direction === "forward" ? "Forward" : "Backward");
const pointName = (p: PathPoint) => (p.signed_path_bohr_amu === 0 ? "Saddle point" : `${side(p.direction)} direction`);

function IrcPath({ job, result, irc }: { job: JobOut; result: ResultOut["result"]; irc: Irc }) {
  const api = useApi();
  const points = useMemo(() => pathOrder(irc.points), [irc]);
  const [chosen, setChosen] = useState(() => Math.max(0, points.findIndex((p) => p.signed_path_bohr_amu === 0)));
  const molecule = result.final_molecule!;
  const structures = useMemo(() => points.map((p) => result.irc!.points[p.index]!.coordinates_angstrom as unknown as Vec3[]), [points, result]);
  const fit = useMemo(() => structures.flat(), [structures]);
  const [error, setError] = useState<unknown>(null);
  if (points.length < 2) return null;
  const p = points[chosen]!;
  const download = (format: "csv" | "xyz") => {
    setError(null);
    api.ircFile(job.job_id, format).then((blob) => downloadBlob(`${job.name}-irc.${format}`, blob), setError);
  };
  return (
    <>
      <div className="grid grid-cols-[repeat(auto-fit,minmax(min(100%,340px),1fr))] gap-4">
        <div className="min-w-0">
          <EnergyProfileChart points={points.map((q) => ({ x: q.signed_path_bohr_amu, y: q.relative_kj_mol, converged: true }))} chosen={chosen} onChoose={setChosen}
            xLabel="Path from the saddle point (bohr amu^½)" yLabel="Relative energy (kJ/mol)"
            label={`Energy along the reaction path relative to the saddle point: backward end ${kjText(points[0]!.relative_kj_mol)} kJ/mol, forward end ${kjText(points[points.length - 1]!.relative_kj_mol)} kJ/mol.`} />
          <label className="mt-2 block text-sm">Point on the reaction path
            <input type="range" min={0} max={points.length - 1} value={chosen} className="block w-full"
              onChange={(e) => setChosen(Number(e.target.value))} aria-valuetext={`${pointName(p)}, ${kjText(p.relative_kj_mol)} kJ/mol`} />
          </label>
          <p className="my-1" data-testid="irc-point">{pointName(p)}: <strong>{kjText(p.relative_kj_mol)} kJ/mol</strong> relative to the saddle point, {Math.abs(p.signed_path_bohr_amu).toFixed(2)} bohr amu^½ along the path.</p>
        </div>
        <StructureSlot molecule={{ ...molecule, bonds: null, coordinates_angstrom: structures[chosen] as unknown as Molecule["coordinates_angstrom"] }} fit={fit}
          label="The structure at the chosen point of the reaction path" />
      </div>
      <details className="my-2">
        <summary className="w-fit font-medium">The path as a table</summary>
        <TableScroll className="max-h-72 overflow-y-auto">
          <table className="rows" aria-label="Points of the reaction path">
            <thead><tr><th className="num">Point</th><th>Direction</th><th className="num">Path (bohr amu^½)</th><th className="num">Relative energy (kJ/mol)</th></tr></thead>
            <tbody>{points.map((q, i) => (
              <tr key={i}><td className="num">{i + 1}</td><td>{pointName(q)}</td><td className="num">{q.signed_path_bohr_amu.toFixed(2).replace("-", "−")}</td><td className="num">{kjText(q.relative_kj_mol)}</td></tr>
            ))}</tbody>
          </table>
        </TableScroll>
      </details>
      <TableScroll>
        <table className="rows mt-3" aria-label="The ends of the reaction path">
          <thead><tr><th>End</th><th>Molecules</th><th>Bonds only in this end</th><th className="num">Relative energy (kJ/mol)</th><th>Note</th></tr></thead>
          <tbody>
            {irc.ends.map((e) => (
              <tr key={e.direction}>
                <td>{side(e.direction)}</td>
                <td>{e.fragments.join(" + ") || "—"}</td>
                <td>{bondsOnlyIn(e, irc.ends.find((o) => o !== e), molecule.elements).join(", ") || "none"}</td>
                <td className="num">{e.relative_kj_mol === null ? "—" : kjText(e.relative_kj_mol)}</td>
                <td>{e.problem ?? (e.relative_kj_mol === null ? "This end was not optimised." : e.optimisation_converged === false ? "The optimisation of this end did not converge." : "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TableScroll>
      <Hint>Each end was optimised to the nearest minimum. Energies are relative to the saddle point, without zero-point or thermal corrections.</Hint>
      <div className="mt-2 flex flex-wrap gap-2">
        <Button type="button" variant="outline" onClick={() => download("csv")}><Download aria-hidden="true" />Download the path (CSV)</Button>
        <Button type="button" variant="outline" onClick={() => download("xyz")}><Download aria-hidden="true" />Download the path (XYZ)</Button>
      </div>
      <ErrorNote error={error} />
    </>
  );
}

/** What each reaction set of the job says about the ends of its path, or how to make a set when there is none. */
function Sets({ job, ts }: { job: JobOut; ts: TsOut }) {
  const api = useApi();
  const [assembling, setAssembling] = useState(false);
  const tables = useQueries({ queries: ts.reaction_sets.map((s) => ({ queryKey: ["set", s.set_id, "reaction", "of-ts"], queryFn: () => api.reactionTable(s.set_id) })) });
  if (ts.reaction_sets.length > 0) {
    return (
      <ul className="my-2 list-none p-0">
        {ts.reaction_sets.map((s, i) => {
          const t = tables[i]?.data;
          return <li key={s.set_id} className="my-1"><Link to="/sets/$setId" params={{ setId: s.set_id }}>{s.name}</Link>{t && `: ${t.refusal ?? (t.connection.text || t.warnings.join(" "))}`}</li>;
        })}
      </ul>
    );
  }
  return (
    <div className="my-2">
      {ts.standalone_note && <p>{ts.standalone_note}</p>}
      {ts.stationary_point === "first-order saddle" && <Button type="button" variant="outline" onClick={() => setAssembling(true)}>Compute a barrier from finished jobs</Button>}
      {assembling && <Suspense fallback={null}><AssembleReactionDialog project={job.project_id} first={job} onClose={() => setAssembling(false)} /></Suspense>}
    </div>
  );
}

export function TsView({ job, out }: { job: JobOut; out: ResultOut }) {
  const api = useApi();
  const details = useQuery({ queryKey: ["result", job.job_id, "ts"], queryFn: () => api.tsDetails(job.job_id) });
  const r = out.result;
  const vib = r.vibrations;
  const ts = details.data;
  if (details.error) return <ErrorNote error={details.error} />;
  if (!ts) return <p>Loading the transition-state search...</p>;
  const firstOrder = ts.stationary_point === "first-order saddle";
  const imaginary = (vib?.frequencies_cm1 ?? []).filter((f) => f < 0);
  const mode = vib?.normal_modes?.[0] as unknown as Vec3[] | undefined;
  const guess = ts.guess_imaginary_count;
  return (
    <div className="grid gap-4 [&>*]:min-w-0">
      <section aria-labelledby="ts-point">
        <h2 id="ts-point" className="mb-1">{pointHeading(ts)}</h2>
        {!firstOrder && <Marking as="p" tone="error" role="alert">{ts.message ?? NOT_A_TS[ts.stationary_point ?? "none"]}</Marking>}
        <Facts>
          {!firstOrder && imaginary.length > 0 && <><dt>Imaginary {imaginary.length === 1 ? "frequency" : "frequencies"}</dt><dd>{imaginary.map(imaginaryText).join(", ")}</dd></>}
          {guess !== null && <><dt>Starting structure</dt><dd>{guess === 0 ? "No imaginary frequency" : `${guess} imaginary ${guess === 1 ? "frequency" : "frequencies"}`}</dd></>}
          {(r.ts_search?.restarts ?? 0) > 0 && <><dt>Restarts with a new Hessian</dt><dd>{r.ts_search!.restarts}</dd></>}
        </Facts>
      </section>
      {imaginary.length > 0 && mode && r.final_molecule && (
        <section aria-labelledby="ts-mode">
          <h2 id="ts-mode" className="mb-1">{firstOrder ? "The imaginary mode" : "The largest imaginary mode"}</h2>
          {firstOrder && <Hint>The atoms move toward the reactant in one half of the cycle and toward the product in the other.</Hint>}
          <ModeAnimation jobId={job.job_id} jobName={job.name} molecule={r.final_molecule} mode={mode} index={0} label={`The mode at ${imaginaryText(imaginary[0]!)}, animated`} />
        </section>
      )}
      {ts.trajectory.length > 0 && (
        <section aria-labelledby="ts-steps">
          <h2 id="ts-steps" className="mb-1">The search</h2>
          <OptimisationSteps title="Search steps" verdict={ts.converged ? `The search converged in ${ts.trajectory.length} steps.` : `The search did not converge after ${ts.trajectory.length} steps.`}
            result={{ optimisation_steps: ts.trajectory.length, optimisation_trajectory: ts.trajectory, optimisation_converged: ts.converged, provenance: r.provenance }} />
        </section>
      )}
      <section aria-labelledby="ts-irc">
        <h2 id="ts-irc" className="mb-1">Reaction path (IRC)</h2>
        {!ts.irc && <p>The job did not follow the reaction path, so its connection to a reactant and a product was not checked.</p>}
        {ts.irc?.problem && <Marking as="p" tone="warning" role="note">{ts.irc.problem}</Marking>}
        {ts.irc && r.final_molecule && <IrcPath job={job} result={r} irc={ts.irc} />}
      </section>
      <section aria-labelledby="ts-sets">
        <h2 id="ts-sets" className="mb-1">Barrier</h2>
        <Sets job={job} ts={ts} />
      </section>
    </div>
  );
}
