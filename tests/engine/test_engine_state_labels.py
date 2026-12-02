"""State labels of the UV-Vis step against QUESTDB's labels (UV-Vis tier B).

The three structures are copies of QUESTDB's XYZ files (data/quest/, CC BY-SA 4.0, with the
commit in each file's header). The tier compares labels in the frame of each QUESTDB structure,
which assumes that QUESTDB names its states in the frame of its own coordinates. These tests
check that assumption for one molecule of each kind of label the tier relies on.
"""

from pathlib import Path

import numpy as np
import pytest

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.excited import excited_states

DATA = Path(__file__).parent / "data" / "quest"
FILES = {"Formaldehyde": "formaldehyde_1.xyz", "Pyridine": "pyridine.xyz",
         "Ethylene": "ethylene.xyz"}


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
# same commit). For formaldehyde and pyridine that is QUESTDB's lowest singlet, ^1A_2 nπ* and
# ^1B_1 nπ*. def2-SVP has no diffuse functions, so for ethylene the lowest computed singlet is
# the ππ* valence state, ^1B_{1u} in QUESTDB, and its π→3s Rydberg state ^1B_{3u} lies above it.
# QUESTDB's ethylene.xyz has the C=C bond along y, and ^1B_{1u} names a ππ* state polarised along
# z, so QUESTDB names ethylene's states in another frame than its coordinates: the label computed
# in the coordinates' frame is B2u. Tier B therefore leaves ethylene out, with the other
# molecules whose labels a probe found in another frame ([excluded] in data/uvvis_quest.toml).
@pytest.mark.parametrize("name,first_singlet", [
    ("Formaldehyde", "A2"),
    ("Pyridine", "B1"),
    pytest.param("Ethylene", "B1u", marks=pytest.mark.xfail(
        strict=True, reason="QUESTDB names ethylene's states with the C=C bond along z, and its "
        "structure has the bond along y; the computed label is B2u")),
])
def test_the_first_singlet_has_the_label_quest_gives_it(name, first_singlet, quest_xyz):
    from pyscf import dft, gto

    from qchem_workbench.runner.excited import orbital_pairs
    from qchem_workbench.validation.symmetry_labels import state_irrep

    mol = gto.M(atom=quest_xyz(name), basis="def2-svp", symmetry=True, verbose=0)
    mf = dft.RKS(mol, xc="camb3lyp")
    mf.grids.level = 3
    mf.kernel()
    td = mf.TDDFT()
    td.nstates = 4
    td.kernel()
    first = int(np.argmin(td.e))
    pair = orbital_pairs([td.xy[first]], mf.mo_occ)[0][0]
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
    assert [s.energy_ev for s in labelled.states] == pytest.approx(
        [s.energy_ev for s in plain.states], abs=1e-6)
    assert [s.oscillator_strength for s in labelled.states] == pytest.approx(
        [s.oscillator_strength for s in plain.states], abs=1e-6)


@pytest.mark.gpu
def test_the_gpu_step_gives_the_cpu_labels(formaldehyde):
    step = _step(validation_symmetry=True)
    cpu = excited_states(formaldehyde, step, "cpu", "cpu", None, None, None)
    gpu = excited_states(formaldehyde, step, "gpu", "gpu", None, None, None)
    assert [s.symmetry for s in gpu.states] == [s.symmetry for s in cpu.states]
    assert None not in [s.symmetry for s in cpu.states]
