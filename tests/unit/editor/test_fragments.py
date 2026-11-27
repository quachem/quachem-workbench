import pytest

from qchem_workbench.editor.errors import EditError, EditorError
from qchem_workbench.editor.fragments import FRAGMENTS, attach_fragment
from qchem_workbench.editor.geometry import measure_angle, measure_distance
from qchem_workbench.editor.structure import MAX_ATOMS, Bond, Structure


def test_methyl_on_a_hydrogen_of_water_replaces_it_making_methanol(water):
    s = attach_fragment(water, "methyl", 1)
    assert (s.elements, s.electrons) == (("O", "H", "C", "H", "H", "H"), 18)
    # The new C sits along the old O-H bond, at the O-C bond length of 0.63 + 0.75 Å.
    assert measure_distance(s, 0, 2) == pytest.approx(1.38, abs=1e-12)
    assert measure_angle(s, 1, 0, 2) == pytest.approx(104.4802, abs=1e-3)
    assert Bond(0, 2, 1.0) in s.bonds


def test_the_fragments_own_geometry_is_kept_methyl_c_h_stays_1_09_angstrom(water):
    s = attach_fragment(water, "methyl", 1)
    assert [round(measure_distance(s, 2, h), 3) for h in (3, 4, 5)] == [1.09, 1.09, 1.09]


def test_phenyl_on_a_lone_carbon_puts_the_rings_first_carbon_1_5_angstrom_away():
    lone = Structure(elements=("C",), coordinates=((0, 0, 0),))
    s = attach_fragment(lone, "phenyl", 0)
    assert (len(s.elements), round(measure_distance(s, 0, 1), 12)) == (12, 1.5)


def test_nitrile_adds_a_triple_bond(water):
    assert Bond(2, 3, 3.0) in attach_fragment(water, "nitrile", 2).bonds


def test_every_fragments_first_atom_is_at_the_origin_and_the_group_extends_along_x():
    for f in FRAGMENTS:
        assert f.coordinates[0] == (0, 0, 0), f.name
        assert all(c[0] >= 0 for c in f.coordinates[1:]), f.name


def test_an_unknown_fragment_is_refused(water):
    with pytest.raises(EditError, match='there is no fragment "adamantyl"'):
        attach_fragment(water, "adamantyl", 1)


def test_the_atom_a_group_attaches_to_stays_where_it_was(water):
    assert attach_fragment(water, "hydroxyl", 1).coordinates[0] == (0.0, 0.0, 0.1173)


def test_a_group_name_is_matched_without_regard_to_case(water):
    assert attach_fragment(water, "Methyl", 1).elements == ("O", "H", "C", "H", "H", "H")


def test_a_hydrogen_on_top_of_its_neighbour_is_refused_with_a_reason():
    s = Structure(elements=("O", "H"), coordinates=((0, 0, 0), (0, 0, 0)), bonds=(Bond(0, 1, 1.0),))
    with pytest.raises(EditorError, match="zero vector"):
        attach_fragment(s, "methyl", 1)


def test_a_fragment_that_would_pass_the_atom_limit_is_refused_with_the_limit():
    spread = tuple((3.0 * i, 0, 0) for i in range(MAX_ATOMS))
    s = Structure(elements=("C",) * MAX_ATOMS, coordinates=spread, bonds=())
    with pytest.raises(EditError, match="at most 20000 atoms"):
        attach_fragment(s, "methyl", 0)


def test_an_atom_that_does_not_exist_is_refused(water):
    with pytest.raises(EditError, match="there is no atom 10"):
        attach_fragment(water, "methyl", 9)
