"""The editor names point groups without PySCF (chem/symmetry.py), and the thermochemistry
names them with PySCF (runner/symmetry.py). Both are pinned to the same literal groups in
tests/editor_symmetry_cases.py: tests/unit/editor/test_symmetry.py checks the editor's names,
and this test checks that the runner, inside the engine container, gives each structure the
same group and symmetry number."""

import pytest
from editor_symmetry_cases import GROUPS, STRUCTURES

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.runner.engine import _mole
from qchem_workbench.runner.symmetry import BOHR_IN_ANGSTROM, point_group_of

pytestmark = pytest.mark.engine


@pytest.mark.parametrize("name", GROUPS)
def test_the_runner_gives_each_editor_test_structure_the_editors_point_group(name):
    molecule = Molecule.from_xyz(STRUCTURES[name], name=name)
    mol = _mole(molecule, "sto-3g")
    found = point_group_of(list(molecule.elements), mol.atom_coords(unit="Angstrom"),
                           mol.atom_mass_list(isotope_avg=True), 0.01 * BOHR_IN_ANGSTROM)
    assert (found.point_group, found.symmetry_number) == GROUPS[name]
