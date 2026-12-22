# tests/unit/test_paths.py
import pytest

from qchem_workbench.core.paths import (
    cumulative_path,
    mass_weighted_step,
    scan_guess_1d,
    scan_saddles_2d,
    scan_values,
    serpentine,
)

M_H = 1.00782503223  # amu, the mass of 1H that PySCF uses


def test_a_hydrogen_atom_moved_0_1_bohr_travels_0_100390_bohr_amu_half():
    assert mass_weighted_step([[0, 0, 0]], [[0.1, 0, 0]], [M_H]) == pytest.approx(
        0.10039048920241399, rel=1e-12
    )


def test_the_path_adds_up_its_steps_from_zero():
    frames = [[[0, 0, 0]], [[0.1, 0, 0]], [[0.2, 0, 0]]]
    assert cumulative_path(frames, [M_H]) == pytest.approx(
        [0.0, 0.10039048920241399, 0.20078097840482798], rel=1e-12
    )


def test_eleven_distance_points_from_1_to_2_angstrom_are_0_1_apart():
    assert scan_values(1.0, 2.0, 11, "distance") == pytest.approx(
        (1.0, 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7, 1.8, 1.9, 2.0)
    )


def test_a_dihedral_scan_across_180_degrees_wraps_its_values():
    assert scan_values(150.0, 210.0, 3, "dihedral") == pytest.approx((150.0, 180.0, -150.0))


def test_a_two_coordinate_grid_is_visited_in_serpentine_order():
    assert serpentine((2, 3)) == ((0, 0), (0, 1), (0, 2), (1, 2), (1, 1), (1, 0))


def test_the_guess_of_a_one_coordinate_scan_is_its_highest_converged_point():
    assert scan_guess_1d([-1.0, -0.9, None, -0.95, -1.1]) == (1, None)


def test_a_maximum_at_the_end_of_the_range_comes_with_a_warning():
    index, warning = scan_guess_1d([-1.0, -0.9, -0.8])
    assert index == 2 and "end of the scan range" in warning


def test_the_centre_of_a_saddle_shaped_grid_is_its_saddle_point():
    assert scan_saddles_2d([[0.0, 5.0, 0.0], [3.0, 4.0, 3.0], [0.0, 5.0, 0.0]]) == ((1, 1),)


def test_a_grid_with_a_missing_neighbour_has_no_saddle_there():
    assert scan_saddles_2d([[0.0, 5.0, 0.0], [3.0, 4.0, None], [0.0, 5.0, 0.0]]) == ()
