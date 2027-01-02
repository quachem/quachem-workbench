import { describe, expect, it } from "vitest";
import type { StructureRecord } from "../api/types";
import { atomList, atomText, crystalFromFile, crystalFromRecord, EMPTY_PERIODIC, periodicProblems, periodicSubmission } from "./periodicInput";

const SLAB = { schema_version: 2, name: "slab", elements: ["B", "N", "He"], coordinates_angstrom: [[0, 0, 0], [1, 1, 0], [0, 0, 3]],
  charge: 0, multiplicity: 1, bonds: null, parent_hash: null, lattice: [[2.5, 0, 0], [0, 2.5, 0], [0, 0, 20]], pbc: [true, true, false],
  groups: { fixed: [0, 1], Adsorbate: [2] } } as unknown as StructureRecord;

describe("the job input for crystals", () => {
  it("names the task and leaves the defaults out for a silicon file", () => {
    const out = periodicSubmission({ ...EMPTY_PERIODIC, task: "relax-cell", crystals: [crystalFromFile("Si primitive.cif", "data_si\n")] });
    expect(out.input_toml).toBe('[periodic]\ntask = "relax-cell"\n\n[[crystal]]\nname = "Si primitive"\nfile = "crystal-1.cif"\n');
    expect(atob(out.script_files["crystal-1.cif"]!)).toBe("data_si\n");
  });
  it("writes a changed method, density, smearing, bands and band-gap step", () => {
    const out = periodicSubmission({ ...EMPTY_PERIODIC, method: "pbesol", density: "30", smearing: true, bands: true, bandGap: "pbe0",
      bandGapDensity: "15", crystals: [crystalFromFile("POSCAR", "Si\n")] });
    expect(out.input_toml).toBe('[periodic]\ntask = "single-point"\nmethod = "pbesol"\nkpoint_density = 30\nsmearing = true\nbands = true\n\n' +
      '[periodic.band_gap]\nmethod = "pbe0"\nkpoint_density = 15\n\n[[crystal]]\nname = "POSCAR"\nfile = "crystal-1.vasp"\n');
  });
  it("writes the equation-of-state table without a task, a band structure or a band-gap step", () => {
    const silicon = [crystalFromFile("Si.cif", "data_si\n")];
    const crystal = '\n[[crystal]]\nname = "Si"\nfile = "crystal-1.cif"\n';
    expect(periodicSubmission({ ...EMPTY_PERIODIC, task: "equation-of-state", bands: true, bandGap: "hse06", crystals: silicon }).input_toml)
      .toBe(`[periodic]\n\n[equation_of_state]\n${crystal}`);
    expect(periodicSubmission({ ...EMPTY_PERIODIC, task: "equation-of-state", eosPoints: "9", eosRange: "4.5", eosAtoms: "hold", crystals: silicon }).input_toml)
      .toBe(`[periodic]\n\n[equation_of_state]\npoints = 9\nrange_percent = 4.5\nrelax_atoms = false\n${crystal}`);
  });
  it("refuses an equation of state with too few volumes, too wide a range or two crystals", () => {
    const silicon = crystalFromFile("Si.cif", "data_si\n");
    expect(periodicProblems({ ...EMPTY_PERIODIC, task: "equation-of-state", eosPoints: "4", eosRange: "20", crystals: [silicon, silicon] })).toEqual([
      "The number of volumes must be a whole number from 5 to 15.", "The volume range must be a number from 1 to 15%.",
      "An equation of state takes one crystal. Remove the others, or submit each one on its own."]);
  });
  it("writes the elastic-constants table without a task, a band structure or a band-gap step", () => {
    const silicon = [crystalFromFile("Si.cif", "data_si\n")];
    const crystal = '\n[[crystal]]\nname = "Si"\nfile = "crystal-1.cif"\n';
    expect(periodicSubmission({ ...EMPTY_PERIODIC, task: "elastic-constants", bands: true, bandGap: "hse06", crystals: silicon }).input_toml)
      .toBe(`[periodic]\n\n[elastic_constants]\n${crystal}`);
    expect(periodicSubmission({ ...EMPTY_PERIODIC, task: "elastic-constants", elasticStrain: "0.6", crystals: silicon }).input_toml)
      .toBe(`[periodic]\n\n[elastic_constants]\nmax_strain_percent = 0.6\n${crystal}`);
  });
  it("refuses elastic constants with too large a strain or two crystals", () => {
    const silicon = crystalFromFile("Si.cif", "data_si\n");
    expect(periodicProblems({ ...EMPTY_PERIODIC, task: "elastic-constants", elasticStrain: "5", crystals: [silicon, silicon] })).toEqual([
      "The largest strain must be a number from 0.2 to 3%.",
      "Elastic constants take one crystal. Remove the others, or submit each one on its own."]);
  });
  it("takes the slab, the fixed atoms and the adsorbate from the editor's structure and its groups", () => {
    const crystal = crystalFromRecord(SLAB, null);
    expect(crystal).toMatchObject({ name: "slab", slab: true, fixed: "1-2", adsorbate: "3" });
    const out = periodicSubmission({ ...EMPTY_PERIODIC, task: "relax-atoms", crystals: [crystal] });
    expect(out.input_toml).toContain('file = "crystal-1.json"\nslab = true\nfixed_atoms = [0, 1]\nadsorbate_atoms = [2]\n');
  });
  it("sets the fixed atoms aside for a task that relaxes nothing", () => {
    expect(periodicSubmission({ ...EMPTY_PERIODIC, crystals: [crystalFromRecord(SLAB, null)] }).input_toml).toContain("fixed_atoms = []\n");
  });
  it("reads and writes 1-based atom ranges", () => {
    expect(atomList("1-3, 9")).toEqual([0, 1, 2, 8]);
    expect(atomText([8, 0, 1, 2])).toBe("1-3, 9");
    expect([atomList("0"), atomList("3-1"), atomList("a")]).toEqual([null, null, null]);
  });
  it("asks for a crystal and a density before it asks the service", () => {
    expect(periodicProblems({ ...EMPTY_PERIODIC, density: "x" })).toEqual([
      "Add a crystal: choose a CIF, POSCAR or extended XYZ file, or open the 3D editor.",
      "The k-point density must be a number above 0 and at most 200 Å."]);
  });
});
