"""The elastic constants of a crystal: its strained cells and jobs (structio/crystals.py) and the
analysis of their stresses (core/elastic_sets.py, core/periodic_sets.py). The constants are made
up."""

from pathlib import Path

import numpy as np
import pytest
from periodic_cases import HBN, SILICON, periodic_result

from qchem_workbench.core.elastic_sets import elastic_csv, elastic_symmetry
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.inputfile import load_job_input, parse_job_input
from qchem_workbench.core.periodic_sets import NOT_PERIODIC, compare_elastic_constants
from qchem_workbench.structio.crystals import periodic_jobs, periodic_plan

SILICON_ENTRY = """
[[crystal]]
name = "silicon"
lattice = [[0, 2.7155, 2.7155], [2.7155, 0, 2.7155], [2.7155, 2.7155, 0]]
atoms = [["Si", 0, 0, 0], ["Si", 0.25, 0.25, 0.25]]
fractional = true
"""
SLAB_ENTRY = """
[[crystal]]
name = "slab"
slab = true
lattice = [[3.84, 0, 0], [0, 3.84, 0], [0, 0, 20]]
atoms = [["Si", 0, 0, 0], ["Si", 1.92, 1.92, 1.36]]
"""
TURN = np.array([[0.0, -1.0, 0.0], [0.6, 0.0, -0.8], [0.8, 0.0, 0.6]])  # a proper rotation


def plan(elastic: str = "", periodic: str = "", crystal: str = SILICON_ENTRY, **files: bytes):
    return periodic_plan(parse_job_input(
        f"[periodic]\n{periodic}\n[elastic_constants]\n{elastic}\n{crystal}", Path("job.toml"),
        script_files={k.replace("__", "."): v for k, v in files.items()}))[1]


def turned_silicon():
    return SILICON.moved(np.array(SILICON.coordinates_angstrom) @ TURN.T,
                         np.array(SILICON.lattice_vectors_angstrom) @ TURN.T)


def plan_of(structure):
    return plan(crystal='[[crystal]]\nfile = "crystal.json"\n',
                crystal__json=structure.to_record().model_dump_json().encode())


# The jobs -------------------------------------------------------------------------------------

def test_a_cubic_crystal_makes_eight_jobs_with_strains_of_half_and_one_percent():
    found = plan()
    assert found.strains == ((1, -0.01), (1, -0.005), (1, 0.005), (1, 0.01),
                             (4, -0.01), (4, -0.005), (4, 0.005), (4, 0.01))
    assert [j.structure.name for j in found.jobs][3:5] == [
        "silicon, xx strain +1%", "silicon, yz strain -1%"]
    assert found.settings["max_strain_percent"].provisional is True


def test_the_job_file_sets_the_largest_strain():
    assert plan("max_strain_percent = 0.6").strains[:4] == (
        (1, -0.006), (1, -0.003), (1, 0.003), (1, 0.006))


def test_a_strained_cell_has_its_vectors_and_atoms_multiplied_by_one_plus_the_strain():
    shear = plan().jobs[7].structure
    assert np.array(shear.lattice_vectors_angstrom) == pytest.approx(np.array([
        [0, 2.7155 * 1.01, 2.7155 * 1.01], [2.7155, 2.7155 * 0.01, 2.7155],
        [2.7155, 2.7155, 2.7155 * 0.01]]))
    assert shear.coordinates_angstrom[1] == pytest.approx(
        (1.35775, 1.35775 * 1.01, 1.35775 * 1.01))


def test_a_crystal_in_another_orientation_is_strained_along_its_conventional_axes():
    # xx +1% makes the cubic cell's edge along x 1% longer in any orientation, so the lengths of
    # the primitive vectors are those of the crystal in its own axes.
    usual, turned = (sorted(np.linalg.norm(p.jobs[3].structure.lattice_vectors_angstrom, axis=1))
                     for p in (plan(), plan_of(turned_silicon())))
    assert turned == pytest.approx(usual)


def test_every_strained_cell_relaxes_its_atoms_in_the_fixed_cell():
    assert {j.resolved.task.value for j in plan().jobs} == {"relax-atoms"}


def test_the_atoms_of_a_strained_cell_relax_to_a_force_of_0_002_unless_the_job_file_sets_one():
    def thresholds(periodic):
        return {j.resolved.value("force_threshold_ev_per_angstrom")
                for j in plan(periodic=periodic).jobs}

    assert thresholds("") == {0.002}
    assert thresholds("force_threshold_ev_per_angstrom = 0.01") == {0.01}


def test_every_strained_cell_uses_the_k_mesh_of_the_starting_crystal():
    # At 26.9 Å the crystal needs 8 points (a = 3.840 Å), and a vector 1% longer would need 7.
    found = plan(periodic="kpoint_density = 26.9").jobs
    assert {tuple(j.resolved.value("kmesh")) for j in found} == {(8, 8, 8)}
    assert "of the starting crystal" in found[0].resolved.settings["kmesh"].source


@pytest.mark.parametrize(("elastic", "periodic", "crystal", "message"), [
    ("max_strain_percent = 5", "", SILICON_ENTRY, "less than or equal to 3"),
    ("", 'task = "relax-cell"', SILICON_ENTRY, "leave task out of [periodic]"),
    ("", "bands = true", SILICON_ENTRY, "leave out bands and [periodic.band_gap]"),
    ("", 'method = "hse06"', SILICON_ENTRY, "offered for the band-gap step only"),
    ("", "", SILICON_ENTRY + SILICON_ENTRY, "start from one [[crystal]] entry"),
    ("", "", SILICON_ENTRY + "fixed_atoms = [0]\n", "take no fixed atoms"),
    ("", "", "[equation_of_state]\n" + SILICON_ENTRY, "and not both"),
    ("", "", SLAB_ENTRY, "take no slab"),
], ids=["a large strain", "a task", "bands", "a hybrid", "two crystals", "fixed atoms",
        "an equation of state too", "a slab"])
def test_a_job_file_that_cannot_give_elastic_constants_is_refused_with_the_reason(
        elastic, periodic, crystal, message):
    with pytest.raises(InputError) as refused:
        plan(elastic, periodic, crystal)
    assert message in str(refused.value)


def test_an_elastic_constants_table_needs_a_periodic_table():
    with pytest.raises(InputError, match="needs a .periodic. table"):
        parse_job_input('[elastic_constants]\n[calculation]\n[[molecule]]\nname = "w"\n'
                        'smiles = "O"\n', Path("job.toml"))


def test_the_example_job_file_gives_eight_pbe_jobs_of_silicon():
    found = periodic_jobs(load_job_input(
        Path(__file__).parents[2] / "examples" / "silicon-elastic-constants.toml"))
    assert [j.resolved.value("method") for j in found] == ["pbe"] * 8
    assert {j.structure.parent_hash for j in found} == {SILICON.content_hash}


# The analysis ---------------------------------------------------------------------------------

def cubic_stress(component: int, strain: float, c44: float = 80.0) -> np.ndarray:
    """The stress of a cubic crystal with C11 = 160 and C12 = 60 GPa."""
    if component == 1:
        return np.diag([160 * strain, 60 * strain, 60 * strain])
    return np.array([[0, 0, 0], [0, 0, 2 * c44 * strain], [0, 2 * c44 * strain, 0]])


def finished(structure=SILICON, start=0.0, c44=80.0, request=None):
    """One finished job for each strained cell, with its stress in the crystal's own axes."""
    found = plan_of(structure)
    axes = np.array(found.symmetry.axes)
    rows = []
    for (c, e), job in zip(found.strains, found.jobs, strict=True):
        own = axes.T @ (cubic_stress(c, e, c44) + start * np.eye(3)) @ axes
        rows.append((job.structure.name, c, e, periodic_result(
            job.structure, {"task": "relax-atoms", "kmesh": (7, 7, 7), **(request or {})},
            stress_gpa=tuple(tuple(row) for row in own))))
    return rows, found.symmetry


@pytest.mark.parametrize("structure", [SILICON, turned_silicon()], ids=["usual", "turned"])
def test_the_fit_gives_the_constants_in_the_axes_of_the_conventional_cell(structure):
    found = compare_elastic_constants(*finished(structure))
    fit = found.elastic_constants.fit
    assert found.reason is None and found.elastic_constants.warnings == ()
    assert {c.name: round(c.value_gpa, 6) for c in fit.constants} == {
        "C11": 160, "C12": 60, "C44": 80}
    assert fit.entries[0] == ("independent", "independent", "dependent", "zero", "zero", "zero")
    assert fit.stable and fit.moduli.bulk_hill_gpa == pytest.approx(93.3333, abs=1e-3)


def test_a_starting_crystal_with_a_stress_above_a_tenth_of_a_gpa_gets_no_constants():
    found = compare_elastic_constants(*finished(start=0.2))
    assert found.elastic_constants.fit is None and len(found.elastic_constants.points) == 8
    assert "has a stress of 0.20 GPa" in found.reason


def test_two_finished_strains_of_a_component_give_no_constants_and_the_reason():
    rows, symmetry = finished()
    rows = [(n, c, e, r if i < 6 else None) for i, (n, c, e, r) in enumerate(rows)]
    found = compare_elastic_constants(rows, symmetry)
    assert found.elastic_constants.fit is None
    assert "yz has fewer (6 of 8 jobs have a completed result)" in found.reason
    assert found.left_out == ("silicon, yz strain +0.5%", "silicon, yz strain +1%")


def test_one_missing_strain_still_gives_the_constants():
    rows, symmetry = finished()
    rows[0] = (*rows[0][:3], None)
    fit = compare_elastic_constants(rows, symmetry).elastic_constants.fit
    assert [c.value_gpa for c in fit.constants] == pytest.approx([160, 60, 80])
    assert [c.larger_strains_gpa for c in fit.constants] == [None] * 3


def test_different_constants_from_smaller_and_larger_strains_give_a_warning():
    rows, symmetry = finished()
    bent, _ = finished(c44=90.0)
    rows = [b if c == 4 and abs(e) == 0.01 else r
            for r, b in zip(rows, bent, strict=True) for _, c, e, _ in [r]]
    warnings = compare_elastic_constants(rows, symmetry).elastic_constants.warnings
    assert any("C44 80.0 and 90.0 GPa" in w for w in warnings)


def test_a_stress_that_does_not_follow_the_strains_gives_a_warning():
    rows, symmetry = finished()
    name, c, e, r = rows[2]
    off = np.array(r.stress_gpa) + np.diag([0.3, 0.0, 0.0])
    rows[2] = (name, c, e, r.model_copy(update={"stress_gpa": tuple(map(tuple, off))}))
    warnings = compare_elastic_constants(rows, symmetry).elastic_constants.warnings
    assert any("do not follow the strains closely" in w for w in warnings)


def test_an_unstable_crystal_gets_a_warning_and_no_averages():
    found = compare_elastic_constants(*finished(c44=-10.0)).elastic_constants
    assert found.fit.stable is False and found.fit.moduli is None
    assert found.fit.eigenvalues_gpa[0] == pytest.approx(-10)
    assert any("not mechanically stable" in w for w in found.warnings)


@pytest.mark.parametrize(("request_b", "label"), [
    ({"method": "pbe"}, "method"), ({"kmesh": (6, 6, 6)}, "k-mesh")])
def test_strained_cells_computed_with_different_settings_are_not_fitted(request_b, label):
    rows, symmetry = finished()
    rows[2] = finished(request=request_b)[0][2]
    found = compare_elastic_constants(rows, symmetry)
    assert found.elastic_constants is None
    assert found.reason == (
        f"These jobs differ in their {label}, so their stresses are not fitted together.")


def test_a_result_that_is_not_periodic_is_never_fitted():
    class GasPhase:
        status = "completed"

    rows, symmetry = finished()
    found = compare_elastic_constants([*rows[:7], (*rows[7][:3], GasPhase())], symmetry)
    assert found.reason == NOT_PERIODIC and found.elastic_constants is None


def test_the_symmetry_of_hexagonal_boron_nitride_names_its_five_constants():
    found = elastic_symmetry(HBN)
    assert (found.space_group.number, found.crystal_system) == (194, "hexagonal")
    assert found.constants().names == ("C11", "C12", "C13", "C33", "C44")


def test_the_csv_file_holds_the_constants_and_one_row_for_each_strained_cell():
    found = compare_elastic_constants(*finished()).elastic_constants
    lines = elastic_csv("silicon", found, ["Periodic DFT is unvalidated."]).splitlines()
    assert "# Periodic DFT is unvalidated." in lines
    assert any(line.startswith("# C44 = 80.00 GPa") for line in lines)
    assert lines[-9].startswith("job,component,strain_percent,stress_xx_gpa")
    assert lines[-1].startswith('"silicon, yz strain +1%",yz,1,0.000000,0.000000,0.000000,1.6')
