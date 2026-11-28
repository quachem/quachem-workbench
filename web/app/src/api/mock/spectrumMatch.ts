// The mock API's copy of the service's spectrum match score (src/qchem_workbench/core/
// spectrum_match.py), so the set page can be developed and tested without the service. The
// tests of both copies check the same literal cases. The method is provisional
// (docs/decisions.md, "Spectrum match score (provisional)").
import type { TraceKind } from "../../chem/spectrum";

const GRID_FROM = 400;
const GRID_TO = 4000;
const GRID_STEP = 2;
const PAIR_WINDOW = 60;
const PAIR_SCALE = 30;
const MIN_INTENSITY = 1;

export const SPECTRUM_MATCH_NOTE = "A match score compares the shapes of the predicted and measured spectra; it suggests which candidate fits best and does not prove the structure. The method is provisional.";

export type MeasuredInput = { trace: { x: number[]; y: number[]; kind: TraceKind } } | { peaks: number[] };

/** The broadened spectrum at each x; imaginary modes (negative frequencies) are left out. */
export function predictedCurve(modes: readonly [number, number][], factor: number, fwhm: number,
                               x: readonly number[]): number[] {
  const half2 = (fwhm / 2) ** 2;
  const real = modes.filter(([f]) => f > 0).map(([f, i]) => [f * factor, i] as const);
  return x.map((v) => real.reduce((sum, [c, i]) => sum + i * half2 / ((v - c) ** 2 + half2), 0));
}

function unitRange(values: number[]): number[] {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo;
  return span === 0 ? values.map(() => 0) : values.map((v) => (v - lo) / span);
}

function traceScore(modes: readonly [number, number][], factor: number, fwhm: number,
                    trace: { x: number[]; y: number[]; kind: TraceKind }): number {
  const rows = trace.x.map((x, i) => [x, trace.y[i]!] as const).sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  const xs = rows.map((r) => r[0]);
  const ys = rows.map((r) => r[1]);
  const points: number[] = [];
  for (let i = 0; GRID_FROM + GRID_STEP * i <= GRID_TO; i++) {
    const p = GRID_FROM + GRID_STEP * i;
    if (p >= xs[0]! && p <= xs.at(-1)!) points.push(p);
  }
  if (points.length < 2) {
    throw new Error(`the measured spectrum (${xs[0]} to ${xs.at(-1)} cm-1) does not cover the compared range of 400 to 4000 cm-1`);
  }
  let j = 0;
  const interpolated = points.map((p) => {
    while (j < xs.length - 2 && xs[j + 1]! < p) j++;
    const [x0, x1, y0, y1] = [xs[j]!, xs[j + 1]!, ys[j]!, ys[j + 1]!];
    return x1 === x0 ? y0 : y0 + (y1 - y0) * (p - x0) / (x1 - x0);
  });
  let measured = unitRange(interpolated);
  if (trace.kind === "transmittance") measured = measured.map((v) => 1 - v);
  const predicted = unitRange(predictedCurve(modes, factor, fwhm, points));
  const dot = measured.reduce((s, a, i) => s + a * predicted[i]!, 0);
  const norms = Math.hypot(...measured) * Math.hypot(...predicted);
  return norms === 0 ? 0 : Math.min(1, Math.max(0, dot / norms));
}

function peakScore(modes: readonly [number, number][], factor: number, peaks: readonly number[]): number {
  const candidates: [number, number, number, number][] = [];
  peaks.forEach((p, k) => modes.forEach(([f, i], m) => {
    const d = f * factor - p;
    if (f > 0 && i >= MIN_INTENSITY && Math.abs(d) <= PAIR_WINDOW) candidates.push([Math.abs(d), k, m, d]);
  }));
  candidates.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
  const usedPeaks = new Set<number>();
  const usedModes = new Set<number>();
  const diffs: number[] = [];
  for (const [, k, m, d] of candidates) {
    if (usedPeaks.has(k) || usedModes.has(m)) continue;
    usedPeaks.add(k);
    usedModes.add(m);
    diffs.push(d);
  }
  if (diffs.length === 0) return 0;
  const mean = diffs.reduce((s, d) => s + Math.abs(d), 0) / diffs.length;
  return diffs.length / peaks.length * Math.exp(-mean / PAIR_SCALE);
}

/** The score, 0 to 1, of the predicted modes ([harmonic cm-1, km/mol]) against a measurement. */
export function matchScore(modes: readonly [number, number][], factor: number, fwhm: number,
                           measured: MeasuredInput): number {
  return "trace" in measured ? traceScore(modes, factor, fwhm, measured.trace) : peakScore(modes, factor, measured.peaks);
}
