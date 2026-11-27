import { describe, expect, it } from "vitest";
import { dipoleMagnitude, formatHartree, formatRelative, fromHartree } from "./units";

describe("energy units", () => {
  it("converts 0.017 hartree to 44.6335 kJ/mol", () => {
    expect(fromHartree(0.017, "kJ/mol")).toBeCloseTo(44.63349387, 7);
  });
  it("converts one hartree to 627.5095 kcal/mol", () => {
    expect(fromHartree(1, "kcal/mol")).toBeCloseTo(627.509474063, 8);
  });
  it("converts the water fixture's HOMO of -0.29 hartree to -7.8913 eV", () => {
    expect(fromHartree(-0.29, "eV")).toBeCloseTo(-7.89130201, 7);
  });
  it("prints an absolute energy with ten decimals, as the command line does", () => {
    expect(formatHartree(-76.41888582246563)).toBe("-76.4188858225 hartree");
  });
  it("prints a relative energy with a sign, and zero without one", () => {
    expect(formatRelative(44.633, "kJ/mol")).toBe("+44.63 kJ/mol");
    expect(formatRelative(-0.001, "kJ/mol")).toBe("0.00 kJ/mol");
  });
  it("measures the water fixture's dipole as 1.8534 D", () => {
    expect(dipoleMagnitude([0, 0, -1.8533805707326236])).toBeCloseTo(1.85338057, 8);
  });
});
