import pytest
from pydantic import ValidationError

from qchem_workbench.core.molecule import Molecule


def test_xyz_with_header_parses_elements_and_coordinates(water):
    assert water.elements == ("O", "H", "H")
    assert water.coordinates_angstrom[1] == (0.0, 0.7572, -0.4692)
    assert water.charge == 0 and water.multiplicity == 1


def test_xyz_without_header_and_lowercase_symbols_parses():
    mol = Molecule.from_xyz("o 0 0 0.1173\nh 0 0.7572 -0.4692\nh 0 -0.7572 -0.4692")
    assert mol.elements == ("O", "H", "H")


def test_xyz_round_trip_preserves_structure(water):
    again = Molecule.from_xyz(water.to_xyz(), name="water")
    assert again.content_hash == water.content_hash


def test_content_hash_ignores_differences_below_1e_minus_9_angstrom(water):
    shifted = water.with_coordinates(
        [(x, y, z + 1e-10) for (x, y, z) in water.coordinates_angstrom]
    )
    assert shifted.content_hash == water.content_hash


def test_content_hash_changes_when_an_atom_moves(water):
    moved = water.with_coordinates(
        [(x, y, z + 0.01) for (x, y, z) in water.coordinates_angstrom]
    )
    assert moved.content_hash != water.content_hash


def test_content_hash_has_sha256_form(water):
    assert water.content_hash.startswith("sha256:")
    assert len(water.content_hash) == len("sha256:") + 64


def test_with_coordinates_records_the_parent_hash(water):
    child = water.with_coordinates(water.coordinates_angstrom)
    assert child.parent_hash == water.content_hash


def test_water_has_ten_electrons(water):
    assert water.n_electrons == 10


def test_odd_electron_count_is_rejected():
    with pytest.raises(ValidationError, match="odd number of electrons"):
        Molecule(elements=("O", "H"), coordinates_angstrom=((0, 0, 0), (0, 0, 0.97)))


def test_open_shell_multiplicity_is_rejected():
    with pytest.raises(ValidationError, match="open-shell"):
        Molecule(
            elements=("O", "O"),
            coordinates_angstrom=((0, 0, 0), (0, 0, 1.21)),
            multiplicity=3,
        )


def test_transition_metal_is_rejected():
    with pytest.raises(ValidationError, match="transition metals"):
        Molecule(elements=("Fe", "C", "O"),
                 coordinates_angstrom=((0, 0, 0), (0, 0, 1.8), (0, 0, 2.95)))


def test_unknown_element_is_rejected():
    with pytest.raises(ValidationError, match="unknown element 'Xx'"):
        Molecule(elements=("Xx", "H"), coordinates_angstrom=((0, 0, 0), (0, 0, 1)))


def test_mismatched_element_and_coordinate_counts_are_rejected():
    with pytest.raises(ValidationError, match="2 elements but 1 coordinate rows"):
        Molecule(elements=("H", "H"), coordinates_angstrom=((0, 0, 0),))


def test_xyz_header_count_mismatch_is_rejected():
    with pytest.raises(ValueError, match="header says 3 atoms but 2 were found"):
        Molecule.from_xyz("3\ncomment\nH 0 0 0\nH 0 0 0.74\n")


def test_with_coordinates_rejects_a_row_count_that_differs_from_the_element_count(water):
    with pytest.raises(ValidationError, match="3 elements but 2 coordinate rows"):
        water.with_coordinates([(0.0, 0.0, 0.0), (0.0, 0.0, 1.0)])


def test_non_finite_coordinate_is_rejected():
    with pytest.raises(ValidationError, match="coordinates must be finite numbers"):
        Molecule(
            elements=("O", "H", "H"),
            coordinates_angstrom=(
                (float("nan"), 0.0, 0.1173),
                (0.0, 0.7572, -0.4692),
                (0.0, -0.7572, -0.4692),
            ),
        )


def test_to_xyz_keeps_a_multiline_name_on_one_comment_line(water):
    named = water.model_copy(update={"name": "a\nb"})
    text = named.to_xyz()
    assert len(text.splitlines()) == 2 + len(named.elements)
    again = Molecule.from_xyz(text)
    assert again.content_hash == water.content_hash


def test_v1_exclusion_covers_the_d_block_and_lanthanides_only():
    from qchem_workbench.core.elements import EXCLUDED_IN_V1

    excluded = ["Sc", "Zn", "Y", "Cd", "La", "Ce", "Lu", "Hf", "Hg"]
    included = ["Ca", "Ga", "Sr", "In", "Ba", "Tl", "Br", "I"]
    for symbol in excluded:
        assert symbol in EXCLUDED_IN_V1, symbol
    for symbol in included:
        assert symbol not in EXCLUDED_IN_V1, symbol


def test_molecule_fields_cannot_be_reassigned(water):
    with pytest.raises(ValidationError):
        water.charge = 1


def test_the_formula_lists_carbon_then_hydrogen_then_the_rest_alphabetically():
    from qchem_workbench.core.molecule import Molecule

    def formula(*elements):
        coords = [(float(i), 0.0, 0.0) for i in range(len(elements))]
        return Molecule(elements=elements, coordinates_angstrom=coords).formula

    assert Molecule.from_xyz("C 0 0 0\nO 1.43 0 0\nH -0.36 1.03 0\nH -0.36 -0.51 0.89\n"
                             "H -0.36 -0.51 -0.89\nH 1.75 0.9 0").formula == "CH4O"
    assert Molecule.from_xyz("O 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692"
                             ).formula == "H2O"
    assert formula("Cl", "C", "Br", "H", "H") == "CH2BrCl"
    assert formula("N", "H", "H", "H") == "H3N"  # without carbon: alphabetical
