"""Write the capped-residue fixtures of the QM/MM tests: Ace-Ala-NMe and Ace-Asp-NMe (the Asp
side chain charged), each with two waters, as ProteinSystem records with Amber atom names.

The coordinates come from RDKit's ETKDG embedding with a fixed seed and an MMFF94 minimisation,
and the waters are placed at fixed offsets from atoms of the peptide. Run once from the
repository root and commit the output:

    python -m uv run --extra app python tests/fixtures/protein/make_fixtures.py
"""

import json
from pathlib import Path

import numpy as np
from rdkit import Chem
from rdkit.Chem import AllChem

HERE = Path(__file__).parent
# Heavy atoms by map number: (residue, number, name). Hydrogens take their names from HYDROGENS.
ALA = ("[CH3:1][C:2](=[O:3])[NH:4][C@@H:5]([CH3:6])[C:7](=[O:8])[NH:9][CH3:10]",
       {1: ("ACE", 1, "CH3"), 2: ("ACE", 1, "C"), 3: ("ACE", 1, "O"), 4: ("ALA", 2, "N"),
        5: ("ALA", 2, "CA"), 6: ("ALA", 2, "CB"), 7: ("ALA", 2, "C"), 8: ("ALA", 2, "O"),
        9: ("NME", 3, "N"), 10: ("NME", 3, "C")})
ASP = ("[CH3:1][C:2](=[O:3])[NH:4][C@@H:5]([CH2:6][C:11](=[O:12])[O-:13])"
       "[C:7](=[O:8])[NH:9][CH3:10]",
       {1: ("ACE", 1, "CH3"), 2: ("ACE", 1, "C"), 3: ("ACE", 1, "O"), 4: ("ASP", 2, "N"),
        5: ("ASP", 2, "CA"), 6: ("ASP", 2, "CB"), 11: ("ASP", 2, "CG"), 12: ("ASP", 2, "OD1"),
        13: ("ASP", 2, "OD2"), 7: ("ASP", 2, "C"), 8: ("ASP", 2, "O"), 9: ("NME", 3, "N"),
        10: ("NME", 3, "C")})
HYDROGENS = {("ACE", "CH3"): ["H1", "H2", "H3"], ("ALA", "N"): ["H"], ("ASP", "N"): ["H"],
             ("ALA", "CA"): ["HA"], ("ASP", "CA"): ["HA"], ("ALA", "CB"): ["HB1", "HB2", "HB3"],
             ("ASP", "CB"): ["HB2", "HB3"], ("NME", "N"): ["H"], ("NME", "C"): ["H1", "H2", "H3"]}
ORDER = {"ACE": ["H1", "CH3", "H2", "H3", "C", "O"],
         "ALA": ["N", "H", "CA", "HA", "CB", "HB1", "HB2", "HB3", "C", "O"],
         "ASP": ["N", "H", "CA", "HA", "CB", "HB2", "HB3", "CG", "OD1", "OD2", "C", "O"],
         "NME": ["N", "H", "C", "H1", "H2", "H3"]}


WATER = np.array([(0.0, 0.0, 0.0), (0.9572, 0.0, 0.0), (-0.2400, 0.9266, 0.0)])


def place_water(coords, centre):
    """The first water, over the 26 directions of a cube from `centre` at 3.0 Å, whose oxygen is
    at least 2.6 Å and whose hydrogens are at least 2.0 Å from every atom."""
    directions = [(x, y, z) for x in (0, 1, -1) for y in (0, 1, -1) for z in (0, 1, -1)][1:]
    for direction in directions:
        d = np.array(direction, dtype=float)
        water = centre + 3.0 * d / np.linalg.norm(d) + WATER
        gaps = np.linalg.norm(water[:, None] - coords[None], axis=-1).min(axis=1)
        if gaps[0] >= 2.6 and gaps[1:].min() >= 2.0:
            return water
    raise AssertionError("no free place for a water")


def build(smiles, heavy, waters_near):
    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    AllChem.EmbedMolecule(mol, randomSeed=7)
    AllChem.MMFFOptimizeMolecule(mol)
    xyz = mol.GetConformer().GetPositions()
    label = {}
    for atom in mol.GetAtoms():
        if atom.GetAtomMapNum():
            label[atom.GetIdx()] = heavy[atom.GetAtomMapNum()]
    for atom in mol.GetAtoms():
        if atom.GetSymbol() == "H":
            parent = atom.GetNeighbors()[0].GetIdx()
            residue, number, name = label[parent]
            names = HYDROGENS[(residue, name)]
            taken = sum(1 for v in label.values() if v[:2] == (residue, number) and v[2] in names)
            label[atom.GetIdx()] = (residue, number, names[taken])
    rows = sorted(label, key=lambda i: (label[i][1], ORDER[label[i][0]].index(label[i][2])))
    new_index = {old: new for new, old in enumerate(rows)}
    atoms = [{"element": mol.GetAtomWithIdx(i).GetSymbol(), "name": label[i][2],
              "residue": label[i][0], "residue_number": label[i][1], "chain": "A",
              "xyz": [round(float(c), 4) for c in xyz[i]]} for i in rows]
    bonds = sorted((min(new_index[b.GetBeginAtomIdx()], new_index[b.GetEndAtomIdx()]),
                    max(new_index[b.GetBeginAtomIdx()], new_index[b.GetEndAtomIdx()]),
                    float(b.GetBondTypeAsDouble())) for b in mol.GetBonds())
    for k, anchor in enumerate(waters_near):
        coords = np.array([a["xyz"] for a in atoms])
        centre = coords[[i for i, a in enumerate(atoms) if (a["residue"], a["name"]) == anchor][0]]
        water = place_water(coords, centre)
        n0 = len(atoms)
        for name, element, xyz in zip(("O", "H1", "H2"), ("O", "H", "H"), water, strict=True):
            atoms.append({"element": element, "name": name, "residue": "HOH",
                          "residue_number": 4 + k, "chain": "A",
                          "xyz": [round(float(c), 4) for c in xyz]})
        bonds += [(n0, n0 + 1, 1.0), (n0, n0 + 2, 1.0)]
    return {"schema_version": 1, "atoms": atoms, "bonds": [list(b) for b in bonds],
            "force_field": {"name": "amber-ff14sb-tip3p"},
            "origin": {"imported": [{"name": "make_fixtures.py",
                                     "sha256": "0" * 64}]}}


def main():
    for name, (smiles, heavy) in {"ala-dipeptide-water": ALA, "asp-dipeptide-water": ASP}.items():
        system = build(smiles, heavy, [("ACE", "O"), ("NME", "N")])
        (HERE / f"{name}.system.json").write_text(json.dumps(system, indent=1) + "\n",
                                                  encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
