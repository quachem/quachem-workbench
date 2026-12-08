import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { emptyMolecule, type Draft } from "./draft";
import { NO_UV_VIS } from "./jobInput";
import { checkInput } from "./unvalidated";

const draft = (fields: Partial<Draft> = {}): Draft => ({ project: "prj-thesis", molecules: [emptyMolecule()], task: "single-point",
  method: null, basis: null, uvVis: NO_UV_VIS, target: "local", device: "auto", startAt: null, priority: "0", after: [], setName: "",
  ...fields });

async function notes(d: Draft): Promise<string[]> {
  const api = new MockWorkbench({ clock: { now: () => Date.parse("2026-12-08T09:00:00Z") }, seed: "empty" });
  return (await api.checkUnvalidated({ input_toml: checkInput(d), files: {} })).unvalidated.map((u) => u.note);
}

describe("the New job form's unvalidated notes", () => {
  it("are none for a default single point before a molecule is entered", async () => {
    expect(checkInput(draft())).toContain('smiles = "C"');
    expect(await notes(draft())).toEqual([]);
  });

  it("name UV-Vis in the exact wording when the UV-Vis step is ticked", async () => {
    expect(await notes(draft({ uvVis: { ...NO_UV_VIS, enabled: true } })))
      .toEqual(["UV-Vis spectra are unvalidated. Please check your work."]);
  });

  it("name metals in the exact wording for a molecule with zinc", async () => {
    const zinc = { ...emptyMolecule(), name: "zinc chloride", kind: "xyz" as const, text: "Zn 0 0 0\nCl 2.1 0 0\nCl -2.1 0 0" };
    expect(await notes(draft({ molecules: [zinc] }))).toEqual(["Metals are unvalidated. Please check your work."]);
  });
});
