import { describe, expect, it } from "vitest";
import { draftProblems, emptyMolecule, toSubmission, withArrivingName, withTypedName, xyzAtomCount, type Draft } from "./draft";

const draft = (fields: Partial<Draft> = {}): Draft => ({ project: "prj-thesis", task: "opt-freq", method: null, basis: null,
  target: "local", device: "auto", startAt: null, priority: "0", after: [], setName: "",
  molecules: [{ name: "acetaldehyde", kind: "smiles", text: "CC=O", charge: "" }], ...fields });

describe("the new-job form", () => {
  it("sends the interface's job input with the schedule and leaves the method to the defaults", () => {
    expect(toSubmission(draft({ startAt: "2026-11-24T20:00:00Z", after: ["job-1"], priority: "2",
      setName: " C2H4O " }))).toEqual({ project: "prj-thesis",
      input_toml: '[calculation]\ntask = "opt-freq"\n\n[[molecule]]\nname = "acetaldehyde"\nsmiles = "CC=O"\n',
      files: {}, target: "local", device: null, not_before: "2026-11-24T20:00:00Z", after: ["job-1"],
      priority: 2, set_name: "C2H4O" });
  });

  it("names every problem before anything is sent", () => {
    expect(draftProblems(draft({ project: "", priority: "high", molecules: [
      { name: "a", kind: "xyz", text: "not a structure", charge: "1.5" },
      { name: "a", kind: "smiles", text: "", charge: "" }] }))).toEqual([
      "Choose a project.",
      "Molecule 1: no line reads as an element and three coordinates in ångström.",
      "Molecule 1: the charge must be a whole number.",
      "Molecule 2: the name a is used twice.",
      "Molecule 2 needs a SMILES string.",
      "The priority must be a whole number."]);
  });

  it("counts the atoms of an XYZ file with or without its two header lines", () => {
    expect(xyzAtomCount("3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")).toBe(3);
    expect(xyzAtomCount("O 0 0 0\nH 0 0 0.97")).toBe(2);
  });

  it("asks the service for a device only when the researcher chose one", () => {
    expect(toSubmission(draft({ device: "cpu" })).device).toBe("cpu");
  });
});

describe("the molecule's name when a new structure arrives", () => {
  it("takes the new structure's name while the researcher has not typed one, and says where it came from", () => {
    const fromFile = withArrivingName(emptyMolecule(), "methanol", "the file methanol.xyz");
    expect([fromFile.name, fromFile.nameTyped, fromFile.nameNote]).toEqual(
      ["methanol", false, "Name taken from the file methanol.xyz. Type a name to use your own."]);
    const fromLookup = withArrivingName(fromFile, "Acetaldehyde", "PubChem");
    expect([fromLookup.name, fromLookup.nameNote]).toEqual(
      ["Acetaldehyde", "Name taken from PubChem. Type a name to use your own."]);
    const fromSketch = withArrivingName(fromLookup, "C2H6O", "the drawing's formula");
    expect([fromSketch.name, fromSketch.nameNote]).toEqual(
      ["C2H6O", "Name taken from the drawing's formula. Type a name to use your own."]);
  });

  it("keeps a name the researcher typed and says which name the job will use", () => {
    const typed = withTypedName(emptyMolecule(), "my product");
    expect([typed.name, typed.nameTyped, typed.nameNote]).toEqual(["my product", true, undefined]);
    const after = withArrivingName(typed, "Acetaldehyde", "PubChem");
    expect([after.name, after.nameTyped, after.nameNote]).toEqual(["my product", true,
      "The job keeps the name you typed, my product. PubChem names this structure Acetaldehyde."]);
  });

  it("treats a Name field the researcher emptied as not typed, so the next structure fills it", () => {
    const cleared = withTypedName(withTypedName(emptyMolecule(), "x"), "  ");
    expect(cleared.nameTyped).toBe(false);
    expect(withArrivingName(cleared, "methanol", "the file methanol.xyz").name).toBe("methanol");
  });
});
