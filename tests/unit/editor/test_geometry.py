import pytest

from qchem_workbench.editor.errors import GeometryError
from qchem_workbench.editor.geometry import (
    distance_motion,
    measure_angle,
    measure_dihedral,
    measure_distance,
    rotate_about_bond,
    set_angle,
    set_dihedral,
    set_distance,
    side,
    translate_atoms,
)


def test_waters_o_h_distance_is_0_9578_angstrom(water):
    assert f"{measure_distance(water, 0, 1):.4f}" == "0.9578"


def test_waters_h_o_h_angle_is_104_48_degrees(water):
    assert f"{measure_angle(water, 1, 0, 2):.2f}" == "104.48"


def test_the_chains_1_2_3_4_dihedral_is_0_degrees(chain):
    assert measure_dihedral(chain, 0, 1, 2, 3) == 0


def test_a_dihedral_with_atom_4_moved_to_plus_z_is_plus_90_degrees(chain):
    moved = translate_atoms(chain, [3], (0, -1, 1))
    assert measure_dihedral(moved, 0, 1, 2, 3) == pytest.approx(90, abs=1e-12)


def test_a_dihedral_across_three_atoms_in_a_line_is_refused(chain):
    with pytest.raises(GeometryError, match="straight line"):
        measure_dihedral(translate_atoms(chain, [0], (-1, -1, 0)), 0, 1, 2, 3)


def test_the_side_of_atom_3_away_from_atom_2_holds_atoms_3_4_and_5(chain):
    assert sorted(side(chain, 2, 1)) == [2, 3, 4]


def test_setting_waters_o_h_to_1_angstrom_moves_only_that_hydrogen(water):
    s = set_distance(water, 0, 1, 1.0)
    assert measure_distance(s, 0, 1) == pytest.approx(1.0, abs=1e-12)
    assert (s.coordinates[0], s.coordinates[2]) == (water.coordinates[0], water.coordinates[2])


def test_the_smaller_side_moves_when_the_chains_2_3_bond_is_set_to_2_angstrom(chain, rounded):
    s = set_distance(chain, 2, 1, 2.0)
    assert rounded(s.coordinates) == [[-0.5, 1, 0], [-0.5, 0, 0], [1.5, 0, 0], [1.5, 1, 0],
                                      [1.5, 2, 0]]


def test_a_set_distance_records_the_parent(water):
    assert set_distance(water, 0, 1, 1.0).parent_hash == water.content_hash


def test_a_bond_in_a_ring_cannot_be_lengthened(ring):
    with pytest.raises(GeometryError, match="also joined through other atoms"):
        set_distance(ring, 0, 1, 1.6)


def test_a_length_of_zero_is_refused(water):
    with pytest.raises(GeometryError, match="greater than 0"):
        set_distance(water, 0, 1, 0)


def test_setting_the_chains_1_2_3_angle_to_120_turns_atom_1_about_atom_2(chain, rounded):
    s = set_angle(chain, 0, 1, 2, 120)
    assert measure_angle(s, 0, 1, 2) == pytest.approx(120, abs=1e-10)
    assert rounded(s.coordinates) == [[-0.5, 0.866025, 0], [0, 0, 0], [1.5, 0, 0], [1.5, 1, 0],
                                      [1.5, 2, 0]]


def test_setting_waters_angle_to_109_47_keeps_both_o_h_lengths(water):
    s = set_angle(water, 1, 0, 2, 109.47)
    assert measure_angle(s, 1, 0, 2) == pytest.approx(109.47, abs=1e-10)
    assert measure_distance(s, 0, 1) == pytest.approx(0.9578, abs=1e-4)
    assert measure_distance(s, 0, 2) == pytest.approx(0.9578, abs=1e-4)


def test_an_angle_inside_a_ring_is_refused(ring):
    with pytest.raises(GeometryError, match="also joined through other atoms"):
        set_angle(ring, 0, 1, 2, 70)


def test_setting_1_2_3_4_to_180_rotates_atoms_1_and_2_about_bond_2_3(chain, rounded):
    s = set_dihedral(chain, 0, 1, 2, 3, 180)
    assert measure_dihedral(s, 0, 1, 2, 3) == pytest.approx(180, abs=1e-10)
    assert rounded(s.coordinates) == [[0, -1, 0], [0, 0, 0], [1.5, 0, 0], [1.5, 1, 0],
                                      [1.5, 2, 0]]


@pytest.mark.parametrize("value", [90, -60])
def test_setting_a_dihedral_gives_exactly_that_value(chain, value):
    s = set_dihedral(chain, 0, 1, 2, 3, value)
    assert measure_dihedral(s, 0, 1, 2, 3) == pytest.approx(value, abs=1e-10)


def test_rotating_by_360_degrees_returns_every_atom_to_its_place(chain, rounded):
    assert rounded(rotate_about_bond(chain, 1, 2, 360).coordinates) == rounded(chain.coordinates)


def test_a_ring_bond_cannot_be_rotated(ring):
    with pytest.raises(GeometryError, match="also joined through other atoms"):
        rotate_about_bond(ring, 0, 1, 30)


def test_the_distance_motion_names_the_moving_atoms_and_the_direction(chain):
    motion = distance_motion(chain, 2, 1)
    assert (sorted(motion.atoms), motion.axis, motion.sign, motion.current) == (
        [0, 1], (-1.0, 0.0, 0.0), 1.0, 1.5)
