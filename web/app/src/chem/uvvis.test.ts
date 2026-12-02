// The UV-Vis arithmetic against the literal cases the service's tests read too
// (tests/fixtures/uvvis-spectrum.json, src/qchem_workbench/core/spectrum.py).
import { describe, expect, it } from "vitest";
import cases from "../../../../tests/fixtures/uvvis-spectrum.json";
import { epsilonAt, evToNm, F_PER_EPSILON_INTEGRAL, matchBands, nmToEv, parseBandList, parseUvVisTrace } from "./uvvis";

describe("UV-Vis arithmetic shared with the service", () => {
  it("uses Hilborn's constant 4.319e-9", () => {
    expect(F_PER_EPSILON_INTEGRAL).toBeCloseTo(cases.f_per_epsilon_integral, 20);
  });
  it.each(cases.epsilon)("gives the service's molar absorptivity at $at_ev eV", (c) => {
    const sticks = c.sticks.map(([energyEv, f]) => ({ energyEv: energyEv!, f: f! }));
    expect(epsilonAt(c.at_ev, sticks, c.fwhm_ev, c.shift_ev) / c.epsilon).toBeCloseTo(1, 9);
  });
  it("converts 5 eV to 247.968 nm and back", () => {
    expect(evToNm(5)).toBeCloseTo(cases.ev_to_nm[0]![1]!, 9);
    expect(nmToEv(248)).toBeCloseTo(cases.nm_to_ev[0]![1]!, 9);
  });
  it.each(cases.match)("pairs each measured band like the service", (c) => {
    const sticks = c.sticks.map(([energyEv, f]) => ({ energyEv: energyEv!, f: f! }));
    const got = matchBands(c.measured_nm, sticks, c.min_f, c.shift_ev);
    expect(got.map((m) => m.stateIndex)).toEqual(c.state_index);
    got.forEach((m, i) => {
      expect(m.differenceEv).toBeCloseTo(c.difference_ev[i]!, 9);
      expect(m.differenceNm).toBeCloseTo(c.difference_nm[i]!, 9);
    });
  });
  it("reads a band list with an optional absorptivity and label, and log epsilon", () => {
    expect(parseBandList("254 12000 benzenoid\n205\n280 log ε 3.0").bands).toEqual([
      { wavelengthNm: 254, epsilon: 12000, label: "benzenoid" },
      { wavelengthNm: 205, epsilon: null, label: "" },
      { wavelengthNm: 280, epsilon: 1000, label: "" }]);
  });
  it("reads the band list forms with units and commas, and reports a line without a wavelength", () => {
    const r = parseBandList("254 nm\n254, 12000, benzenoid\n254 log ε 4.08\nnot a band");
    expect(r.bands.map((b) => [b.wavelengthNm, b.label])).toEqual([[254, ""], [254, "benzenoid"], [254, ""]]);
    expect(r.bands[1]!.epsilon).toBe(12000);
    expect(r.bands[2]!.epsilon).toBeCloseTo(10 ** 4.08, 6);
    expect(r.problems).toEqual(['line 4: "not a band" does not start with a wavelength in nm']);
  });
  it("reads a two-column trace and turns log epsilon into epsilon", () => {
    expect(parseUvVisTrace("nm,logE\n280,3.0\n254,4.0", "log-epsilon")).toEqual({ xNm: [254, 280], y: [10000, 1000] });
    expect(parseUvVisTrace("254 0.5\n280 0.25", "absorbance")).toEqual({ xNm: [254, 280], y: [0.5, 0.25] });
  });
  it("refuses a trace row whose wavelength is zero or negative, and names its line", () => {
    expect(() => parseUvVisTrace("254 0.5\n0 0.25\n280 0.1", "absorbance"))
      .toThrow("line 2 has a wavelength of 0 nm, which is not positive");
    expect(() => parseUvVisTrace("254 0.5\n-280 0.25", "absorbance"))
      .toThrow("line 2 has a wavelength of -280 nm, which is not positive");
  });
});
