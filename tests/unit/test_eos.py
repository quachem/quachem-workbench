"""The Birch-Murnaghan fit, on curves whose parameters are known."""

import pytest

from qchem_workbench.core.eos import fit_birch_murnaghan

# V0 = 20 Å³, E0 = -7.9 hartree, B0 = 100 GPa and B1 = 4.5.
VOLUMES = (18.8, 19.2, 19.6, 20.0, 20.4, 20.8, 21.2)


def energy_hartree(volume: float) -> float:
    """The third-order Birch-Murnaghan equation, written out on its own."""
    b0 = 100 / 160.2176634 / 27.211386245988  # hartree/Å³
    r = (20.0 / volume) ** (2 / 3)
    return -7.9 + 9 * 20.0 * b0 / 16 * ((r - 1) ** 3 * 4.5 + (r - 1) ** 2 * (6 - 4 * r))


def test_the_fit_recovers_the_parameters_of_a_known_curve():
    found = fit_birch_murnaghan(VOLUMES, [energy_hartree(v) for v in VOLUMES])
    assert found.v0_angstrom3 == pytest.approx(20.0, rel=1e-7)
    assert found.e0_hartree == pytest.approx(-7.9, abs=1e-10)
    assert found.b0_gpa == pytest.approx(100.0, rel=1e-5)
    assert found.b1 == pytest.approx(4.5, rel=1e-4)


def test_the_order_of_the_points_does_not_change_the_fit():
    shuffled = (20.4, 18.8, 21.2, 19.6, 20.0, 19.2, 20.8)
    found = fit_birch_murnaghan(shuffled, [energy_hartree(v) for v in shuffled])
    assert found.v0_angstrom3 == pytest.approx(20.0, rel=1e-7)


def test_four_volumes_are_refused():
    with pytest.raises(ValueError, match="at least 5 different volumes"):
        fit_birch_murnaghan(VOLUMES[:4], [energy_hartree(v) for v in VOLUMES[:4]])


def test_a_repeated_volume_does_not_count_as_another_point():
    volumes = (19.2, 19.6, 20.0, 20.4, 20.4)
    with pytest.raises(ValueError, match="at least 5 different volumes"):
        fit_birch_murnaghan(volumes, [energy_hartree(v) for v in volumes])


def test_energies_that_only_fall_have_no_minimum_and_are_refused():
    volumes = (21.0, 21.4, 21.8, 22.2, 22.6)
    with pytest.raises(ValueError, match="no minimum between"):
        fit_birch_murnaghan(volumes, [energy_hartree(v) for v in volumes])


def test_a_missing_energy_is_refused():
    with pytest.raises(ValueError, match="one energy for each volume"):
        fit_birch_murnaghan(VOLUMES, [-7.9] * 6)
