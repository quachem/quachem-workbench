"""The symmetry, the fit and the averages of elastic constants (core/elastic.py), with made-up
matrices. The stresses come from the full tensor equation σ_ij = Σ C_ijkl ε_kl, which has no Voigt
factors, so they check the factor of 2 of a shear strain."""

import numpy as np
import pytest
import spglib
import spglib.error

from qchem_workbench.core.cell import lattice_from_parameters
from qchem_workbench.core.elastic import (
    constants_at,
    eigenvalues,
    fit_constants,
    independent_constants,
    polycrystal_moduli,
    strain_components,
    strain_tensor,
    symmetry_of,
    to_voigt,
)

spglib.error.OLD_ERROR_HANDLING = False  # errors are raised, as the workbench sets it
PAIR = {(0, 0): 0, (1, 1): 1, (2, 2): 2, (1, 2): 3, (2, 1): 3, (0, 2): 4, (2, 0): 4, (0, 1): 5,
        (1, 0): 5}
CUBIC = [[160, 60, 60, 0, 0, 0], [60, 160, 60, 0, 0, 0], [60, 60, 160, 0, 0, 0],
         [0, 0, 0, 80, 0, 0], [0, 0, 0, 0, 80, 0], [0, 0, 0, 0, 0, 80]]
# A trigonal crystal of the higher symmetry: C24 = -C14, C56 = C14 and C66 = (C11 - C12) / 2.
TRIGONAL = [[90, 10, 12, -18, 0, 0], [10, 90, 12, 18, 0, 0], [12, 12, 110, 0, 0, 0],
            [-18, 18, 0, 60, 0, 0], [0, 0, 0, 0, 60, -18], [0, 0, 0, 0, -18, 40]]
TRICLINIC = [[100, 31, 42, 3, -4, 5], [31, 120, 53, -6, 7, 8], [42, 53, 140, 9, -2, 1],
             [3, -6, 9, 50, 11, -12], [-4, 7, -2, 11, 60, 13], [5, 8, 1, -12, 13, 70]]
STRAINS = (-0.01, -0.005, 0.005, 0.01)
SYSTEMS = [
    # Hall number, cell, constants, strained components (the table of the design)
    pytest.param(517, (5, 5, 5, 90, 90, 90), 3, (1, 4), id="cubic Pm-3m"),
    pytest.param(485, (5, 5, 7, 90, 90, 120), 5, (1, 3, 4), id="hexagonal P6/mmm"),
    pytest.param(456, (5, 5, 7, 90, 90, 120), 6, (1, 3, 4), id="trigonal P-3m1"),
    pytest.param(435, (5, 5, 7, 90, 90, 120), 7, (1, 3, 4), id="trigonal P-3"),
    pytest.param(400, (5, 5, 7, 90, 90, 90), 6, (1, 3, 4, 6), id="tetragonal P4/mmm"),
    pytest.param(357, (5, 5, 7, 90, 90, 90), 7, (1, 3, 4, 6), id="tetragonal P4/m"),
    pytest.param(227, (5, 6, 7, 90, 90, 90), 9, (1, 2, 3, 4, 5, 6), id="orthorhombic Pmmm"),
    pytest.param(57, (5, 6, 7, 90, 105, 90), 13, (1, 2, 3, 4, 5, 6), id="monoclinic P2/m"),
    pytest.param(2, (5, 6, 7, 80, 95, 103), 21, (1, 2, 3, 4, 5, 6), id="triclinic P-1"),
]


def crystal(hall: int, cell):
    """One kind of atom on the general position of a space group."""
    found = spglib.get_symmetry_from_database(hall)
    atoms = []
    for w, t in zip(found["rotations"], found["translations"], strict=True):
        atoms.append((w @ (0.137, 0.271, 0.053) + t) % 1)
    return lattice_from_parameters(*cell), atoms, [14] * len(atoms)


def constants_of(hall: int, cell):
    return independent_constants(symmetry_of(*crystal(hall, cell), 1e-3).rotations)


def stress(matrix, strain: np.ndarray) -> np.ndarray:
    c = np.array([[[[matrix[PAIR[i, j]][PAIR[k, m]] for m in range(3)] for k in range(3)]
                   for j in range(3)] for i in range(3)], float)
    return np.einsum("ijkl,kl->ij", c, strain)


def synthetic(matrix, components):
    strains = [(c, e) for c in components for e in STRAINS]
    return strains, [to_voigt(stress(matrix, strain_tensor(c, e))) for c, e in strains]


@pytest.mark.parametrize(("hall", "cell", "count", "components"), SYSTEMS)
def test_the_symmetry_gives_the_number_of_constants_and_the_components_to_strain(
        hall, cell, count, components):
    found = constants_of(hall, cell)
    assert len(found.names) == count
    assert strain_components(found) == components


def test_a_supercell_has_the_symmetry_of_its_crystal():
    lattice, atoms, numbers = crystal(517, (5, 5, 5, 90, 90, 90))
    double = [[10, 0, 0], *lattice[1:]]
    both = [(a + (k, 0, 0)) / (2, 1, 1) for k in (0, 1) for a in atoms]
    found = symmetry_of(double, both, numbers * 2, 1e-3)
    assert independent_constants(found.rotations).names == ("C11", "C12", "C44")


@pytest.mark.parametrize(("hall", "cell", "matrix"), [
    pytest.param(517, (5, 5, 5, 90, 90, 90), CUBIC, id="cubic"),
    pytest.param(456, (5, 5, 7, 90, 90, 120), TRIGONAL, id="trigonal"),
    pytest.param(2, (5, 6, 7, 80, 95, 103), TRICLINIC, id="triclinic")])
def test_the_fit_recovers_a_known_matrix(hall, cell, matrix):
    constants = constants_of(hall, cell)
    fit = fit_constants(constants, *synthetic(matrix, strain_components(constants)))
    assert fit.matrix == pytest.approx(np.array(matrix, float), abs=1e-8)
    assert fit.rms_residual == pytest.approx(0, abs=1e-10)


def test_a_shear_strain_of_1_percent_gives_a_stress_of_twice_c44_times_the_strain():
    assert to_voigt(stress(CUBIC, strain_tensor(4, 0.01))) == pytest.approx(
        [0, 0, 0, 1.6, 0, 0])


def test_a_stress_of_the_starting_crystal_does_not_change_the_constants():
    constants = constants_of(517, (5, 5, 5, 90, 90, 90))
    strains, stresses = synthetic(CUBIC, (1, 4))
    fit = fit_constants(constants, strains, np.array(stresses) + [0.05, 0.05, 0.05, 0, 0, 0])
    assert fit.values == pytest.approx([160, 60, 80])
    assert fit.starting_stress == pytest.approx([0.05, 0.05, 0.05, 0, 0, 0], abs=1e-10)


def test_a_curved_stress_changes_neither_the_constants_nor_the_stress_at_zero_strain():
    constants = constants_of(517, (5, 5, 5, 90, 90, 90))
    strains, stresses = synthetic(CUBIC, (1, 4))
    curved = [s + np.array([-400, -250, -250, 0, 0, 0]) * e**2 * (c == 1)
              for (c, e), s in zip(strains, stresses, strict=True)]
    fit = fit_constants(constants, strains[1:], curved[1:])  # without xx -1%
    assert fit.values == pytest.approx([160, 60, 80])
    assert fit.starting_stress == pytest.approx([0] * 6, abs=1e-9)


def test_two_strains_of_a_component_are_too_few_to_fit():
    constants = constants_of(517, (5, 5, 5, 90, 90, 90))
    strains, stresses = synthetic(CUBIC, (1, 4))
    with pytest.raises(ValueError, match="component 4 needs at least 3 different strains"):
        fit_constants(constants, strains[:6], stresses[:6])


def test_components_that_do_not_fix_every_constant_are_refused():
    constants = constants_of(517, (5, 5, 5, 90, 90, 90))
    with pytest.raises(ValueError, match="do not fix every elastic constant"):
        fit_constants(constants, *synthetic(CUBIC, (1, 2)))


def test_the_smaller_and_the_larger_strains_give_their_own_constants():
    constants = constants_of(517, (5, 5, 5, 90, 90, 90))
    strains, stresses = synthetic(CUBIC, (1, 4))
    # C44 is 90 GPa between the strains of 1%, and 80 GPa between those of 0.5%.
    bent = [s * (90 / 80 if c == 4 and abs(e) == 0.01 else 1)
            for (c, e), s in zip(strains, stresses, strict=True)]
    assert constants_at(constants, strains, bent, 0.005) == pytest.approx([160, 60, 80])
    assert constants_at(constants, strains, bent, 0.01) == pytest.approx([160, 60, 90])


def test_the_averages_of_a_cubic_crystal_are_voigts_reusss_and_hills():
    m = polycrystal_moduli(CUBIC)
    # K = (C11 + 2 C12) / 3; G_V = (C11 - C12 + 3 C44) / 5;
    # G_R = 5 (C11 - C12) C44 / (4 C44 + 3 (C11 - C12)).
    assert (m.bulk_voigt, m.bulk_reuss, m.bulk_hill) == pytest.approx((93.3333, 93.3333, 93.3333))
    assert (m.shear_voigt, m.shear_reuss, m.shear_hill) == pytest.approx(
        (68.0, 64.5161, 66.2581), abs=1e-4)
    # E = 9KG / (3K + G) = 9 × 93.3333 × 66.2581 / 346.2581
    assert m.young == pytest.approx(160.738, abs=1e-3)
    # (3K - 2G) / (2 (3K + G)) = 147.4838 / 692.5162
    assert m.poisson == pytest.approx(0.212968, abs=1e-5)


def test_reuss_is_below_voigt_for_a_triclinic_crystal():
    m = polycrystal_moduli(TRICLINIC)
    assert m.bulk_voigt == pytest.approx(612 / 9)
    assert m.shear_voigt == pytest.approx(774 / 15)
    assert m.bulk_reuss < m.bulk_voigt and m.shear_reuss < m.shear_voigt


def test_a_cubic_matrix_with_c12_above_c11_has_a_negative_eigenvalue():
    unstable = np.array(CUBIC, float)
    unstable[:3, :3] = [[50, 60, 60], [60, 50, 60], [60, 60, 50]]
    assert eigenvalues(unstable)[0] == pytest.approx(-10)
    assert eigenvalues(CUBIC)[0] == pytest.approx(80)
