// The UV-Vis spectrum arithmetic of the interface: unit conversions, Gaussian broadening on the
// energy axis into the molar absorption coefficient, band matching, and the readers for measured
// band lists and traces. src/qchem_workbench/core/spectrum.py implements the same arithmetic, and
// both are tested against tests/fixtures/uvvis-spectrum.json.
//
// Sources: hc and e/(hc) are exact from the SI definitions of h, c and e. The relation
// f = 4.319e-9 * integral(epsilon d nu~), epsilon in L mol-1 cm-1 and nu~ in cm-1, follows from the
// definition of the oscillator strength in Hilborn, Am. J. Phys. 1982, 50, 982; the constant is
// 1000 ln 10 / (N_A pi r_e) with CODATA 2022 values.
import type { UvVisKind } from "./jcamp";

export const HC_EV_NM = 1239.8419843320026;
export const EV_TO_CM1 = 8065.543937349211;
const N_A = 6.02214076e23;
const R_E_CM = 2.8179403205e-13;
export const F_PER_EPSILON_INTEGRAL = (1000 * Math.log(10)) / (N_A * Math.PI * R_E_CM);
export const MIN_MATCH_F = 0.01;
const FWHM_TO_SIGMA = 1 / (2 * Math.sqrt(2 * Math.log(2)));

export interface Stick { energyEv: number; f: number }

export function evToNm(e: number): number {
  if (!(e > 0)) throw new Error("the energy must be positive, in eV");
  return HC_EV_NM / e;
}

export function nmToEv(nm: number): number {
  if (!(nm > 0)) throw new Error("the wavelength must be positive, in nm");
  return HC_EV_NM / nm;
}

export function evToCm1(e: number): number {
  return e * EV_TO_CM1;
}

/** The molar absorption coefficient, in L mol-1 cm-1, at one photon energy. */
export function epsilonAt(energyEv: number, sticks: readonly Stick[], fwhmEv: number, shiftEv = 0): number {
  if (!(fwhmEv > 0)) throw new Error("the broadening width must be a positive number of eV");
  const sigmaEv = fwhmEv * FWHM_TO_SIGMA;
  const sigmaCm1 = evToCm1(sigmaEv);
  let total = 0;
  for (const s of sticks) {
    const peak = s.f / (F_PER_EPSILON_INTEGRAL * sigmaCm1 * Math.sqrt(2 * Math.PI));
    const d = energyEv - (s.energyEv + shiftEv);
    total += peak * Math.exp((-d * d) / (2 * sigmaEv * sigmaEv));
  }
  return total;
}

/** The broadened curve at equally spaced points from `from` to `to` on the chosen axis. */
export function curveOn(axis: "nm" | "ev" | "cm-1", sticks: readonly Stick[], fwhmEv: number,
                        shiftEv: number, from: number, to: number, points = 611): { x: number[]; y: number[] } {
  if (points < 2) throw new Error("a curve needs at least two points");
  const x = Array.from({ length: points }, (_, i) => from + ((to - from) * i) / (points - 1));
  const y = x.map((v) => {
    const energyEv = axis === "nm" ? nmToEv(v) : axis === "ev" ? v : v / EV_TO_CM1;
    return epsilonAt(energyEv, sticks, fwhmEv, shiftEv);
  });
  return { x, y };
}

export interface BandMatch {
  measuredNm: number;
  stateIndex: number | null;
  differenceEv: number | null;
  differenceNm: number | null;
}

/** Pairs each measured band with the nearest computed state in energy that has f >= minF. */
export function matchBands(measuredNm: readonly number[], sticks: readonly Stick[], minF = MIN_MATCH_F,
                           shiftEv = 0): BandMatch[] {
  return measuredNm.map((nm) => {
    const target = nmToEv(nm);
    let best: number | null = null;
    sticks.forEach((s, i) => {
      if (s.f < minF) return;
      if (best === null || Math.abs(s.energyEv + shiftEv - target) < Math.abs(sticks[best]!.energyEv + shiftEv - target)) best = i;
    });
    if (best === null) return { measuredNm: nm, stateIndex: null, differenceEv: null, differenceNm: null };
    const e = sticks[best]!.energyEv + shiftEv;
    return { measuredNm: nm, stateIndex: best, differenceEv: e - target, differenceNm: evToNm(e) - nm };
  });
}

export interface MeasuredBand { wavelengthNm: number; epsilon: number | null; label: string }

const NUMBER = String.raw`[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?`;

/**
 * Reads a list of measured bands, one per line: a wavelength in nm, then an optional molar
 * absorptivity (or "log ε" followed by its logarithm), then an optional label. Blank lines and
 * lines starting with "#" are skipped, and a line that cannot be read is reported in `problems`.
 */
export function parseBandList(text: string): { bands: MeasuredBand[]; problems: string[] } {
  const bands: MeasuredBand[] = [];
  const problems: string[] = [];
  text.split(/\r?\n/).forEach((raw, index) => {
    const line = raw.trim();
    if (line === "" || line.startsWith("#")) return;
    const head = new RegExp(String.raw`^(${NUMBER})(?:\s*nm\b)?[\s,;]*(.*)$`, "i").exec(line);
    const wavelength = head ? Number(head[1]) : NaN;
    if (!head || !(wavelength > 0)) {
      problems.push(`line ${index + 1}: "${line}" does not start with a wavelength in nm`);
      return;
    }
    let rest = head[2]!;
    let epsilon: number | null = null;
    const log = new RegExp(String.raw`^log\s*(?:ε|epsilon|eps|e)\s*[=:]?\s*(${NUMBER})[\s,;]*(.*)$`, "i").exec(rest);
    if (log) {
      epsilon = 10 ** Number(log[1]);
      rest = log[2]!;
    } else {
      const plain = new RegExp(String.raw`^(${NUMBER})(?=$|[\s,;])[\s,;]*(.*)$`).exec(rest);
      if (plain) {
        epsilon = Number(plain[1]);
        rest = plain[2]!;
      }
    }
    bands.push({ wavelengthNm: wavelength, epsilon, label: rest.trim() });
  });
  return { bands, problems };
}

/**
 * Reads a measured trace of two columns (wavelength in nm, then absorbance, molar absorptivity
 * or log epsilon) separated by commas, semicolons, tabs or spaces; header lines that do not start
 * with two numbers are skipped. A log epsilon column is returned as epsilon. Rows are sorted by
 * wavelength.
 */
export function parseUvVisTrace(text: string, kind: UvVisKind | "log-epsilon"): { xNm: number[]; y: number[] } {
  const rows: [number, number][] = [];
  for (const [index, raw] of text.split(/\r?\n/).entries()) {
    const parts = raw.trim().split(/[\s,;]+/);
    if (parts.length < 2 || parts[0] === "" || parts[1] === "") continue;
    const a = Number(parts[0]);
    const b = Number(parts[1]);
    if (!Number.isFinite(a) || !Number.isFinite(b)) continue;
    if (!(a > 0)) throw new Error(`line ${index + 1} has a wavelength of ${a} nm, which is not positive`);
    rows.push([a, kind === "log-epsilon" ? 10 ** b : b]);
  }
  if (rows.length < 2) throw new Error("the file has fewer than two rows of two numbers (wavelength in nm, value)");
  rows.sort((p, q) => p[0] - q[0]);
  return { xNm: rows.map((r) => r[0]), y: rows.map((r) => r[1]) };
}
