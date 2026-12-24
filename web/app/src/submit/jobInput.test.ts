import { describe, expect, it } from "vitest";
import { buildJobInput, scanOfMark, tomlRecord, tomlString } from "./jobInput";

describe("the job input the interface sends", () => {
  it("leaves out the method and basis so that the service applies its defaults", () => {
    const text = buildJobInput({ task: "opt-freq", method: null, basis: null },
      [{ name: "acetaldehyde", source: { kind: "smiles", smiles: " CC=O " }, charge: null }]);
    expect(text).toBe(
      '[calculation]\ntask = "opt-freq"\n\n[[molecule]]\nname = "acetaldehyde"\n' +
      'smiles = "CC=O"\n');
  });

  it("writes an XYZ structure as one escaped string with its charge", () => {
    const text = buildJobInput({ task: "single-point", method: "b3lyp-d3bj", basis: "def2-svp" },
      [{ name: "hydroxide", source: { kind: "xyz", xyz: "O 0 0 0\nH 0 0 0.97\n" }, charge: -1 }]);
    expect(text).toBe(
      '[calculation]\ntask = "single-point"\nmethod = "b3lyp-d3bj"\nbasis = "def2-svp"\n\n' +
      '[[molecule]]\nname = "hydroxide"\nxyz = "O 0 0 0\\nH 0 0 0.97"\ncharge = -1\n');
  });

  it("escapes quotes, backslashes and control characters in names", () => {
    expect(tomlString('a "b" \\ c\u0001')).toBe('"a \\"b\\" \\\\ c\\u0001"');
  });

  it("writes a structure's edit history from the 3D editor into its molecule entry", () => {
    const toml = buildJobInput({ task: "opt", method: null, basis: null },
      [{ name: "ether", source: { kind: "xyz", xyz: "1\n\nO 0 0 0" }, charge: null,
        edit: { log: "fragment methyl, 9\n", startCharge: 0, endCharge: -1, start: { schema_version: 1, name: "acrolein",
          elements: ["C", "O"], coordinates_angstrom: [[0, 0, 1e-7], [0, 0, 1.21]], charge: 0, multiplicity: 1, bonds: [[0, 1, 2]] } } }]);
    expect(toml).toContain('edit_log = "fragment methyl, 9\\n"\nedit_start = { schema_version = 1, name = "acrolein", '
      + 'elements = ["C", "O"], coordinates_angstrom = [[0, 0, 1e-7], [0, 0, 1.21]], charge = 0, multiplicity = 1, '
      + "bonds = [[0, 1, 2]] }\nedit_start_charge = 0\nedit_end_charge = -1\n");
  });

  it("leaves a starting structure's null fields out of its table, as TOML has no null", () => {
    expect(tomlRecord({ schema_version: 1, name: null, elements: [], coordinates_angstrom: [], charge: 0, multiplicity: 1, bonds: null, parent_hash: null }))
      .toBe("{ schema_version = 1, elements = [], coordinates_angstrom = [], charge = 0, multiplicity = 1 }");
  });

  it("leaves the edit log out of a molecule entry that has none", () => {
    const toml = buildJobInput({ task: "opt", method: null, basis: null },
      [{ name: "water", source: { kind: "smiles", smiles: "O" }, charge: null }]);
    expect(toml).not.toContain("edit_log");
  });

  it("refuses an input without molecules", () => {
    expect(() => buildJobInput({ task: "opt", method: null, basis: null }, [])).toThrow(
      "a job input needs at least one molecule");
  });

  const water = { name: "water", source: { kind: "smiles" as const, smiles: "O" }, charge: null };
  const off = { enabled: false, method: null, basis: null, approximation: null, states: null, minWavelengthNm: null, spin: null, solvent: null };

  it("writes the UV-Vis step with only the keys the researcher set", () => {
    const text = buildJobInput({ task: "opt", method: null, basis: null }, [water], { ...off, enabled: true, states: 20, solvent: "ethanol" });
    expect(text).toContain('[calculation.uv_vis]\nstates = 20\nsolvent = "ethanol"\n');
  });

  it("writes the UV-Vis step after every calculation key and before the first molecule", () => {
    const text = buildJobInput({ task: "opt", method: "pbe0", basis: "def2-svp" }, [water],
      { ...off, enabled: true, method: "wb97x-3c", approximation: "tda", minWavelengthNm: 250, spin: "both" });
    expect(text).toBe('[calculation]\ntask = "opt"\nmethod = "pbe0"\nbasis = "def2-svp"\n\n[calculation.uv_vis]\n' +
      'method = "wb97x-3c"\napproximation = "tda"\nmin_wavelength_nm = 250\nspin = "both"\n\n' +
      '[[molecule]]\nname = "water"\nsmiles = "O"\n');
  });

  it("writes the NMR step after the UV-Vis step and before the first molecule", () => {
    const text = buildJobInput({ task: "opt", method: null, basis: null }, [water], { ...off, enabled: true },
      { enabled: true, method: "pbe0", conformerSearch: false });
    expect(text).toBe('[calculation]\ntask = "opt"\n\n[calculation.uv_vis]\n\n[calculation.nmr]\nmethod = "pbe0"\n\n' +
      '[[molecule]]\nname = "water"\nsmiles = "O"\n');
  });

  it("writes no NMR step when its box is unticked", () => {
    expect(buildJobInput({ task: "opt", method: null, basis: null }, [water], off,
      { enabled: false, method: null, conformerSearch: false })).not.toContain("nmr");
  });

  it("writes no UV-Vis step when the box is unticked or the form has none", () => {
    expect(buildJobInput({ task: "opt", method: null, basis: null }, [water], off)).not.toContain("uv_vis");
    expect(buildJobInput({ task: "opt", method: null, basis: null }, [water])).not.toContain("uv_vis");
  });
});

describe("transition-state and scan inputs", () => {
  const water = [{ name: "water", source: { kind: "smiles" as const, smiles: "O" }, charge: null }];

  it("writes the IRC choice of a ts job in its own table", () => {
    const text = buildJobInput({ task: "ts", method: "hf", basis: "def2-svp" }, water, undefined, undefined, { ts: { irc: false } });
    expect(text).toContain('task = "ts"\nmethod = "hf"\nbasis = "def2-svp"\n\n[calculation.ts]\nirc = false\n');
  });

  it("writes a scan's coordinates as inline tables with 1-based atoms", () => {
    const text = buildJobInput({ task: "scan", method: null, basis: null }, water, undefined, undefined,
      { scan: { coordinates: [{ kind: "distance", atoms: [1, 2], start: 0.9, stop: 1.3, points: 5 }] } });
    expect(text).toContain('[calculation.scan]\ncoordinates = [{ kind = "distance", atoms = [1, 2], start = 0.9, stop = 1.3, points = 5 }]\n');
  });
});

describe("the scan a marked coordinate starts with", () => {
  it("stretches a distance by 1.0 Å in 11 points", () => {
    expect(scanOfMark({ kind: "distance", atoms: [1, 3], value: 1.065 })).toEqual({ coordinates: [{ kind: "distance", atoms: [1, 3], start: 1.065, stop: 2.065, points: 11 }] });
  });
  it("opens an angle 30° each way in 13 points and stops at 179°", () => {
    expect(scanOfMark({ kind: "angle", atoms: [1, 2, 3], value: 104.5 }).coordinates[0]).toMatchObject({ start: 74.5, stop: 134.5, points: 13 });
    expect(scanOfMark({ kind: "angle", atoms: [1, 2, 3], value: 178 }).coordinates[0]).toMatchObject({ start: 148, stop: 179 });
  });
  it("turns a dihedral once in 12 points of 30° without repeating the first", () => {
    expect(scanOfMark({ kind: "dihedral", atoms: [1, 2, 3, 4], value: -60 }).coordinates[0]).toMatchObject({ start: -60, stop: 270, points: 12 });
  });
});

describe("a reaction set's job input", () => {
  const xyz = { kind: "xyz" as const, xyz: "1\n\nH 0 0 0" };
  it("holds each molecule's role and count and no task, and its device in the calculation table", () => {
    const text = buildJobInput({ task: null, method: "hf", basis: "def2-svp", device: "cpu" },
      [{ name: "a", source: xyz, charge: null, role: "reactant", count: 2 }, { name: "guess", source: xyz, charge: -1, role: "ts" }],
      undefined, undefined, { ts: { irc: false, restart: true } });
    expect(text).toBe('[calculation]\nmethod = "hf"\nbasis = "def2-svp"\ndevice = "cpu"\n\n[calculation.ts]\nirc = false\nhessian_restarts = 1\n'
      + '\n[[molecule]]\nname = "a"\nxyz = "1\\n\\nH 0 0 0"\nrole = "reactant"\ncount = 2\n'
      + '\n[[molecule]]\nname = "guess"\nxyz = "1\\n\\nH 0 0 0"\ncharge = -1\nrole = "ts"\ncount = 1\n');
  });
});
