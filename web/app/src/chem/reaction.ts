// Barrier, rate and quasi-RRHO arithmetic for reaction sets: the interface twin of
// src/qchem_workbench/core/kinetics.py. Both read tests/fixtures/barrier-arithmetic.json in their
// tests, so the two cannot drift apart. R, kB and h are exact in the SI since 2019; c is exact.
// Quasi-RRHO after Grimme, Chem. Eur. J. 2012, 18, 9955 (provisional; docs/decisions.md,
// "Reaction sets").

export const R_J_PER_MOL_K = 8.314462618;
export const K_B = 1.380649e-23;
export const H_PLANCK = 6.62607015e-34;
export const C_LIGHT = 299792458.0;
export const HC_OVER_KB_CM_K = ((H_PLANCK * C_LIGHT) / K_B) * 100;
export const B_AV_KG_M2 = 1e-44;
export const QRRHO_W0_CM1 = 100.0;
export const QRRHO_ALPHA = 4;
export const STANDARD_CONCENTRATION_MOL_M3 = 1000.0;

/** G(1 mol/L) - G(pressurePa) of one ideal-gas species, in kJ/mol. */
export function standardStateShiftKjMol(temperatureK: number, pressurePa: number): number {
  const rt = R_J_PER_MOL_K * temperatureK;
  return (rt * Math.log((STANDARD_CONCENTRATION_MOL_M3 * rt) / pressurePa)) / 1000;
}

export function eyringRatePerS(deltaGKjMol: number, temperatureK: number, kappa = 1): number {
  return ((kappa * K_B * temperatureK) / H_PLANCK) * Math.exp((-deltaGKjMol * 1000) / (R_J_PER_MOL_K * temperatureK));
}

export function halfLifeS(ratePerS: number): number {
  return Math.LN2 / ratePerS;
}

/** The Wigner tunnelling factor; it takes the size of the imaginary frequency. */
export function wignerKappa(imaginaryCm1: number, temperatureK: number): number {
  const u = (HC_OVER_KB_CM_K * Math.abs(imaginaryCm1)) / temperatureK;
  return 1 + (u * u) / 24;
}

export function harmonicEntropyJMolK(frequencyCm1: number, temperatureK: number): number {
  const x = (HC_OVER_KB_CM_K * frequencyCm1) / temperatureK;
  return R_J_PER_MOL_K * (x / Math.expm1(x) - Math.log(1 - Math.exp(-x)));
}

export function freeRotorEntropyJMolK(frequencyCm1: number, temperatureK: number): number {
  const nu = frequencyCm1 * 100 * C_LIGHT;
  const mu = H_PLANCK / (8 * Math.PI ** 2 * nu);
  const muEff = (mu * B_AV_KG_M2) / (mu + B_AV_KG_M2);
  return R_J_PER_MOL_K * (0.5 + Math.log(Math.sqrt((8 * Math.PI ** 3 * muEff * K_B * temperatureK) / H_PLANCK ** 2)));
}

export function qrrhoWeight(frequencyCm1: number): number {
  return 1 / (1 + (QRRHO_W0_CM1 / frequencyCm1) ** QRRHO_ALPHA);
}

/** Sum over the real modes of w S_V + (1 - w) S_R - S_V; imaginary (negative) modes are skipped. */
export function qrrhoEntropyCorrectionJMolK(frequenciesCm1: readonly number[], temperatureK: number): number {
  let total = 0;
  for (const f of frequenciesCm1) {
    if (f <= 0) continue;
    const w = qrrhoWeight(f);
    const sV = harmonicEntropyJMolK(f, temperatureK);
    total += w * sV + (1 - w) * freeRotorEntropyJMolK(f, temperatureK) - sV;
  }
  return total;
}

/** The largest atom displacement of the imaginary-mode animation, in ångström: the twin of
 *  MODE_MAX_DISPLACEMENT_ANGSTROM in core/ts_exports.py (a display choice, provisional). */
export const MODE_MAX_DISPLACEMENT_ANGSTROM = 0.3;

type Vec3 = readonly [number, number, number];

/** Frame k of `frames` of a normal-mode animation: the structure displaced by
 *  sin(2πk/frames) × s × mode, with s scaling the mode so its largest atom moves
 *  MODE_MAX_DISPLACEMENT_ANGSTROM, as core/ts_exports.py mode_frames writes it. */
export function modeFrame(coordinates: readonly Vec3[], mode: readonly Vec3[], k: number, frames: number,
  maxDisplacement = MODE_MAX_DISPLACEMENT_ANGSTROM): Vec3[] {
  const largest = Math.max(...mode.map(([x, y, z]) => Math.hypot(x, y, z)));
  if (largest === 0) return coordinates.map((c) => [...c] as unknown as Vec3);
  const amplitude = (Math.sin((2 * Math.PI * k) / frames) * maxDisplacement) / largest;
  return coordinates.map((c, i) => [c[0] + amplitude * mode[i]![0], c[1] + amplitude * mode[i]![1],
    c[2] + amplitude * mode[i]![2]] as const);
}
