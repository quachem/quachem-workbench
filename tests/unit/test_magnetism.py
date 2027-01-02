"""Starting moments, their checks, and the orders of a comparison (core/magnetism.py), and the
part of the spin-polarised SCF that needs no engine (runner/periodic/magnetism.py)."""

import json

import numpy as np
import pytest
from periodic_cases import ALUMINIUM, IRON, NICKEL_OXIDE, SILICON, cubic, magnetic_result
from pydantic import ValidationError

from qchem_workbench.core.errors import InputError
from qchem_workbench.core.magnetism import (
    MagnetismRequest,
    StartingMoments,
    given_moments,
    moment_changes,
    moment_warning,
    order_of,
    orders_to_compare,
    symmetry_labels,
)
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.runner.periodic.magnetism import Shell, shell_spins, spin_electrons

NIO = NICKEL_OXIDE.elements  # Ni Ni O O
AFM = (2.0, -2.0, 0.0, 0.0)


def request(**fields) -> MagnetismRequest:
    return MagnetismRequest(**{"moments": {"Ni": 2}, **fields})


def test_moments_by_element_give_every_atom_of_the_element_its_moment_and_the_others_none():
    assert given_moments(request(moments={"ni": 2}), NIO) == (2.0, 2.0, 0.0, 0.0)


@pytest.mark.parametrize(("fields", "message"), [
    ({"moments": {"Fe": 2}}, "moments names Fe, which the crystal does not hold"),
    ({"moments": None, "atom_moments": (2, -2)}, "has 2 values, and the cell has 4 atoms"),
    ({"moments": {"O": 7}}, r"atom 3 \(O\) cannot start with a moment of 7"),
    ({"moments": {"Ni": float("nan")}}, "cannot start with a moment of nan"),
    ({"moments": {"Ni": 0}}, "every starting moment is zero"),
], ids=["absent element", "too few atoms", "more than the valence electrons", "not a number",
        "all zero"])
def test_moments_that_do_not_fit_the_atoms_are_refused_with_the_reason(fields, message):
    with pytest.raises(InputError, match=message):
        given_moments(request(**fields), NIO)


@pytest.mark.parametrize(("fields", "message"), [
    ({"atom_moments": AFM}, "and not both"), ({"moments": None}, "and not both"),
    ({"pattern": [{"name": "a", "atom_moments": AFM}]}, "needs compare_orders = true"),
    ({"compare_orders": True, "pattern": [{"name": "Ferromagnetic", "atom_moments": AFM}]},
     "give the pattern another name"),
    ({"compare_orders": True, "pattern": [{"name": "a", "atom_moments": AFM},
                                          {"name": "A", "atom_moments": AFM}]}, "the same name"),
], ids=["both", "neither", "pattern without a comparison", "reserved name", "repeated name"])
def test_a_magnetism_table_that_contradicts_itself_is_refused(fields, message):
    with pytest.raises(ValidationError, match=message):
        request(**fields)


# The electrons ---------------------------------------------------------------------------------

def resolved(structure, moments, **fields):
    return resolve_periodic(PeriodicRequest(**fields), structure,
                            None if moments is None else StartingMoments(atom_moments=moments))


def test_an_odd_cell_runs_with_an_odd_total_moment_and_is_refused_without_moments():
    aluminium = cubic(4.0, [("Al", (0, 0, 0))])
    assert resolved(aluminium, (1.0,)).magnetism.total == 1.0
    with pytest.raises(InputError, match="odd number of electrons"):
        resolved(aluminium, None)


@pytest.mark.parametrize(("structure", "moments", "message"), [
    (IRON, (2.2,), "must be an even whole number in this cell of 16 electrons"),
    (IRON, (1.0,), "must be an even whole number"),
    (cubic(4.0, [("Al", (0, 0, 0))]), (2.0,), "must be an odd whole number"),
    (cubic(4.0, [("Al", (0, 0, 0))]), (0.0,), "set smearing = true"),
    (cubic(3.0, [("H", (0, 0, 0))]), (-1.0,), "point every electron down"),
], ids=["fraction", "wrong parity", "even total of an odd cell", "non-magnetic odd cell",
        "all down"])
def test_a_total_moment_the_cell_cannot_keep_is_refused_without_smearing(structure, moments,
                                                                         message):
    with pytest.raises(InputError, match=message):
        resolved(structure, moments)


def test_with_smearing_the_starting_moments_can_add_up_to_any_number():
    assert resolved(IRON, (2.2,), smearing=True).magnetism.total == 2.2
    assert resolved(cubic(4.0, [("Al", (0, 0, 0))]), (0.0,), smearing=True).magnetism.total == 0


def test_a_moment_that_needs_more_functions_than_the_basis_set_has_is_refused():
    # Hydrogen's SZV has one function, so one spin holds at most one electron.
    helium = cubic(3.0, [("He", (0, 0, 0))])
    with pytest.raises(InputError, match="puts? 2 electrons in one spin"):
        resolved(helium, (2.0,), basis="gth-szv-molopt-sr")


def test_a_job_without_moments_keeps_its_json_form():
    assert "magnetism" not in json.loads(resolved(SILICON, None).model_dump_json())
    plain = resolved(ALUMINIUM, None)
    assert type(plain).model_validate_json(plain.model_dump_json()) == plain


# The orders ------------------------------------------------------------------------------------

def test_a_comparison_has_the_non_magnetic_order_the_ferromagnetic_one_and_each_pattern():
    found = orders_to_compare(request(compare_orders=True, pattern=[
        {"name": "type II", "atom_moments": AFM}]), NIO)
    assert [(o.order, o.atom_moments) for o in found] == [
        ("non-magnetic", (0, 0, 0, 0)), ("ferromagnetic", (2, 2, 0, 0)), ("type II", AFM)]


@pytest.mark.parametrize(("moments", "message"), [
    ((-2, -2, 0, 0), "the same order as ferromagnetic"),
    ((0, 0, 0, 0), "the same order as non-magnetic"),
    ((2, -2), "the pattern p: atom_moments has 2 values")])
def test_a_pattern_that_repeats_an_order_or_does_not_fit_the_atoms_is_refused(moments, message):
    with pytest.raises(InputError, match=message):
        orders_to_compare(request(compare_orders=True, pattern=[
            {"name": "p", "atom_moments": moments}]), NIO)


def test_a_comparison_never_leaves_out_starting_moments_of_both_signs_without_saying_so():
    given = {"moments": None, "atom_moments": AFM, "compare_orders": True}
    with pytest.raises(InputError, match=r"add them as a \[\[magnetism.pattern\]\] too"):
        orders_to_compare(request(**given), NIO)
    both = orders_to_compare(request(**given, pattern=[
        {"name": "p", "atom_moments": (-2, 2, 0, 0)}]), NIO)
    assert len(both) == 3


@pytest.mark.parametrize(("moments", "order"), [
    ((0.0, 0.05), "non-magnetic"), ((1.0, 1.0, 0.0), "ferromagnetic"),
    ((-1.0, -2.0), "ferromagnetic"), ((1.7, -1.7, 0.0), "antiferromagnetic"),
    ((4.0, -2.0), "ferrimagnetic")])
def test_moments_are_named_by_their_kind_of_order(moments, order):
    assert order_of(moments) == order


# Symmetry --------------------------------------------------------------------------------------

def test_atoms_with_different_moments_are_different_to_the_symmetry_search():
    assert symmetry_labels((28, 28, 8, 8), None) == [28, 28, 8, 8]
    assert symmetry_labels((28, 28, 8, 8), AFM) == [1, 2, 3, 3]
    assert symmetry_labels((28, 28, 8, 8), (2, 2, 0, 0), (1.7, 1.5, 0, 0)) == [1, 2, 3, 3]


def test_forces_that_vanish_between_equal_atoms_are_computed_between_atoms_of_different_moments():
    pytest.importorskip("spglib")
    from qchem_workbench.runner.periodic.symmetry import forces_vanish

    # Four hydrogen atoms on a line: with these moments the middle of each bond is no centre.
    chain = cubic(8.0, [("H", (0, 0, z / 4)) for z in range(4)])
    cell = (np.array(chain.lattice_vectors_angstrom), chain.fractional_coordinates())
    assert forces_vanish(*cell, symmetry_labels([1] * 4, None))
    assert not forces_vanish(*cell, symmetry_labels([1] * 4, (1.0, 1.0, -1.0, 0.0)))


# The final moments ----------------------------------------------------------------------------

def test_an_atom_that_lost_its_moment_and_one_that_turned_are_named_in_the_warning():
    found = moment_warning((2, 2, 2, 0), (1.7, 0.02, -1.6, 0.1), ("Ni", "Ni", "Ni", "O"))
    assert "atom 2 (Ni) lost its moment, and atom 3 (Ni) reversed its moment" in found
    assert "The energy belongs to the pattern it ended in." in found


def test_moments_that_all_turned_together_or_only_shrank_are_no_change_of_pattern():
    assert not moment_changes((2, -2, 0), (-1.2, 1.2, 0.3))
    assert moment_warning((2, -2, 0), (1.2, -1.2, 0.05), ("Ni", "Ni", "O")) is None


# The starting density -------------------------------------------------------------------------

def test_the_d_shell_of_nickel_carries_its_moment_and_the_filled_s_and_p_shells_none():
    shells = [Shell(0, 2.0), Shell(1, 2.0), Shell(2, 2.0)]  # 3s2 3p6 3d10
    assert shell_spins(shells, 2.0) == pytest.approx([0, 0, 0.4])
    assert shell_spins(shells, -2.0) == pytest.approx([0, 0, -0.4])


def test_a_moment_above_the_open_shells_takes_the_rest_from_the_filled_ones():
    shells = [Shell(0, 2.0), Shell(1, 4 / 3)]  # oxygen, 2s2 2p4
    found = shell_spins(shells, 5.0)
    assert found == pytest.approx([1.0, 4 / 3])
    assert sum(s.electrons for s in shells) == 6


def test_the_electrons_of_each_spin_are_counted_over_the_whole_k_mesh():
    assert spin_electrons(16, 2.0, 27) == (9 * 27, 7 * 27)
    assert sum(spin_electrons(13, 0.3, 8)) == 13 * 8


def test_the_results_of_a_magnetic_crystal_survive_their_json_form():
    result = magnetic_result(AFM, (1.6, -1.6, 0.0, 0.0), order="type II")
    again = type(result).model_validate_json(result.model_dump_json())
    assert again == result and again.magnetism.order == "type II"
