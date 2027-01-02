import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { MockWorkbench } from "../api/mock/mockApi";
import { emptyMolecule, type Draft } from "./draft";
import { NO_NMR, NO_UV_VIS } from "./jobInput";
import { PERIODIC_NOTE } from "./CrystalJobForm";
import { QMMM_NOTE } from "./ProteinJobForm";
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

  it("are none for the UV-Vis step's defaults, and name TDA or a basis set no tier tested", async () => {
    const step = { ...NO_UV_VIS, enabled: true };
    expect(await notes(draft({ uvVis: { ...step, solvent: "ethanol" } }))).toEqual([]);
    expect(await notes(draft({ uvVis: { ...step, approximation: "tda" } })))
      .toEqual(["UV-Vis spectra with CAM-B3LYP/def2-TZVP (TDA) are unvalidated. Please check your work."]);
    expect(await notes(draft({ uvVis: { ...step, method: "pbe0", basis: "def2-svp" } })))
      .toEqual(["UV-Vis spectra with PBE0/def2-SVP are unvalidated. Please check your work."]);
  });

  it("name metals in the exact wording for a molecule with zinc", async () => {
    const zinc = { ...emptyMolecule(), name: "zinc chloride", kind: "xyz" as const, text: "Zn 0 0 0\nCl 2.1 0 0\nCl -2.1 0 0" };
    expect(await notes(draft({ molecules: [zinc] }))).toEqual(["Metals are unvalidated. Please check your work."]);
  });

  it("are none for the single-point energy of a bromide or an ion of charge +1 or -1", async () => {
    const molecule = (text: string, charge = "") => [{ ...emptyMolecule(), name: "m", kind: "xyz" as const, text, charge }];
    expect(await notes(draft({ molecules: molecule("H 0 0 0\nBr 1.4 0 0") }))).toEqual([]);
    expect(await notes(draft({ molecules: molecule("N 0 0 0\nH 0 0 1", "1") }))).toEqual([]);
    expect(await notes(draft({ molecules: molecule("O 0 0 0\nH 0 0 1", "-1") }))).toEqual([]);
  });
});

const xyz = (text: string, charge = "") => [{ ...emptyMolecule(), name: "m", kind: "xyz" as const, text, charge }];
const chain = Array.from({ length: 37 }, (_, i) => `C ${i} 0 0`).join("\n");
/** One draft for each capability of docs/validation-status.md that carries a note, by the capability's name there. */
const DRAFT_FOR: Record<string, Partial<Draft>> = {
  "This method and basis set": { method: "b3lyp-d3bj", basis: "def2-svp" },
  Metals: { molecules: xyz("Zn 0 0 0") },
  "Molecules with other elements": { task: "opt", molecules: xyz("Br 0 0 0\nBr 2.3 0 0") },
  "Charged molecules": { task: "opt", molecules: xyz("O 0 0 0\nH 0 0 0.97", "-1") },
  "Molecules of more than 36 atoms": { molecules: xyz(chain) },
  Thermochemistry: { task: "opt-freq" },
  "IR intensities": { task: "opt-freq" },
  "UV-Vis spectra with this method": { uvVis: { ...NO_UV_VIS, enabled: true, approximation: "tda" } },
  "NMR shifts": { nmr: { ...NO_NMR, enabled: true } },
  "Transition-state searches": { task: "ts" },
  "Relaxed scans": { task: "scan" },
  "Your own scripts": { mode: "script" },
};
const SUBJECT: Record<string, string> = { "This method and basis set": "B3LYP-D3(BJ)/def2-SVP is", "Molecules with other elements": "Molecules with Br are",
  "UV-Vis spectra with this method": "UV-Vis spectra with CAM-B3LYP/def2-TZVP (TDA) are" };

describe("every capability the validation suite has not checked", () => {
  // The page is written from the registry (core/validation_status.py), so a new capability fails here until the form shows its note.
  const rows = readFileSync(join(process.cwd(), "../../docs/validation-status.md"), "utf8").split("\n")
    .filter((l) => l.startsWith("| ") && l.includes("Please check your work.")).map((l) => l.split("|").map((c) => c.trim()));

  it("shows its note on the New job form as soon as a job uses it", async () => {
    expect(rows.length).toBeGreaterThan(10);
    for (const row of rows) {
      const [name, note] = [row[1]!, row[6]!];
      if (name === "QM/MM") {
        expect(QMMM_NOTE).toBe(note); // the protein form shows it for every job (ProteinResultViews.test.tsx)
        continue;
      }
      if (name === "Periodic DFT") {
        expect(PERIODIC_NOTE).toBe(note); // the crystal form shows it for every job (CrystalJobForm.test.tsx)
        continue;
      }
      const fields = DRAFT_FOR[name];
      if (!fields) throw new Error(`no draft for ${name}: does the New job form show its note?`);
      const wanted = SUBJECT[name] ? `${SUBJECT[name]} unvalidated. Please check your work.` : note;
      expect(await notes(draft(fields)), name).toContain(wanted);
    }
  });

  it("keeps its note while a number of the step is half typed", async () => {
    const scan = { coordinates: [{ kind: "distance" as const, atoms: [1], start: Number.NaN, stop: 2, points: 5 }] };
    expect(await notes(draft({ task: "scan", scan }))).toEqual(["Relaxed scans are unvalidated. Please check your work."]);
    expect(await notes(draft({ uvVis: { ...NO_UV_VIS, enabled: true, approximation: "tda", states: Number.NaN } })))
      .toEqual(["UV-Vis spectra with CAM-B3LYP/def2-TZVP (TDA) are unvalidated. Please check your work."]);
  });
});
