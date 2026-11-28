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
  "Workbench display choice, provisional until the chemist collaborator's review; the fitted " +
  "scale factor of each method comes from validation tier C";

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

/**
 * Read measured peaks, one per line: a wavenumber in cm-1, then an optional label such as
 * "s", "C=O stretch" or "broad". Commas, tabs and semicolons may separate the two. Blank lines
 * and lines starting with # are skipped.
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
    peaks.push({ wavenumber: value, label: match[2]!.trim() });
  });
  return { peaks, problems };
}

export interface PeakMatch {
  measured: MeasuredPeak;
  mode: Mode | null;
  /** Scaled prediction minus measurement, in cm-1. */
  difference: number | null;
}

/**
 * Pair each measured peak with the nearest scaled real mode whose intensity is at least
 * `minIntensity` km/mol. A pairing is a reading aid, not an assignment.
 */
export function matchPeaks(measured: readonly MeasuredPeak[], modes: readonly Mode[],
                           minIntensity = 1): PeakMatch[] {
  const candidates = modes.filter((m) => !m.imaginary && m.intensity >= minIntensity);
  return measured.map((peak) => {
    let best: Mode | null = null;
    for (const m of candidates) {
      if (best === null || Math.abs(m.scaled - peak.wavenumber) < Math.abs(best.scaled - peak.wavenumber)) {
        best = m;
      }
    }
    return { measured: peak, mode: best, difference: best ? best.scaled - peak.wavenumber : null };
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
