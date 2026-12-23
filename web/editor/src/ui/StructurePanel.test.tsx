import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { StructureOut } from "../api/types";
import { cellParameters, chains, ligands, StructurePanel, titratable } from "./StructurePanel";

const BASE: StructureOut = {
  schema_version: 2, name: "p", elements: ["N", "C", "C", "O", "Zn", "O"], coordinates_angstrom: [[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0], [9, 0, 0], [12, 0, 0]],
  charge: 0, multiplicity: 1, bonds: [], parent_hash: null, name_chosen: false, content_hash: "sha256:" + "0".repeat(64), electrons: 0,
  v1_issues: [], chemistry_problems: [], chemistry_checked: true, has_metal: true, entry_id: "m1",
  atom_names: ["N", "CA", "C", "O", "ZN", "O"], residue_index: [0, 0, 1, 1, 2, 3],
  residues: [
    { chain: "A", name: "HIE", number: 57, insertion: "", hetero: false, secondary: "none" },
    { chain: "A", name: "GLY", number: 58, insertion: "", hetero: false, secondary: "none" },
    { chain: "A", name: "ZN", number: 301, insertion: "", hetero: true, secondary: "none" },
    { chain: "A", name: "HOH", number: 401, insertion: "", hetero: true, secondary: "none" },
  ],
};

describe("StructurePanel", () => {
  it("lists chains, ligands other than water, and titratable residues", () => {
    expect(chains(BASE)).toEqual([["A", 2]]);
    expect(ligands(BASE).map((l) => l.selection)).toEqual(["resi 301 and chain A"]);
    expect(titratable(BASE).map((l) => l.residue.name)).toEqual(["HIE"]);
  });

  it("runs select and zoom for a ligand, and names the site within 6 Å", () => {
    const run = vi.fn();
    render(<StructurePanel structure={BASE} run={run} />);
    fireEvent.click(screen.getByText("ZN A301"));
    expect(run.mock.calls).toEqual([["select resi 301 and chain A"], ["zoom sele"]]);
    fireEvent.click(screen.getByText("Name the site"));
    expect(run).toHaveBeenLastCalledWith("group site, byres within 6 of (resi 301 and chain A)");
  });

  it("shows the cell parameters of a lattice", () => {
    const p = cellParameters([[5.43, 0, 0], [0, 5.43, 0], [0, 0, 5.43]]);
    expect(p.lengths).toEqual([5.43, 5.43, 5.43]);
    expect(p.angles).toEqual([90, 90, 90]);
    expect(p.volume).toBeCloseTo(160.103, 3);
  });

  it("asks for the k-point mesh of a typed spacing", () => {
    const run = vi.fn();
    render(<StructurePanel structure={{ ...BASE, residues: null, residue_index: null, lattice: [[3, 0, 0], [0, 3, 0], [0, 0, 3]] }} run={run} />);
    fireEvent.change(screen.getByLabelText(/k-point spacing/), { target: { value: "0.2" } });
    fireEvent.click(screen.getByText("Mesh"));
    expect(run).toHaveBeenLastCalledWith("kpoints 0.2");
  });
});
