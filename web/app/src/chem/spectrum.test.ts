import { describe, expect, it } from "vitest";
import { broadened, matchPeaks, parsePeakList, parseSpectrum, scaleModes } from "./spectrum";

// The water fixture of tests/conftest.py.
const FREQS = [1636.55, 3869.16, 3990.46];
const INTS = [79.2, 4.8, 42.5];

describe("the predicted IR spectrum", () => {
  it("scales each harmonic frequency by the chosen factor", () => {
    expect(scaleModes(FREQS, INTS, 0.96).map((m) => Number(m.scaled.toFixed(4))))
      .toEqual([1571.088, 3714.3936, 3830.8416]);
  });

  it("leaves frequencies unchanged at the default factor of 1", () => {
    expect(scaleModes(FREQS, INTS, 1).map((m) => m.scaled)).toEqual(FREQS);
  });

  it("marks an imaginary mode and leaves it out of the broadened curve", () => {
    const modes = scaleModes([-412.3, 1600], [210, 50], 1);
    expect(modes[0]!.imaginary).toBe(true);
    const curve = broadened(modes, 10, 400, 420, 20);
    expect(curve.y[0]).toBeCloseTo(50 * 25 / (1200 * 1200 + 25), 10);
  });

  it("puts the full intensity at the centre of an isolated band and half at half the width", () => {
    const modes = scaleModes([1000], [80], 1);
    const curve = broadened(modes, 10, 995, 1000, 5);
    expect(curve.x).toEqual([995, 1000]);
    expect(curve.y).toEqual([40, 80]);
  });

  it("refuses a scale factor that is not positive", () => {
    expect(() => scaleModes(FREQS, INTS, 0)).toThrow("the scale factor must be a positive number");
  });
});

describe("measured peaks", () => {
  it("reads one peak per line with an optional label, and reports lines it cannot read", () => {
    expect(parsePeakList("# from the FTIR report\n1595 m\n3657, s, O-H stretch\n3756\tw\nabout 1700\n"))
      .toEqual({ peaks: [{ wavenumber: 1595, label: "m" },
        { wavenumber: 3657, label: "s, O-H stretch" }, { wavenumber: 3756, label: "w" }],
      problems: ['line 5: "about 1700" does not start with a wavenumber in cm-1'] });
  });

  it("pairs each measured peak with the nearest scaled mode and gives the difference", () => {
    const modes = scaleModes(FREQS, INTS, 0.96);
    const matches = matchPeaks([{ wavenumber: 1595, label: "" }, { wavenumber: 3756, label: "" }], modes);
    expect(matches.map((m) => [m.mode?.number, Number(m.difference?.toFixed(4))]))
      .toEqual([[1, -23.912], [2, -41.6064]]);
  });

  it("skips modes weaker than the intensity threshold when pairing", () => {
    const modes = scaleModes(FREQS, INTS, 1);
    expect(matchPeaks([{ wavenumber: 3870, label: "" }], modes, 10)[0]!.mode?.number).toBe(3);
  });
});

describe("a measured spectrum file", () => {
  it("reads two columns after a header, sorts them and scales absorbance to 0..1", () => {
    expect(parseSpectrum("cm-1,A\n2000,0.5\n1000,0.1\n1500,0.9\n", "absorbance"))
      .toEqual({ x: [1000, 1500, 2000], y: [0, 1, 0.5] });
  });

  it("turns a transmittance trace over so that bands point up", () => {
    expect(parseSpectrum("1000 100\n1500 20\n2000 60", "transmittance").y).toEqual([0, 1, 0.5]);
  });

  it("refuses a file without two rows of numbers", () => {
    expect(() => parseSpectrum("wavenumber;T\n", "transmittance")).toThrow(
      "the file has fewer than two rows of two numbers (wavenumber, value)");
  });
});

describe("two bands 15 cm-1 apart at the default line width", () => {
  it("show as two separate maxima with a dip between them below 60% of the peaks", () => {
    const modes = scaleModes([3700, 3715], [100, 100], 1);
    const { x, y } = broadened(modes, 10, 3650, 3765, 1);
    const at = (v: number) => y[x.indexOf(v)]!;
    const maxima = x.filter((_, i) => i > 0 && i < y.length - 1 && y[i]! > y[i - 1]! && y[i]! >= y[i + 1]!);
    const dip = Math.min(...x.filter((v) => v > 3703 && v < 3712).map(at));
    expect([maxima, dip / Math.max(...y) < 0.6]).toEqual([[3700, 3715], true]);
  });
});
