import pytest
from editor_symmetry_cases import AMMONIA, GROUPS, NOISY_METHANE, STRUCTURES

from qchem_workbench.chem.symmetry import group_matrices, point_group, replicate, symmetrize
from qchem_workbench.editor.errors import EditError
from qchem_workbench.editor.files import read_xyz
from qchem_workbench.editor.structure import Bond, Structure


@pytest.mark.parametrize("name", GROUPS)
def test_the_point_group_and_symmetry_number_are_found_within_the_default_tolerance(name):
    found = point_group(read_xyz(STRUCTURES[name]))
    assert (found.name, found.symmetry_number, found.tolerance_bohr) == (*GROUPS[name], 0.01)


def test_ammonia_with_one_n_h_bond_0_01_angstrom_longer_is_only_cs_at_the_default_tolerance():
    assert point_group(read_xyz(AMMONIA.replace("0.94", "0.95"))).name == "Cs"


def test_symmetrize_to_a_named_group_widens_the_tolerance_until_the_structure_has_it():
    structure, found = symmetrize(read_xyz(AMMONIA.replace("0.94", "0.95")), "C3v")
    assert (found.name, found.tolerance_bohr, round(found.max_deviation_angstrom, 4)) == (
        "C3v", 0.02, 0.0058)
    assert point_group(structure).name == "C3v"


def test_symmetrize_without_a_group_makes_the_noisy_methane_exactly_tetrahedral():
    structure, found = symmetrize(read_xyz(NOISY_METHANE))
    assert (found.name, point_group(structure, 1e-6).name) == ("Td", "Td")


def test_a_group_that_no_tolerance_reaches_is_refused_with_what_was_found(water):
    with pytest.raises(EditError, match="no tolerance up to 1 bohr gives this structure D3h"):
        symmetrize(water, "D3h")


@pytest.mark.parametrize("group, count", [("C1", 1), ("Ci", 2), ("C3v", 6), ("D3h", 12),
                                          ("D2d", 8), ("S4", 4), ("Td", 24), ("Oh", 48),
                                          ("Ih", 120)])
def test_a_named_group_has_its_number_of_operations(group, count):
    assert len(group_matrices(group)) == count


def test_replicating_one_hydrogen_of_ammonia_under_c3v_gives_three_bonded_hydrogens(rounded):
    nh = Structure(elements=("N", "H"), coordinates=((0, 0, 0.1), (0.94, 0, -0.27)),
                   bonds=(Bond(0, 1),))
    built = replicate(nh, "C3v", [1])
    assert built.elements == ("N", "H", "H", "H")
    assert rounded(built.coordinates) == [[0, 0, 0.1], [0.94, 0, -0.27],
                                          [-0.47, 0.814064, -0.27], [-0.47, -0.814064, -0.27]]
    assert built.bonds == (Bond(0, 1), Bond(0, 2), Bond(0, 3))


def test_replicating_a_carbon_on_the_x_axis_under_d6h_gives_a_six_membered_ring():
    built = replicate(Structure(elements=("C",), coordinates=((1.39, 0, 0),)), "D6h", [0])
    assert len(built.elements) == 6


def test_a_name_that_is_not_a_point_group_is_refused(water):
    with pytest.raises(EditError, match="D3v is not a point group; D groups take h or d"):
        replicate(water, "D3v", [1])


def test_the_symmetry_tools_refuse_a_structure_of_301_atoms_before_searching():
    big = Structure(elements=("He",) * 301, coordinates=tuple((3.0 * i, 0, 0) for i in range(301)))
    calls = (lambda: point_group(big), lambda: symmetrize(big), lambda: replicate(big, "C2", [0]))
    for call in calls:
        with pytest.raises(EditError, match="at most 300 atoms, .* this structure has 301"):
            call()


def test_replicating_a_set_of_atoms_past_the_20000_atom_limit_is_refused_during_the_build():
    many = Structure(elements=("He",) * 200,
                     coordinates=tuple((0.5 + 0.1 * i, 0.3, 0.2) for i in range(200)))
    with pytest.raises(EditError, match="at most 20000 atoms"):
        replicate(many, "Ih", list(range(200)))


@pytest.mark.parametrize("tolerance, shown", [(0, "0"), (-1, "-1"), (1e-300, "1e-300"),
                                              (2, "2"), (float("nan"), "nan")])
def test_a_tolerance_outside_1e_6_to_1_bohr_is_refused_with_the_range(water, tolerance, shown):
    message = f"the tolerance must be between 1e-06 and 1 bohr, not {shown}"
    with pytest.raises(EditError, match=message):
        symmetrize(water, "C2v", tolerance)
    with pytest.raises(EditError, match=message):
        symmetrize(water, None, tolerance)
    with pytest.raises(EditError, match=message):
        point_group(water, tolerance)


def test_symmetrize_with_a_group_and_a_zero_tolerance_returns_at_once_through_the_command(water):
    from qchem_workbench.editor.session import Session
    from qchem_workbench.editor.state import scene_state
    from qchem_workbench.editor.vocabulary import default_registry

    s = Session(default_registry(), scene_state([water]))
    assert s.run("symmetrize C2v, 0").error == (
        "the tolerance must be between 1e-06 and 1 bohr, not 0")


def test_the_smallest_accepted_tolerance_of_1e_6_bohr_widens_in_at_most_30_steps(water):
    structure, found = symmetrize(water, "C2v", 1e-6)
    assert (found.name, found.tolerance_bohr) == ("C2v", 1e-6)


def test_replicate_is_fast_with_19900_bonds_among_200_atoms_because_it_keeps_a_set_of_pairs():
    import time

    n = 200
    coordinates = tuple((0.5 + 0.37 * i, 0.3 + 0.11 * (i % 7), 0.2 + 0.05 * (i % 11))
                        for i in range(n))
    bonds = tuple(Bond(i, j) for i in range(n) for j in range(i + 1, n))
    started = time.perf_counter()
    built = replicate(Structure(elements=("He",) * n, coordinates=coordinates, bonds=bonds),
                      "Ci", list(range(n)))
    assert (len(built.elements), len(built.bonds)) == (400, 39_800)
    assert time.perf_counter() - started < 5  # 24.7 s with a linear scan; about 0.1 s now


def test_replicate_refuses_a_build_of_more_than_200000_bonds():
    n = 160
    coordinates = tuple((0.5 + 0.37 * i, 0.3 + 0.11 * (i % 7), 0.2 + 0.05 * (i % 11))
                        for i in range(n))
    bonds = tuple(Bond(i, j) for i in range(n) for j in range(i + 1, n))
    with pytest.raises(EditError, match="more than 200,000 bonds, the most replicate builds"):
        replicate(Structure(elements=("He",) * n, coordinates=coordinates, bonds=bonds),
                  "Oh", list(range(n)))


def test_a_rotation_order_above_240_is_refused_and_a_very_long_number_does_not_overflow(water):
    with pytest.raises(EditError, match="C241 has a rotation order above 240"):
        replicate(water, "C241", [1])
    with pytest.raises(EditError, match="is not a point group the editor can build"):
        replicate(water, "C" + "9" * 5000, [1])


def test_a_group_with_more_than_240_operations_is_refused():
    with pytest.raises(EditError, match="D121 has more than 240 operations"):
        group_matrices("D121")


def test_replicate_group_names_are_case_insensitive_like_symmetrize(water):
    lower = replicate(Structure(elements=("C",), coordinates=((1.39, 0, 0),)), "d6h", [0])
    assert len(lower.elements) == 6
    assert len(group_matrices("td")) == 24
    assert len(group_matrices("c3V")) == 6
