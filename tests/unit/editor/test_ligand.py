"""Adding a ligand from SMILES or a sketch near the selection, and its close-contact check
(chem/ligand.py, the ligand and clashes commands)."""

from pathlib import Path

import numpy as np

from qchem_workbench.chem.ligand import close_contacts, smiles_from_molblock
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.common import build
from qchem_workbench.structio.pdb import read_pdb

TRP_CAGE = Path(__file__).parents[2] / "fixtures" / "protein" / "1l2y.pdb"


def _protein_session() -> Session:
    s = read_pdb(TRP_CAGE.read_text(encoding="utf-8")).structures[0]
    return Session(default_registry(), scene_state([s]))


def test_phenol_is_placed_near_the_selection_without_close_contacts():
    session = _protein_session()
    assert session.run("select resi 6").ok
    before = active_structure(session.state)
    centre = np.asarray(before.coordinates)[list(session.state.selection)].mean(axis=0)
    out = session.run("ligand c1ccccc1O")
    assert out.ok, out.error
    assert out.message == ("added c1ccccc1O as 13 atoms near the selection, in the group ligand; "
                           "no close contacts")
    s = active_structure(session.state)
    ligand = s.groups["ligand"]
    assert ligand == tuple(range(len(before.elements), len(before.elements) + 13))
    assert session.state.selection == ligand
    placed = np.asarray(s.coordinates)[list(ligand)].mean(axis=0)
    assert np.linalg.norm(placed - centre) <= 8.0
    assert s.annotations.residues[-1].name == "LIG" and s.annotations.residues[-1].hetero
    assert close_contacts(s, ligand) == []


def test_a_charged_ligand_adds_its_charge():
    session = _protein_session()
    session.run("select resi 6")
    assert session.run("ligand CC(=O)[O-]").ok
    assert active_structure(session.state).charge == -1


def test_clashes_reports_a_ligand_moved_onto_the_protein():
    session = _protein_session()
    session.run("select resi 6")
    session.run("ligand C")
    s = active_structure(session.state)
    carbon = s.groups["ligand"][0]
    target = np.asarray(s.coordinates)[5]  # an atom of the protein
    by = target - np.asarray(s.coordinates)[carbon] + np.array([0.0, 0.0, 1.0])
    assert session.run(f"move ligand, {by[0]:.4f} {by[1]:.4f} {by[2]:.4f}").ok
    message = session.run("clashes").message
    assert message.splitlines()[0].endswith("close contacts:") or \
        message.splitlines()[0].endswith("close contact:")
    assert "C1 of LIG A21 is 1.00 Å from" in message


def test_without_a_selection_the_ligand_goes_beside_the_structure():
    water = build(("O", "H", "H"), ((0, 0, 0.12), (0, 0.76, -0.47), (0, -0.76, -0.47)),
                  name="water")
    session = Session(default_registry(), scene_state([water]))
    out = session.run("ligand O")
    assert out.ok and "beside the structure" in out.message and "no close contacts" in out.message
    assert active_structure(session.state).groups == {"ligand": (3, 4, 5)}


def test_an_unreadable_smiles_is_refused():
    out = _protein_session().run("ligand C1CC")
    assert not out.ok and "RDKit could not parse the SMILES string" in out.error


def test_a_sketch_becomes_smiles_with_its_stereochemistry():
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.MolFromSmiles("C[C@H](N)C(=O)O")
    AllChem.Compute2DCoords(mol)
    assert smiles_from_molblock(Chem.MolToMolBlock(mol)) == "C[C@H](N)C(=O)O"
