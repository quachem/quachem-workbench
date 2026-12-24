"""A ligand through the steps a researcher takes: turned as a rigid body (pivot), protonated
with the protein, cut into a quantum region and saved (plan Task 34)."""

from pathlib import Path

import numpy as np
import pytest

from qchem_workbench.editor.files import read_file, write_file
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.pdb import read_pdb

FIXTURES = Path(__file__).parents[2] / "fixtures"
L_ALANINATE = "C[C@H](N)C(=O)[O-]"  # charged and chiral: (S)-alanine's carboxylate


def _session(name="structures/hdk.pdb") -> Session:
    s = read_pdb((FIXTURES / name).read_text(encoding="utf-8")).structures[0]
    return Session(default_registry(), scene_state([s]))


def _with_ligand(smiles=L_ALANINATE) -> Session:
    session = _session()
    assert session.run("select resi 3").ok
    out = session.run(f"ligand {smiles}")
    assert out.ok, out.error
    return session


def _bond_lengths(s, atoms):
    xyz = np.asarray(s.coordinates)
    inside = set(atoms)
    return sorted((b.a, b.b, round(float(np.linalg.norm(xyz[b.a] - xyz[b.b])), 9))
                  for b in s.bonds if b.a in inside and b.b in inside)


def _cip(s, atoms) -> list[str]:
    """The CIP labels of the stereocentres among the atoms, from their 3D coordinates."""
    from rdkit import Chem

    from qchem_workbench.chem.rdmol import to_rdkit
    from qchem_workbench.editor.structure import Bond, Structure

    keep = list(atoms)
    pos = {old: k for k, old in enumerate(keep)}
    sub = Structure(elements=tuple(s.elements[i] for i in keep),
                    coordinates=tuple(s.coordinates[i] for i in keep),
                    bonds=tuple(Bond(pos[b.a], pos[b.b], b.order) for b in s.bonds
                                if b.a in pos and b.b in pos),
                    charge=-1)
    mol = to_rdkit(sub)
    Chem.SanitizeMol(mol)
    Chem.AssignStereochemistryFrom3D(mol)
    return [a.GetProp("_CIPCode") for a in mol.GetAtoms() if a.HasProp("_CIPCode")]


def test_a_charged_chiral_ligand_keeps_its_charge_and_handedness_when_placed():
    session = _with_ligand()
    s = active_structure(session.state)
    assert s.annotations.residues[-1].formal_charge == -1
    assert _cip(s, s.groups["ligand"]) == ["S"]


def test_pivot_keeps_bond_lengths():
    session = _with_ligand()
    before = active_structure(session.state)
    ligand = before.groups["ligand"]
    assert session.run("pivot ligand, 1 1 0, 73").ok
    after = active_structure(session.state)
    assert _bond_lengths(after, ligand) == _bond_lengths(before, ligand)


def test_pivot_keeps_chirality():
    session = _with_ligand()
    assert session.run("pivot ligand, x, 180").ok
    s = active_structure(session.state)
    assert _cip(s, s.groups["ligand"]) == ["S"]


def test_pivot_leaves_the_other_atoms_and_the_centre_where_they_were():
    session = _with_ligand()
    before = active_structure(session.state)
    ligand = list(before.groups["ligand"])
    out = session.run("pivot ligand, z, 45")
    assert out.message == f"turned {len(ligand)} atoms by 45.00° about their centre"
    after = active_structure(session.state)
    others = [i for i in range(len(before.elements)) if i not in set(ligand)]
    assert [after.coordinates[i] for i in others] == [before.coordinates[i] for i in others]
    centre = np.asarray(before.coordinates)[ligand].mean(axis=0)
    assert np.asarray(after.coordinates)[ligand].mean(axis=0) == pytest.approx(centre, abs=1e-9)
    assert after.coordinates[ligand[0]] != before.coordinates[ligand[0]]


def test_pivot_refuses_an_axis_that_is_not_a_direction():
    out = _with_ligand().run("pivot ligand, 0 0 0, 30")
    assert out.error == "the axis must be a direction, such as y or 0 0 1"


def test_protonating_after_adding_a_ligand_keeps_the_ligand():
    session = _with_ligand("c1ccccc1C(=O)[O-]")  # benzoate: aromatic bonds and a charge
    before = active_structure(session.state)
    ligand = before.groups["ligand"]
    lig_xyz = [before.coordinates[i] for i in ligand]
    lig_orders = sorted(b.order for b in before.bonds if b.a in set(ligand) and b.b in set(ligand))
    out = session.run("protonate")
    assert out.ok, out.error
    s = active_structure(session.state)
    kept = s.groups["ligand"]
    assert [s.coordinates[i] for i in kept] == lig_xyz
    assert [s.elements[i] for i in kept] == [before.elements[i] for i in ligand]
    assert sorted(b.order for b in s.bonds if b.a in set(kept) and b.b in set(kept)) == lig_orders
    # The peptide's residue states give 0 at pH 7 and the benzoate adds -1.
    assert s.charge == -1
    assert s.annotations.residues[-1].name == "LIG"


def test_a_quantum_region_of_the_ligand_takes_its_charge_and_a_split_is_refused():
    session = _with_ligand()
    out = session.run("qmregion ligand")
    assert out.ok, out.error
    assert out.message.splitlines()[0].startswith("quantum region: 12 atoms and 0 caps, charge -1")
    out = session.run("qmregion ligand and elem O")
    assert not out.ok
    assert "splits LIG A102, whose charge of -1 belongs to the whole residue" in out.error


def test_save_as_keeps_the_ligand():
    session = _with_ligand()
    s = active_structure(session.state)
    again = read_file("x.json", write_file(s, "json")).structures[0]
    assert again.annotations.residues[-1].formal_charge == -1
    assert again.groups["ligand"] == s.groups["ligand"]
    for fmt, name in (("pdb", "x.pdb"), ("mmcif", "x.cif")):
        back = read_file(name, write_file(s, fmt)).structures[0]
        assert len(back.elements) == len(s.elements)
        assert back.annotations.residues[-1].name == "LIG"


def test_a_charged_ligand_raises_no_chemistry_problem():
    from qchem_workbench.chem.editing import chemistry_problems

    s = active_structure(_with_ligand().state)
    ligand = set(s.groups["ligand"])
    assert [p.message for p in chemistry_problems(s) if set(p.atoms) & ligand] == []
