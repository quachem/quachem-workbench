import { describe, expect, it } from "vitest";
import { hillFormula, isomerTable, type IsomerInput } from "./isomers";

const C2H4O = ["C", "C", "O", "H", "H", "H", "H"];
const STD = { temperature_k: 298.15, pressure_pa: 101325 };
const row = (fields: Partial<IsomerInput>): IsomerInput => ({ jobId: "j", name: "x",
  method: "r2scan-3c", basis: "def2-mtzvpp", elements: C2H4O, energy: -153.8, gibbs: null,
  conditions: STD, isMinimum: true, ...fields });

describe("the isomer energy table", () => {
  it("writes formulas in Hill order", () => {
    expect(hillFormula(C2H4O)).toBe("C2H4O");
    expect(hillFormula(["O", "H", "H"])).toBe("H2O");
  });

  it("gives each isomer's electronic and Gibbs energy relative to the lowest, in kJ/mol", () => {
    const [group] = isomerTable([
      row({ jobId: "a", name: "acetaldehyde", energy: -153.854, gibbs: -153.8312 }),
      row({ jobId: "v", name: "vinyl alcohol", energy: -153.837, gibbs: -153.8146 }),
    ]);
    expect(group!.rows.map((r) => [r.name, Number(r.deltaE!.toFixed(4)), Number(r.deltaG!.toFixed(4))]))
      .toEqual([["acetaldehyde", 0, 0], ["vinyl alcohol", 44.6335, 43.5833]]);
    expect(group!.warnings).toEqual([]);
  });

  it("gives no Gibbs energy to a structure that is not a minimum, and says so", () => {
    const [group] = isomerTable([
      row({ jobId: "a", energy: -153.854, gibbs: -153.8312 }),
      row({ jobId: "b", energy: -153.85, gibbs: null, isMinimum: false }),
    ]);
    const b = group!.rows.find((r) => r.jobId === "b")!;
    expect([b.deltaG, b.note]).toEqual([null, "NOT A MINIMUM: no Gibbs energy"]);
    expect(b.deltaE).toBeCloseTo(10.502, 3);
  });

  it("compares nothing between structures with different formulas", () => {
    const [group] = isomerTable([row({ jobId: "a" }), row({ jobId: "w", elements: ["O", "H", "H"] })]);
    expect(group!.rows.every((r) => r.deltaE === null)).toBe(true);
    expect(group!.warnings).toEqual(["The structures have different formulas (C2H4O, H2O), so " +
      "they are not isomers and their energies are not compared."]);
  });

  it("compares energies only within one method and basis set", () => {
    const groups = isomerTable([row({ jobId: "a" }), row({ jobId: "b", method: "b3lyp-d3bj",
      basis: "def2-tzvp" })]);
    expect(groups.map((g) => g.level)).toEqual(["r2scan-3c/def2-mtzvpp", "b3lyp-d3bj/def2-tzvp"]);
    expect(groups[0]!.warnings[0]).toMatch(/^These jobs used different methods or basis sets/);
  });

  it("does not compare Gibbs energies computed at different temperatures", () => {
    const [group] = isomerTable([
      row({ jobId: "a", gibbs: -153.83 }),
      row({ jobId: "b", gibbs: -153.81, conditions: { temperature_k: 350, pressure_pa: 101325 } }),
    ]);
    expect(group!.rows.map((r) => r.deltaG)).toEqual([null, null]);
  });

  it("lists a job without a result last, without relative energies", () => {
    const [group] = isomerTable([row({ jobId: "late", energy: null, elements: null }),
      row({ jobId: "a", energy: -153.854 })]);
    expect(group!.rows.map((r) => [r.jobId, r.note])).toEqual([["a", "no thermochemistry"], ["late", "no result yet"]]);
  });
});
