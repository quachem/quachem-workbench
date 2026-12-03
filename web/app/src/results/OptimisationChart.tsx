// The energy at each optimisation step, relative to the first step, in kJ/mol. A point marks each
// step. The researcher moves the pointer over the chart, or focuses it and uses the arrow keys, and
// the workbench marks the nearest step and shows its exact energy, as the spectrum charts do.
import { useEffect, useState, type KeyboardEvent, type PointerEvent } from "react";
import { niceStep, niceTicks, tickLabel, useMeasuredWidth } from "../ui/chart";
import { kjMol, relativeKjMol } from "./optimisation";
import { ANNOUNCE_PAUSE_MS } from "./SpectrumHover";

const H = 240;
const PAD = { left: 64, right: 16, top: 14, bottom: 46 };
/** The first and last points sit this far inside the axes, so neither lands on an axis line. */
const INSET = 14;

/** Whole-number step ticks: every step when there are few, otherwise a round interval. */
function stepTicks(first: number, last: number): number[] {
  const every = Math.max(1, Math.round(niceStep(last - first, 6)));
  const out: number[] = [];
  for (let s = Math.ceil(first / every) * every; s <= last; s += every) out.push(s);
  if (out[0] !== first && (out[0] ?? Infinity) - first >= every / 2) out.unshift(first);
  return out;
}

/** The chart's label for screen readers: every value when there are few steps, else the overall change. */
export function chartLabel(firstStep: number, relative: readonly number[]): string {
  const head = `Energy at each optimisation step, relative to step ${firstStep}, in kJ/mol`;
  if (relative.length <= 10) {
    return `${head}: ${relative.map((v, i) => `step ${firstStep + i}, ${kjMol(v)}`).join("; ")}.`;
  }
  return `${head}: ${relative.length} steps, ending at ${kjMol(relative[relative.length - 1]!)}.`;
}

export function OptimisationChart({ energiesHartree, firstStep = 1 }: {
  energiesHartree: readonly number[];
  /** The step number of the first energy: 1 unless older steps were left out. */
  firstStep?: number;
}) {
  const [box, W] = useMeasuredWidth(520, 280);
  const [active, setActive] = useState<number | null>(null);
  const [announced, setAnnounced] = useState("");
  const relative = relativeKjMol(energiesHartree);
  const n = relative.length;
  const lastStep = firstStep + n - 1;
  const reading = active === null ? null : [`Step ${firstStep + active}`,
    `${kjMol(relative[active]!)} kJ/mol relative to step ${firstStep}`,
    `${energiesHartree[active]!.toFixed(6)} hartree`];
  const spoken = reading ? reading.join(". ") : "";
  useEffect(() => {
    if (spoken === "") { setAnnounced(""); return; }
    const timer = setTimeout(() => setAnnounced(spoken), ANNOUNCE_PAUSE_MS);
    return () => clearTimeout(timer);
  }, [spoken]);
  if (n < 2) return null;

  const low = Math.min(...relative, 0);
  const high = Math.max(...relative, 0);
  const pad = high === low ? 1 : (high - low) * 0.08;
  // A tick at 0 can come out as 1e-17 from the floating-point steps; it is drawn as 0.
  const yTicks = niceTicks(low - pad, high + pad, 5).map((t) => (Math.abs(t) < (high - low + pad) * 1e-9 ? 0 : t));
  const yFrom = Math.min(low - pad, yTicks[0] ?? low);
  const yTo = Math.max(high + pad, yTicks[yTicks.length - 1] ?? high);
  const plotW = W - PAD.left - PAD.right;
  const plotH = H - PAD.top - PAD.bottom;
  const runW = plotW - 2 * INSET;
  const sx = (step: number) => PAD.left + INSET + ((step - firstStep) / (lastStep - firstStep)) * runW;
  const sy = (v: number) => PAD.top + ((yTo - v) / (yTo - yFrom)) * plotH;
  const points = relative.map((v, i) => `${sx(firstStep + i)},${sy(v)}`).join(" ");

  const pointer = (e: PointerEvent<HTMLDivElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width === 0) return;
    const x = ((e.clientX - rect.left) / rect.width) * W;
    if (x < PAD.left - 12 || x > W - PAD.right + 12) { setActive(null); return; }
    const i = Math.round(((x - PAD.left - INSET) / runW) * (n - 1));
    setActive(Math.min(n - 1, Math.max(0, i)));
  };
  const keys = (e: KeyboardEvent) => {
    const moves: Record<string, (i: number) => number> = { ArrowLeft: (i) => i - 1, ArrowRight: (i) => i + 1,
      Home: () => 0, End: () => n - 1 };
    const move = moves[e.key];
    if (!move) return;
    e.preventDefault();
    setActive((i) => Math.min(n - 1, Math.max(0, move(i ?? 0))));
  };

  const x = active === null ? 0 : sx(firstStep + active);
  const flip = x > W * 0.6;
  return (
    <div ref={box} className="spectrum my-2 max-w-xl">
      <div role="group" tabIndex={0} className="spectrum-chart"
        aria-label="Optimisation energy chart. Move the pointer over the chart, or use the Left and Right arrow keys, to read each step's energy; the Home and End keys go to the first and last step."
        onPointerMove={pointer} onPointerDown={pointer} onKeyDown={keys}
        onFocus={() => setActive((i) => i ?? n - 1)} onBlur={() => setActive(null)}
        onPointerLeave={(e) => { if (document.activeElement !== e.currentTarget) setActive(null); }}>
        <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={chartLabel(firstStep, relative)}
          data-testid="optimisation-chart">
          {yTicks.map((t) => (
            <g key={t}>
              <line className="grid" x1={PAD.left} x2={W - PAD.right} y1={sy(t)} y2={sy(t)} />
              <text className="tick" x={PAD.left - 7} y={sy(t) + 4} textAnchor="end">{t === 0 ? "0" : tickLabel(t).replace("-", "−")}</text>
            </g>
          ))}
          <line className="axis" x1={PAD.left} y1={H - PAD.bottom} x2={W - PAD.right} y2={H - PAD.bottom} />
          <line className="axis" x1={PAD.left} y1={PAD.top} x2={PAD.left} y2={H - PAD.bottom} />
          {stepTicks(firstStep, lastStep).map((s) => (
            <text key={s} className="tick" x={sx(s)} y={H - PAD.bottom + 16} textAnchor="middle">{s}</text>
          ))}
          <text className="tick" x={PAD.left + plotW / 2} y={H - 8} textAnchor="middle">Optimisation step</text>
          <text className="tick" x={14} y={PAD.top + plotH / 2} transform={`rotate(-90 14 ${PAD.top + plotH / 2})`}
            textAnchor="middle">{`Energy vs step ${firstStep} (kJ/mol)`}</text>
          <polyline className="curve" points={points} />
          {relative.map((v, i) => (
            <circle key={i} className={i === active ? "step-point active" : "step-point"} cx={sx(firstStep + i)} cy={sy(v)}
              r={i === active ? 5 : n > 40 ? 2 : 3.5} />
          ))}
        </svg>
        {reading !== null && (
          <>
            <svg className="crosshair-layer" viewBox={`0 0 ${W} ${H}`} aria-hidden="true">
              <line className="crosshair" x1={x} x2={x} y1={PAD.top} y2={H - PAD.bottom} />
            </svg>
            <div className="spectrum-tooltip" aria-hidden="true"
              style={{ top: `${(PAD.top / H) * 100}%`, ...(flip ? { right: `${100 - (x / W) * 100}%` } : { left: `${(x / W) * 100}%` }) }}>
              {reading.map((l) => <div key={l}>{l}</div>)}
            </div>
          </>
        )}
        <div role="status" className="sr-only">{announced}</div>
      </div>
    </div>
  );
}
