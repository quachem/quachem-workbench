import { describe, expect, it } from "vitest";
import { buildJobInput, tomlString } from "./jobInput";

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
        edit: { log: "fragment methyl, 9\n", startXyz: "1\nwater\nO 0.0 0.0 0.0\n", startCharge: 0, endCharge: -1 } }]);
    expect(toml).toContain('edit_log = "fragment methyl, 9\\n"\nedit_start = "1\\nwater\\nO 0.0 0.0 0.0\\n"\n'
      + "edit_start_charge = 0\nedit_end_charge = -1\n");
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
});
