from datetime import UTC, datetime

from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.result import is_stub
from qchem_workbench.executors.stub import stub_progress, stub_result

IMAGE = EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64)


def bundle(molecule, **request):
    return JobBundle(job_id="j1", created_at=datetime.now(UTC), molecule=molecule,
                     calculation=resolve(CalculationRequest(**request)), image=IMAGE)


def test_a_stand_in_ts_job_is_a_first_order_saddle_with_a_search_and_both_irc_ends(water):
    r = stub_result(bundle(water, task=Task.TS), datetime.now(UTC))
    assert is_stub(r) and r.vibrations.stationary_point == "first-order saddle"
    assert r.ts_search.converged and [e.direction for e in r.irc.ends] == ["forward", "backward"]
    assert r.thermochemistry.excluded_imaginary_cm1 == r.vibrations.frequencies_cm1[0] < 0


def test_the_last_step_of_a_stand_in_search_is_below_the_default_convergence_limits(water):
    last = stub_result(bundle(water, task=Task.TS), datetime.now(UTC)).ts_search.trajectory[-1]
    assert last.max_gradient_hartree_per_bohr < 4.5e-4
    assert last.rms_gradient_hartree_per_bohr < 3e-4


def test_a_stand_in_one_coordinate_scan_has_its_guess_at_the_highest_point(water):
    scan = {"coordinates": [{"kind": "distance", "atoms": [1, 2], "start": 0.9, "stop": 1.1,
                             "points": 5}]}
    r = stub_result(bundle(water, task=Task.SCAN, scan=scan), datetime.now(UTC))
    assert len(r.scan.points) == 5 and r.scan.guess_point == 2 and r.scan.guess_warning is None


def test_a_stand_in_two_coordinate_scan_has_a_saddle_point_at_its_centre(water):
    scan = {"coordinates": [
        {"kind": "distance", "atoms": [1, 2], "start": 0.9, "stop": 1.1, "points": 3},
        {"kind": "angle", "atoms": [2, 1, 3], "start": 95, "stop": 115, "points": 3}]}
    r = stub_result(bundle(water, task=Task.SCAN, scan=scan), datetime.now(UTC))
    assert r.scan.points[r.scan.guess_point].grid_index == (1, 1)


def test_the_stand_in_stages_of_a_ts_job_follow_the_runner(water):
    stages = [p.stage for p in stub_progress(bundle(water, task=Task.TS, ts={"irc": False}))]
    assert stages == ["ts_hessian", "ts_search", "final_scf", "hessian", "ir_intensities"]
