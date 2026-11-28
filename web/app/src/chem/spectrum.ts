// The predicted IR spectrum and its comparison with measured peaks (spec section 2, job 1).
//
// Display defaults, provisional until the chemist collaborator's review:
// - The scale factor starts as the workbench's own fitted factor for the method when validation
//   tier C fitted one on the result's engine image, otherwise as a published factor for the
//   method with its source (GET /jobs/{job_id}/scale-factors, core/scale_factors.py), and
//   otherwise as 1 (unscaled). The researcher can type any factor; the export states which
//   factor was used.
// - Each mode is broadened with a Lorentzian of 10 cm-1 full width at half maximum, a
//   workbench display choice. Peak heights equal the computed intensities, so the curve's
//   height at an isolated mode reads in km/mol.
export const DEFAULT_SCALE_FACTOR = 1;
export const DEFAULT_FWHM_CM1 = 10;
export const DISPLAY_DEFAULTS_SOURCE =
  "The workbench chose the 10 cm⁻¹ line width for display; it is provisional until a chemist reviews it. " +
  "The workbench's own scale factor for each method comes from its validation suite.";

export interface Mode {
  /** 1-based mode number in the order the engine reported them. */
  number: number;
  harmonic: number; // cm-1; negative for an imaginary mode
  scaled: number; // cm-1
  intensity: number; // km/mol
  imaginary: boolean;
}

export function scaleModes(frequencies: readonly number[], intensities: readonly number[],
                           factor: number): Mode[] {
  if (frequencies.length !== intensities.length) {
    throw new Error(`${frequencies.length} frequencies but ${intensities.length} intensities`);
  }
  if (!(factor > 0)) {
    throw new Error("the scale factor must be a positive number");
  }
  return frequencies.map((f, i) => ({ number: i + 1, harmonic: f, scaled: f * factor,
    intensity: intensities[i]!, imaginary: f < 0 }));
}

/** The broadened spectrum on a grid from `from` to `to` (cm-1), imaginary modes left out. */
export function broadened(modes: readonly Mode[], fwhm: number, from: number, to: number,
                          step = 2): { x: number[]; y: number[] } {
  if (!(fwhm > 0)) throw new Error("the line width must be a positive number");
  const half = fwhm / 2;
  const real = modes.filter((m) => !m.imaginary);
  const x: number[] = [];
  const y: number[] = [];
  for (let v = from; v <= to + 1e-9; v += step) {
    let sum = 0;
    for (const m of real) {
      const d = v - m.scaled;
      sum += m.intensity * (half * half) / (d * d + half * half);
    }
    x.push(v);
    y.push(sum);
  }
  return { x, y };
}

/** How strong a measured band is, in the letters of an IR peak table: very strong to very weak, or broad. */
export type PeakIntensity = "vs" | "s" | "m" | "w" | "vw" | "br";

export interface MeasuredPeak {
  wavenumber: number;
  label: string;
  intensity?: PeakIntensity | null;
}

/** What the IR chart shows at a wavenumber: the curve's height there, and the band and measured peak near it. */
export interface PointReading {
  wavenumber: number;
  /** The broadened curve's value at the wavenumber, interpolated linearly between its points. */
  intensity: number;
  /** The strongest scaled real mode within the tolerance, or null. */
  mode: Mode | null;
  /** The nearest measured peak within the tolerance, or null. */
  peak: MeasuredPeak | null;
}

/** Read the chart at `wavenumber` (cm-1): the curve's value, and the mode and measured peak within `tolerance` cm-1. */
export function nearestAt(wavenumber: number, modes: readonly Mode[], peaks: readonly MeasuredPeak[],
                          curve: { x: readonly number[]; y: readonly number[] }, tolerance = 15): PointReading {
  let mode: Mode | null = null;
  for (const m of modes) {
    if (m.imaginary || Math.abs(m.scaled - wavenumber) > tolerance) continue;
    if (mode === null || m.intensity > mode.intensity) mode = m;
  }
  let peak: MeasuredPeak | null = null;
  for (const p of peaks) {
    const d = Math.abs(p.wavenumber - wavenumber);
    if (d <= tolerance && (peak === null || d < Math.abs(peak.wavenumber - wavenumber))) peak = p;
  }
  return { wavenumber, intensity: interpolate(curve, wavenumber), mode, peak };
}

function interpolate({ x, y }: { x: readonly number[]; y: readonly number[] }, at: number): number {
  if (x.length === 0) return 0;
  if (at <= x[0]!) return y[0]!;
  if (at >= x.at(-1)!) return y.at(-1)!;
  let i = 1;
  while (x[i]! < at) i++;
  const [x0, x1, y0, y1] = [x[i - 1]!, x[i]!, y[i - 1]!, y[i]!];
  return x1 === x0 ? y0 : y0 + (y1 - y0) * (at - x0) / (x1 - x0);
}

const INTENSITY = /^(vs|vw|br|s|m|w)(?=$|[\s,;])[\s,;]*(.*)$/i;

/**
 * Read measured peaks, one per line: a wavenumber in cm-1, then an optional intensity letter (vs,
 * s, m, w, vw, or br for broad), then an optional label such as "C=O stretch". Commas, tabs and
 * semicolons may separate them. Blank lines and lines starting with # are skipped. The command line
 * reads peak lists the same way (src/qchem_workbench/chem/measured.py, read_peak_entries), and
 * tests/fixtures/measured-peaks.json holds the cases both are tested with.
 */
export function parsePeakList(text: string): { peaks: MeasuredPeak[]; problems: string[] } {
  const peaks: MeasuredPeak[] = [];
  const problems: string[] = [];
  text.split(/\r?\n/).forEach((raw, index) => {
    const line = raw.trim();
    if (line === "" || line.startsWith("#")) return;
    const match = /^([0-9]+(?:\.[0-9]+)?)\s*(?:cm-1|cm⁻¹)?\s*[,;\t]?\s*(.*)$/i.exec(line);
    const value = match ? Number(match[1]) : NaN;
    if (!match || !(value > 0 && value < 10000)) {
      problems.push(`line ${index + 1}: "${line}" does not start with a wavenumber in cm-1`);
      return;
    }
    const rest = match[2]!.trim();
    const letter = INTENSITY.exec(rest);
    peaks.push({ wavenumber: value, intensity: letter ? letter[1]!.toLowerCase() as PeakIntensity : null,
      label: (letter ? letter[2]! : rest).trim() });
  });
  return { peaks, problems };
}

export interface PeakMatch {
  measured: MeasuredPeak;
  mode: Mode | null;
  /** Scaled prediction minus measurement, in cm-1. */
  difference: number | null;
  /** "paired": one to one with a strong band; "weak": the nearest mode within 15 cm-1 of a peak left unpaired. */
  kind: "paired" | "weak" | null;
}

// Pairing measured peaks with predicted bands, as the service's spectrum match pairs them
// (src/qchem_workbench/core/spectrum_match.py, strong_bands and pair_peaks); provisional
// (docs/decisions.md, "Spectrum match score (provisional)").
export const PAIR_FROM_CM1 = 400;
export const PAIR_TO_CM1 = 4000;
export const PAIR_WINDOW_CM1 = 60;
export const STRONG_FRACTION = 0.05;
export const WEAK_WINDOW_CM1 = 15;
export const NO_MODE_NEARBY = "none nearby";

/**
 * The indices of the strong bands among [scaled wavenumber, intensity] pairs: real modes between 400
 * and 4000 cm-1 with at least 5% of the intensity of the strongest of them. An imaginary mode has a
 * negative wavenumber and is never strong.
 */
export function strongBandIndices(bands: readonly (readonly [number, number])[]): number[] {
  const inside = bands.map((_, i) => i).filter((i) => bands[i]![0] > 0 && bands[i]![0] >= PAIR_FROM_CM1 && bands[i]![0] <= PAIR_TO_CM1);
  const strongest = Math.max(0, ...inside.map((i) => bands[i]![1]));
  return strongest <= 0 ? [] : inside.filter((i) => bands[i]![1] >= STRONG_FRACTION * strongest);
}

/**
 * Pair measured peaks with strong bands one to one: the closest pair first, each peak and band used
 * once, within 60 cm-1. Returns the band index for each peak, or null.
 */
export function pairPeakIndices(bands: readonly (readonly [number, number])[], peaks: readonly number[]): (number | null)[] {
  const strong = strongBandIndices(bands);
  const candidates: [number, number, number][] = [];
  peaks.forEach((p, k) => strong.forEach((m) => {
    const d = Math.abs(bands[m]![0] - p);
    if (d <= PAIR_WINDOW_CM1) candidates.push([d, k, m]);
  }));
  candidates.sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2]);
  const paired: (number | null)[] = peaks.map(() => null);
  const used = new Set<number>();
  for (const [, k, m] of candidates) {
    if (paired[k] !== null || used.has(m)) continue;
    paired[k] = m;
    used.add(m);
  }
  return paired;
}

/**
 * For each measured peak, the mode the job page's table names: its one-to-one pairing with a strong
 * band ("paired"), or, for a peak left unpaired, the nearest real mode within 15 cm-1 ("weak"), the
 * IR chart's tooltip tolerance; otherwise none. A weak row is not one to one. The service gives the
 * same rows (core/spectrum_match.py, peak_rows); provisional.
 */
export function peakRows(bands: readonly (readonly [number, number])[], peaks: readonly number[]):
  ({ index: number; kind: "paired" | "weak" } | null)[] {
  const paired = pairPeakIndices(bands, peaks);
  return peaks.map((p, k) => {
    if (paired[k] !== null) return { index: paired[k]!, kind: "paired" as const };
    let near: number | null = null;
    bands.forEach(([f], m) => {
      if (f > 0 && Math.abs(f - p) <= WEAK_WINDOW_CM1 && (near === null || Math.abs(f - p) < Math.abs(bands[near]![0] - p))) near = m;
    });
    return near === null ? null : { index: near, kind: "weak" as const };
  });
}

/**
 * Pair each measured peak with a predicted mode as the set page's spectrum match pairs them (one to
 * one with the closest strong band within 60 cm-1), and name the nearest mode within 15 cm-1, marked
 * weak, for a peak left unpaired. The pairing helps the researcher read the chart; the researcher
 * assigns the bands.
 */
export function matchPeaks(measured: readonly MeasuredPeak[], modes: readonly Mode[]): PeakMatch[] {
  const bands = modes.map((m) => [m.imaginary ? -1 : m.scaled, m.intensity] as const);
  const rows = peakRows(bands, measured.map((p) => p.wavenumber));
  return measured.map((peak, k) => {
    const row = rows[k];
    const mode = row ? modes[row.index]! : null;
    return { measured: peak, mode, difference: mode ? mode.scaled - peak.wavenumber : null, kind: row?.kind ?? null };
  });
}

export type TraceKind = "absorbance" | "transmittance";

/**
 * Read a measured spectrum exported as two columns (wavenumber, then absorbance or
 * transmittance), separated by commas, semicolons, tabs or spaces. Header lines that do not
 * start with two numbers are skipped. The values are scaled to 0..1 for display, and a
 * transmittance trace is turned over so that bands point up, as the predicted ones do.
 */
export function parseSpectrum(text: string, kind: TraceKind): { x: number[]; y: number[] } {
  const raw = readSpectrumRows(text);
  return { x: raw.x, y: scaledTrace(raw.y, kind) };
}

/**
 * The rows of a two-column measured spectrum as the file gives them, sorted by wavenumber: the
 * values the service's spectrum match reads (POST /sets/{set_id}/spectrum-match).
 */
export function readSpectrumRows(text: string): { x: number[]; y: number[] } {
  const rows: [number, number][] = [];
  for (const raw of text.split(/\r?\n/)) {
    const parts = raw.trim().split(/[\s,;]+/);
    if (parts.length < 2) continue;
    const a = Number(parts[0]);
    const b = Number(parts[1]);
    if (Number.isFinite(a) && Number.isFinite(b) && parts[0] !== "" && parts[1] !== "") rows.push([a, b]);
  }
  if (rows.length < 2) {
    throw new Error("the file has fewer than two rows of two numbers (wavenumber, value)");
  }
  rows.sort((p, q) => p[0] - q[0]);
  return { x: rows.map((r) => r[0]), y: rows.map((r) => r[1]) };
}

/** Values scaled to 0..1, a transmittance trace turned over so that bands point up. */
export function scaledTrace(values: readonly number[], kind: TraceKind): number[] {
  const lo = Math.min(...values);
  const hi = Math.max(...values);
  const span = hi - lo || 1;
  return values.map((v) => (kind === "absorbance" ? (v - lo) / span : (hi - v) / span));
}
