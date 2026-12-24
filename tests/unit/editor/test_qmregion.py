"""Quantum regions, cluster models and QM/MM setups from the 3D editor (chem/qmregion.py,
editor/builtin/biochem.py)."""

from pathlib import Path

import pytest

from qchem_workbench.chem.qmregion import qm_region
from qchem_workbench.core.protein import ProteinSystem
from qchem_workbench.core.qmmm import QmmmSetup, check_setup
from qchem_workbench.editor.files import read_file, write_file
from qchem_workbench.editor.session import Session
from qchem_workbench.editor.state import active_structure, scene_state
from qchem_workbench.editor.vocabulary import default_registry
from qchem_workbench.structio.common import build
from qchem_workbench.structio.pdb import read_pdb

ROOT = Path(__file__).parents[2] / "fixtures"
SYSTEM = ROOT / "protein" / "ala-dipeptide-water.system.json"


def _gly_ala():
    return read_pdb((ROOT / "structures" / "gly_ala.pdb").read_text(encoding="utf-8"))\
        .structures[0]


def _system_session():
    result = read_file(SYSTEM.name, SYSTEM.read_text(encoding="utf-8"))
    return Session(default_registry(), scene_state(result.structures, result.systems)), \
        result.systems[0]


def test_alanine_side_chain_cut_at_ca_cb_with_the_cap_on_the_bond_line():
    s = _gly_ala()
    region = qm_region(s, [8])  # CB of alanine
    [boundary] = region.boundaries
    assert (boundary.quantum, boundary.classical, boundary.order) == (8, 5, 1.0)
    assert boundary.cap == pytest.approx((-1.4166, -0.3627, -0.7246), abs=1e-4)
    assert region.problems == ()
    # Seven electrons: the file has no hydrogens.
    assert region.warnings == ("The quantum region has 7 electrons with its caps, which cannot "
                               "have multiplicity 1; add hydrogens or change the multiplicity.",)


def test_cut_through_a_peptide_carbonyl_is_refused():
    out = Session(default_registry(), scene_state([_gly_ala()])).run(
        "qmregion resi 1 and not name O")
    assert not out.ok
    assert ("The selection cuts the bond between C of GLY A1 (atom 3) and O of GLY A1 (atom 4), "
            "of order 2; only single bonds can be cut.") in out.error


def test_qm_region_with_zinc_reports_the_metal_note():
    s = build(("Zn", "O", "H", "H"), ((0, 0, 0), (2.0, 0, 0), (2.6, 0.76, 0), (2.6, -0.76, 0)),
              name="zinc water", charge=2)
    session = Session(default_registry(), scene_state([s]))
    out = session.run("qmregion all")
    assert out.ok, out.error
    assert out.message.splitlines()[-1] == "Metals are unvalidated. Please check your work."
    assert qm_region(s, range(4)).has_metal


def test_qmregion_on_a_protein_system_uses_the_qmmm_check_and_writes_its_setup():
    session, system = _system_session()
    out = session.run("qmregion resn ALA and not name N+H+C+O")
    assert out.ok, out.error
    assert out.message.splitlines()[0] == ("quantum region: 6 atoms and 2 caps, charge 0, "
                                           "18 electrons")
    s = active_structure(session.state)
    assert s.groups == {"qm": (8, 9, 10, 11, 12, 13)}
    setup = QmmmSetup.model_validate_json(write_file(s, "qmmm", system))
    assert setup.system_hash == system.content_hash()
    assert setup.quantum_atoms == (8, 9, 10, 11, 12, 13)
    assert (setup.charge, setup.multiplicity) == (0, 1)
    assert check_setup(system, setup) == []


def test_qmregion_on_a_protein_system_refuses_what_the_job_refuses():
    session, _ = _system_session()
    out = session.run("qmregion resn ALA and not name CA+HA+CB+HB1+HB2+HB3")
    assert not out.ok
    assert "only single bonds can be cut" in out.error or "sp3 carbon" in out.error


def test_setup_is_refused_after_the_atoms_moved():
    session, system = _system_session()
    assert session.run("qmregion resn ALA and not name N+H+C+O").ok
    assert session.run("move index 1, 0.1 0 0").ok
    from qchem_workbench.editor.errors import EditorError

    with pytest.raises(EditorError, match="no longer matches the QM/MM system"):
        write_file(active_structure(session.state), "qmmm", system)


def test_cluster_makes_an_active_site_model_with_caps_fixed():
    session, _ = _system_session()
    assert session.run("qmregion resn ALA and not name N+H+C+O").ok
    out = session.run("cluster")
    assert out.ok, out.error
    model = active_structure(session.state)
    assert len(session.state.entries) == 2
    assert model.elements == ("C", "H", "C", "H", "H", "H", "H", "H")
    assert model.charge == 0
    assert model.groups == {"fixed": (0, 6, 7)}
    assert model.v1_issues() == []


def test_qmmm_format_without_a_system_is_refused():
    from qchem_workbench.editor.errors import FileError

    with pytest.raises(FileError, match="a QM/MM setup names a protein system"):
        write_file(_gly_ala(), "qmmm")


def test_multiplicity_sets_the_spin_and_warns_on_parity():
    session = Session(default_registry(), scene_state([_gly_ala()]))
    out = session.run("multiplicity 2")
    assert out.ok and "cannot have it" in out.message
    assert active_structure(session.state).multiplicity == 2


def test_system_fixture_is_a_protein_system():
    ProteinSystem.model_validate_json(SYSTEM.read_text(encoding="utf-8"))
