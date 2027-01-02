"""The comparison of magnetic orders and the texts of a magnetic crystal (core/magnetic_sets.py,
periodic_sets.py, periodic_methods.py, periodic_labels.py, periodic_exports.py). The energies and
the moments are made up."""

from pathlib import Path

import pytest
from periodic_cases import BANDS, magnetic_result, periodic_result

from qchem_workbench.core.eos_sets import _moments_warning
from qchem_workbench.core.inputfile import parse_job_input
from qchem_workbench.core.periodic_exports import bands_csv, dos_csv
from qchem_workbench.core.periodic_labels import (
    FIXED_TOTAL_LABEL,
    FREE_TOTAL_LABEL,
    MOMENT_LABEL,
    SPACE_GROUP_LABEL,
    labels,
)
from qchem_workbench.core.periodic_methods import magnetic_methods, periodic_methods_paragraph
from qchem_workbench.core.periodic_sets import comparable, compare_magnetic_orders
from qchem_workbench.core.periodic_summary import periodic_summary_lines
from qchem_workbench.structio.crystals import periodic_jobs

MEV = 1 / 27211.386245981  # hartree
NONE, FM, AFM = (0.0, 0.0, 0.0, 0.0), (2.0, 2.0, 0.0, 0.0), (2.0, -2.0, 0.0, 0.0)
STARTS = {"non-magnetic": NONE, "ferromagnetic": FM, "type II": AFM}


def row(order, final, mev, **fields):
    """An order whose cell of two formula units is `mev` above -400 hartree."""
    return (f"NiO, {order}", order, STARTS[order],
            magnetic_result(STARTS[order], final, order=order,
                            energy_hartree=-400 + mev * MEV, **fields))


def rows():
    return [row("non-magnetic", NONE, 800), row("ferromagnetic", (1.7, 1.7, 0.2, 0.2), 200),
            row("type II", (1.6, -1.6, 0.0, 0.0), 0)]


def test_the_orders_are_listed_by_their_energy_per_formula_unit_above_the_lowest():
    found = compare_magnetic_orders(rows()).magnetic_orders
    assert (found.formula, found.formula_units, found.planned) == ("NiO", 2, 3)
    assert [(r.order, r.ended_as, r.changed) for r in found.rows] == [
        ("type II", "type II", False), ("ferromagnetic", "ferromagnetic", False),
        ("non-magnetic", "non-magnetic", False)]
    assert [r.relative_mev_per_formula_unit for r in found.rows] == pytest.approx(
        [0, 100, 400], abs=1e-4)
    assert found.warnings == ()


def test_an_order_that_ended_in_another_pattern_keeps_its_energy_with_the_pattern_it_ended_in():
    jobs = [*rows()[:1], row("ferromagnetic", (-1.6, 1.6, 0.0, 0.0), 1), rows()[2]]
    found = compare_magnetic_orders(jobs).magnetic_orders
    changed = next(r for r in found.rows if r.order == "ferromagnetic")
    assert (changed.ended_as, changed.changed) == ("type II", True)
    assert found.warnings == ("The job that started as ferromagnetic ended as type II, so its "
                              "energy is not that of the ferromagnetic order.",)
    text, _ = magnetic_methods(jobs[0][3], found)
    assert "The calculation that started as ferromagnetic converged to type II." in text


def test_a_final_pattern_outside_the_set_is_named_by_its_kind():
    found = compare_magnetic_orders([
        rows()[0], row("ferromagnetic", (1.7, -0.9, 0.2, 0.0), 5)]).magnetic_orders
    assert found.rows[1].ended_as == "ferrimagnetic"


def test_a_comparison_waits_for_two_finished_orders_and_names_the_others():
    jobs = [*rows()[:1], ("NiO, ferromagnetic", "ferromagnetic", FM, None)]
    found = compare_magnetic_orders(jobs)
    assert found.magnetic_orders is None and "at least two finished orders" in found.reason
    assert found.left_out == ("NiO, ferromagnetic",)


@pytest.mark.parametrize(("other", "label"), [
    ({"request": {"method": "pbe"}}, "method"), ({"request": {"smearing": True}}, "smearing"),
    ({"request": {"kmesh": (2, 2, 2)}}, "k-")])
def test_orders_with_different_settings_are_not_compared(other, label):
    found = compare_magnetic_orders([rows()[0], row("type II", (1.6, -1.6, 0, 0), 0, **other)])
    assert found.magnetic_orders is None and label in found.reason


def test_a_result_with_moments_is_not_compared_with_one_without_them():
    plain = periodic_result(magnetic_result(FM, FM).final_structure)
    assert "starting moments and others have none" in comparable([plain, magnetic_result(FM, FM)])


def test_the_example_file_makes_a_job_for_each_order():
    path = Path(__file__).parents[2] / "examples" / "nickel-oxide-magnetic-orders.toml"
    jobs = periodic_jobs(parse_job_input(path.read_text("utf-8"), path))
    assert [j.resolved.magnetism.order for j in jobs] == [
        "non-magnetic", "ferromagnetic", "antiferromagnetic"]
    assert jobs[2].resolved.magnetism.atom_moments == AFM


# Texts ---------------------------------------------------------------------------------------

def test_the_methods_text_states_the_starting_moments_and_the_fixed_total():
    text = periodic_methods_paragraph(magnetic_result(FM, (1.7, 1.7, 0.2, 0.2)))
    assert "spin-unrestricted Kohn-Sham equations with collinear moments" in text
    assert "started from moments of 2 Bohr magnetons on each Ni atom." in text
    assert "The total moment kept the sum of the starting moments." in text
    assert "moments of 2, -2, 0, 0 Bohr magnetons" in periodic_methods_paragraph(
        magnetic_result(AFM, AFM))


def test_the_methods_text_of_a_comparison_names_every_order_and_the_citations_of_the_method():
    found = compare_magnetic_orders(rows()).magnetic_orders
    text, citations = magnetic_methods(rows()[0][3], found)
    assert "The energies of 3 magnetic orders were computed in the same starting cell" in text
    assert "non-magnetic, with both spins kept equal" in text
    assert "type II, from moments of 2, -2, 0, 0 Bohr magnetons" in text
    assert "so the crystal has no moments" not in text and citations


@pytest.mark.parametrize(("request_", "label"), [({}, FIXED_TOTAL_LABEL),
                                                 ({"smearing": True}, FREE_TOTAL_LABEL)])
def test_a_magnetic_result_says_whether_its_total_moment_was_fixed(request_, label):
    found = labels(magnetic_result(FM, (1.7, 1.7, 0.2, 0.2), request=request_))
    assert label in found and MOMENT_LABEL in found and SPACE_GROUP_LABEL in found


def test_a_result_without_moments_has_no_label_line_or_column_about_spins():
    result = periodic_result(request={"bands": True})
    text = "\n".join([*labels(result), *periodic_summary_lines(result), dos_csv("x", result),
                      bands_csv("x", result), periodic_methods_paragraph(result)])
    assert not [w for w in ("moment", "spin-", "up_", "down_") if w in text]


def test_the_summary_gives_the_gap_of_each_spin_and_the_moments():
    lines = periodic_summary_lines(magnetic_result(AFM, (1.6, -1.6, 0.0, 0.0), order="type II"))
    assert any(line.startswith("gap of the spin-up bands: 1.1") for line in lines)
    assert any(line.startswith("gap of the spin-down bands: 0.9") for line in lines)
    assert "started as: type II" in lines
    assert "total moment: 0.000 Bohr magnetons per cell, fixed" in lines
    assert "atom moments: 1 Ni +1.60, 2 Ni -1.60" in lines


def test_the_dos_file_has_columns_for_each_spin_that_add_up_to_the_total():
    text = dos_csv("x", magnetic_result(FM, FM))
    header, *data = [line for line in text.splitlines() if not line.startswith("#")]
    assert header == "energy_ev,total,Si,up_total,up_Si,down_total,down_Si"
    for line in data:
        _, total, _, up, _, down, _ = map(float, line.split(","))
        assert up + down == pytest.approx(total)


def test_the_bands_file_has_the_spin_up_bands_and_then_the_spin_down_ones():
    bands = BANDS.model_copy(update={"energies_down_ev": ((6.0,), (5.9,), (5.0,), (5.1,))})
    text = bands_csv("x", magnetic_result(FM, FM, bands=bands))
    header, first = [line for line in text.splitlines() if not line.startswith("#")][:2]
    assert header == "distance,label,up_band_1,up_band_2,down_band_1"
    assert first == "0.000000,G,0.000000,2.600000,-0.400000"


def test_an_equation_of_state_warns_when_the_pattern_differs_between_volumes():
    same = [magnetic_result(FM, (m, m, 0.1, 0.1)) for m in (1.5, 1.6, 1.7)]
    assert _moments_warning(same) is None
    assert _moments_warning([periodic_result(), periodic_result()]) is None
    collapsed = [magnetic_result(FM, (0.0, 0.0, 0.0, 0.0)), *same]
    assert "another pattern at some volumes" in _moments_warning(collapsed)
