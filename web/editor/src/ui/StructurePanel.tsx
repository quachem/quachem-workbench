// The side panel for proteins and crystals: the chains and the ligands of a structure with
// residues, the states of its titratable residues and its quantum region; the lattice
// parameters, space group and k-point mesh of a structure with a lattice. Every button runs an
// editor command, so the panel adds no action the command line lacks.
import { useState } from "react";
import type { StructureOut } from "../api/types";

type Run = (line: string) => void;

const WATERS = new Set(["HOH", "WAT", "DOD", "H2O", "TIP3", "TIP", "SOL"]);
const POLYMER = new Set(["ALA", "ARG", "ASN", "ASP", "CYS", "GLN", "GLU", "GLY", "HIS", "ILE", "LEU", "LYS", "MET", "PHE", "PRO", "SER",
  "THR", "TRP", "TYR", "VAL", "HID", "HIE", "HIP", "ASH", "GLH", "LYN", "CYX", "CYM", "MSE", "ACE", "NME", "NMA",
  "A", "C", "G", "U", "I", "DA", "DC", "DG", "DT", "DI"]);
/** The residue names that carry a protonation state (chem/protonate.py, STATES). */
export const TITRATABLE = new Set(["HID", "HIE", "HIP", "HIS", "ASP", "ASH", "GLU", "GLH", "LYS", "LYN", "CYS", "CYX", "CYM", "TYR", "ARG"]);
/** The active-site radius the panel's button uses, in Å (provisional; docs/decisions.md,
 * "Quantum regions in the 3D editor"). */
export const SITE_RADIUS = 6;

type Residue = NonNullable<StructureOut["residues"]>[number];

export interface PanelResidue {
  readonly residue: Residue;
  readonly selection: string;
}

const select = (r: Residue) => `resi ${r.number}${r.insertion ?? ""} and chain ${r.chain}`;

/** The chains with their residue counts, in the order they appear. */
export function chains(s: StructureOut): [string, number][] {
  const counts = new Map<string, number>();
  for (const r of s.residues ?? []) {
    if (POLYMER.has(r.name)) counts.set(r.chain, (counts.get(r.chain) ?? 0) + 1);
  }
  return [...counts];
}

/** Every residue that is neither polymer nor water: ligands, cofactors and ions. */
export function ligands(s: StructureOut): PanelResidue[] {
  return (s.residues ?? []).filter((r) => !POLYMER.has(r.name) && !WATERS.has(r.name)).map((residue) => ({ residue, selection: select(residue) }));
}

export function titratable(s: StructureOut): PanelResidue[] {
  return (s.residues ?? []).filter((r) => TITRATABLE.has(r.name)).map((residue) => ({ residue, selection: select(residue) }));
}

/** The lengths in Å, the angles in degrees and the volume in Å³ of a lattice. */
export function cellParameters(lattice: NonNullable<StructureOut["lattice"]>): { lengths: number[]; angles: number[]; volume: number } {
  const [a, b, c] = lattice;
  const dot = (u: readonly number[], v: readonly number[]) => u[0]! * v[0]! + u[1]! * v[1]! + u[2]! * v[2]!;
  const len = (u: readonly number[]) => Math.sqrt(dot(u, u));
  const angle = (u: readonly number[], v: readonly number[]) => (Math.acos(Math.max(-1, Math.min(1, dot(u, v) / (len(u) * len(v))))) * 180) / Math.PI;
  const cross = [b[1] * c[2] - b[2] * c[1], b[2] * c[0] - b[0] * c[2], b[0] * c[1] - b[1] * c[0]];
  return { lengths: [len(a), len(b), len(c)], angles: [angle(b, c), angle(a, c), angle(a, b)], volume: Math.abs(dot(a, cross)) };
}

export function StructurePanel({ structure, run }: { structure: StructureOut; run: Run }) {
  const [spacing, setSpacing] = useState("");
  const qm = structure.groups?.qm ?? null;
  const hasResidues = Boolean(structure.residues && structure.residues.length > 0);
  if (!hasResidues && !structure.lattice) return null;
  const found = ligands(structure);
  const states = titratable(structure);
  return (
    <aside className="qcw-panel" aria-label="Structure" data-testid="structure-panel">
      {hasResidues && (
        <>
          <h3>Chains</h3>
          <ul>
            {chains(structure).map(([chain, count]) => (
              <li key={chain}>
                <button type="button" className="qcw-link" onClick={() => run(`select chain ${chain} and polymer`)}>Chain {chain}</button> {count} residues
              </li>
            ))}
          </ul>
          <h3>Ligands</h3>
          {found.length === 0 ? <p>None besides water.</p> : (
            <ul>
              {found.map(({ residue, selection }) => (
                <li key={selection}>
                  <button type="button" className="qcw-link" onClick={() => { run(`select ${selection}`); run("zoom sele"); }}>
                    {residue.name} {residue.chain}{residue.number}{residue.insertion}
                  </button>{" "}
                  <button type="button" className="qcw-link" onClick={() => run(`group site, byres within ${SITE_RADIUS} of (${selection})`)}>Name the site</button>
                </li>
              ))}
            </ul>
          )}
          <h3>Protonation</h3>
          <button type="button" onClick={() => run("protonate")}>Add hydrogens at pH 7</button>
          {states.length > 0 && (
            <ul data-testid="titratable">
              {states.map(({ residue, selection }) => (
                <li key={selection}>
                  <button type="button" className="qcw-link" onClick={() => run(`select ${selection}`)}>{residue.name} {residue.chain}{residue.number}{residue.insertion}</button>
                </li>
              ))}
            </ul>
          )}
          <h3>Quantum region</h3>
          {qm ? (
            <p>
              {qm.length} atoms. <button type="button" className="qcw-link" onClick={() => run("qmregion")}>Describe</button>{" "}
              <button type="button" className="qcw-link" onClick={() => run("cluster")}>Make a cluster model</button>
            </p>
          ) : <p>Select atoms, then type <code>qmregion sele</code>.</p>}
        </>
      )}
      {structure.lattice && (() => {
        const p = cellParameters(structure.lattice);
        return (
          <>
            <h3>Cell</h3>
            <p data-testid="cell-parameters">
              a {p.lengths[0]!.toFixed(4)}, b {p.lengths[1]!.toFixed(4)}, c {p.lengths[2]!.toFixed(4)} Å<br />
              α {p.angles[0]!.toFixed(2)}°, β {p.angles[1]!.toFixed(2)}°, γ {p.angles[2]!.toFixed(2)}°<br />
              volume {p.volume.toFixed(3)} Å³
            </p>
            <button type="button" onClick={() => run("spacegroup")}>Space group</button>{" "}
            <button type="button" onClick={() => run("cell")}>Describe the cell</button>
            <form className="qcw-kpoints" onSubmit={(e) => { e.preventDefault(); if (spacing.trim()) run(`kpoints ${spacing.trim()}`); }}>
              <label>k-point spacing (1/Å) <input value={spacing} onChange={(e) => setSpacing(e.target.value)} inputMode="decimal" size={6} /></label>
              <button type="submit">Mesh</button>
            </form>
          </>
        );
      })()}
    </aside>
  );
}
