// The mock's spectrum match against tests/fixtures/spectrum-match.json, which the service's tests
// (tests/unit/test_spectrum_match.py) read too, so the TypeScript copy gives the service's scores.
import { describe, expect, it } from "vitest";
import fixture from "../../../../../tests/fixtures/spectrum-match.json";
import { MockWorkbench } from "./mockApi";
import { bestMatch, matchScore, predictedCurve } from "./spectrumMatch";

const MODES: [number, number][] = [[1700, 200], [2900, 50]];
const GRID = Array.from({ length: 1801 }, (_, i) => 400 + 2 * i);
type Case = { name: string; modes: [number, number][]; factor: number; peaks: number[]; score: number };

describe("the mock's spectrum match", () => {
  it.each((fixture.cases as Case[]).map((c) => [c.name, c] as const))("scores the shared case: %s", (_name, c) => {
    expect(matchScore(c.modes, c.factor, 10, { peaks: c.peaks })).toBeCloseTo(c.score, 12);
  });

  it("scores a spectrum against itself as one", () => {
    const y = predictedCurve(MODES, 1, 10, GRID);
    expect(matchScore(MODES, 1, 10, { trace: { x: GRID, y, kind: "absorbance" } })).toBeCloseTo(1, 9);
  });

  it("refuses a trace outside 400 to 4000 wavenumbers", () => {
    expect(() => matchScore(MODES, 1, 10, { trace: { x: [4100, 4200], y: [1, 2], kind: "absorbance" } })).toThrow("does not cover");
  });

  it("names a best match only when it leads the next by a tenth", () => {
    expect([bestMatch([["a", 0.9], ["b", 0.8]]), bestMatch([["a", 0.9], ["b", 0.85]])]).toEqual(["a", null]);
  });

  it("ranks the mock's isomers against a peak list with a score for each", async () => {
    const out = await new MockWorkbench().spectrumMatch("set-c2h4o", { factor: 1, fwhm: 10, peaks: [1748] });
    expect(out.rows.map((r) => r.score === null)).toEqual([false, false, false]);
  });
});
