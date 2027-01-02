// The band structure and the density of states of a periodic result, with energies relative to the
// valence-band maximum. The researcher moves the pointer over a chart, or focuses it and uses the
// arrow keys, and the workbench shows the values there.
import { useId, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from "react";
import { Hint } from "@/components/app/layout";
import { Input } from "@/components/ui/input";
import type { BandPath, Dos } from "../api/types";
import { niceTicks, niceTop, tickLabel, useMeasuredWidth } from "../ui/chart";
import { bandLines, labelRows, pathTicks, shiftedDos, type BandLine } from "./periodic";

const H = 380;
const PAD = { left: 60, right: 16, top: 14, bottom: 46 };
/** The energies the charts start with, in eV about the valence-band maximum. */
const WINDOW = { from: -12, to: 8 };
const minus = (text: string) => text.replace("-", "−");
const ev = (x: number) => `${minus(x.toFixed(2))} eV`;

/** The typed energy window; null while it is not a range. */
function useWindow(): [{ from: number; to: number }, ReactNode] {
  const [from, setFrom] = useState(String(WINDOW.from));
  const [to, setTo] = useState(String(WINDOW.to));
  const id = useId();
  const range = { from: Number(from), to: Number(to) };
  const valid = from.trim() !== "" && to.trim() !== "" && Number.isFinite(range.from) && Number.isFinite(range.to) && range.to - range.from >= 0.5;
  return [valid ? range : WINDOW, (
    <div className="my-2 flex flex-wrap items-center gap-2">
      <label htmlFor={`${id}-from`}>Energy from</label>
      <Input id={`${id}-from`} value={from} onChange={(e) => setFrom(e.target.value)} inputMode="decimal" className="w-20" aria-invalid={!valid} />
      <label htmlFor={`${id}-to`}>to</label>
      <Input id={`${id}-to`} value={to} onChange={(e) => setTo(e.target.value)} inputMode="decimal" className="w-20" aria-invalid={!valid} />
      <span>eV</span>
      {!valid && <Hint role="status">Give two energies at least 0.5 eV apart.</Hint>}
    </div>)];
}

/** A chart whose crosshair picks one of `count` positions, by pointer or arrow keys. */
function Readout({ label, count, width, height, position, reading, children }: { label: string; count: number; width: number;
  height: number; position: (i: number) => number; reading: (i: number) => string[]; children: ReactNode }) {
  const [active, setActive] = useState<number | null>(null);
  const pointer = (e: PointerEvent<HTMLDivElement>) => {
    const box = e.currentTarget.getBoundingClientRect();
    if (box.width === 0) return;
    const x = ((e.clientX - box.left) / box.width) * width;
    let best = 0;
    for (let i = 1; i < count; i++) if (Math.abs(position(i) - x) < Math.abs(position(best) - x)) best = i;
    setActive(best);
  };
  const keys = (e: KeyboardEvent) => {
    const step = e.shiftKey ? 10 : 1;
    const moves: Record<string, (i: number) => number> = { ArrowLeft: (i) => i - step, ArrowRight: (i) => i + step, Home: () => 0, End: () => count - 1 };
    if (!moves[e.key]) return;
    e.preventDefault();
    setActive((i) => Math.min(count - 1, Math.max(0, moves[e.key]!(i ?? 0))));
  };
  const x = active === null ? 0 : position(active);
  const lines = active === null ? [] : reading(active);
  return (
    <div role="group" tabIndex={0} className="spectrum-chart" onPointerMove={pointer} onPointerDown={pointer} onKeyDown={keys}
      onBlur={() => setActive(null)} onPointerLeave={(e) => { if (document.activeElement !== e.currentTarget) setActive(null); }}
      aria-label={`${label}. Move the pointer over the chart, or use the Left and Right arrow keys, to read its values.`}>
      {children}
      {active !== null && (<>
        <svg className="crosshair-layer" viewBox={`0 0 ${width} ${height}`} aria-hidden="true">
          <line className="crosshair" x1={x} x2={x} y1={PAD.top} y2={height - PAD.bottom} /></svg>
        <div className="spectrum-tooltip" aria-hidden="true" style={{ top: `${(PAD.top / height) * 100}%`,
          ...(x > width * 0.6 ? { right: `${100 - (x / width) * 100}%` } : { left: `${(x / width) * 100}%` }) }}>
          {lines.map((l) => <div key={l}>{l}</div>)}</div>
      </>)}
      <div role="status" className="sr-only">{lines.join(". ")}</div>
    </div>
  );
}

export function BandsChart({ bands, vbm, method }: { bands: BandPath; vbm: number; method: string }) {
  const [box, W] = useMeasuredWidth();
  const [range, controls] = useWindow();
  const clip = useId();
  const lines = bandLines(bands, vbm);
  const magnetic = lines.some((l) => l.spin !== null);
  // Without spins the colour tells valence from conduction bands; with them it tells the spin.
  const style = (l: BandLine) => (l.spin ? (l.spin === "up" ? "series-0" : "conduction") : l.occupied ? "series-0" : "conduction");
  const ticks = pathTicks(bands);
  const end = bands.distances[bands.distances.length - 1] ?? 1;
  const sx = (d: number) => PAD.left + (d / (end || 1)) * (W - PAD.left - PAD.right);
  const rows = labelRows(ticks.map((t) => ({ x: sx(t.at), label: t.label })));
  const sy = (e: number) => PAD.top + ((range.to - e) / (range.to - range.from)) * (H - PAD.top - PAD.bottom);
  const at = (i: number) => {
    const label = ticks.find((t) => Math.abs(t.at - bands.distances[i]!) < 1e-6)?.label;
    return [label ? `At ${label}` : `${bands.distances[i]!.toFixed(2)} Å⁻¹ along the path`,
      ...(magnetic ? ["up", "down"] as const : [null]).flatMap((spin) => {
        const own = lines.filter((l) => l.spin === spin).map((l) => ({ e: l.energies[i]!, occupied: l.occupied }));
        const top = Math.max(...own.filter((x) => x.occupied).map((x) => x.e));
        const bottom = Math.min(...own.filter((x) => !x.occupied).map((x) => x.e));
        const which = spin ? `spin ${spin}: ` : "";
        return [...(Number.isFinite(top) ? [`${which}highest valence band ${ev(top)}`] : []), ...(Number.isFinite(bottom) ? [`${which}lowest conduction band ${ev(bottom)}`] : [])];
      })];
  };
  return (
    <div ref={box} className="spectrum my-2">
      {controls}
      <Readout label={`${method} band structure along ${ticks.map((t) => t.label).join(", ")}`} count={bands.distances.length} width={W} height={H}
        position={(i) => sx(bands.distances[i]!)} reading={at}>
        <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" data-testid="bands-chart"
          aria-label={`${method} band structure: ${lines.length} bands along ${ticks.map((t) => t.label).join(", ")}`}>
          <clipPath id={clip}><rect x={PAD.left} y={PAD.top} width={W - PAD.left - PAD.right} height={H - PAD.top - PAD.bottom} /></clipPath>
          {niceTicks(range.from, range.to, 8).map((t) => (
            <g key={t}><line className="grid" x1={PAD.left} x2={W - PAD.right} y1={sy(t)} y2={sy(t)} />
              <text className="tick" x={PAD.left - 7} y={sy(t) + 4} textAnchor="end">{minus(tickLabel(t))}</text></g>))}
          {ticks.map((t, i) => (
            <g key={t.at} data-testid="path-tick"><line className="axis" x1={sx(t.at)} x2={sx(t.at)} y1={PAD.top} y2={H - PAD.bottom} />
              <text className="tick" x={sx(t.at)} y={H - PAD.bottom + 18 + 14 * rows[i]!} textAnchor="middle">{t.label}</text></g>))}
          <g clipPath={`url(#${clip})`}>
            {lines.map((l, n) => (
              <polyline key={n} className={`line ${style(l)}`}
                points={l.energies.map((e, i) => `${sx(bands.distances[i]!)},${sy(e)}`).join(" ")} />))}
          </g>
          <line className="vbm-line" x1={PAD.left} x2={W - PAD.right} y1={sy(0)} y2={sy(0)} />
          <text className="tick" x={14} y={H / 2} transform={`rotate(-90 14 ${H / 2})`} textAnchor="middle">E − E(VBM) (eV)</text>
        </svg>
      </Readout>
      <p className="mt-1 flex flex-wrap gap-4 text-xs text-muted-foreground">
        <LegendLine className="series-0">{magnetic ? "Spin-up bands" : "Valence bands"}</LegendLine><LegendLine className="conduction">{magnetic ? "Spin-down bands" : "Conduction bands"}</LegendLine>
        <span>0 eV is the valence-band maximum on the k-mesh.</span></p>
    </div>
  );
}

function LegendLine({ className, children }: { className: string; children: ReactNode }) {
  return <span className="inline-flex items-center gap-1.5"><svg width="26" height="8" aria-hidden="true" className="spectrum-key">
    <line className={`line ${className}`} x1="0" x2="26" y1="4" y2="4" /></svg>{children}</span>;
}

/** The elements drawn as their own curves; the CSV file holds every element. */
const SHOWN_ELEMENTS = 3;

export function DosChart({ dos, vbm, method }: { dos: Dos; vbm: number; method: string }) {
  const [box, W] = useMeasuredWidth();
  const [range, controls] = useWindow();
  const clip = useId();
  const d = shiftedDos(dos, vbm);
  const inside = d.energies.map((e, i) => ({ e, i })).filter(({ e }) => e >= range.from && e <= range.to).map(({ i }) => i);
  // A magnetic crystal has its spin-up states above zero and its spin-down states below.
  const spins = dos.spin_up && dos.spin_down ? { up: dos.spin_up, down: dos.spin_down } : null;
  const top = niceTop(Math.max(0.1, ...(spins ? [spins.up.total, spins.down.total] : [d.total]).flatMap((c) => inside.map((i) => c[i]!))) * 1.04, 5);
  const sx = (e: number) => PAD.left + ((e - range.from) / (range.to - range.from)) * (W - PAD.left - PAD.right);
  const sy = (v: number) => spins ? PAD.top + ((top - v) / (2 * top)) * (H - PAD.top - PAD.bottom) : H - PAD.bottom - (v / top) * (H - PAD.top - PAD.bottom);
  const curves = [{ name: "Total", values: d.total, up: spins?.up.total, down: spins?.down.total, className: "series-0" },
    ...(d.elements.length > 1 ? d.elements.slice(0, SHOWN_ELEMENTS).map((e, i) => ({ ...e, up: spins?.up.per_element[e.name], down: spins?.down.per_element[e.name],
      className: `series-${i + 1}` })) : [])];
  const points = (values: number[]) => inside.map((i) => `${sx(d.energies[i]!)},${sy(values[i]!)}`).join(" ");
  return (
    <div ref={box} className="spectrum my-2">
      {controls}
      <Readout label={`${method} density of states`} count={inside.length} width={W} height={H} position={(k) => sx(d.energies[inside[k]!]!)}
        reading={(k) => [ev(d.energies[inside[k]!]!), ...curves.map((c) => {
          const at = inside[k]!;
          return spins ? `${c.name}: spin up ${c.up![at]!.toFixed(2)}, spin down ${c.down![at]!.toFixed(2)} states/eV` : `${c.name}: ${c.values[at]!.toFixed(2)} states/eV`;
        })]}>
        <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" data-testid="dos-chart"
          aria-label={`${method} density of states from ${range.from} to ${range.to} eV about the valence-band maximum: ${curves.map((c) => c.name).join(", ")}`}>
          <clipPath id={clip}><rect x={PAD.left} y={PAD.top} width={W - PAD.left - PAD.right} height={H - PAD.top - PAD.bottom} /></clipPath>
          {niceTicks(spins ? -top : 0, top, 5).map((t) => (
            <g key={t}><line className="grid" x1={PAD.left} x2={W - PAD.right} y1={sy(t)} y2={sy(t)} />
              <text className="tick" x={PAD.left - 7} y={sy(t) + 4} textAnchor="end">{tickLabel(Math.abs(t))}</text></g>))}
          {niceTicks(range.from, range.to, 8).map((t) => (
            <text key={t} className="tick" x={sx(t)} y={H - PAD.bottom + 18} textAnchor="middle">{minus(tickLabel(t))}</text>))}
          <line className="axis" x1={PAD.left} x2={W - PAD.right} y1={sy(0)} y2={sy(0)} />
          {range.from < 0 && range.to > 0 && <line className="vbm-line" x1={sx(0)} x2={sx(0)} y1={PAD.top} y2={H - PAD.bottom} />}
          <g clipPath={`url(#${clip})`}>{curves.flatMap((c) => (spins ? [c.up!, c.down!.map((v) => -v)] : [c.values]).map((values, s) => (
            <polyline key={`${c.name}-${s}`} className={`line ${c.className}`} points={points(values)} />)))}</g>
          <text className="tick" x={(PAD.left + W - PAD.right) / 2} y={H - 8} textAnchor="middle">E − E(VBM) (eV)</text>
          <text className="tick" x={14} y={H / 2} transform={`rotate(-90 14 ${H / 2})`} textAnchor="middle">States per eV and cell</text>
        </svg>
      </Readout>
      <p className="mt-1 flex flex-wrap gap-4 text-xs text-muted-foreground">
        {curves.map((c) => <LegendLine key={c.name} className={c.className}>{c.name}</LegendLine>)}
        {d.elements.length > SHOWN_ELEMENTS && <span>The CSV file holds all {d.elements.length} elements.</span>}
        {spins && <span>Spin up is above the axis and spin down below it.</span>}
        <span>Gaussian broadening of {dos.broadening_ev} eV{curves.length > 1 ? "; element shares by Mulliken projection" : ""}.</span></p>
    </div>
  );
}
