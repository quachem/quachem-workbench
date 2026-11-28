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
const STRONG_FRACTION = 0.05;
export const BEST_MARGIN = 0.1;

export const PEAK_EXPLANATION = "Peak-list score: 1 means every measured peak has a strong predicted band within a few " +
  "cm⁻¹ and every strong predicted band has a measured peak; 0 means no measured peak is within 60 cm⁻¹ of a strong " +
  "predicted band. A strong band has at least 5% of the intensity of the molecule's strongest band between 400 and 4000 cm⁻¹.";
export const TRACE_EXPLANATION = "Spectrum score: the cosine similarity of the predicted and measured curves, each " +
  "scaled to 0–1 over the range they share; 1 means the two curves have the same shape.";
export const COMMON_EXPLANATION = "Scores from a peak list and from a spectrum file are not on one scale, so compare " +
  "scores of one kind only. Unscaled harmonic frequencies lie above the measured bands and lower the score; a " +
  "published scale factor for the method gives a fairer comparison.";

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

/** The strong bands: scaled real modes in 400-4000 cm-1 with at least 5% of the strongest one's intensity. */
export function strongBands(modes: readonly [number, number][], factor: number): number[] {
  const inside = modes.map((_, m) => m).filter((m) => modes[m]![0] > 0 && modes[m]![0] * factor >= GRID_FROM && modes[m]![0] * factor <= GRID_TO);
  const strongest = Math.max(0, ...inside.map((m) => modes[m]![1]));
  return strongest <= 0 ? [] : inside.filter((m) => modes[m]![1] >= STRONG_FRACTION * strongest);
}

function peakScore(modes: readonly [number, number][], factor: number, peaks: readonly number[]): number {
  const strong = strongBands(modes, factor);
  const candidates: [number, number, number, number][] = [];
  peaks.forEach((p, k) => strong.forEach((m) => {
    const d = modes[m]![0] * factor - p;
    if (Math.abs(d) <= PAIR_WINDOW) candidates.push([Math.abs(d), k, m, d]);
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
  return diffs.length / peaks.length * diffs.length / strong.length * Math.exp(-mean / PAIR_SCALE);
}

/** The key of the highest score when it is above 0 and leads the next by BEST_MARGIN. */
export function bestMatch(scores: readonly [string, number | null][]): string | null {
  const ranked = scores.filter(([, s]) => s !== null).map(([k, s]) => [k, s!] as const).sort((a, b) => b[1] - a[1]);
  if (ranked.length === 0 || ranked[0]![1] <= 0) return null;
  if (ranked.length > 1 && ranked[0]![1] - ranked[1]![1] < BEST_MARGIN - 1e-12) return null;
  return ranked[0]![0];
}

/** The score, 0 to 1, of the predicted modes ([harmonic cm-1, km/mol]) against a measurement. */
export function matchScore(modes: readonly [number, number][], factor: number, fwhm: number,
                           measured: MeasuredInput): number {
  return "trace" in measured ? traceScore(modes, factor, fwhm, measured.trace) : peakScore(modes, factor, measured.peaks);
}
