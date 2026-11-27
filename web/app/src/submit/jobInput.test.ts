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

  it("refuses an input without molecules", () => {
    expect(() => buildJobInput({ task: "opt", method: null, basis: null }, [])).toThrow(
      "a job input needs at least one molecule");
  });
});
