import { describe, expect, it } from "vitest";
import { draftProblems, emptyMolecule, fromFragments, moleculeProblem, reactionProblems, rolesOf, scanAtomProblems, sceneMolecules, toNmrSetSubmission, toSubmission, withArrivingName, withKind, withTypedName, withEditedStructure, withPurpose, withTypedText, xyzAtomCount, type Draft, type DraftMolecule } from "./draft";

const NITROGEN = { schema_version: 1 as const, elements: ["N"], coordinates_angstrom: [[0, 0, 0]] as [number, number, number][], charge: 0, multiplicity: 1, bonds: [] };
const HISTORY = { log: "element O, 1  # typed\n", start: NITROGEN, startCharge: 0, endCharge: 0 };
// A starting structure as the service exports it: a molecule record with its bonds.
const ETHANOL_START = { schema_version: 1 as const, name: "ethanol", elements: ["O", "H"],
  coordinates_angstrom: [[0, 0, 0], [0, 0.75720000045, -0.4692]] as [number, number, number][], charge: 0, multiplicity: 1,
  bonds: [[0, 1, 1]] as [number, number, number][], parent_hash: null };

const draft = (fields: Partial<Draft> = {}): Draft => ({ project: "prj-thesis", task: "opt-freq", method: null, basis: null,
  target: "local", device: "auto", startAt: null, priority: "0", after: [], setName: "",
  molecules: [{ name: "acetaldehyde", kind: "smiles", text: "CC=O", charge: "" }], ...fields });

const molecule = (elements: string[], coordinates: [number, number, number][]) =>
  ({ schema_version: 1 as const, elements, coordinates_angstrom: coordinates, charge: 0, multiplicity: 1 });
const WATER = molecule(["O", "H", "H"], [[0, 0, 0], [0, 0.76, -0.47], [0, -0.76, -0.47]]);
const METHANE = molecule(["C", "H", "H", "H", "H"], [[0, 0, 0], [1, 1, 1], [-1, -1, 1], [-1, 1, -1], [1, -1, -1]]);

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

describe("separate molecules", () => {
  it("turns two separate molecules into two named rows, each with its own structure", () => {
    const rows = fromFragments(emptyMolecule(), [
      { formula: "H2O", smiles: "O", xyz: "3\n\nO 0 0 0\nH 0 0.76 -0.47\nH 0 -0.76 -0.47\n", molecule: WATER },
      { formula: "CH4", smiles: "C", xyz: "5\n\nC 0 0 0\nH 1 1 1\nH -1 -1 1\nH -1 1 -1\nH 1 -1 -1\n", molecule: METHANE },
    ], "the drawing");
    expect(rows.map((r) => [r.name, r.kind, r.text.split("\n")[0]])).toEqual([["H2O", "xyz", "3"], ["CH4", "xyz", "5"]]);
    expect(rows[0]!.origin).toBe("H2O, molecule 1 of 2 from the drawing.");
  });

  it("gives each row the formal charge of its own molecule", () => {
    const ion = { ...molecule(["Na"], [[0, 0, 0]]), charge: 1 };
    const rows = fromFragments(emptyMolecule(), [{ formula: "Na", smiles: "[Na+]", xyz: "1\n\nNa 0 0 0\n", molecule: ion },
      { formula: "H2O", smiles: "O", xyz: "3\n\n", molecule: WATER }], "the file salt.sdf");
    expect(rows.map((r) => r.charge)).toEqual(["1", "0"]);
  });
});

describe("a SMILES row with a dot", () => {
  it("is refused until the researcher has chosen what to do with its molecules", () => {
    expect(draftProblems(draft({ molecules: [{ name: "water and methane", kind: "smiles", text: "O.C", charge: "" }] }))).toEqual([
      "Molecule 1: the dot in this SMILES string separates molecules. Choose Use these molecules, then choose what to do with each."]);
  });
});

describe("a refusal that names a molecule", () => {
  const two = draft({ molecules: [
    { name: "water", kind: "smiles", text: "O", charge: "" },
    { name: "oops", kind: "smiles", text: "O2", charge: "" }] });

  it("is matched to the second molecule with the service's reason", () => {
    expect(moleculeProblem(two, "input.toml: molecule 'oops': RDKit could not parse the SMILES string 'O2'")).toEqual({
      index: 1, reason: "RDKit could not parse the SMILES string 'O2'" });
  });

  it("is not matched when the refusal names no molecule of the form", () => {
    expect(moleculeProblem(two, "input.toml: molecule 'gone': too many atoms")).toBeNull();
    expect(moleculeProblem(two, "the target is not available")).toBeNull();
  });
});

describe("where typed text came from", () => {
  it("says a SMILES string was typed, and that an XYZ block was typed, and says nothing for empty text", () => {
    const smiles = withTypedText(emptyMolecule(), "CCO");
    expect(smiles.origin).toBe("Typed as a SMILES string");
    expect(withTypedText({ ...emptyMolecule(), kind: "xyz" }, "O 0 0 0").origin).toBe("Typed as XYZ coordinates");
    expect(withTypedText(smiles, "  ").origin).toBeUndefined();
  });

  it("drops the credit of an earlier PubChem lookup when the text is typed over", () => {
    const looked = { ...emptyMolecule(), text: "CC=O", origin: "From PubChem: Acetaldehyde (C2H4O)",
      credit: { text: "Structure from PubChem, compound 177", url: "https://pubchem.ncbi.nlm.nih.gov/compound/177" } };
    expect(withTypedText(looked, "CCO").credit).toBeUndefined();
  });

  it("drops the 3D editor's history when the structure text is typed over, since the log no longer describes it", () => {
    const edited = { ...emptyMolecule(), kind: "xyz" as const, text: "1\n\nO 0 0 0", edit: HISTORY };
    expect(withTypedText(edited, "1\n\nN 0 0 0").edit).toBeUndefined();
  });
});

describe("a structure from the 3D editor", () => {
  const EDITED = { xyz: "3\nC3H8O\nO 0 0 0\n", log: "fragment methyl, 9  # typed\n", name: "C3H8O", charge: 0,
    start: { record: ETHANOL_START, charge: 0 } };
  const edited = () => withEditedStructure(emptyMolecule(), EDITED, "Edited in the 3D editor (1 command).");

  it("fills the XYZ field, the charge and the history, and names the row by the editor's name", () => {
    expect(edited()).toMatchObject({
      name: "C3H8O", kind: "xyz", text: "3\nC3H8O\nO 0 0 0\n", charge: "0", origin: "Edited in the 3D editor (1 command).",
      edit: { log: "fragment methyl, 9  # typed\n", start: ETHANOL_START, startCharge: 0, endCharge: 0 } });
  });

  it("keeps no history for a session without commands", () => {
    const opened = { ...EDITED, log: "# qcw editor log 1\n# start sha256:" + "0".repeat(64) + "\n# end sha256:" + "0".repeat(64) + "\n" };
    expect(withEditedStructure(emptyMolecule(), opened, "Opened in the 3D editor, with no edits.").edit).toBeUndefined();
  });

  it("keeps a name the researcher typed", () => {
    const typed = { ...emptyMolecule(), name: "ether", nameTyped: true };
    expect(withEditedStructure(typed, EDITED, "Edited in the 3D editor (1 command).").name).toBe("ether");
  });

  it("keeps the history when the researcher changes the charge", () => {
    expect({ ...edited(), charge: "1" }.edit?.endCharge).toBe(0);
  });

  it("drops the history when the researcher switches the row to SMILES", () => {
    expect(withKind(edited(), "smiles").edit).toBeUndefined();
  });

  it("keeps the history when the researcher chooses the kind the row already has", () => {
    expect(withKind(edited(), "xyz").edit?.log).toBe("fragment methyl, 9  # typed\n");
  });

  it("sends the history as the molecule's edit_ fields", () => {
    const draft: Draft = { project: "p", molecules: [edited()], task: "opt", method: null, basis: null, target: "local", device: "auto",
      startAt: null, priority: "0", after: [], setName: "" };
    expect(toSubmission(draft).input_toml).toContain('edit_log = "fragment methyl, 9  # typed\\n"\n'
      + 'edit_start = { schema_version = 1, name = "ethanol", elements = ["O", "H"], '
      + "coordinates_angstrom = [[0, 0, 0], [0, 0.75720000045, -0.4692]], charge = 0, multiplicity = 1, bonds = [[0, 1, 1]] }\n"
      + "edit_start_charge = 0\nedit_end_charge = 0\n");
  });
});

describe("the UV-Vis step in the draft", () => {
  const step = { enabled: true, method: null, basis: null, approximation: null, states: 20, minWavelengthNm: null, spin: null, solvent: "ethanol" };

  it("sends the step in the job input", () => {
    expect(toSubmission(draft({ uvVis: step })).input_toml).toBe('[calculation]\ntask = "opt-freq"\n\n[calculation.uv_vis]\n' +
      'states = 20\nsolvent = "ethanol"\n\n[[molecule]]\nname = "acetaldehyde"\nsmiles = "CC=O"\n');
  });

  it("loads an older draft without the step as a job without UV-Vis", () => {
    const older = draft();
    expect("uvVis" in older).toBe(false);
    expect(toSubmission(older).input_toml).not.toContain("uv_vis");
    expect(draftProblems(older)).toEqual([]);
  });

  it("keeps the step when the draft is copied with other fields changed", () => {
    expect({ ...draft({ uvVis: step }), task: "freq" as const }.uvVis).toEqual(step);
  });

  it("refuses a state count and a wavelength outside the service's ranges", () => {
    expect(draftProblems(draft({ uvVis: { ...step, states: 51, minWavelengthNm: 40 } }))).toEqual([
      "UV-Vis: the number of states must be a whole number from 1 to 50.",
      "UV-Vis: the wavelength must be a number of nm between 50 and 2000."]);
    expect(draftProblems(draft({ uvVis: { ...step, states: Number.NaN } }))).toHaveLength(1);
    expect(draftProblems(draft({ uvVis: { ...step, enabled: false, states: 99 } }))).toEqual([]);
  });
});

describe("the scan's checks", () => {
  it("names a dihedral without four different atoms and a scan above 441 points", async () => {
    const { scanProblems } = await import("./draft");
    expect(scanProblems({ coordinates: [{ kind: "dihedral", atoms: [1, 2, 2, 4], start: 0, stop: 180, points: 7 }] }))
      .toEqual(["Scan coordinate 1: a dihedral needs 4 different atom numbers, counted from 1."]);
    expect(scanProblems({ coordinates: [{ kind: "distance", atoms: [1, 2], start: 1, stop: 2, points: 51 },
      { kind: "distance", atoms: [2, 3], start: 1, stop: 2, points: 51 }] }))
      .toEqual(["This scan has 2601 points; a scan can have at most 441. Use fewer points per coordinate."]);
  });
});

describe("an NMR set from the New job form", () => {
  it("is submitted as an NMR set when the NMR step asks for a conformer search", () => {
    const d = draft({ nmr: { enabled: true, method: null, conformerSearch: true }, setName: "" });
    const out = toNmrSetSubmission(d)!;
    expect(out.conformer_search).toBe(true);
    expect(out.input_toml).toContain("[calculation.nmr]");
  });

  it("is an ordinary submission without the conformer search", () => {
    expect(toNmrSetSubmission(draft({ nmr: { enabled: true, method: null, conformerSearch: false } }))).toBeNull();
  });
});


describe("sceneMolecules", () => {
  it("makes one xyz molecule of each scene structure, named by the structure or its position", () => {
    const out = sceneMolecules([{ xyz: "1\n\nO 0 0 0\n", name: "butane conformer 1", charge: 0 }, { xyz: "1\n\nO 0 0 1\n", name: null, charge: -1 }]);
    expect(out.map((m) => [m.name, m.kind, m.charge, m.nameTyped])).toEqual([["butane conformer 1", "xyz", "0", true], ["structure 2", "xyz", "-1", false]]);
    expect(out[1]!.origin).toBe("Structure 2 of 2 from the 3D editor's scene.");
  });
});

describe("the roles of a reaction's molecules", () => {
  const m = (fields: Partial<DraftMolecule> = {}): DraftMolecule => ({ ...emptyMolecule(), ...fields });
  it("are a reactant, the transition-state guess and products in that order until the researcher chooses", () => {
    expect(rolesOf([m(), m(), m(), m()])).toEqual(["reactant", "ts", "product", "product"]);
    expect(rolesOf([m({ role: "ts" }), m(), m()])).toEqual(["ts", "reactant", "product"]);
  });
  it("must include exactly one guess and a reactant, with whole counts", () => {
    expect(reactionProblems([m()])).toEqual(["A reaction needs exactly one transition-state guess. Add it in section 1 and give it that role."]);
    expect(reactionProblems([m({ role: "ts" }), m({ role: "product" })])).toEqual(["A reaction needs at least one reactant."]);
    expect(reactionProblems([m({ count: "0" }), m()])).toEqual(["Molecule 1: the count must be a whole number, 1 or more."]);
    expect(reactionProblems([m({ count: "2" }), m()])).toEqual([]);
  });
});

describe("a scan's atom numbers", () => {
  const scan = (atoms: number[]) => ({ coordinates: [{ kind: "distance" as const, atoms, start: 1, stop: 2, points: 3 }] });
  const water = { ...emptyMolecule(), kind: "xyz" as const, text: "3\n\nO 0 0 0\nH 0 0 1\nH 0 1 0" };
  it("are refused when the molecule given as coordinates has fewer atoms", () => {
    expect(scanAtomProblems(scan([1, 4]), [water])).toEqual(["Atom 4 is not in this molecule, which has 3 atoms."]);
    expect(scanAtomProblems(scan([1, 3]), [water])).toEqual([]);
    expect(scanAtomProblems(scan([1, 4]), [{ ...emptyMolecule(), text: "O" }])).toEqual([]);
  });
});

describe("the purpose a structure from the 3D editor comes with", () => {
  const draft = (fields: Partial<Draft>): Draft => ({ project: "p", molecules: [emptyMolecule(), emptyMolecule(), emptyMolecule()], task: "opt-freq", method: null, basis: null,
    target: "", device: "auto", startAt: null, priority: "0", after: [], setName: "", ...fields });
  it("gives the molecule the guess's role in a reaction barrier, and its own role to the earlier guess", () => {
    const d = withPurpose(draft({ mode: "reaction" }), 2, { task: "ts" });
    expect([d.mode, d.task, d.molecules.map((m) => m.role)]).toEqual(["reaction", "opt-freq", ["reactant", "product", "ts"]]);
  });
  it("sets the task to a transition-state search for any other job", () => {
    expect(withPurpose(draft({}), 0, { task: "ts" }).task).toBe("ts");
  });
  it("sets a scan of the marked coordinate from its value over the next 1 Å", () => {
    const d = withPurpose(draft({ mode: "reaction" }), 0, { task: "scan", coordinate: { kind: "distance", atoms: [1, 3], value: 1.065 } });
    expect([d.mode, d.task, d.scan]).toEqual(["preset", "scan", { coordinates: [{ kind: "distance", atoms: [1, 3], start: 1.065, stop: 2.065, points: 11 }] }]);
  });
});
