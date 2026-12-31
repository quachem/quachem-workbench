"""Comparing the energies of a periodic job set (core/periodic_sets.py)."""

import pytest
from periodic_cases import BN_LAYER, SILICON, cubic, periodic_result

from qchem_workbench.core.periodic_sets import NOT_PERIODIC, comparable, compare_periodic

HARTREE = 2625.499639479  # kJ/mol


def silica(a: float, units: int):
    """A made-up SiO2 cell with this many formula units, its atoms on a line of sites."""
    atoms = []
    for k in range(units):
        z = k / units
        atoms += [("Si", (0, 0, z)), ("O", (0.33, 0.33, z)), ("O", (0.67, 0.67, z))]
    return cubic(a, atoms)


def test_polymorph_energies_are_per_formula_unit_in_kj_per_mol():
    a = periodic_result(silica(6.0, 3), energy_hartree=-300.0)
    b = periodic_result(silica(9.0, 6), energy_hartree=-600.0 + 6 * 12.5 / HARTREE)
    table = compare_periodic([("b", None, b), ("a", None, a)]).polymorphs
    assert table.formula == "O2Si"
    assert [(r.name, r.formula_units) for r in table.rows] == [("a", 3), ("b", 6)]
    assert [r.relative_kj_per_mol for r in table.rows] == pytest.approx([0.0, 12.5], abs=1e-6)


@pytest.mark.parametrize(("request_b", "label"), [
    ({"kpoint_density": 30}, "k-point density"), ({"method": "pbe"}, "method"),
    ({"basis": "gth-szv-molopt-sr"}, "basis set"), ({"smearing": True}, "smearing")])
def test_results_with_different_settings_are_not_compared(request_b, label):
    a, b = periodic_result(), periodic_result(request=request_b)
    found = compare_periodic([("a", None, a), ("b", None, b)])
    assert found.polymorphs is None and f"differ in their {label}" in found.reason


def test_named_k_meshes_in_different_cells_are_not_compared():
    bigger = SILICON.moved([(0, 0, 0), (1.4, 1.4, 1.4)],
                           [[c * 1.1 for c in row] for row in SILICON.lattice_vectors_angstrom])
    a, b = (periodic_result(s, {"kmesh": (4, 4, 4)}) for s in (SILICON, bigger))
    assert "name their own k-meshes" in comparable([a, b])
    assert comparable([a, a]) is None


def test_crystals_of_different_formulas_are_not_compared():
    neon = periodic_result(cubic(4.0, [("Ne", (0, 0, 0))]))
    found = compare_periodic([("a", None, periodic_result()), ("b", None, neon)])
    assert "different formulas" in found.reason


def adsorption(combined, slab, adsorbate):
    results = [None if e is None else periodic_result(BN_LAYER, energy_hartree=e)
               for e in (combined, slab, adsorbate)]
    return compare_periodic(list(zip(("c", "s", "a"), ("combined", "slab", "adsorbate"),
                                     results, strict=True)))


def test_the_adsorption_energy_is_combined_minus_slab_minus_adsorbate():
    energy = adsorption(-30.51, -20.0, -10.5).adsorption
    assert energy.kj_per_mol == pytest.approx(-0.01 * HARTREE)
    assert energy.ev == pytest.approx(-0.27211386)


def test_an_adsorption_energy_waits_for_all_three_jobs():
    found = adsorption(-30.51, -20.0, None)
    assert found.adsorption is None and "all three jobs" in found.reason
    assert found.left_out == ("a",)


def test_a_gas_phase_result_never_enters_a_periodic_comparison():
    class GasPhase:
        status = "completed"

    found = compare_periodic([("a", None, periodic_result()), ("b", None, GasPhase())])
    assert found.reason == NOT_PERIODIC and found.polymorphs is None
