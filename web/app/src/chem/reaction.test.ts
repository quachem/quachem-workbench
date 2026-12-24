// The interface's barrier arithmetic against the fixture the service's tests read
// (tests/unit/test_kinetics.py), so the TypeScript copy cannot drift from core/kinetics.py.
import { describe, expect, it } from "vitest";
import F from "../../../../tests/fixtures/barrier-arithmetic.json";
import {
  eyringRatePerS, freeRotorEntropyJMolK, halfLifeS, harmonicEntropyJMolK, qrrhoEntropyCorrectionJMolK, qrrhoWeight,
  standardStateShiftKjMol, wignerKappa,
} from "./reaction";

const close = (got: number, want: number, rel: number) => expect(Math.abs(got - want)).toBeLessThanOrEqual(rel * Math.abs(want));

describe("barrier arithmetic", () => {
  it("gains 7.926 kJ/mol for one species from 1 atm to 1 mol/L at 298.15 K", () => {
    const c = F.standard_state[0]!;
    close(standardStateShiftKjMol(c.temperature_k, c.pressure_pa), c.shift_kj_mol, 1e-12);
  });

  it.each(F.eyring)("gives the literal Eyring rate and half-life at $delta_g_kj_mol kJ/mol", (c) => {
    const k = eyringRatePerS(c.delta_g_kj_mol, c.temperature_k);
    close(k, c.rate_per_s, 1e-12);
    close(halfLifeS(k), c.half_life_s, 1e-12);
  });

  it.each(F.wigner)("gives the literal Wigner factor at $imaginary_cm1 cm-1 of either sign", (c) => {
    close(wignerKappa(c.imaginary_cm1, c.temperature_k), c.kappa, 1e-12);
    close(wignerKappa(-c.imaginary_cm1, c.temperature_k), c.kappa, 1e-12);
  });

  it.each(F.qrrho.modes)("gives the literal weight and entropies at $frequency_cm1 cm-1", (m) => {
    close(qrrhoWeight(m.frequency_cm1), m.weight, 1e-12);
    close(harmonicEntropyJMolK(m.frequency_cm1, F.qrrho.temperature_k), m.harmonic, 1e-10);
    close(freeRotorEntropyJMolK(m.frequency_cm1, F.qrrho.temperature_k), m.rotor, 1e-10);
  });

  it("skips the imaginary mode in the quasi-RRHO correction", () => {
    const freqs = [-1199.7, ...F.qrrho.modes.map((m) => m.frequency_cm1)];
    close(qrrhoEntropyCorrectionJMolK(freqs, F.qrrho.temperature_k), F.qrrho.correction_j_mol_k, 1e-10);
  });
});

describe("the imaginary-mode animation", () => {
  it("moves the largest atom by 0.3 Å at the peak of a four-frame animation, as the service's XYZ does", async () => {
    const { modeFrame } = await import("./reaction");
    const h2 = [[0, 0, 0], [0.74, 0, 0]] as const;
    const mode = [[0.5, 0, 0], [-0.5, 0, 0]] as const;
    const peak = modeFrame(h2, mode, 1, 4);
    expect(peak[0]![0]).toBeCloseTo(0.3, 12);
    expect(peak[1]![0]).toBeCloseTo(0.44, 12);
    expect(modeFrame(h2, mode, 3, 4)[1]![0]).toBeCloseTo(1.04, 12);
  });
});
