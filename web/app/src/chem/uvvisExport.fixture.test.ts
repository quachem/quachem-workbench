// The browser's UV-Vis files equal, byte for byte, the files the service writes for the same
// inputs (tests/fixtures/uvvis-export.json, made by scripts/uvvis_export_fixture.py from
// src/qchem_workbench/core/spectrum_files.py), and the phase sentence the tab removes from the
// summary warnings equals the one the service writes.
import { describe, expect, it } from "vitest";
import fixture from "../../../../tests/fixtures/uvvis-export.json";
import basis from "../api/mock/basis.json";
import methods from "../api/mock/methods.json";
import type { ExcitedStates } from "../api/types";
import { phaseSentence, uvVisCsv, uvVisJcamp, uvVisLevel, uvVisStatesCsv } from "./uvvisExport";

type Case = (typeof fixture.cases)[number];

function blockOf(c: Case): ExcitedStates {
  return {
    method: c.method, basis: c.basis, approximation: "tddft",
    solvation: c.solvent === null ? null : { model: "IEF-PCM", solvent: c.solvent, epsilon: 24.852, epsilon_optical: 1.85259321, equilibrium: "non-equilibrium" },
    states: fixture.states.map((s) => ({
      index: s.index, spin: s.spin, energy_ev: s.energy_ev, energy_hartree: s.energy_ev / 27.211386245981,
      wavelength_nm: 1239.8419843320026 / s.energy_ev, oscillator_strength: s.oscillator_strength,
      transition_dipole_au: [0, 0, 0], overlap_lambda: s.overlap_lambda, converged: true,
      pairs: s.pairs.map(([label, weight]) => ({ occupied: 7, virtual: 8, label: label as string, weight: weight as number })),
    })),
  } as unknown as ExcitedStates;
}

const levelOf = (c: Case) => {
  const method = methods.uv_vis_methods.find((m) => m.name === c.method)!;
  const shown = (basis as [string, string, string][]).find(([key]) => key === c.basis)?.[1] ?? c.basis;
  return uvVisLevel(method, shown);
};

describe("the UV-Vis files against the service's", () => {
  it("name the level as the service does", () => {
    for (const c of fixture.cases) expect(levelOf(c)).toBe(c.level);
  });
  for (const c of fixture.cases) {
    const label = c.solvent ?? "gas phase";
    it(`write the same CSV as the service (${label})`, () => {
      expect(uvVisCsv(c.name, blockOf(c), c.level, c.fwhm_ev, c.shift_ev)).toBe(c.csv);
    });
    it(`write the same JCAMP-DX as the service (${label})`, () => {
      expect(uvVisJcamp(c.name, blockOf(c), c.level, c.fwhm_ev, c.shift_ev)).toBe(c.jcamp);
    });
    it(`write the same states CSV as the service (${label})`, () => {
      expect(uvVisStatesCsv(c.name, blockOf(c), c.level)).toBe(c.states_csv);
    });
    it(`give the phase sentence the service gives (${label})`, () => {
      expect(phaseSentence(blockOf(c))).toBe(c.phase_sentence);
    });
  }
});
