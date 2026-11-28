// The mock's spectrum match against the literal cases of tests/unit/test_spectrum_match.py, so
// the TypeScript copy gives the service's scores.
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "./mockApi";
import { matchScore, predictedCurve } from "./spectrumMatch";

const MODES: [number, number][] = [[1700, 200], [2900, 50]];
const GRID = Array.from({ length: 1801 }, (_, i) => 400 + 2 * i);

describe("the mock's spectrum match", () => {
  it("scores a spectrum against itself as one", () => {
    const y = predictedCurve(MODES, 1, 10, GRID);
    expect(matchScore(MODES, 1, 10, { trace: { x: GRID, y, kind: "absorbance" } })).toBeCloseTo(1, 9);
  });

  it("scores peaks far from every mode as zero", () => {
    expect(matchScore([[1700, 200]], 1, 10, { peaks: [3600] })).toBe(0);
  });

  it("scores two peaks three wavenumbers off two modes as exp(-0.1)", () => {
    expect(matchScore(MODES, 1, 10, { peaks: [1703, 2897] })).toBeCloseTo(Math.exp(-3 / 30), 12);
  });

  it("pairs only one of two peaks near one mode and scores one half", () => {
    expect(matchScore([[1700, 200]], 1, 10, { peaks: [1700, 1710] })).toBeCloseTo(0.5, 12);
  });

  it("refuses a trace outside 400 to 4000 wavenumbers", () => {
    expect(() => matchScore(MODES, 1, 10, { trace: { x: [4100, 4200], y: [1, 2], kind: "absorbance" } })).toThrow("does not cover");
  });

  it("ranks the mock's isomers against a peak list with a score for each", async () => {
    const out = await new MockWorkbench().spectrumMatch("set-c2h4o", { factor: 1, fwhm: 10, peaks: [1748] });
    expect(out.rows.map((r) => r.score === null)).toEqual([false, false, false]);
  });
});
