"""The equation of state of a crystal: its volumes and jobs (structio/crystals.py) and the
analysis of their energies (core/eos_sets.py, core/periodic_sets.py)."""

from pathlib import Path

import pytest
from periodic_cases import HBN, MGO, SILICON, periodic_result

from qchem_workbench.core.eos_sets import eos_csv
from qchem_workbench.core.errors import InputError
from qchem_workbench.core.inputfile import load_job_input, parse_job_input
from qchem_workbench.core.periodic_result import SpaceGroup
from qchem_workbench.core.periodic_sets import NOT_PERIODIC, compare_equation_of_state
from qchem_workbench.structio.crystals import periodic_jobs

FRACTIONS = (0.94, 0.96, 0.98, 1.0, 1.02, 1.04, 1.06)
SILICON_ENTRY = """
[[crystal]]
name = "silicon"
lattice = [[0, 2.7155, 2.7155], [2.7155, 0, 2.7155], [2.7155, 2.7155, 0]]
atoms = [["Si", 0, 0, 0], ["Si", 0.25, 0.25, 0.25]]
fractional = true
"""


def jobs(eos: str = "", periodic: str = "", crystal: str = SILICON_ENTRY, **files: bytes):
    return periodic_jobs(parse_job_input(
        f"[periodic]\n{periodic}\n[equation_of_state]\n{eos}\n{crystal}", Path("job.toml"),
        script_files={k.replace("__", "."): v for k, v in files.items()}))


def hbn_jobs(eos: str = ""):
    return jobs(eos, crystal='[[crystal]]\nfile = "hbn.json"\n',
                hbn__json=HBN.to_record().model_dump_json().encode())


# The jobs -------------------------------------------------------------------------------------

def test_an_equation_of_state_runs_seven_volumes_from_94_to_106_percent_by_default():
    found = jobs()
    volumes = [j.structure.volume_angstrom3 for j in found]
    assert [v / SILICON.volume_angstrom3 for v in volumes] == pytest.approx(FRACTIONS)
    assert [j.structure.name for j in found][::3] == [
        "silicon, 94% volume", "silicon, 100% volume", "silicon, 106% volume"]


def test_the_job_file_sets_the_number_of_volumes_and_their_range():
    volumes = [j.structure.volume_angstrom3 for j in jobs("points = 5\nrange_percent = 10")]
    assert [v / SILICON.volume_angstrom3 for v in volumes] == pytest.approx(
        [0.9, 0.95, 1.0, 1.05, 1.1])


def test_a_scaled_cell_keeps_its_shape_and_the_atoms_their_fractional_positions():
    smallest = hbn_jobs()[0].structure
    a, b = smallest.lattice_parameters(), HBN.lattice_parameters()
    assert a.c_angstrom / a.a_angstrom == pytest.approx(b.c_angstrom / b.a_angstrom)
    assert a.gamma_degrees == pytest.approx(120.0)
    for mine, theirs in zip(smallest.fractional_coordinates(), HBN.fractional_coordinates(),
                            strict=True):
        assert mine == pytest.approx(theirs)


def test_every_volume_uses_the_k_mesh_that_the_smallest_volume_needs():
    # At 23 Å the cell needs 6 points at its own volume (a = 3.840 Å) and 7 at 94% (3.762 Å).
    found = jobs(periodic="kpoint_density = 23")
    assert {tuple(j.resolved.value("kmesh")) for j in found} == {(7, 7, 7)}
    assert {j.resolved.value("kpoint_density_angstrom") for j in found} == {23}
    assert "at the smallest volume" in found[-1].resolved.settings["kmesh"].source


def test_a_k_mesh_in_the_job_file_is_used_at_every_volume():
    found = jobs(periodic="kmesh = [3, 3, 3]")
    assert {tuple(j.resolved.value("kmesh")) for j in found} == {(3, 3, 3)}


def test_atoms_that_symmetry_holds_in_place_give_single_points():
    assert {j.resolved.task.value for j in jobs()} == {"single-point"}


def test_atoms_that_symmetry_leaves_free_are_relaxed_at_each_volume():
    moved = SILICON_ENTRY.replace("0.25, 0.25, 0.25", "0.26, 0.25, 0.25")
    assert {j.resolved.task.value for j in jobs(crystal=moved)} == {"relax-atoms"}


@pytest.mark.parametrize(("choice", "task"), [("true", "relax-atoms"),
                                              ("false", "single-point")])
def test_the_job_file_decides_whether_atoms_relax(choice, task):
    assert {j.resolved.task.value for j in jobs(f"relax_atoms = {choice}")} == {task}


@pytest.mark.parametrize(("eos", "periodic", "crystal", "message"), [
    ("points = 4", "", SILICON_ENTRY, "greater than or equal to 5"),
    ("", 'task = "relax-cell"', SILICON_ENTRY, "leave task out of [periodic]"),
    ("", "bands = true", SILICON_ENTRY, "leave out bands and [periodic.band_gap]"),
    ("", "", SILICON_ENTRY + SILICON_ENTRY, "starts from one [[crystal]] entry"),
    ("", "", '[[crystal]]\nname = "slab"\nslab = true\n'
     'lattice = [[3.84, 0, 0], [0, 3.84, 0], [0, 0, 20]]\n'
     'atoms = [["Si", 0, 0, 0], ["Si", 1.92, 1.92, 1.36]]\n', "takes no slab"),
], ids=["too few volumes", "a task", "bands", "two crystals", "a slab"])
def test_a_job_file_that_cannot_give_an_equation_of_state_is_refused_with_the_reason(
        eos, periodic, crystal, message):
    with pytest.raises(InputError) as refused:
        jobs(eos, periodic, crystal)
    assert message in str(refused.value)


def test_an_equation_of_state_table_needs_a_periodic_table():
    with pytest.raises(InputError, match="needs a .periodic. table"):
        parse_job_input('[equation_of_state]\n[calculation]\n[[molecule]]\nname = "w"\n'
                        'smiles = "O"\n', Path("job.toml"))


def test_the_example_job_file_gives_seven_pbe_jobs_of_silicon():
    found = periodic_jobs(load_job_input(
        Path(__file__).parents[2] / "examples" / "silicon-equation-of-state.toml"))
    assert [j.resolved.value("method") for j in found] == ["pbe"] * 7
    assert found[3].structure.content_hash == SILICON.content_hash


# The analysis ---------------------------------------------------------------------------------

def energy(volume: float, v0: float = 40.0) -> float:
    """A Birch-Murnaghan curve with E0 = -7.8 hartree, B0 = 90 GPa and B0' = 4.2."""
    b0 = 90 / 160.2176634 / 27.211386245988
    r = (v0 / volume) ** (2 / 3)
    return -7.8 + 9 * v0 * b0 / 16 * ((r - 1) ** 3 * 4.2 + (r - 1) ** 2 * (6 - 4 * r))


def scaled(structure, fraction):
    s = fraction ** (1 / 3)
    return structure.moved([[x * s for x in row] for row in structure.coordinates_angstrom],
                           [[x * s for x in row] for row in structure.lattice_vectors_angstrom])


def volumes(structure=SILICON, v0=40.0, request=None, fractions=FRACTIONS, **fields):
    """One finished job for each volume, with its energy from the curve above."""
    out = []
    for f in fractions:
        cell = scaled(structure, f)
        out.append((f"{f:g}", f, periodic_result(
            cell, {"kmesh": (7, 7, 7), **(request or {})},
            energy_hartree=energy(cell.volume_angstrom3, v0), **fields)))
    return out


def test_the_fit_gives_the_volume_the_lattice_and_the_bulk_modulus_of_a_known_curve():
    found = compare_equation_of_state(volumes())
    fit = found.equation_of_state.fit
    assert found.reason is None and found.equation_of_state.warnings == ()
    assert fit.v0_angstrom3 == pytest.approx(40.0, abs=1e-5)
    assert fit.v0_per_atom_angstrom3 == pytest.approx(20.0, abs=1e-5)
    assert fit.b0_gpa == pytest.approx(90.0, abs=1e-2)
    assert fit.b0_pressure_derivative == pytest.approx(4.2, abs=1e-2)
    assert fit.rms_residual_mev_per_atom == pytest.approx(0.0, abs=1e-4)
    # The primitive cell holds a quarter of the cubic cell: a = (4 × 40)^(1/3).
    assert fit.lattice.a_angstrom == pytest.approx(3.838766, abs=1e-5)
    assert fit.cubic_lattice_constant_angstrom == pytest.approx(5.428835, abs=1e-5)


def test_a_residual_is_the_distance_between_a_computed_energy_and_the_curve():
    jobs = volumes()
    name, f, r = jobs[3]
    jobs[3] = (name, f, r.model_copy(update={"energy_hartree": r.energy_hartree + 1e-4}))
    eos = compare_equation_of_state(jobs).equation_of_state
    for p in eos.points:
        above = p.energy_hartree - eos.fit.e0_hartree
        assert p.relative_mev_per_atom == pytest.approx(above * 27211.386246 / 2, abs=1e-6)
    squares = [p.residual_mev_per_atom**2 for p in eos.points]
    assert eos.fit.rms_residual_mev_per_atom == pytest.approx((sum(squares) / 7) ** 0.5)
    assert eos.points[3].residual_mev_per_atom > 0.5
    assert any("does not follow the points closely" in w for w in eos.warnings)


def test_four_finished_volumes_give_no_fit_and_the_reason():
    jobs = [(n, f, r if i < 4 else None) for i, (n, f, r) in enumerate(volumes())]
    found = compare_equation_of_state(jobs)
    assert found.equation_of_state.fit is None and len(found.equation_of_state.points) == 4
    assert "at least 5 finished volumes, and 4 of 7" in found.reason
    assert found.left_out == ("1.02", "1.04", "1.06")


@pytest.mark.parametrize(("v0", "words"), [(30.0, "still falling at the smallest volume"),
                                           (55.0, "still falling at the largest volume")])
def test_a_minimum_outside_the_volumes_gives_no_fit_and_names_the_side(v0, words):
    found = compare_equation_of_state(volumes(v0=v0))
    assert found.equation_of_state.fit is None and words in found.reason


def test_a_minimum_near_the_edge_of_the_volumes_is_fitted_with_a_warning():
    eos = compare_equation_of_state(volumes(v0=42.2)).equation_of_state
    assert eos.fit.v0_angstrom3 == pytest.approx(42.2, abs=1e-3)
    assert any("close to the edge" in w for w in eos.warnings)


@pytest.mark.parametrize(("request_b", "label"), [
    ({"method": "pbe"}, "method"), ({"basis": "gth-szv-molopt-sr"}, "basis set"),
    ({"smearing": True}, "smearing"), ({"kmesh": (6, 6, 6)}, "k-mesh")])
def test_volumes_computed_with_different_settings_are_not_fitted(request_b, label):
    jobs = volumes()
    jobs[2] = volumes(request=request_b)[2]
    found = compare_equation_of_state(jobs)
    assert found.equation_of_state is None and f"differ in their {label}" in found.reason


def test_volumes_from_different_devices_are_not_fitted():
    jobs = volumes()
    name, f, r = jobs[0]
    jobs[0] = (name, f, r.model_copy(update={"provenance": r.provenance.model_copy(
        update={"device": "gpu"})}))
    assert "differ in their device" in compare_equation_of_state(jobs).reason


def test_a_result_that_is_not_periodic_is_never_fitted():
    class GasPhase:
        status = "completed"

    found = compare_equation_of_state([*volumes()[:6], ("x", 1.06, GasPhase())])
    assert found.reason == NOT_PERIODIC and found.equation_of_state is None


def test_a_crystal_that_is_not_cubic_has_no_cubic_constant_and_says_its_shape_was_held():
    found = compare_equation_of_state(volumes(
        HBN, v0=HBN.volume_angstrom3, space_group_final=SpaceGroup(
            symbol="P6_3/mmc", number=194))).equation_of_state
    assert found.fit.cubic_lattice_constant_angstrom is None
    assert "shape" in found.shape_note
    assert compare_equation_of_state(volumes()).equation_of_state.shape_note is None


def test_a_space_group_that_changes_between_volumes_gives_a_warning():
    jobs = volumes(MGO, v0=MGO.volume_angstrom3)
    name, f, r = jobs[6]
    jobs[6] = (name, f, r.model_copy(update={"space_group_final": SpaceGroup(
        symbol="R-3m", number=166)}))
    eos = compare_equation_of_state(jobs).equation_of_state
    assert any("Fd-3m and R-3m" in w for w in eos.warnings)


def test_the_csv_file_holds_the_fit_and_one_row_for_each_volume():
    eos = compare_equation_of_state(volumes()).equation_of_state
    text = eos_csv("silicon", eos, ["Periodic DFT is unvalidated. Please check your work."])
    lines = text.splitlines()
    assert "# Periodic DFT is unvalidated. Please check your work." in lines
    assert "# B0 = 90.00 GPa" in lines
    assert lines[-8] == ("job,volume_percent,volume_angstrom3,energy_hartree,"
                         "energy_mev_per_atom,residual_mev_per_atom")
    assert lines[-4].startswith("1,100,40.047869")
