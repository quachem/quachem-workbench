"""Residues, atom names and groups stay aligned with the atoms through every editor edit."""

from pathlib import Path

from qchem_workbench.core.annotations import Residue
from qchem_workbench.editor.files import read_record
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.pdb import read_pdb

FIXTURE = Path(__file__).parents[2] / "fixtures" / "structures" / "gly_ala.pdb"


def _session(groups=None) -> Session:
    s = read_pdb(FIXTURE.read_text(encoding="utf-8")).structures[0]
    for name, atoms in (groups or {}).items():
        s = s.with_annotations(s.annotations.with_group(name, atoms))
    return Session(default_registry(), scene_state([s]))


def _active(session: Session):
    return active_structure(session.state)


def test_delete_drops_atom_names_and_remaps_groups():
    session = _session({"site": (8, 9, 10)})
    assert session.run("delete index 1-4").ok  # glycine
    s = _active(session)
    assert s.annotations.atom_names == ("N", "CA", "C", "O", "CB", "OXT", "O")
    assert [r.name for r in s.annotations.residues] == ["ALA", "HOH"]
    assert s.annotations.residue_index == (0, 0, 0, 0, 0, 0, 1)
    assert s.groups == {"site": (4, 5, 6)}


def test_added_atom_joins_residue_of_bonded_atom():
    session = _session()
    assert session.run("add C, 9").ok  # bonded to alanine CB
    s = _active(session)
    assert s.annotations.residue_index[-1] == 1
    assert s.annotations.atom_names[-1] == "C1"
    assert s.annotations.b_factors[-1] == 0.0


def test_unbonded_new_atom_gets_residue_UNL():
    session = _session()
    assert session.run("add Na, 10 10 10").ok
    s = _active(session)
    assert s.annotations.residues[-1] == Residue(chain="A", name="UNL", number=102, hetero=True)
    assert s.annotations.residue_index[-1] == 3
    assert s.annotations.atom_names[-1] == "Na1"


def test_addh_hydrogens_join_their_heavy_atoms_residue():
    session = _session()
    before = len(_active(session).elements)
    assert session.run("addh").ok
    s = _active(session)
    for i in range(before, len(s.elements)):
        heavy = next(b.a for b in s.bonds if b.b == i)
        assert s.annotations.residue_index[i] == s.annotations.residue_index[heavy]
    names = s.annotations.atom_names
    gly_h = [names[i] for i in range(before, len(names)) if s.annotations.residue_index[i] == 0]
    assert gly_h[:2] == ["H1", "H2"]


def test_fragment_on_a_hydrogen_keeps_names_aligned():
    session = _session()
    assert session.run("addh").ok
    s = _active(session)
    h = next(i for i, e in enumerate(s.elements) if e == "H")
    assert session.run(f"fragment methyl, {h + 1}").ok
    s = _active(session)
    assert len(s.annotations.atom_names) == len(s.elements)
    assert s.annotations.problem(len(s.elements)) is None


def test_undo_restores_identical_annotations():
    session = _session({"qm": (5, 8)})
    before = _active(session).annotations
    assert session.run("delete index 6").ok
    assert _active(session).groups == {"qm": (7,)}
    assert session.run("undo").ok
    assert _active(session).annotations == before


def test_record_round_trip_keeps_residues_groups_and_lattice():
    s = read_pdb(FIXTURE.read_text(encoding="utf-8")).structures[0]
    s = s.with_annotations(s.annotations.with_group("ligand", (10,)))
    again = read_record(s.to_record().model_dump_json())
    assert again.annotations == s.annotations
    assert again.content_hash == s.content_hash
