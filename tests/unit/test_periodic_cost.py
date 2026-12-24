"""The size of a periodic job before it runs (core/periodic_cost.py), against the meshes that PySCF
2.15.1 printed in engine runs."""

import json
from pathlib import Path

import pytest
from periodic_cases import HBN, MGO, SILICON, UREA

import qchem_workbench.core.periodic_cost as periodic_cost_module
from qchem_workbench.core.periodic import PeriodicRequest, resolve_periodic
from qchem_workbench.core.periodic_cost import (
    FORCE_SHARES,
    TESTED_SHARES,
    PeriodicSize,
    default_cutoff,
    element_cutoff,
    periodic_cost,
    periodic_size,
    scf_seconds,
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


def test_every_default_share_passed_the_probe_and_so_did_the_share_below_it():
    probe = (Path(__file__).parents[2] / "docs" / "evidence" / "2026-12-23-periodic-meshes"
             / "probe.jsonl")
    rows = [json.loads(line) for line in probe.read_text(encoding="utf-8").splitlines()]
    crystal_of = {"H": "lih", "Li": "lih", "N": "aln", "F": "lif", "Si": "silicon",
                  "O": "sio2", "Mg": "mgo", "Zn": "zno",
                  "C": "diamond", "Ca": "cao"}
    assert {e for _, e in TESTED_SHARES} == set(crystal_of)
    for (basis, element), share in TESTED_SHARES.items():
        hartree = share * element_cutoff(basis, element)
        measured = sorted((r for r in rows if r["part"] == "cutoff"
                           and r["crystal"] == crystal_of[element]),
                          key=lambda r: r["cutoff_hartree"])
        at_or_below = [r for r in measured if r["cutoff_hartree"] <= hartree + 1][-2:]
        assert at_or_below[1]["cutoff_hartree"] == pytest.approx(hartree, rel=0.01), element
        for row in at_or_below:
            for key, limit in LIMITS.items():
                if (basis, element) in FORCE_SHARES and "force" in key:
                    continue  # its forces have a mesh of their own
                assert abs(row[key]) <= limit, (element, row["fraction"], key)


@pytest.mark.parametrize(("crystal", "points", "functions", "volume", "measured"), [
    ("silicon", 41**3, 26, 40.05, 29.9), ("AlN", 75**3, 26, 21.0, 463.8),
    ("LiF", 91**3, 19, 16.24, 1805.4), ("MgO", 139**3, 22, 18.65, 3468.3)])
def test_the_estimated_scf_time_is_within_a_factor_of_three_of_the_probes(
        crystal, points, functions, volume, measured):
    size = PeriodicSize(functions, "", 0.0, (points, 1, 1))
    # The probe used all four k-points, so the estimate gets the mesh whose half has four.
    assert measured / 3 < scf_seconds(size, volume, 7) < measured * 3


def test_zinc_raises_the_cutoff_of_its_oxide_above_the_shares_that_failed():
    # At 0.5 of oxygen's cutoff (533.1 hartree) the forces of ZnO change by 7.9e-5 hartree/bohr.
    assert default_cutoff(DZVP, ["Zn", "O"]) == pytest.approx(853.0, abs=0.5)
    assert default_cutoff(DZVP, ["Si", "O"]) == pytest.approx(426.5, abs=0.1)


def test_only_the_forces_of_magnesium_get_a_denser_mesh():
    mgo, silicon = (resolve_periodic(PeriodicRequest(), s) for s in (MGO, SILICON))
    assert mgo.value("force_cutoff_hartree") == pytest.approx(2911.9, abs=0.1)
    assert mgo.value("pw_cutoff_hartree") == pytest.approx(0.5 * 2911.9, abs=0.1)
    assert silicon.value("force_cutoff_hartree") == silicon.value("pw_cutoff_hartree") == 58.1
