"""Protonation with PDB2PQR and PROPKA (chem/protonate.py, the protonate command), on a
hand-written Gly-His-Asp-Lys-Gly peptide with one water (tests/fixtures/structures/hdk.pdb)."""

from pathlib import Path

import pytest

from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.pdb import read_pdb

FIXTURE = Path(__file__).parents[2] / "fixtures" / "structures" / "hdk.pdb"


@pytest.fixture
def session():
    s = read_pdb(FIXTURE.read_text(encoding="utf-8")).structures[0]
    return Session(default_registry(), scene_state([s]))


def _residue_names(s):
    return [r.name for r in s.annotations.residues]


def test_protonate_at_ph_7_chooses_states_and_sets_the_charge(session):
    out = session.run("protonate")
    assert out.ok, out.error
    s = active_structure(session.state)
    assert _residue_names(s) == ["GLY", "HID", "ASP", "LYS", "GLY", "HOH"]
    assert s.charge == 0
    assert len(s.elements) == 69
    assert out.message.splitlines()[:4] == ["protonated at pH 7: 69 atoms, charge 0",
                                            "HID A2, pKa 6.40", "ASP A3, pKa 3.84",
                                            "LYS A4, pKa 10.48"]


def test_protonate_keeps_the_water_as_it_was(session):
    session.run("protonate")
    s = active_structure(session.state)
    assert s.coordinates[-1] == (12.0, 12.0, 12.0)
    assert s.annotations.residues[-1].name == "HOH"


def test_setting_a_state_by_hand_changes_hydrogens_and_charge(session):
    session.run("protonate")
    out = session.run("protonate resi 2, HIP")
    assert out.ok, out.error
    s = active_structure(session.state)
    assert _residue_names(s)[1] == "HIP"
    assert (len(s.elements), s.charge) == (70, 1)


def test_a_state_the_residue_does_not_have_is_refused(session):
    out = session.run("protonate resi 3, HIE")
    assert out.error == "ASP A3 has no state HIE; its states are ASP, ASH"


def test_protonate_needs_residues():
    from qchem_workbench.structio.common import build

    water = build(("O", "H", "H"), ((0, 0, 0.12), (0, 0.76, -0.47), (0, -0.76, -0.47)),
                  name="water")
    out = Session(default_registry(), scene_state([water])).run("protonate")
    assert "protonate needs a protein with residues" in out.error
