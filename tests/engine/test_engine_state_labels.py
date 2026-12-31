"""State labels of the UV-Vis step against QUESTDB's labels (UV-Vis tier B).

The four structures are copies of QUESTDB's XYZ files (data/quest/, CC BY-SA 4.0, with the
commit in each file's header). The step names states in the axis convention of Mulliken
(J. Chem. Phys. 23, 1997 (1955)), which fixes the axes from the structure, and the tier assumes
that QUESTDB's labels follow the same convention. These tests check that for C2v molecules whose
coordinates already follow it (formaldehyde, pyridine) and for D2h molecules whose coordinates do
not (ethylene has its C=C bond along y, and tetrazine lies in the xz plane).
"""

from pathlib import Path

import numpy as np
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.excited import excited_states

DATA = Path(__file__).parent / "data" / "quest"
FILES = {"Formaldehyde": "formaldehyde_1.xyz", "Pyridine": "pyridine.xyz",
         "Ethylene": "ethylene.xyz", "Tetrazine": "tetrazine.xyz"}


def _xyz_text(name: str) -> str:
    return "\n".join(line for line in (DATA / FILES[name]).read_text(encoding="utf-8").splitlines()
                     if not line.startswith("#"))


@pytest.fixture
def quest_xyz():
    """The atom lines of a QUESTDB structure, for gto.M(atom=...)."""
    def atoms(name: str) -> str:
        lines = _xyz_text(name).splitlines()
        return "\n".join(lines[2:2 + int(lines[0])])
    return atoms


# QUESTDB's label of the lowest singlet that CAM-B3LYP/def2-SVP finds (data/json/MAIN at the
# same commit). For formaldehyde, pyridine and tetrazine that is QUESTDB's lowest singlet,
# ^1A_2, ^1B_1 and ^1B_{3u} nπ*. def2-SVP has no diffuse functions, so for ethylene the lowest
# computed singlet is the ππ* valence state, ^1B_{1u} in QUESTDB, and its π→3s Rydberg state
# ^1B_{3u} lies above it. In the frame of the coordinates the ethylene label would be B2u and
# the tetrazine label B2u. Tetrazine uses TDA: PySCF 2.15.1's full TDDFT solver, diagonalising
# each symmetry sector of its subspace, stops for tetrazine with "could not broadcast input
# array from shape (242,) into shape (247,)" (pyscf/tdscf/_lr_eig.py, line 632). The
# approximation does not change which representation a state belongs to.
@pytest.mark.parametrize("name,first_singlet,approximation", [
    ("Formaldehyde", "A2", "TDDFT"),
    ("Pyridine", "B1", "TDDFT"),
    ("Ethylene", "B1u", "TDDFT"),
    ("Tetrazine", "B3u", "TDA"),
])
def test_the_first_singlet_has_the_label_quest_gives_it(name, first_singlet, approximation,
                                                        quest_xyz):
    from pyscf import dft, gto

    from qchem_workbench.runner.excited import orbital_pairs
    from qchem_workbench.validation.symmetry_labels import state_irrep

    mol = gto.M(atom=quest_xyz(name), basis="def2-svp", symmetry=True, verbose=0)
    mf = dft.RKS(mol, xc="camb3lyp")
    mf.grids.level = 3
    mf.kernel()
    td = getattr(mf, approximation)()
    td.nstates = 4
    td.kernel()
    first = int(np.argmin(td.e))
    x, y = td.xy[first]
    # PySCF's TDA gives Y as the number 0; orbital_pairs takes None for a TDA state.
    pair = orbital_pairs([(x, y if approximation == "TDDFT" else None)], mf.mo_occ)[0][0]
    assert state_irrep(mol, mf.mo_coeff, pair) == first_singlet


def _step(**kw):
    return resolve(CalculationRequest(task=Task.SINGLE_POINT, device="cpu", uv_vis={
        "basis": "def2-svp", "states": 4, "spin": "both", **kw})).uv_vis


@pytest.fixture(scope="module")
def formaldehyde():
    return Molecule.from_xyz(_xyz_text("Formaldehyde"), name="formaldehyde")


def test_the_step_labels_each_state_only_when_a_validation_job_asks(formaldehyde):
    plain = excited_states(formaldehyde, _step(), "cpu", "cpu", None, None, None)
    labelled = excited_states(formaldehyde, _step(validation_symmetry=True), "cpu", "cpu", None,
                              None, None)
    assert {s.symmetry for s in plain.states} == {None}
    first = {s.spin: s.symmetry for s in reversed(labelled.states)}
    assert first == {"singlet": "A2", "triplet": "A2"}


def test_labelling_the_states_leaves_their_energies_and_strengths_unchanged(formaldehyde):
    plain = excited_states(formaldehyde, _step(), "cpu", "cpu", None, None, None)
    labelled = excited_states(formaldehyde, _step(validation_symmetry=True), "cpu", "cpu", None,
                              None, None)
    # The solver stops at a residual of 1e-5 hartree (2.7e-4 eV), and the symmetry-adapted
    # orbitals start it from other vectors, so the two runs agree within the limits of the other
    # UV-Vis tests and not to the last digit: on arm64 two energies differed by 5e-6 eV.
    assert [s.energy_ev for s in labelled.states] == pytest.approx(
        [s.energy_ev for s in plain.states], abs=1e-4)
    assert [s.oscillator_strength for s in labelled.states] == pytest.approx(
        [s.oscillator_strength for s in plain.states], abs=1e-3)


@pytest.mark.gpu
def test_the_gpu_step_gives_the_cpu_labels(formaldehyde):
    step = _step(validation_symmetry=True)
    cpu = excited_states(formaldehyde, step, "cpu", "cpu", None, None, None)
    gpu = excited_states(formaldehyde, step, "gpu", "gpu", None, None, None)
    assert [s.symmetry for s in gpu.states] == [s.symmetry for s in cpu.states]
    assert None not in [s.symmetry for s in cpu.states]


def test_the_frame_uses_nuclear_charges_when_an_ecp_replaces_core_electrons():
    # Diiodomethane in def2-SVP with its ECP: iodine's ECP replaces 28 core electrons, so PySCF's
    # atom_charges gives 25 (manganese), and the covalent radius must come from charge 53.
    from pyscf import gto

    from qchem_workbench.validation.symmetry_labels import mulliken_axes, nuclear_charges

    mol = gto.M(atom="C 0 0 0.6; I 1.79 0 -0.35; I -1.79 0 -0.35; H 0 0.9 1.2; H 0 -0.9 1.2",
                basis="def2-svp", ecp={"I": "def2-svp"}, symmetry=True, verbose=0)
    assert mol.atom_charges().tolist() == [6, 25, 25, 1, 1]
    assert nuclear_charges(mol).tolist() == [6, 53, 53, 1, 1]
    # C and both I atoms lie in PySCF's xz plane, so Mulliken's x axis is PySCF's y axis.
    assert (mol.groupname, mulliken_axes(mol)) == ("C2v", (1, 0, 2))
