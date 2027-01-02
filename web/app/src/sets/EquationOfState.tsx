// An equation of state's page: the equilibrium volume, the lattice and the bulk modulus that the
// service fitted, the energy at each volume with the fitted curve, or the reason there is no fit.
import { useMutation } from "@tanstack/react-query";
import { Download } from "lucide-react";
import { useState, type KeyboardEvent, type PointerEvent } from "react";
import { Facts, Hint, Panel } from "@/components/app/layout";
import { Button } from "@/components/ui/button";
import type { ComparisonOut, EquationOfState } from "../api/types";
import { useApi } from "../app/api-context";
import { ErrorNote, Marking } from "../ui/Badges";
import { niceTicks, tickLabel, useMeasuredWidth } from "../ui/chart";
import { downloadText } from "../ui/download";
import { PaperDownload } from "../ui/PaperDownload";
import { TableScroll } from "../ui/TableScroll";
import { SetMethods } from "./SetMethods";

const H = 300;
const PAD = { left: 64, right: 16, top: 14, bottom: 46 };
const minus = (text: string) => text.replace("-", "−");

export function EquationOfStatePanel({ comparison }: { comparison: ComparisonOut | undefined }) {
  const found = comparison?.periodic;
  if (!found) return null;
  const eos = found.equation_of_state;
  const fit = eos?.fit;
  const cell = fit?.lattice;
  return (
    <Panel aria-labelledby="eos-title">
      <h2 id="eos-title" className="mb-2">Equation of state{eos ? ` of ${eos.formula}` : ""}</h2>
      {found.reason && <Marking as="p" tone="warning" role="note">{found.reason}</Marking>}
      {(eos?.warnings ?? []).map((w) => <Marking key={w} as="p" tone="warning" role="note">{w}</Marking>)}
      {fit && cell && <Facts data-testid="eos-fit">
        <dt>Equilibrium volume, V₀</dt><dd>{fit.v0_angstrom3.toFixed(3)} Å³ per cell ({fit.v0_per_atom_angstrom3.toFixed(3)} Å³ per atom)</dd>
        {fit.cubic_lattice_constant_angstrom != null && <><dt>Cubic lattice constant at V₀</dt><dd>{fit.cubic_lattice_constant_angstrom.toFixed(4)} Å</dd></>}
        <dt>Cell at V₀</dt><dd>a, b, c: {[cell.a_angstrom, cell.b_angstrom, cell.c_angstrom].map((x) => x.toFixed(4)).join(", ")} Å; α, β, γ: {
          [cell.alpha_degrees, cell.beta_degrees, cell.gamma_degrees].map((x) => x.toFixed(2)).join(", ")}°</dd>
        <dt>Bulk modulus, B₀</dt><dd>{fit.b0_gpa.toFixed(1)} GPa</dd>
        <dt>Pressure derivative, B₀′</dt><dd>{fit.b0_pressure_derivative.toFixed(2)}</dd>
        <dt>Fit residual</dt><dd>{fit.rms_residual_mev_per_atom.toPrecision(2)} meV per atom (root mean square)</dd></Facts>}
      {eos?.shape_note && <Marking as="p" tone="warning" role="note">{eos.shape_note}</Marking>}
      {eos && eos.points.length > 1 && <EosChart eos={eos} />}
      {eos && <TableScroll><table className="rows" data-testid="eos-points">
        <caption className="text-left">The energy of the cell at each volume</caption>
        <thead><tr><th className="num">Volume (%)</th><th className="num">Volume (Å³)</th><th className="num">Energy (hartree)</th>
          <th className="num">Relative (meV per atom)</th><th className="num">Residual (meV per atom)</th></tr></thead>
        <tbody>{eos.points.map((p) => (
          <tr key={p.name}><td className="num mono">{Number((p.volume_fraction * 100).toFixed(2))}</td><td className="num mono">{p.volume_angstrom3.toFixed(3)}</td>
            <td className="num mono">{minus(p.energy_hartree.toFixed(8))}</td><td className="num mono">{minus(p.relative_mev_per_atom.toFixed(3))}</td>
            <td className="num mono">{p.residual_mev_per_atom == null ? "" : minus(p.residual_mev_per_atom.toFixed(3))}</td></tr>))}</tbody></table></TableScroll>}
      {fit && (found.left_out ?? []).length > 0 && <Hint>Without a completed result: {found.left_out!.join("; ")}.</Hint>}
    </Panel>
  );
}

/** The energies as points and the fitted curve as a line; the pointer or the arrow keys pick a point. */
function EosChart({ eos }: { eos: EquationOfState }) {
  const [box, W] = useMeasuredWidth(520, 280);
  const [active, setActive] = useState<number | null>(null);
  const { points, fit } = eos;
  const curve = fit?.curve ?? [];
  const volumes = points.map((p) => p.volume_angstrom3);
  const low = volumes[0]!, high = volumes[volumes.length - 1]!;
  const margin = (high - low) * 0.04;
  const energies = [0, ...points.map((p) => p.relative_mev_per_atom), ...curve.map(([, e]) => e)];
  const top = Math.max(...energies) * 1.08 || 1;
  const bottom = Math.min(...energies) - top * 0.05;
  const sx = (v: number) => PAD.left + ((v - low + margin) / (high - low + 2 * margin)) * (W - PAD.left - PAD.right);
  const sy = (e: number) => PAD.top + ((top - e) / (top - bottom)) * (H - PAD.top - PAD.bottom);
  const pick = (e: PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width === 0) return;
    const x = ((e.clientX - rect.left) / rect.width) * W;
    setActive(volumes.reduce((best, v, i) => (Math.abs(sx(v) - x) < Math.abs(sx(volumes[best]!) - x) ? i : best), 0));
  };
  const keys = (e: KeyboardEvent) => {
    const moves: Record<string, (i: number) => number> = { ArrowLeft: (i) => i - 1, ArrowRight: (i) => i + 1, Home: () => 0, End: () => points.length - 1 };
    const move = moves[e.key];
    if (!move) return;
    e.preventDefault();
    setActive((i) => Math.min(points.length - 1, Math.max(0, i === null ? 0 : move(i))));
  };
  const at = active === null ? null : points[active]!;
  const reading = at ? [`${at.volume_angstrom3.toFixed(3)} Å³ (${Number((at.volume_fraction * 100).toFixed(2))}%)`, `${minus(at.relative_mev_per_atom.toFixed(3))} meV per atom`] : [];
  const x = at ? sx(at.volume_angstrom3) : 0;
  const zero = fit ? "the fitted minimum" : "the lowest energy";
  return (
    <div ref={box} className="spectrum my-3 max-w-2xl">
      <div role="group" tabIndex={0} className="spectrum-chart" onPointerMove={pick} onPointerDown={pick} onKeyDown={keys} onBlur={() => setActive(null)}
        onPointerLeave={(e) => { if (document.activeElement !== e.currentTarget) setActive(null); }}
        aria-label="Energy against volume. Move the pointer over the chart, or use the Left and Right arrow keys, to read each volume's energy.">
        <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" data-testid="eos-chart"
          aria-label={`Energy above ${zero} at ${points.length} volumes from ${low.toFixed(2)} to ${high.toFixed(2)} Å³${fit ? ", with the fitted curve" : ""}`}>
          {niceTicks(bottom, top, 5).map((t) => (
            <g key={t}><line className="grid" x1={PAD.left} x2={W - PAD.right} y1={sy(t)} y2={sy(t)} />
              <text className="tick" x={PAD.left - 7} y={sy(t) + 4} textAnchor="end">{minus(tickLabel(Math.abs(t) < 1e-9 ? 0 : t))}</text></g>))}
          <line className="axis" x1={PAD.left} y1={H - PAD.bottom} x2={W - PAD.right} y2={H - PAD.bottom} />
          <line className="axis" x1={PAD.left} y1={PAD.top} x2={PAD.left} y2={H - PAD.bottom} />
          {niceTicks(low, high, 6).map((t) => <text key={t} className="tick" x={sx(t)} y={H - PAD.bottom + 16} textAnchor="middle">{tickLabel(t)}</text>)}
          <text className="tick" x={(PAD.left + W - PAD.right) / 2} y={H - 8} textAnchor="middle">Volume of the cell (Å³)</text>
          <text className="tick" x={14} y={(H - PAD.bottom + PAD.top) / 2} transform={`rotate(-90 14 ${(H - PAD.bottom + PAD.top) / 2})`} textAnchor="middle">Energy (meV per atom)</text>
          {curve.length > 0 && <polyline className="curve" points={curve.map(([v, e]) => `${sx(v)},${sy(e)}`).join(" ")} />}
          {points.map((p, i) => <circle key={p.name} className="step-point" cx={sx(p.volume_angstrom3)} cy={sy(p.relative_mev_per_atom)} r={i === active ? 6 : 4.5} />)}
        </svg>
        {at && <div className="spectrum-tooltip" aria-hidden="true" style={{ top: `${(PAD.top / H) * 100}%`,
          ...(x > W * 0.6 ? { right: `${100 - (x / W) * 100}%` } : { left: `${(x / W) * 100}%` }) }}>{reading.map((l) => <div key={l}>{l}</div>)}</div>}
        <div role="status" className="sr-only">{reading.join(". ")}</div>
      </div>
      <Hint>Points are the computed energies, relative to {zero}.{fit ? " The line is the fitted third-order Birch-Murnaghan curve." : ""}</Hint>
    </div>
  );
}

export function EquationOfStateExport({ setId, name, comparison }: { setId: string; name: string; comparison: ComparisonOut | undefined }) {
  const api = useApi();
  const csv = useMutation({ mutationFn: () => api.setEquationOfState(setId), onSuccess: (text) => downloadText(`${name}.csv`, text, "text/csv") });
  if (!comparison?.periodic?.equation_of_state) return null;
  return (
    <Panel aria-labelledby="set-export-title">
      <h2 id="set-export-title" className="mb-1">Export</h2>
      <Hint className="mb-3">The ZIP holds the table of energies and volumes with the fitted values, a folder for each volume, and the methods paragraph with its references.</Hint>
      <div className="my-2 flex flex-wrap gap-2">
        <PaperDownload fetchLink={() => api.setPaper(setId)}>Download for a paper (ZIP)</PaperDownload>
        <Button type="button" variant="outline" disabled={csv.isPending} onClick={() => csv.mutate()}><Download />Download the energies and volumes (CSV)</Button>
      </div>
      <ErrorNote error={csv.error} />
      <SetMethods comparison={comparison} />
    </Panel>
  );
}
