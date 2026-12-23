"""Protein preparation (runner/prepare_protein.py) on Trp-cage (PDB 1L2Y, model 1, heavy atoms
only, with the NZ atom of Lys 8 deleted; tests/fixtures/protein/1l2y.pdb)."""

from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("openmm")
pytest.importorskip("pdbfixer")
pytest.importorskip("propka")

from qchem_workbench.core.prepare import PrepareRequest, ResidueState  # noqa: E402
from qchem_workbench.runner.prepare_protein import prepare  # noqa: E402
from qchem_workbench.runner.qmmm.mm import build_mm_system, mm_energy  # noqa: E402

PDB = Path(__file__).parents[1] / "fixtures" / "protein" / "1l2y.pdb"


def heavy_atoms(path: Path) -> dict[tuple[int, str], np.ndarray]:
    found = {}
    for line in path.read_text().splitlines():
        if line.startswith("ATOM"):
            found[(int(line[22:26]), line[12:16].strip())] = np.array(
                [float(line[30:38]), float(line[38:46]), float(line[46:54])])
    return found


@pytest.fixture(scope="module")
def at_ph_7():
    return prepare(PDB, PrepareRequest(structure="1l2y.pdb", ph=7.0), "prep-1")


def state(system, number):
    return next(a.residue for a in system.atoms if a.residue_number == number)


def test_preparation_restores_the_deleted_heavy_atom(at_ph_7):
    system = at_ph_7[0]
    assert any(a.residue_number == 8 and a.name == "NZ" for a in system.atoms)


def test_preparation_protonates_asp_at_ph_2_and_deprotonates_it_at_ph_7(at_ph_7):
    low = prepare(PDB, PrepareRequest(structure="1l2y.pdb", ph=2.0), "prep-2")[0]
    assert state(at_ph_7[0], 9) == "ASP"
    assert state(low, 9) == "ASH"
    entry = next(e for e in at_ph_7[1] if e.residue_number == 9)
    assert entry.source == "propka" and 2.0 < entry.pka < 7.0


def test_preparation_keeps_a_researcher_chosen_state():
    system, table, *_ = prepare(PDB, PrepareRequest(
        structure="1l2y.pdb", states=[ResidueState(chain="A", residue_number=8, state="LYN")]),
        "prep-3")
    assert state(system, 8) == "LYN"
    assert next(e for e in table if e.residue_number == 8).source == "researcher"


def test_preparation_adds_water_within_8_angstrom_only(at_ph_7):
    system = at_ph_7[0]
    protein = np.array([a.xyz for a in system.atoms
                        if a.residue != "HOH" and a.element != "H"])
    waters = np.array([a.xyz for a in system.atoms if a.residue == "HOH" and a.name == "O"])
    assert len(waters) > 50
    nearest = np.linalg.norm(waters[:, None] - protein[None], axis=-1).min(axis=1)
    assert nearest.max() <= 8.0 + 0.5  # the minimisation moves unrestrained water a little


def test_preparation_restrained_minimisation_moves_protein_heavy_atoms_less_than_0_3_angstrom(
        at_ph_7):
    before = heavy_atoms(PDB)
    moved = [np.linalg.norm(np.array(a.xyz) - before[(a.residue_number, a.name)])
             for a in at_ph_7[0].atoms if (a.residue_number, a.name) in before]
    assert len(moved) == 153
    assert max(moved) < 0.3


def test_preparation_reports_a_chain_break_as_two_termini(tmp_path):
    broken = tmp_path / "broken.pdb"
    broken.write_text("\n".join(line for line in PDB.read_text().splitlines()
                                if not (line.startswith("ATOM") and int(line[22:26]) == 10)))
    _, _, breaks, _, warnings = prepare(broken, PrepareRequest(structure="broken.pdb"), "p")
    assert [(b.after_residue, b.before_residue) for b in breaks] == [(9, 11)]
    assert any("between 9 and 11" in w for w in warnings)


def test_preparation_writes_a_protein_system_that_passes_its_own_checks(at_ph_7):
    system = at_ph_7[0]
    assert system.origin.preparation_job == "prep-1"
    assert sum(system.formal_charges()) == 1  # Trp-cage: N terminus, Lys, Arg, Asp, C terminus
    model = build_mm_system(system)
    energy = mm_energy(model, np.array([a.xyz for a in system.atoms]))
    assert np.isfinite(energy.total)
