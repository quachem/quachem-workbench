// What the set chart's tooltip says at a wavenumber, with two small literal spectra.
import { describe, expect, it } from "vitest";
import type { Mode } from "../chem/spectrum";
import { setHoverLines, type SeriesReading } from "./setReading";

const mode = (number: number, scaled: number, intensity: number): Mode => ({ number, harmonic: scaled, scaled, intensity, imaginary: false });
const ketone: SeriesReading = { name: "acetone", modes: [mode(5, 1718.2, 210.4)], curve: { x: [1714, 1716], y: [180, 184] } };
const ring: SeriesReading = { name: "oxirane", modes: [mode(3, 1270, 12)], curve: { x: [1714, 1716], y: [2, 4] } };

describe("the set chart's reading at a wavenumber", () => {
  it("gives each molecule's height in km/mol and the mode within 15 cm-1", () => {
    expect(setHoverLines(1715, [ketone, ring], false)).toEqual([
      "1715 cm⁻¹", "acetone: 182 km/mol", "Mode 5: 1718.2 cm⁻¹, 210.4 km/mol", "oxirane: 3.0 km/mol"]);
  });

  it("gives the height as a percent of the strongest band when the spectra are scaled", () => {
    expect(setHoverLines(1715, [ketone], true)).toEqual([
      "1715 cm⁻¹", "acetone: 99% of its strongest band", "Mode 5: 1718.2 cm⁻¹, 210.4 km/mol"]);
  });

  it("names no mode further than 15 cm-1 away", () => {
    expect(setHoverLines(1650, [ketone], false)).toEqual(["1650 cm⁻¹", "acetone: 180 km/mol"]);
  });

  it("lists only the wavenumber when no spectrum is shown", () => {
    expect(setHoverLines(1715, [], false)).toEqual(["1715 cm⁻¹"]);
  });
});
