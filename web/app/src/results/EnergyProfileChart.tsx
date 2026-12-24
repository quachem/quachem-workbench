// The energy along one coordinate, as the reaction path and the relaxed scan show it: labelled axes
// with units, a mark at every point, a hollow mark where the point did not converge, and a ring round
// the chosen point. A click chooses the nearest point; the slider or the table beside the chart does
// the same from the keyboard, and gives every value as text.
import type { MouseEvent } from "react";
import { niceTicks, tickLabel, useMeasuredWidth } from "../ui/chart";

const H = 260;
const PAD = { left: 64, right: 16, top: 14, bottom: 46 };
const INSET = 12;

/** `y` is null for a point without an energy, which the chart leaves out. */
export interface ProfilePoint { x: number; y: number | null; converged: boolean }

/** A relative energy to one decimal, with a true minus sign and no negative zero. */
export function kjText(kj: number): string {
  return kj.toFixed(1).replace(/^-(0\.0)$/, "$1").replace("-", "−");
}

export function EnergyProfileChart({ points, chosen, onChoose, xLabel, yLabel, label }: {
  points: readonly ProfilePoint[]; chosen: number | null; onChoose: (index: number) => void;
  xLabel: string; yLabel: string; label: string;
}) {
  const [box, W] = useMeasuredWidth(520, 280);
  const drawn = points.flatMap((p, index) => (p.y === null ? [] : [{ x: p.x, y: p.y, converged: p.converged, index }])).sort((a, b) => a.x - b.x);
  if (drawn.length < 2) return null;
  const [x0, x1] = [drawn[0]!.x, drawn[drawn.length - 1]!.x];
  const [low, high] = [Math.min(0, ...drawn.map((p) => p.y)), Math.max(0, ...drawn.map((p) => p.y))];
  const pad = high === low ? 1 : (high - low) * 0.06;
  const [yFrom, yTo] = [low - pad, high + pad];
  const right = W - PAD.right;
  const bottom = H - PAD.bottom;
  const sx = (v: number) => PAD.left + INSET + ((v - x0) / (x1 - x0 || 1)) * (right - PAD.left - 2 * INSET);
  const sy = (v: number) => PAD.top + ((yTo - v) / (yTo - yFrom)) * (bottom - PAD.top);
  const zero = (t: number, span: number) => (Math.abs(t) < span * 1e-9 ? 0 : t);
  const text = (t: number) => tickLabel(t).replace("-", "−");
  const middle = PAD.top + (bottom - PAD.top) / 2;
  const choose = (e: MouseEvent<SVGSVGElement>) => {
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width === 0) return;
    const x = ((e.clientX - rect.left) / rect.width) * W;
    onChoose(drawn.reduce((best, p) => (Math.abs(sx(p.x) - x) < Math.abs(sx(best.x) - x) ? p : best)).index);
  };
  return (
    <div ref={box} className="spectrum my-2 max-w-2xl">
      <svg viewBox={`0 0 ${W} ${H}`} width={W} height={H} role="img" aria-label={label} onClick={choose} className="cursor-pointer">
        {niceTicks(yFrom, yTo, 5).map((t) => zero(t, yTo - yFrom)).map((t) => (
          <g key={t}>
            <line className="grid" x1={PAD.left} x2={right} y1={sy(t)} y2={sy(t)} />
            <text className="tick" x={PAD.left - 7} y={sy(t) + 4} textAnchor="end">{text(t)}</text>
          </g>
        ))}
        <line className="axis" x1={PAD.left} x2={right} y1={bottom} y2={bottom} />
        <line className="axis" x1={PAD.left} x2={PAD.left} y1={PAD.top} y2={bottom} />
        {niceTicks(x0, x1, Math.max(3, Math.round(W / 100))).map((t) => zero(t, x1 - x0)).map((t) => (
          <g key={t}>
            <line className="axis" x1={sx(t)} x2={sx(t)} y1={bottom} y2={bottom + 4} />
            <text className="tick" x={sx(t)} y={bottom + 17} textAnchor="middle">{text(t)}</text>
          </g>
        ))}
        <text className="tick" x={(PAD.left + right) / 2} y={H - 7} textAnchor="middle">{xLabel}</text>
        <text className="tick" x={14} y={middle} transform={`rotate(-90 14 ${middle})`} textAnchor="middle">{yLabel}</text>
        <polyline className="curve" points={drawn.map((p) => `${sx(p.x)},${sy(p.y)}`).join(" ")} />
        {drawn.map((p) => (
          <circle key={p.index} cx={sx(p.x)} cy={sy(p.y)} r={drawn.length > 40 ? 2 : 3.5} data-converged={p.converged}
            className={p.converged ? "step-point" : "fill-surface stroke-brand"} strokeWidth={p.converged ? undefined : 1.5} />
        ))}
        {drawn.filter((p) => p.index === chosen).map((p) => (
          <circle key="chosen" cx={sx(p.x)} cy={sy(p.y)} r={8} fill="none" className="stroke-foreground" strokeWidth={2} />
        ))}
      </svg>
    </div>
  );
}
