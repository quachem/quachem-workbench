"""The size of a periodic job before it runs (core/periodic_cost.py), against the meshes that PySCF
2.15.1 printed in engine runs."""

import json
from itertools import takewhile
from pathlib import Path

import numpy as np
import pytest
from periodic_cases import CASE_SETTINGS, HBN, MGO, SEMILOCAL_CASES, SILICON, UREA

import qchem_workbench.core.periodic_cost as periodic_cost_module
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.core.periodic_cost import (
    FORCE_SHARES,
    TESTED_SHARES,
    PeriodicSize,
    cpu_integrator,
    default_cutoff,
    default_force_cutoff,
    element_cutoff,
    memory_gb,
    periodic_cost,
    periodic_size,
    scf_seconds,
    single_point_seconds,
)
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig
from qchem_workbench.runner.errors import CalculationFailed
from qchem_workbench.runner.periodic.run import mesh_warning, refuse_without_memory

DZVP = "gth-dzvp-molopt-sr"
FIXTURES = Path(__file__).parents[1] / "fixtures" / "periodic"


def test_silicon_gets_the_cutoff_and_the_mesh_of_the_engine_run():
    assert element_cutoff(DZVP, "Si") == pytest.approx(145.26285, abs=1e-4)
    size = periodic_size(SILICON, DZVP, 145.26285)
    assert (size.pw_mesh, size.basis_functions) == ((41, 41, 41), 26)


def test_boron_nitride_gets_the_mesh_of_the_engine_run():
    recorded = json.loads((FIXTURES / "hbn.json").read_text(encoding="utf-8"))["pw_mesh"]
    size = periodic_size(HBN, DZVP)
    assert (size.hardest_element, list(size.pw_mesh)) == ("B", recorded)
    assert recorded == [41, 41, 103]


def test_magnesium_sets_the_mesh_of_magnesium_oxide():
    size = periodic_size(MGO, DZVP, element_cutoff(DZVP, "Mg"))
    assert (size.hardest_element, size.pw_mesh) == ("Mg", (139, 139, 139))
    assert size.cutoff_hartree == pytest.approx(2911.9, abs=0.1)


def test_oxygen_needs_seven_times_the_cutoff_of_silicon():
    assert element_cutoff(DZVP, "O") / element_cutoff(DZVP, "Si") == pytest.approx(7.3, abs=0.1)


def test_a_small_crystal_gets_no_warning():
    assert periodic_cost(SILICON, DZVP, (7, 7, 7)).warning() is None


def test_a_job_that_needs_more_memory_than_its_target_gives_says_so_and_names_the_element():
    cost = periodic_cost(MGO, DZVP, (9, 9, 9), element_cutoff(DZVP, "Mg"))
    text = cost.warning(target_memory_gb=6)
    assert text.startswith("Mg needs a dense plane-wave mesh, ")
    assert "The target gives a job 6 GB, so the job would probably run out of memory." in text
    assert "run out of memory" not in cost.warning(target_memory_gb=64)


def test_a_crystal_too_large_for_the_jobs_memory_is_refused_before_its_first_scf():
    resolved = resolve_periodic(PeriodicRequest(), UREA)
    with pytest.raises(CalculationFailed) as failed:
        refuse_without_memory(UREA, resolved, available_gb=4.0)
    assert failed.value.reason == "not_enough_memory"
    assert "This job can use 4.0 GB." in failed.value.message
    refuse_without_memory(UREA, resolved, available_gb=200.0)
    refuse_without_memory(UREA, resolved, available_gb=None)


@pytest.mark.parametrize(("setting", "gigabytes"), [
    ("16G", 16), ("8000M", 7.8125), ("2048", 2), ("1T", 1024), (None, None)])
def test_a_slurm_targets_memory_per_job_is_read_in_gigabytes(setting, gigabytes):
    target = TargetConfig(name="hpc", kind="slurm", cpus_per_job=8,
                          remote=RemoteConfig(host="login.example.org", username="alex",
                                              remote_root="/scratch/alex/qcw", runtime="cluster",
                                              slurm=SlurmConfig(mem_per_job=setting)))
    assert target.job_memory_gb() == gigabytes


def test_a_local_targets_memory_is_not_known():
    assert TargetConfig(name="local").job_memory_gb() is None


def test_an_element_nobody_has_tested_keeps_pyscfs_cutoff_and_the_setting_says_so(monkeypatch):
    monkeypatch.setattr(periodic_cost_module, "TESTED_SHARES", {(DZVP, "O"): 0.4})
    setting = resolve_periodic(PeriodicRequest(), MGO).settings["pw_cutoff_hartree"]
    assert setting.value == pytest.approx(2911.9, abs=0.1) and setting.provisional
    assert "nobody has tested a lower cutoff for it" in setting.source


def test_a_tested_element_gets_its_share_and_stops_setting_the_mesh_for_a_softer_one(monkeypatch):
    monkeypatch.setattr(periodic_cost_module, "TESTED_SHARES", {
        (DZVP, "Mg"): 0.3, (DZVP, "O"): 0.4})
    setting = resolve_periodic(PeriodicRequest(), MGO).settings["pw_cutoff_hartree"]
    assert setting.value == pytest.approx(0.3 * 2911.9, abs=0.1)
    assert setting.source.startswith("30% of PySCF's estimate for Mg")


def test_a_cutoff_in_the_job_input_sets_the_mesh():
    resolved = resolve_periodic(PeriodicRequest(pw_cutoff_hartree=58.1), SILICON)
    assert resolved.settings["pw_cutoff_hartree"].origin == "user"
    assert periodic_size(SILICON, DZVP, 58.1).pw_mesh == (27, 27, 27)


def test_forces_that_do_not_add_up_to_zero_give_a_warning():
    assert mesh_warning(0.002) is None
    assert "The forces add up to 0.0100 eV/Å" in mesh_warning(0.01)


# What a lower cutoff may change: the energy per atom, the gap, and a tenth of a relaxation's
# default force and stress thresholds.
LIMITS = {"energy_per_atom_change": 1e-6, "gap_change_ev": 1e-3, "forces_change": 4.5e-5,
          "net_force": 4.5e-5, "stress_change": 3.4e-7}


# The crystals that test each element. In rock salt only the atom off its site has a force error.
CRYSTALS_OF = {"H": ["lih"], "Li": ["lih"], "C": ["diamond"], "N": ["aln"], "Si": ["silicon"],
               "O": ["sio2", "li2o", "cao"], "F": ["lif", "lif-f"], "Mg": ["mgo"], "Ca": ["cao"],
               "Zn": ["zno", "zns"]}


def probe_rows(part: str, crystal: str) -> list[dict]:
    path = (Path(__file__).parents[2] / "docs" / "evidence" / "2026-12-23-periodic-meshes"
            / "probe.jsonl")
    rows = (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines())
    return [r for r in rows if r["part"] == part and r["crystal"] == crystal]


def one_step_above_the_lowest_pass(rows: list[tuple[float, bool]]) -> float:
    """The cutoff above the lowest one from which every tested cutoff passes. rows: each cutoff
    and whether it passed."""
    passing = list(takewhile(lambda row: row[1], sorted(rows, reverse=True)))
    return passing[-2][0]


def test_a_pass_below_a_failure_does_not_lower_a_share():
    assert one_step_above_the_lowest_pass(
        [(100, True), (80, True), (60, True), (50, False), (40, True)]) == 80


def test_every_default_share_is_one_step_above_the_lowest_that_passed_in_every_crystal():
    assert {e for _, e in TESTED_SHARES} == set(CRYSTALS_OF)
    for (basis, element), share in TESTED_SHARES.items():
        keys = [k for k in LIMITS if (basis, element) not in FORCE_SHARES or "force" not in k]
        needed = max(one_step_above_the_lowest_pass(
            [(r["cutoff_hartree"], all(abs(r[k]) <= LIMITS[k] for k in keys))
             for r in probe_rows("cutoff", crystal)]) for crystal in CRYSTALS_OF[element])
        assert share >= 0.4 and share * element_cutoff(basis, element) >= needed - 1, element


def test_fluorines_forces_get_the_mesh_one_step_above_the_lowest_that_passed():
    rows = [(r["fraction"], max(abs(r["forces_change"]), r["net_force"]) <= 4.5e-5)
            for r in probe_rows("cutoff", "lif-f")]
    assert FORCE_SHARES[(DZVP, "F")] == one_step_above_the_lowest_pass(rows) == 1.0


def test_magnesiums_forces_get_the_mesh_one_step_above_the_lowest_that_passed():
    rows = [r for r in probe_rows("forces", "mgo") if r.get("position") == [0.0, 0.0, 0.0]]
    finest = np.array(max(rows, key=lambda r: r["fraction"])["forces"])
    passed = [(r["fraction"], max(np.abs(np.array(r["forces"]) - finest).max(),
                                  r["net_force"]) <= 4.5e-5) for r in rows]
    assert FORCE_SHARES[(DZVP, "Mg")] == one_step_above_the_lowest_pass(passed) == 1.5


@pytest.mark.parametrize(("crystal", "points", "functions", "volume", "measured"), [
    ("silicon", 41**3, 26, 40.05, 29.9), ("AlN", 75**3, 26, 21.0, 463.8),
    ("LiF", 91**3, 19, 16.24, 1805.4), ("MgO", 139**3, 22, 18.65, 3468.3)])
def test_the_estimated_scf_time_is_within_a_factor_of_three_of_the_probes(
        crystal, points, functions, volume, measured):
    size = PeriodicSize(functions, "", 0.0, (points, 1, 1))
    assert measured / 3 < scf_seconds(size, volume, (2, 2, 1), "FFTDF") < measured * 3


QUARTZ = (99 * 99 * 109, 117, 113.0, (6, 6, 5), None)
MAGNESIA = (99**3, 22, 18.67, (9, 9, 9), 169**3)


@pytest.mark.parametrize(("crystal", "integrator", "measured"), [
    pytest.param((27**3, 26, 40.05, (7, 7, 7), None), "FFTDF", 348.0, id="silicon"),
    pytest.param(MAGNESIA, "FFTDF", 36665.2, id="MgO-FFTDF"),
    pytest.param(MAGNESIA, "multigrid", 29670.5, id="MgO"),
    pytest.param((89 * 89 * 97, *QUARTZ[1:]), "FFTDF", 25945.7, id="quartz-lower-cutoff"),
    pytest.param(QUARTZ, "FFTDF", 36943.8, id="quartz-FFTDF"),
    pytest.param(QUARTZ, "FFTDF", 40497.0, id="quartz-FFTDF-12-GB"),
    pytest.param(QUARTZ, "multigrid", 36547.8, id="quartz")])
def test_the_estimate_of_a_whole_default_job_is_between_0_9_and_1_2_of_its_time(
        crystal, integrator, measured):
    # docs/evidence/2026-12-30-periodic-time
    points, functions, volume, kmesh, force_points = crystal
    size = PeriodicSize(functions, "", 0.0, (points, 1, 1))
    estimate = single_point_seconds(size, volume, kmesh, force_points, integrator)
    assert 0.9 < estimate / measured < 1.2


@pytest.mark.parametrize(("name", "measured"), [
    ("silicon", 48), ("silicon-pbesol", 46), ("aluminium", 346), ("aln", 359), ("hbn", 480),
    ("lif", 1553), ("bn-layer", 346), ("zns", 2053), ("mgo", 2472), ("urea", 4084)])
def test_the_estimate_of_an_engine_test_case_is_as_near_as_the_warning_says(name, measured):
    # The time of each case with the integrator that a job of its size uses. The warning says that
    # jobs took from half to 1.6 times their estimates; bn-layer took 0.45 of its estimate.
    structure, settings = SEMILOCAL_CASES[name]
    r = resolve_periodic(PeriodicRequest(**{**CASE_SETTINGS, **settings}), structure)
    cost = periodic_cost(structure, r.value("basis"), r.value("kmesh"),
                         r.value("pw_cutoff_hartree"), r.value("force_cutoff_hartree"))
    assert 0.45 <= measured / (cost.single_point_hours * 3600) < 1.65


@pytest.mark.parametrize(("points", "functions", "kmesh", "measured"), [
    pytest.param(99**3, 22, (2, 2, 1), 468.7, id="MgO"),
    pytest.param(99**3, 22, (9, 9, 9), 1431.0, id="MgO-default"),
    pytest.param(99 * 99 * 109, 117, (6, 6, 5), 2728.5, id="quartz")])
def test_the_estimated_multigrid_scf_time_is_within_a_factor_of_two_of_the_probes(
        points, functions, kmesh, measured):
    # The runs of docs/evidence/2026-12-24-cpu-multigrid on meshes that a job gives to multigrid.
    # The volume does not count.
    size = PeriodicSize(functions, "", 0.0, (points, 1, 1))
    assert measured / 2 < scf_seconds(size, 1.0, kmesh, "multigrid") < measured * 2


def test_the_memory_estimate_of_quartz_covers_its_peak_and_fits_the_job_it_ran_in():
    # It peaked at 10205 MB in a job with 12 GB.
    size = PeriodicSize(117, "O", 533.1, (99, 99, 109))
    assert 10.2 < memory_gb(size, 9, (6, 6, 5)) < 12


def test_a_small_mesh_with_many_k_points_still_needs_the_stresss_block_of_basis_functions():
    # The probe's silicon peaked at 5865 MB, on 41³ points with four k-points.
    assert memory_gb(PeriodicSize(26, "Si", 145.3, (41, 41, 41)), 2, (2, 2, 1)) == (
        pytest.approx(5.9, abs=0.1))


def test_the_mesh_decides_the_integrator_as_the_timed_crystals_did():
    # FFTDF was faster in diamond and silicon, and multigrid in magnesium oxide.
    assert [cpu_integrator(n**3) for n in (35, 41, 99)] == ["FFTDF", "FFTDF", "multigrid"]
    assert [cpu_integrator(n) for n in (249_999, 250_000)] == ["FFTDF", "multigrid"]


def test_a_multigrid_scf_shortens_the_estimate_of_a_whole_job_only_a_little():
    # Measured: 19% of magnesium oxide's time and 1% of quartz's. The stress takes most of both.
    for (points, functions, volume, kmesh, force_points), least, most in (
            (MAGNESIA, 0.15, 0.35), (QUARTZ, 0.0, 0.05)):
        size = PeriodicSize(functions, "", 0.0, (points, 1, 1))
        usual, fast = (single_point_seconds(size, volume, kmesh, force_points, i)
                       for i in ("FFTDF", None))
        assert least < 1 - fast / usual < most


def test_a_denser_mesh_for_the_forces_makes_the_estimate_longer():
    size = PeriodicSize(22, "Mg", 1456.0, (99, 99, 99))
    same, denser = (single_point_seconds(size, 18.65, (2, 2, 1), points)
                    for points in (None, 169**3))
    assert denser > same


def test_zinc_raises_the_cutoff_of_its_oxide_above_the_shares_that_failed():
    # At 0.5 of oxygen's cutoff (533.1 hartree) the forces of ZnO change by 7.9e-5 hartree/bohr.
    assert default_cutoff(DZVP, ["Zn", "O"]) == pytest.approx(853.0, abs=0.5)
    assert default_cutoff(DZVP, ["Si", "O"]) == pytest.approx(533.1, abs=0.1)


def test_only_the_forces_of_magnesium_and_fluorine_get_a_denser_mesh():
    mgo, silicon = (resolve_periodic(PeriodicRequest(), s) for s in (MGO, SILICON))
    assert mgo.value("force_cutoff_hartree") == pytest.approx(1.5 * 2911.9, abs=0.1)
    assert mgo.value("pw_cutoff_hartree") == pytest.approx(0.5 * 2911.9, abs=0.1)
    assert silicon.value("force_cutoff_hartree") == silicon.value("pw_cutoff_hartree") == 58.1
    assert default_cutoff(DZVP, ["Li", "F"]) == pytest.approx(676.6, abs=0.1)
    assert default_force_cutoff(DZVP, ["Li", "F"]) == pytest.approx(1353.2, abs=0.1)
