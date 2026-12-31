"""One test per guarantee in spec section 7, named in plain English."""

import re
import subprocess
from datetime import timedelta
from itertools import pairwise

import pytest
from conftest import MST
from helpers import excited_block, excited_state, nmr_block, nmr_result_for, uv_result_for
from pydantic import ValidationError

from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.citations import CITATIONS
from qchem_workbench.core.defaults import DEFAULTS
from qchem_workbench.core.methods import METHODS, NMR_METHODS, UV_VIS_METHODS
from qchem_workbench.core.methods_text import methods_paragraph
from qchem_workbench.core.result import Result, Vibrations, write_result
from qchem_workbench.core.spectrum import UvVisDisplay
from qchem_workbench.executors.local import LocalDockerExecutor


def test_every_chemistry_default_records_its_source():
    for key, default in DEFAULTS.items():
        assert default.source.strip(), f"default {key!r} has no source"


def test_every_offered_method_records_its_source_and_known_citations():
    for name, spec in METHODS.items():
        assert spec.source.strip(), f"method {name!r} has no source"
        assert spec.gpu_source.strip(), f"method {name!r} has no GPU-enablement source"
        assert spec.citations, f"method {name!r} has no citations"
        for key in spec.citations:
            assert key in CITATIONS, f"method {name!r} cites unknown key {key!r}"


def test_every_offered_method_states_its_caveats_for_the_researcher():
    for name, spec in METHODS.items():
        assert spec.notes.strip(), f"method {name!r} has no caveat notes"
        if not spec.cpu_gradients:
            assert spec.cpu_gradients_source.strip(), (
                f"method {name!r} has no source for its CPU-gradient limit"
            )


def test_every_method_grid_level_for_hessians_records_its_source_and_is_provisional():
    for name, spec in METHODS.items():
        if spec.hessian_grid_level is None:
            continue
        assert spec.hessian_grid_level_source.strip(), f"method {name!r} has no grid source"
        for task in (Task.FREQ, Task.OPT_FREQ):
            grid = resolve(CalculationRequest(task=task, method=name)).settings["grid_level"]
            assert grid.value == spec.hessian_grid_level and grid.origin == "method"
            assert grid.provisional is True, f"method {name!r} grid level is not provisional"


def test_a_grid_level_set_in_the_job_input_is_never_replaced_by_a_method_default():
    scan = {"coordinates": [{"kind": "distance", "atoms": [1, 2], "start": 1.0, "stop": 1.2,
                             "points": 3}]}
    for name in METHODS:
        for task in Task:
            extra = {"scan": scan} if task is Task.SCAN else {}
            grid = resolve(CalculationRequest(task=task, method=name, grid_level=2,
                                              **extra)).settings["grid_level"]
            assert grid.value == 2 and grid.origin == "user", (name, task)


def test_every_citation_in_a_methods_template_is_listed_in_the_method_citations():
    for name, spec in METHODS.items():
        for key in re.findall(r"\{cite:([a-z0-9-]+)\}", spec.methods_template):
            assert key in spec.citations, f"method {name!r} template cites unlisted {key!r}"
            assert key in CITATIONS, f"method {name!r} template cites unknown {key!r}"


def test_a_result_is_never_modified_after_it_is_written(tmp_path, completed_result):
    path = tmp_path / "result.json"
    write_result(path, completed_result)
    with pytest.raises(FileExistsError):
        write_result(path, completed_result)
    assert path.read_text(encoding="utf-8") == completed_result.model_dump_json(indent=2)


@pytest.mark.parametrize("digest", [None, "unknown", "sha256:", "sha256:abc", "sha256:" + "A" * 64,
                                    "sha256:" + "a" * 64 + "0"])
def test_a_result_cannot_be_created_without_an_image_digest(completed_result, digest):
    data = completed_result.model_dump()
    data["provenance"]["image"]["digest"] = digest
    with pytest.raises(ValidationError):
        Result.model_validate(data)


def test_a_result_names_exactly_one_of_the_image_and_the_environment_record(completed_result):
    data = completed_result.model_dump()
    data["provenance"]["image"] = None
    with pytest.raises(ValidationError, match="either the engine image or the host's"):
        Result.model_validate(data)
    data["provenance"]["environment"] = {"modules": ["python/3.12.4"],
                                         "path": "/home/u/quachem/env",
                                         "python": "/home/u/quachem/env/bin/python",
                                         "python_version": "3.12.4",
                                         "packages": {"pyscf": "2.14.0"}}
    assert Result.model_validate(data).provenance.environment.packages == {"pyscf": "2.14.0"}


def test_every_ground_state_result_is_labelled_as_a_gas_phase_value(completed_result):
    assert completed_result.phase == "gas"
    assert '"phase": "gas"' in completed_result.model_dump_json(indent=2)


def test_every_result_records_the_image_or_environment_engine_versions_and_every_setting(
    completed_result,
):
    prov = completed_result.provenance
    assert prov.image.reference and prov.image.digest
    assert prov.engine_versions["pyscf"] == "2.15.1"
    assert set(prov.settings) == {
        "method", "basis", "density_fitting", "device", "scf_conv_tol", "scf_max_cycle",
        "grid_level", "optimizer", "opt_max_steps", "opt_convergence", "temperature_k",
        "pressure_pa", "symmetry_tolerance_bohr", "ecp",
    }


def test_an_optimisation_ending_with_imaginary_frequencies_is_never_presented_as_a_minimum(
    completed_result,
):
    data = completed_result.model_dump()
    data["vibrations"] = Vibrations(
        frequencies_cm1=[-120.0, 1600.0, 3800.0], ir_intensities_km_mol=[1.0, 2.0, 3.0],
        residual_gradient=completed_result.vibrations.residual_gradient,
    ).model_dump()
    with pytest.raises(ValidationError, match="only for a structure that is a minimum"):
        Result.model_validate(data)  # thermochemistry present with an imaginary mode
    data["thermochemistry"] = None
    result = Result.model_validate(data)
    assert result.vibrations.is_minimum is False


def test_a_frequency_result_always_records_the_residual_gradient_at_its_geometry(
    completed_result, make_gradient, stationary_rows,
):
    data = completed_result.model_dump()
    del data["vibrations"]["residual_gradient"]
    with pytest.raises(ValidationError, match="residual_gradient"):
        Result.model_validate(data)
    # Two rows for three atoms.
    data["vibrations"]["residual_gradient"] = make_gradient(stationary_rows[:2]).model_dump()
    with pytest.raises(ValidationError, match="one row per atom"):
        Result.model_validate(data)


def test_a_structure_that_is_not_at_a_stationary_point_is_never_presented_as_a_minimum(
    completed_result, make_gradient, non_stationary_rows,
):
    data = completed_result.model_dump()
    data["vibrations"]["residual_gradient"] = make_gradient(non_stationary_rows).model_dump()
    data["thermochemistry"] = None
    vib = Result.model_validate(data).vibrations
    assert vib.imaginary_count == 0
    assert vib.is_minimum is False
    assert vib.residual_gradient.warning is not None


def test_thermochemistry_is_reported_only_for_a_result_that_is_a_minimum(
    completed_result, make_gradient, non_stationary_rows,
):
    assert completed_result.vibrations.is_minimum and completed_result.thermochemistry
    not_stationary = completed_result.model_dump()
    not_stationary["vibrations"]["residual_gradient"] = make_gradient(
        non_stationary_rows).model_dump()
    imaginary = completed_result.model_dump()
    imaginary["vibrations"]["frequencies_cm1"] = [-120.0, 1600.0, 3800.0]
    no_frequencies = completed_result.model_dump()
    no_frequencies["vibrations"] = None
    for data in (not_stationary, imaginary, no_frequencies):
        with pytest.raises(ValidationError, match="only for a structure that is a minimum"):
            Result.model_validate(data)


def _isomer(job_id, energy, gibbs=None, minimum=True, imaginary=()):
    from qchem_workbench.core.isomers import IsomerInput

    return IsomerInput(job_id=job_id, name=job_id, method="m", basis="b", elements=["H", "H"],
                       energy_hartree=energy, gibbs_hartree=gibbs, zpe_hartree=0.01,
                       enthalpy_hartree=None if gibbs is None else gibbs + 0.01,
                       conditions=None if gibbs is None else {"temperature_k": 298.15,
                                                              "pressure_pa": 101325.0},
                       is_minimum=minimum, imaginary_frequencies_cm1=list(imaginary))


def test_a_set_comparison_never_gives_a_gibbs_energy_to_a_structure_that_is_not_a_minimum():
    from qchem_workbench.core.isomers import compare

    [group] = compare([_isomer("a", -1.0, -0.99), _isomer("b", -1.01, -1.0, minimum=False,
                                                          imaginary=[-300.0])])
    saddle = next(r for r in group.rows if r.job_id == "b")
    assert (saddle.delta_g_kj, saddle.delta_h_kj, saddle.population) == (None, None, None)


def test_a_set_comparison_warns_whenever_its_lowest_structure_is_not_a_minimum():
    from qchem_workbench.core.isomers import compare

    [group] = compare([_isomer("a", -1.0), _isomer("b", -1.01, minimum=False,
                                                    imaginary=[-300.0])])
    assert any("is not a minimum, so this ranking may be wrong" in w for w in group.warnings)


def test_a_ranking_led_by_an_unchecked_structure_always_says_it_assumes_a_minimum():
    from qchem_workbench.core.isomers import UNCHECKED_CAUTION, compare

    [group] = compare([_isomer("a", -1.0, minimum=None), _isomer("b", -1.01, minimum=None)])
    assert UNCHECKED_CAUTION in group.warnings


def test_a_set_comparison_never_ranks_structures_of_different_charge_together():
    from qchem_workbench.core.isomers import compare

    [group] = compare([_isomer("a", -1.0), _isomer("b", -1.01).model_copy(update={"charge": 1})])
    assert (group.lowest, [r.delta_e_kj for r in group.rows]) == (None, [None, None])


def test_boltzmann_populations_are_given_only_when_every_structure_has_a_gibbs_energy():
    from qchem_workbench.core.isomers import compare

    [group] = compare([_isomer("a", -1.0, -0.99), _isomer("b", -1.001, -0.991),
                       _isomer("c", -1.002, minimum=None)])
    assert [r.population for r in group.rows] == [None, None, None]


def test_every_spectrum_match_says_that_a_score_does_not_prove_a_structure():
    from qchem_workbench.api.models import SpectrumMatchOut

    [note] = SpectrumMatchOut.model_fields["note"].annotation.__args__
    assert "does not prove the structure" in note


def _image_inspect(args):
    return subprocess.CompletedProcess(args, 0, stdout="sha256:" + "b" * 64, stderr="")


def test_the_runner_container_never_has_network_access(tmp_path):
    for gpus in (True, False):
        executor = LocalDockerExecutor("img", gpus=gpus, cpus=1, command_runner=_image_inspect)
        cmd = executor.build_run_command(tmp_path, "n", gpus=gpus)
        assert cmd[cmd.index("--network") + 1] == "none"


BROWSER_ONLY_ROUTES = {("post", "/api/v1/approvals/{job_id}/approve"),
                       ("post", "/api/v1/approvals/submissions/{submission_id}/approve"),
                       ("post", "/api/v1/approvals/{job_id}/reject"),
                       ("put", "/api/v1/settings/approval"),
                       ("put", "/api/v1/service/start-mode")}


def test_every_api_route_except_health_requires_the_token_or_a_browser_session():
    from qchem_workbench.api.app import create_app

    for path, item in create_app(None).openapi()["paths"].items():
        for method, op in item.items():
            security = op.get("security")
            if path == "/api/v1/health":
                assert security is None
            elif path == "/api/v1/downloads/archive":
                # Reached by following a link, so it takes a single-use token and nothing else.
                assert security == [{"downloadToken": []}]
            else:
                assert security and all(s in ({"token": []}, {"browserSession": []})
                                        for s in security), f"{method.upper()} {path}"


def test_only_a_browser_session_can_approve_or_reject_jobs_or_change_approval_limits():
    from qchem_workbench.api.app import create_app

    paths = create_app(None).openapi()["paths"]
    for method, path in BROWSER_ONLY_ROUTES:
        assert paths[path][method]["security"] == [{"browserSession": []}], path
    for path, item in paths.items():
        for method in item:
            # Any credential may turn the approval of agent scripts on; the route refuses to
            # turn it off for anything but a browser session without an actor label
            # (test_an_agent_labelled_request_can_never_switch_off_the_approval_of_scripts).
            if ("approval" in path and method != "get"
                    and path != "/api/v1/settings/agent-script-approval"):
                assert (method, path) in BROWSER_ONLY_ROUTES, path


def test_the_command_line_cannot_change_approval_limits_through_the_api_settings_patch():
    from qchem_workbench.api.models import SettingsPatch

    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        SettingsPatch.model_validate({"approval": {"max_jobs_per_submission": 1000}})


def test_the_api_refuses_a_job_input_file_path_that_leaves_the_input_folder():
    from qchem_workbench.api.models import SubmissionIn

    for name in ("../water.xyz", "geoms/../../water.xyz", "C:\\water.xyz", "C:/water.xyz",
                 "/etc/passwd", ".."):
        with pytest.raises(ValidationError, match="not a relative file path"):
            SubmissionIn.model_validate({"project": "p", "input_toml": "x",
                                         "files": {name: ""}})

def test_a_job_or_set_id_from_a_caller_never_names_a_folder(tmp_path):
    from qchem_workbench.api.models import MoveIn, SubmissionIn
    from qchem_workbench.storage.base import NotFound
    from qchem_workbench.storage.folders import FolderStorage

    bad = ("../x", "a/b", "a\b", "..", ".", "C:x", "")
    for ref in bad:
        with pytest.raises(ValidationError):
            SubmissionIn.model_validate({"project": "p", "input_toml": "x", "after": [ref]})
        with pytest.raises(ValidationError):
            MoveIn.model_validate({"before": ref})
    storage = FolderStorage(tmp_path / "index.sqlite3", tmp_path / "projects.json")
    try:
        for ref in bad:
            with pytest.raises(NotFound):
                storage.job_path(ref)
    finally:
        storage.close()


def test_job_listings_always_come_newest_first_and_keep_each_submissions_order(api_env):
    submissions = [[j["job_id"] for j in api_env.submit(n)["jobs"]] for n in (1, 3, 1, 2)]
    listed = [j["job_id"] for j in api_env.client.get(
        "/api/v1/jobs", headers=api_env.auth()).json()["items"]]
    assert listed == [job for ids in reversed(submissions) for job in ids]


def test_every_engine_container_is_labelled_with_its_job_id(tmp_path):
    from datetime import UTC, datetime

    from qchem_workbench.core.bundle import EngineImage, JobBundle
    from qchem_workbench.core.molecule import Molecule

    calls = []

    def runner(args):
        calls.append(args)
        out = "sha256:" + "b" * 64 if args[1] == "image" else "cid"
        return subprocess.CompletedProcess(args, 0, stdout=out, stderr="")

    for job_id in ("a1", "b2"):
        directory = tmp_path / job_id
        JobBundle(job_id=job_id, created_at=datetime.now(UTC),
                  molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
                  calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
                  image=EngineImage(reference="img", digest="sha256:" + "b" * 64)
                  ).write(directory)
        LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner).submit(directory)
    runs = [c for c in calls if c[1] == "run" and "--entrypoint" not in c]
    assert [c[c.index("--label") + 1] for c in runs] == ["qcw.job_id=a1", "qcw.job_id=b2"]

def test_deleting_the_search_index_loses_no_data(tmp_path, job_spec):
    from qchem_workbench.storage.folders import FolderStorage

    home = tmp_path / "home"
    store = FolderStorage(home / "index.sqlite3", home / "projects.json")
    project = store.create_project("P", tmp_path / "p", route="cli")
    pid = project.record.project_id
    store.create_jobs([job_spec(job_id="a", project_id=pid), job_spec(job_id="b", project_id=pid)])
    store.append("a", "state", route="service", data={"state": "submitted", "handle": "qcw-a"})
    store.append("b", "state", route="service", data={"state": "cancelled"})
    before = (store.projects(), store.jobs())
    store.close()
    for suffix in ("", "-wal", "-shm"):
        (home / f"index.sqlite3{suffix}").unlink(missing_ok=True)
    store = FolderStorage(home / "index.sqlite3", home / "projects.json")
    store.rebuild_index()
    assert (store.projects(), store.jobs()) == before
    store.close()


def test_a_target_never_runs_more_jobs_at_once_than_its_concurrency_limit():
    from datetime import UTC, datetime

    from qchem_workbench.jobs.scheduler import Candidate, TargetView, plan
    from qchem_workbench.jobs.targets import TargetConfig

    now = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)
    for limit in range(1, 5):
        for running in range(0, limit + 1):
            for queued in range(0, 7):
                candidates = [Candidate(job_id=f"j{i}", target="local", priority=i % 3,
                                        position=float(i), created_at=now)
                              for i in range(queued)]
                targets = {"local": TargetView(config=TargetConfig(name="local",
                                                                   max_concurrent=limit),
                                               running=running)}
                starts = plan(now, candidates, targets, {}).starts
                assert running + len(starts) <= limit, (limit, running, queued)


def test_a_scheduled_job_never_starts_early_outside_its_window_or_before_its_dependencies():
    from datetime import UTC, datetime, timedelta, timezone

    from qchem_workbench.jobs.scheduler import Candidate, TargetView, plan
    from qchem_workbench.jobs.targets import TargetConfig

    mst = timezone(timedelta(hours=-7))
    night = TargetConfig(name="local", max_concurrent=8, run_windows=("daily 20:00-07:00",))
    targets = {"local": TargetView(config=night)}
    start = datetime(2026, 11, 24, 0, 0, tzinfo=UTC)
    deadline = start + timedelta(hours=1, minutes=30)  # 2026-11-24 01:30 UTC
    first_start: dict[str, int] = {}
    for step in range(0, 48 * 4):
        now = start + timedelta(minutes=15 * step)
        local_hour = now.astimezone(mst).hour
        candidates = [
            Candidate(job_id="timed", target="local", priority=0, position=0.0,
                      created_at=start, not_before=deadline),
            Candidate(job_id="dependent", target="local", priority=0, position=1.0,
                      created_at=start, depends_on=("dep",)),
        ]
        deps = {"dep": "succeeded" if step >= 100 else "pending"}
        started = {s.job_id for s in plan(now, candidates, targets, deps, tz=mst).starts}
        in_window = local_hour >= 20 or local_hour < 7
        if "timed" in started:
            assert now >= deadline and in_window, now
        if "dependent" in started:
            assert step >= 100 and in_window, now
        for job_id in started:
            first_start.setdefault(job_id, step)
    # Step 0 is 2026-11-23 17:00 at UTC-7. The window first opens at 20:00 (step 12), after the
    # start time of 18:30; the dependency succeeds at step 100 (2026-11-24 18:00), and the
    # window opens again at 20:00 (step 108).
    assert first_start == {"timed": 12, "dependent": 108}


def test_gpu_jobs_never_share_a_gpu_and_never_exceed_the_free_gpus():
    from datetime import UTC, datetime

    from qchem_workbench.jobs.scheduler import Candidate, TargetView, plan
    from qchem_workbench.jobs.targets import TargetConfig

    now = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)
    for gpus in range(0, 4):
        devices = tuple(str(i) for i in range(gpus))
        for busy in range(0, gpus + 1):
            for queued in range(0, 6):
                for runtime in (False, True):
                    candidates = [Candidate(job_id=f"j{i}", target="local", priority=i % 2,
                                            position=float(i), created_at=now,
                                            wants_gpu=i % 3 != 2)
                                  for i in range(queued)]
                    in_use = frozenset(devices[:busy])
                    targets = {"local": TargetView(
                        config=TargetConfig(name="local", max_concurrent=8), running=busy,
                        gpus_in_use=in_use, gpu_devices=devices, gpu_runtime=runtime)}
                    starts = plan(now, candidates, targets, {}).starts
                    gpu_jobs = {f"j{i}" for i in range(queued) if i % 3 != 2}
                    taken = [s.gpu_device for s in starts if s.job_id in gpu_jobs]
                    key = (gpus, busy, queued, runtime)
                    if devices or runtime:
                        assert None not in taken, key  # a GPU job never starts on the CPU
                    else:
                        assert set(taken) <= {None}, key  # a target without GPUs
                    given = [d for d in taken if d is not None]
                    assert len(given) == len(set(given)), key
                    assert not set(given) & in_use, key
                    assert all(s.gpu_device is None for s in starts
                               if s.job_id not in gpu_jobs), key



def test_a_shared_gpu_never_runs_more_jobs_than_its_target_allows():
    from collections import Counter
    from datetime import UTC, datetime

    from qchem_workbench.jobs.scheduler import Candidate, TargetView, plan
    from qchem_workbench.jobs.targets import TargetConfig

    now = datetime(2026, 11, 24, 19, 0, tzinfo=UTC)
    devices = ("0", "1")
    for per_gpu in (1, 2, 3):
        for load0 in range(per_gpu + 1):
            for load1 in range(per_gpu + 1):
                for queued in range(0, 8):
                    loads = {"0": load0, "1": load1}
                    candidates = [Candidate(job_id=f"j{i}", target="local", priority=0,
                                            position=float(i), created_at=now, wants_gpu=True)
                                  for i in range(queued)]
                    targets = {"local": TargetView(
                        config=TargetConfig(name="local", max_concurrent=16,
                                            jobs_per_gpu=per_gpu),
                        running=load0 + load1, gpu_devices=devices, gpu_jobs=loads,
                        gpus_in_use=frozenset(d for d in devices if loads[d] >= per_gpu))}
                    starts = plan(now, candidates, targets, {}).starts
                    total = Counter(loads) + Counter(s.gpu_device for s in starts)
                    key = (per_gpu, load0, load1, queued)
                    assert all(total[d] <= per_gpu for d in devices), key
                    assert len(starts) == min(queued, 2 * per_gpu - load0 - load1), key


def _state_event(seq, state):
    from datetime import UTC, datetime

    from qchem_workbench.jobs.model import JobEvent

    data = {"state": state}
    if state == "submitted":
        data["handle"] = "qcw-x"
    if state == "finished":
        data.update(outcome="completed", result_id="r1")
    if state == "failed":
        data["failure"] = {"reason": "engine_crashed", "message": "stopped"}
    return JobEvent(seq=seq, at=datetime(2026, 11, 23, 12, seq, tzinfo=UTC), kind="state",
                    route="service", data=data)


def test_a_jobs_state_only_moves_forward(job_spec):
    from datetime import UTC, datetime

    from qchem_workbench.jobs.model import TERMINAL_STATES, JobEvent, JobState
    from qchem_workbench.jobs.statemachine import (
        RANK,
        IllegalTransition,
        apply_event,
        initial_status,
    )

    created = JobEvent(seq=0, at=datetime(2026, 11, 23, 12, tzinfo=UTC), kind="created",
                       route="cli")
    for first in JobState:
        if first == JobState.QUEUED:
            continue
        reached = apply_event(initial_status(job_spec(), created), _state_event(1, first.value))
        for second in JobState:
            forward = first not in TERMINAL_STATES and RANK[second] > RANK[first]
            try:
                apply_event(reached, _state_event(2, second.value))
            except IllegalTransition:
                assert not forward, (first, second)
            else:
                assert forward, (first, second)


def test_a_dropped_connection_never_marks_a_job_as_failed(manager_env):
    from qchem_workbench.jobs.model import JobState

    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    for _ in range(100):
        manager_env.tick(manager, seconds=60)
    assert manager.view(view.spec.job_id).status.state == JobState.RUNNING


def test_after_a_restart_every_running_job_is_reconciled_before_its_state_is_shown_as_current(
    manager_env,
):
    manager = manager_env.manager(max_concurrent=3)
    ids = [v.spec.job_id for v in manager.submit(manager_env.request(3))]
    manager_env.tick(manager)
    manager_env.tick(manager)
    restarted = manager_env.manager(max_concurrent=3)
    assert [restarted.view(j).confirmed_current for j in ids] == [False, False, False]
    restarted.reconcile_at_startup()
    assert [restarted.view(j).confirmed_current for j in ids] == [True, True, True]


def test_a_job_whose_target_has_not_been_checked_yet_is_never_reported_as_unreachable(
    manager_env,
):
    manager = manager_env.manager(max_concurrent=3)
    ids = [v.spec.job_id for v in manager.submit(manager_env.request(3))]
    manager_env.tick(manager)
    manager_env.tick(manager)
    restarted = manager_env.manager(max_concurrent=3)
    new = restarted.submit(manager_env.request(1))[0].spec.job_id
    assert [restarted.view(j).confirmation for j in [*ids, new]] == ["checking"] * 4


def test_a_jobs_displayed_state_always_shows_when_it_was_last_confirmed(manager_env,
                                                                        completed_result):
    from qchem_workbench.executors.base import ExecutionState

    manager = manager_env.manager(max_concurrent=2)
    manager.reconcile_at_startup()
    a, b, c = (v.spec.job_id for v in manager.submit(manager_env.request(3)))
    manager_env.tick(manager)
    manager_env.executor.finish(a, completed_result)
    manager_env.tick(manager)
    manager_env.executor.reachable = False
    manager_env.tick(manager)
    manager_env.executor.finish(b, None, ExecutionState.FAILED)
    for view in manager.views():
        assert view.last_confirmed_at is not None
        assert view.last_confirmed_at.utcoffset() is not None


def test_a_job_whose_dependency_failed_never_starts_and_names_that_dependency(manager_env):
    from qchem_workbench.executors.base import ExecutionState
    from qchem_workbench.jobs.model import JobState

    manager = manager_env.manager(max_concurrent=4)
    [first] = manager.submit(manager_env.request(1))
    [second] = manager.submit(manager_env.request(1, after=(first.spec.job_id,)))
    manager_env.tick(manager)
    manager_env.executor.finish(first.spec.job_id, None, ExecutionState.FAILED)
    for _ in range(5):
        manager_env.tick(manager)
    status = manager.view(second.spec.job_id).status
    assert status.state == JobState.FAILED
    assert status.failure.dependency_id == first.spec.job_id
    assert first.spec.job_id in status.failure.message
    assert [job for job, _ in manager_env.executor.submitted] == [first.spec.job_id]


def test_every_job_and_every_edit_records_the_route_that_made_it(manager_env):
    from datetime import timedelta

    from qchem_workbench.storage.eventlog import read_events

    manager = manager_env.manager()
    a, b = manager.submit(manager_env.request(2, route="cli", actor="agent"))
    manager.set_priority(a.spec.job_id, 3, route="interface", actor="Ada")
    manager.move(b.spec.job_id, to="top", route="cli", actor="agent")
    manager.reschedule(a.spec.job_id, manager_env.clock.now + timedelta(hours=2),
                       route="interface")
    manager.cancel(b.spec.job_id, route="cli", actor="agent")
    edits = {"created", "priority", "position", "rescheduled", "cancel_requested", "approved",
             "rejected"}
    for view in (a, b):
        assert view.spec.route == "cli"
        events = read_events(manager_env.storage.job_path(view.spec.job_id) / "events.jsonl")
        assert all(e.route in ("cli", "interface") for e in events if e.kind in edits)
        assert all(e.route == "service" for e in events if e.kind not in edits)


def test_a_cancelled_job_stays_cancelled_after_a_restart(manager_env):
    from qchem_workbench.jobs.model import JobState

    manager = manager_env.manager()
    [view] = manager.submit(manager_env.request(1))
    manager_env.tick(manager)
    manager.cancel(view.spec.job_id, route="cli")
    restarted = manager_env.manager()
    restarted.reconcile_at_startup()
    for _ in range(3):
        manager_env.tick(restarted)
    assert restarted.view(view.spec.job_id).status.state == JobState.CANCELLED
    assert len(manager_env.executor.submitted) == 1


def test_a_job_finishes_only_with_a_readable_result_and_takes_its_outcome_from_that_result(
    manager_env, completed_result,
):
    from qchem_workbench.core.result import Failure
    from qchem_workbench.executors.base import ExecutionState
    from qchem_workbench.jobs.model import JobState

    failed = completed_result.model_copy(update={
        "status": "failed", "vibrations": None, "thermochemistry": None,
        "failure": Failure(reason="scf_not_converged", message="no convergence")})
    manager = manager_env.manager(max_concurrent=3)
    none, bad, good = (v.spec.job_id for v in manager.submit(manager_env.request(3)))
    manager_env.tick(manager)
    manager_env.executor.finish(none, None, ExecutionState.COMPLETED)
    manager_env.executor.finish(bad, failed, ExecutionState.COMPLETED)
    manager_env.executor.finish(good, completed_result, ExecutionState.FAILED)
    manager_env.tick(manager)
    assert manager.view(none).status.state == JobState.FAILED
    assert (manager.view(bad).status.state, manager.view(bad).status.outcome) == (
        JobState.FINISHED, "failed")
    assert (manager.view(good).status.state, manager.view(good).status.outcome) == (
        JobState.FINISHED, "completed")


def test_qcw_open_never_prints_or_hands_the_browser_a_sign_in_code(cli_client, monkeypatch):
    import json as json_module
    from pathlib import Path
    from urllib.parse import urlparse
    from urllib.request import url2pathname

    from typer.testing import CliRunner

    from qchem_workbench.cli import admin_cmds
    from qchem_workbench.cli.main import app

    opened = []
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: opened.append(url) or True)
    outputs = [CliRunner().invoke(app, ["open"]), CliRunner().invoke(app, ["open", "--json"]),
               CliRunner().invoke(app, ["open", "--print-url", "--json"])]
    printed = json_module.loads(outputs[2].stdout)["url"]
    for url in [*opened, printed]:
        page = Path(url2pathname(urlparse(url).path))
        code = re.search(r"code=([^&\"]+)", page.read_text(encoding="utf-8")).group(1)
        assert code not in url
        for result in outputs:
            assert code not in result.stdout and code not in result.stderr


def _leaf_commands():
    import typer

    from qchem_workbench.cli import main as cli

    def walk(command, path):
        # Typer 0.29 vendors its own copy of click, so groups are recognised by their commands.
        if hasattr(command, "commands"):
            for name, sub in command.commands.items():
                yield from walk(sub, [*path, name])
        else:
            yield " ".join(path), command

    return dict(walk(typer.main.get_command(cli.app), ["qcw"]))


def test_every_api_operation_except_browser_approval_and_the_editor_window_has_a_command_line_equivalent():  # noqa: E501
    from typer.testing import CliRunner

    from qchem_workbench.api.app import create_app
    from qchem_workbench.cli.coverage import BROWSER_ONLY, CLI_FOR, WINDOW_ONLY
    from qchem_workbench.cli.main import app

    operations = {f"{method.upper()} {path}"
                  for path, item in create_app(None).openapi()["paths"].items()
                  for method in item}
    assert operations == set(CLI_FOR) | BROWSER_ONLY | WINDOW_ONLY
    assert not set(CLI_FOR) & BROWSER_ONLY
    assert not set(CLI_FOR) & WINDOW_ONLY
    assert not BROWSER_ONLY & WINDOW_ONLY
    commands = _leaf_commands()
    for operation, command in CLI_FOR.items():
        assert command in commands, command
        assert CliRunner().invoke(app, [*command.split()[1:], "--help"]).exit_code == 0, operation


def test_only_the_mode_decision_reads_standard_input_and_no_option_prompts():
    """The one call that reads standard input is in interaction.ask, which asks only in
    interactive mode, and no option prompts. What every route into non-interactive mode does
    with a real command is the next test's guarantee."""
    import ast
    from pathlib import Path

    import qchem_workbench.cli as cli_package

    banned = {"input", "prompt", "confirm", "getpass", "pause"}
    for path in Path(cli_package.__file__).parent.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        allowed = {id(node) for fn in ast.walk(tree) if isinstance(fn, ast.FunctionDef)
                   and path.name == "interaction.py" and fn.name == "ask"
                   for node in ast.walk(fn)}
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and id(node) not in allowed:
                name = getattr(node.func, "attr", getattr(node.func, "id", ""))
                assert name not in banned, f"{path.name} calls {name}"
                assert not any(k.arg == "prompt" for k in node.keywords), path.name
    for name, command in _leaf_commands().items():
        for param in command.params:
            assert not getattr(param, "prompt", None), f"{name} --{param.name} prompts"


def test_every_command_and_group_accepts_actor_and_no_input_from_one_definition():
    """Every command, and every group, takes --actor and --no-input, so an agent can give
    either before or after any command's name; each has the one help text in common.py."""
    import typer.main

    from qchem_workbench.cli.common import ACTOR_HELP, NO_INPUT_HELP
    from qchem_workbench.cli.main import app

    def walk(command, path):
        yield path, command
        for name, sub in getattr(command, "commands", {}).items():
            yield from walk(sub, f"{path} {name}")

    for path, command in walk(typer.main.get_command(app), "qcw"):
        options = {name: param for param in command.params
                   for name in getattr(param, "opts", ())}
        assert options["--actor"].help == ACTOR_HELP, path
        assert options["--no-input"].help == NO_INPUT_HELP, path
        assert options["--actor"].envvar == "QCW_ACTOR", path


def test_no_command_waits_for_input_when_run_by_an_agent_a_script_or_without_a_console(
        tmp_path):
    """The real qcw open, run in its own process against a real service that runs other code,
    meets the one question the command line has. Without a console (standard input from the
    null device or a closed pipe), and in a console (a new Windows console, or a POSIX
    pseudo-terminal) with QCW_ACTOR set, with --actor or --no-input before or after the
    command's name, with QCW_NO_INPUT=1 or with
    --json, it never reads standard input, prints the restart commands and exits within the
    60 s each run has: 0, or with an actor label not 0, because the service refuses a sign-in
    code to a labelled request. The test that follows shows that the same console run without any of
    them asks, so these runs reach the question."""
    import subprocess

    from helpers import in_a_console, piped, run_qcw_against_a_stale_service

    hints = ["Restart it with: qcw service restart",
             "qcw start --restart-if-stale restarts it without asking and runs this install's "
             "service in the terminal."]
    without_a_console = [piped(["open", "--print-url"], subprocess.DEVNULL),
                         piped(["open", "--print-url"], subprocess.PIPE)]
    in_console = {
        "QCW_ACTOR": in_a_console(["open", "--print-url"], tmp_path / "actor.txt",
                                  {"QCW_ACTOR": "claude-code"}),
        "--actor before": in_a_console(["--actor", "claude-code", "open", "--print-url"],
                                       tmp_path / "actor-before.txt"),
        "--actor after": in_a_console(["open", "--print-url", "--actor", "claude-code"],
                                      tmp_path / "actor-after.txt"),
        "--no-input before": in_a_console(["--no-input", "open", "--print-url"],
                                          tmp_path / "no-input.txt"),
        "--no-input after": in_a_console(["open", "--print-url", "--no-input"],
                                         tmp_path / "no-input-after.txt"),
        "QCW_NO_INPUT": in_a_console(["open", "--print-url"], tmp_path / "env.txt",
                                     {"QCW_NO_INPUT": "1"}),
        "--json": in_a_console(["open", "--print-url", "--json"], tmp_path / "json.txt")}
    runs = run_qcw_against_a_stale_service(tmp_path, [*without_a_console, *in_console.values()])
    for run in runs[:2]:
        lines = run.stdout.splitlines()
        assert run.returncode == 0, run.stderr
        assert "Restart the service with this install's code?" not in run.stdout
        assert lines[0].startswith("The running workbench service runs the code in ")
        assert lines[1:3] == hints
        assert lines[3].startswith("file:")
    for route, run in zip(in_console, runs[2:], strict=True):
        labelled = route in ("QCW_ACTOR", "--actor before", "--actor after")
        assert (route, run.returncode == 0, run.asked) == (route, not labelled, False)
        if run.output is not None:  # POSIX: the pseudo-terminal's text
            assert "Restart the service with this install's code?" not in run.output, route
            if route != "--json":
                assert all(hint in run.output for hint in hints), route


def test_a_person_at_a_console_is_asked_whether_to_restart_a_service_from_another_folder(
        tmp_path):
    """The same real qcw open in a console with no actor label, no --no-input, no QCW_NO_INPUT
    and text output runs in interactive mode and asks the question; the recorded answer ends
    the input, which counts as no, so it exits 0."""
    from helpers import in_a_console, run_qcw_against_a_stale_service

    [run] = run_qcw_against_a_stale_service(tmp_path, [
        in_a_console(["open", "--print-url"], tmp_path / "person.txt")])
    assert (run.returncode, run.asked) == (0, True)
    if run.output is not None:
        assert "Restart the service with this install's code? [y/N]: " in run.output


def test_authentication_prompts_never_appear_on_the_command_line():
    import ast
    from pathlib import Path

    import qchem_workbench.cli as cli_package

    for path in Path(cli_package.__file__).parent.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = {alias.name for node in ast.walk(tree)
                    if isinstance(node, (ast.Import, ast.ImportFrom)) for alias in node.names}
        assert "getpass" not in imported, path.name
    for name, command in _leaf_commands().items():
        for param in command.params:
            assert not getattr(param, "hide_input", False), f"{name} --{param.name}"


def test_every_json_output_validates_against_its_published_schema(cli_env, tmp_path,
                                                                  monkeypatch):
    import json
    from pathlib import Path

    import jsonschema
    from typer.testing import CliRunner

    from qchem_workbench.cli import admin_cmds
    from qchem_workbench.cli import main as cli

    published = Path(__file__).parents[2] / "docs" / "schemas"
    monkeypatch.setattr(admin_cmds.webbrowser, "open", lambda url: True)
    example = Path(__file__).parents[2] / "examples" / "water-opt-freq.toml"
    runner = CliRunner()
    seen = set()

    def check(*args):
        result = runner.invoke(cli.app, [*args, "--json"])
        document = json.loads(result.stdout)
        schema = json.loads((published / f"{document['schema']}.json").read_text("utf-8"))
        jsonschema.validate(document, schema)
        seen.add(document["schema"])
        return document

    run = check("run", str(example), "--out", str(tmp_path / "r"))
    job_id = run["jobs"][0]["job_id"]
    cli_env.executor.on_submit = None  # the next jobs stay queued, so they can be changed
    submitted = check("submit", str(example), "--project", "Test", "--start-at",
                      "2999-01-01T00:00")
    queued = submitted["jobs"][0]["job_id"]
    for args in (("methods",), ("service", "status"), ("project", "list"),
                 ("project", "show", "Test"), ("jobs", "list"), ("jobs", "show", job_id),
                 ("jobs", "wait", job_id), ("jobs", "result", job_id),
                 ("jobs", "rerun", job_id), ("targets", "list"), ("targets", "show", "local"),
                 ("targets", "set", "local", "--max-concurrent", "1"), ("settings", "show"),
                 ("settings", "set", "--desktop", "on"), ("approvals", "list"),
                 ("index", "rebuild"),
                 ("open",), ("guide",), ("schemas", "qcw.run.v1"),
                 ("jobs", "show", "no-such-job"), ("sets", "list", "--project", "Test")):
        check(*args)
    for args in (("jobs", "priority", queued, "2"), ("jobs", "move", queued, "--bottom"),
                 ("jobs", "reschedule", queued, "--now"), ("jobs", "cancel", queued)):
        check(*args)
    water = tmp_path / "water.xyz"
    water.write_text("3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n",
                     encoding="utf-8")
    for args in (("edit", "run", str(water), "-c", "delete 3"),
                 ("edit", "run", str(water), "-c", "unbond 2, 3"), ("edit", "commands")):
        check(*args)
    assert {"qcw.run.v1", "qcw.submit.v1", "qcw.jobs.v1", "qcw.job.v1", "qcw.wait.v1",
            "qcw.result.v1", "qcw.targets.v1", "qcw.target.v1", "qcw.settings.v1",
            "qcw.approvals.v1", "qcw.index-rebuild.v1", "qcw.open.v1", "qcw.guide.v1",
            "qcw.schemas.v1", "qcw.error.v1", "qcw.sets.v1", "qcw.service.v1",
            "qcw.projects.v1", "qcw.project.v1", "qcw.methods.v1", "qcw.edit.v1",
            "qcw.edit-commands.v1"} <= seen


def test_a_command_line_job_above_the_approval_limits_never_starts_before_the_researcher_approves_it(  # noqa: E501
    api_env,
):
    from qchem_workbench.jobs.approval import ApprovalLimits

    api_env.ctx.settings.update(approval=ApprovalLimits(max_jobs_per_submission=1))
    ids = [j["job_id"] for j in api_env.submit(2)["jobs"]]
    for _ in range(10):
        api_env.tick()
    assert api_env.executor.submitted == []
    assert api_env.client.post(f"/api/v1/approvals/{ids[0]}/approve",
                               headers=api_env.auth()).status_code == 403
    api_env.browser().post(f"/api/v1/approvals/{ids[0]}/approve")
    api_env.tick()
    assert [job for job, _ in api_env.executor.submitted] == [ids[0]]


def test_a_script_submitted_with_an_actor_label_never_starts_before_the_researcher_approves_it(
    manager_env,
):
    from conftest import script_request

    manager = manager_env.manager()
    [view] = manager.submit(script_request(manager_env.project_id, "run.py", "print(1)\n",
                                           actor="agent"))
    for _ in range(10):
        manager_env.tick(manager)
    assert manager_env.executor.submitted == []
    manager.approve(view.spec.job_id, route="interface")
    manager_env.tick(manager)
    assert [job for job, _ in manager_env.executor.submitted] == [view.spec.job_id]


def test_an_agent_labelled_request_can_never_switch_off_the_approval_of_scripts(api_env):
    from conftest import script_request

    [view] = api_env.ctx.manager.submit(script_request(
        api_env.project_id, "run.py", "print(1)\n", actor="agent"))
    job, submission = view.spec.job_id, view.spec.submission_id
    stop = {"stop_asking_for_agent_scripts": True}
    browser = api_env.browser()
    attempts = [
        (client, method, path, body, headers)
        for client, headers in ((api_env.client, api_env.auth("agent")),
                                (api_env.client, api_env.auth()),
                                (browser, {"X-QCW-Actor": "agent"}))
        for method, path, body in (
            ("put", "/api/v1/settings/agent-script-approval", {"enabled": False}),
            ("post", f"/api/v1/approvals/{job}/approve", stop),
            ("post", f"/api/v1/approvals/submissions/{submission}/approve", stop))]
    for client, method, path, body, headers in attempts:
        r = getattr(client, method)(path, json=body, headers=headers)
        assert r.status_code == 403, (path, headers)
    assert api_env.ctx.settings.load().agent_script_approval is True
    assert api_env.ctx.manager.view(job).status.approval == "pending"
    for _ in range(3):
        api_env.tick()
    assert api_env.executor.submitted == []


def test_an_agent_labelled_request_can_never_sign_in_a_browser_session(api_env):
    # The whole route an agent with the token and an actor label would take: get a sign-in
    # code, redeem it, and use the session to switch off the approval of scripts.
    from fastapi.testclient import TestClient

    r = api_env.client.post("/api/v1/auth/browser-code", headers=api_env.auth("agent"))
    if r.status_code == 200:
        page = open(r.json()["path"], encoding="utf-8").read()
        code = page.split("code=")[1].split("&")[0]
        signed_in = api_env.client.get("/auth/browser", params={"code": code})
        key = signed_in.text.split('name="qcw-session-key" content="')[1].split('"')[0]
        browser = TestClient(api_env.client.app, base_url="http://127.0.0.1:8765",
                             headers={"Origin": "http://127.0.0.1:8765",
                                      "X-QCW-Session-Key": key})
        browser.cookies.set("qcw_session", signed_in.cookies["qcw_session"])
        browser.put("/api/v1/settings/agent-script-approval", json={"enabled": False})
    assert r.status_code == 403
    assert api_env.ctx.settings.load().agent_script_approval is True


def test_while_script_jobs_are_switched_off_no_script_job_is_accepted_or_started(api_env):
    from conftest import script_request

    from qchem_workbench.jobs.manager import StateConflict
    from qchem_workbench.service.policy import Policy

    def submit():
        return api_env.ctx.manager.submit(script_request(api_env.project_id, "run.py",
                                                         "print(1)" + chr(10)))

    [queued] = submit()
    for switch_off in (lambda: api_env.ctx.settings.update(script_jobs=False),
                       lambda: setattr(api_env.ctx, "policy", Policy(script_jobs=False))):
        api_env.ctx.settings.update(script_jobs=True)
        api_env.ctx.policy = Policy()
        switch_off()
        with pytest.raises(StateConflict):
            submit()
        for _ in range(5):
            api_env.tick()
        assert api_env.executor.submitted == []
    assert api_env.ctx.storage.job_count() == 1
    assert api_env.ctx.manager.view(queued.spec.job_id).status.state == "queued"


def test_a_script_jobs_download_serves_only_the_files_its_result_lists_and_never_follows_a_link(
        api_env):
    import os

    from conftest import script_request
    from helpers import script_result

    [view] = api_env.ctx.manager.submit(script_request(api_env.project_id, "run.py",
                                                       "print(1)" + chr(10)))
    job = view.spec.job_id
    api_env.tick()
    out = api_env.executor.bundles[job] / "output"
    (out / "files").mkdir(parents=True)
    (out / "files" / "out.txt").write_bytes(b"abc")
    api_env.executor.finish(job, script_result())
    api_env.tick()
    base = f"/api/v1/jobs/{job}/files/"
    for name in ("result.json", "..%2Fresult.json", "%2E%2E%2Fresult.json", "%2Fetc%2Fpasswd",
                 "..%5Cresult.json", "files%2F..%2Fresult.json", "engine.log"):
        assert api_env.client.get(base + name, headers=api_env.auth()).status_code == 404, name
    assert api_env.client.get(base + "out.txt", headers=api_env.auth()).content == b"abc"
    (out / "files" / "out.txt").unlink()
    try:
        os.symlink(out / "result.json", out / "files" / "out.txt")
    except OSError:  # Windows without the symbolic-link privilege; Linux runs this part
        return
    r = api_env.client.get(base + "out.txt", headers=api_env.auth())
    assert r.status_code == 409 and b"result_id" not in r.content


def test_every_job_and_edit_made_through_the_api_records_the_route_of_its_credential(api_env,
                                                                                    tmp_path):
    from qchem_workbench.service.audit import read_changes

    cli_project = api_env.client.post("/api/v1/projects", json={
        "name": "From CLI", "path": str(tmp_path / "a")}, headers=api_env.auth()).json()
    browser = api_env.browser()
    ui_project = browser.post("/api/v1/projects", json={
        "name": "From UI", "path": str(tmp_path / "b")}).json()
    assert (cli_project["route"], ui_project["route"]) == ("cli", "interface")
    body = {"project": "From UI", "input_toml": '[calculation]\ntask = "single-point"\n'
            'method = "hf"\nbasis = "def2-svp"\n[[molecule]]\nname = "h2"\n'
            'xyz = "2\\nh2\\nH 0 0 0\\nH 0 0 0.74"\n'}
    response = browser.post("/api/v1/submissions", json=body)
    assert response.status_code == 201, response.text
    assert response.json()["jobs"][0]["route"] == "interface"
    api_env.client.patch("/api/v1/targets/local", json={"max_concurrent": 2},
                         headers=api_env.auth())
    browser.patch("/api/v1/targets/local", json={"max_concurrent": 1})
    targets = [c for c in read_changes(api_env.ctx.home.changes) if c["kind"] == "target"]
    assert [c["route"] for c in targets] == ["cli", "interface"]


def test_credentials_are_never_written_to_disk_logs_or_results(api_env, tmp_path,
                                                               completed_result, caplog):
    from qchem_workbench.jobs.manager import Notice
    from qchem_workbench.service.notify import EmailSender, Notifier
    from qchem_workbench.service.settings import EmailSettings, NotificationSettings

    secret = "correct-horse-battery-staple"

    class Keyring:
        def __init__(self):
            self.passwords = {}

        def get(self, username):
            return self.passwords.get(username)

        def set(self, username, password):
            self.passwords[username] = password

        def delete(self, username):
            self.passwords.pop(username, None)

    class SMTP:
        logins = []

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def login(self, user, password):
            SMTP.logins.append(password)

        def send_message(self, message):
            pass

    class Desktop:
        def send(self, title, message):
            pass

    keyring = Keyring()
    notifier = Notifier(api_env.ctx.settings, desktop=Desktop(), keyring=keyring,
                        email=EmailSender(connect=lambda s: SMTP(), password=keyring.get),
                        desktop_window=0.0, email_window=0.0)
    api_env.ctx.notifier = notifier
    api_env.ctx.settings.update(notifications=NotificationSettings(email=EmailSettings(
        smtp_host="smtp.example.org", username="lab@example.org",
        from_address="lab@example.org", to_address="me@example.org")))
    caplog.set_level("DEBUG")
    assert api_env.client.put("/api/v1/settings/email-password", json={"password": secret},
                              headers=api_env.auth()).status_code == 204
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    api_env.tick()
    api_env.executor.finish(job_id, completed_result)
    api_env.tick()
    notifier.send(Notice("job_finished", "Job finished: water-1", "water-1 finished.",
                         api_env.project_id, (job_id,)))
    assert notifier.flush()
    assert SMTP.logins and set(SMTP.logins) == {secret}  # the password was used, from the keyring
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert secret.encode() not in path.read_bytes(), path
    assert secret not in caplog.text


def test_no_thread_subclass_in_the_workbench_reuses_a_name_that_threading_thread_uses():
    """Python 3.12's Thread.join() calls self._stop(); a subclass that sets self._stop to an
    Event breaks join() there. Every name a Thread subclass defines, as a method or as a
    self attribute, must be free of Thread's own names on this interpreter, and of the private
    names Python 3.12 and 3.13 use."""
    import ast
    import threading
    from pathlib import Path

    import qchem_workbench

    taken = set(dir(threading.Thread)) | set(vars(threading.Thread()))
    taken |= {"_stop", "_started", "_is_stopped", "_tstate_lock", "_target", "_name", "_args",
              "_kwargs", "_daemonic", "_ident", "_native_id", "_handle", "_os_thread_handle",
              "_invoke_excepthook", "_initialized", "_stderr", "_context", "_wait_for_tstate_lock",
              "_set_ident", "_set_native_id", "_set_tstate_lock", "_bootstrap",
              "_bootstrap_inner", "_delete", "_reset_internal_locks"}
    allowed = {"run", "__init__"}  # the names a subclass is meant to override
    found = []
    for path in Path(qchem_workbench.__file__).parent.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for cls in (n for n in ast.walk(tree) if isinstance(n, ast.ClassDef)):
            bases = {ast.unparse(b) for b in cls.bases}
            if not bases & {"threading.Thread", "Thread"}:
                continue
            found.append(cls.name)
            names = {n.name for n in cls.body if isinstance(n, ast.FunctionDef)}
            names |= {t.attr for n in ast.walk(cls) if isinstance(n, ast.Assign)
                      for t in n.targets if isinstance(t, ast.Attribute)
                      and isinstance(t.value, ast.Name) and t.value.id == "self"}
            clashes = sorted((names - allowed) & taken)
            assert not clashes, f"{path.name}: {cls.name} reuses {clashes}"
    assert sorted(found) == ["Ticker", "_EventListener"]


# Slurm targets (Plan 3, Task 9) ---------------------------------------------------------

def _slurm_manager(manager_env, remote_world, **target):
    from conftest import login, slurm_target

    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.jobs.manager import JobManager

    cluster, hub = remote_world
    config = slurm_target(cluster, engine="stub", **target)
    hub.set_config(config)
    login(hub, "hpc")
    executor = SlurmExecutor("hpc", hub, manager_env.storage.bundle_dir,
                             clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"hpc": executor}, {"hpc": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    return cluster, hub, manager


def test_a_dropped_ssh_connection_never_marks_a_slurm_job_as_failed(manager_env,
                                                                    remote_world):
    from conftest import login

    from qchem_workbench.jobs.model import JobState

    cluster, hub, manager = _slurm_manager(manager_env, remote_world)
    job_id = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    manager_env.tick(manager)
    cluster.start_job(cluster.slurm_id_of(job_id))
    cluster.drop_connections()
    for _ in range(24):  # twelve minutes without a connection
        manager_env.tick(manager, seconds=30)
        view = manager.view(job_id)
        assert view.status.state not in (JobState.FAILED, JobState.CANCELLED)
    assert view.confirmed_current is False and view.unconfirmed_reason.startswith("Not connected")
    cluster.finish(cluster.slurm_id_of(job_id), write_result=False)
    login(hub, "hpc")
    for _ in range(15):  # the next poll the backoff allows, at most ten minutes away
        manager_env.tick(manager, seconds=60)
    assert manager.view(job_id).status.state == JobState.FINISHED


def test_polling_never_runs_more_often_than_every_two_minutes(manager_env, remote_world):
    cluster, hub, manager = _slurm_manager(manager_env, remote_world)
    first = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    for step in range(360):  # three hours in 30-second passes
        manager_env.tick(manager, seconds=30)
        if step == 20:
            cluster.start_job(cluster.slurm_id_of(first))
        if step == 40:
            manager.submit(manager_env.request(target="hpc"))
        if step == 120:
            cluster.finish(cluster.slurm_id_of(first), write_result=False)
    squeues = [c.at for c in cluster.calls if c.command.startswith("squeue")]
    saccts = [c.at for c in cluster.calls if c.command.startswith("sacct")]
    gaps = [(b - a).total_seconds() for a, b in pairwise(squeues)]
    assert len(squeues) >= 10 and min(gaps) >= 120
    assert set(saccts) <= set(squeues)  # every sacct belongs to a poll that ran squeue


@pytest.mark.parametrize("handover", ["early", "at_start"])
def test_a_slurm_target_never_has_more_jobs_at_once_than_its_limit_in_either_handover_mode(
        manager_env, remote_world, handover):
    from conftest import login, slurm_target

    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.model import JobState
    from qchem_workbench.jobs.targets import SlurmConfig

    cluster, hub = remote_world
    config = slurm_target(cluster, engine="stub", max_concurrent=2, remote_fields={
        "slurm": SlurmConfig(partition="compute", delayed_handover=handover)})
    hub.set_config(config)
    login(hub, "hpc")
    executor = SlurmExecutor("hpc", hub, manager_env.storage.bundle_dir,
                             clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"hpc": executor}, {"hpc": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    now = manager_env.clock.now
    starts = [None, now + timedelta(hours=1), None, now + timedelta(hours=2), None]
    ids = [manager.submit(manager_env.request(target="hpc", not_before=t))[0].spec.job_id
           for t in starts]
    active = ("PENDING", "RUNNING")
    for step in range(720):  # six hours in 30-second passes
        manager_env.tick(manager, seconds=30)
        handed = [j for j in cluster.jobs.values() if j.state in active]
        assert len(handed) <= 2
        if step % 20 == 19 and handed:  # every ten minutes the oldest job on the cluster ends
            oldest = min(handed, key=lambda j: int(j.slurm_id))
            cluster.finish(oldest.slurm_id, write_result=False)
    assert [manager.view(j).status.state for j in ids] == [JobState.FINISHED] * 5


# A drop during any submission command (review fix round) ---------------------------------------

def _tick_until(manager_env, manager, condition, passes=40, seconds=60):
    for _ in range(passes):
        if condition():
            return True
        manager_env.tick(manager, seconds=seconds)
    return condition()


@pytest.mark.parametrize("command", ["mkdir -p", "tar -xf", "sbatch"])
def test_a_drop_during_any_slurm_submission_command_never_fails_or_duplicates_the_job(
        manager_env, remote_world, command):
    from conftest import login

    from qchem_workbench.jobs.model import JobState

    cluster, hub, manager = _slurm_manager(manager_env, remote_world)
    job_id = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    cluster.drop_during = command
    manager_env.tick(manager)
    assert manager.view(job_id).status.state != JobState.FAILED
    assert login(hub, "hpc").interactive == "open"
    name = f"qcw-{job_id}"
    assert _tick_until(manager_env, manager, lambda: any(
        j.name == name for j in cluster.jobs.values())
        and manager.view(job_id).status.state in (JobState.SUBMITTED, JobState.RUNNING))
    assert [j.name for j in cluster.jobs.values()].count(name) == 1
    cluster.finish(cluster.slurm_id_of(job_id), write_result=False)
    assert _tick_until(manager_env, manager,
                       lambda: manager.view(job_id).status.state == JobState.FINISHED)
    assert [j.name for j in cluster.jobs.values()].count(name) == 1


@pytest.fixture
def ws_world(manager_env, tmp_path):
    """A fake workstation and a hub on manager_env's clock."""
    from remote_fakes import FakeCluster

    from qchem_workbench.remote.hub import ConnectionHub

    fake = FakeCluster(tmp_path / "ws", manager_env.clock, user="alex", kind="ssh", duo=False)
    fake.start()
    h = ConnectionHub(tmp_path / "home" / "remote-ws", clock=manager_env.clock,
                      user_known_hosts=None, load_default_keys=False, tz=MST)
    yield fake, h
    h.close()
    fake.stop()


@pytest.mark.parametrize("command", ["mkdir -p", "tar -xf", "sh "])
def test_a_drop_during_any_workstation_submission_command_never_fails_or_duplicates_the_job(
        manager_env, ws_world, command):
    from conftest import login, ssh_target
    from remote_fakes import PASSWORD

    from qchem_workbench.executors.ssh import SshWorkstationExecutor
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.model import JobState

    workstation, hub = ws_world
    config = ssh_target(workstation, engine="stub")
    hub.set_config(config)
    login(hub, "ws", {"Password: ": PASSWORD})
    executor = SshWorkstationExecutor("ws", hub, manager_env.storage.bundle_dir,
                                      clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"ws": executor}, {"ws": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    job_id = manager.submit(manager_env.request(target="ws"))[0].spec.job_id
    workstation.drop_during = command
    manager_env.tick(manager)
    assert manager.view(job_id).status.state != JobState.FAILED
    assert login(hub, "ws", {"Password: ": PASSWORD}).interactive == "open"
    assert _tick_until(manager_env, manager,
                       lambda: manager.view(job_id).status.state in (
                           JobState.SUBMITTED, JobState.RUNNING))
    starts = [c for c in workstation.commands() if c.endswith("qcw-ws.sh start")]
    workstation.ws_finish(job_id)
    assert _tick_until(manager_env, manager,
                       lambda: manager.view(job_id).status.state == JobState.FINISHED)
    # The helper ran the job once: a second start, if any, found it started before.
    assert len(starts) <= 2 and len(workstation.ws_jobs) == 0


# Automation hosts (Plan 3, Task 11) ----------------------------------------------------

def _automation_world(manager_env, remote_world, tmp_path):
    import asyncssh
    from conftest import login, slurm_target

    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.jobs.manager import JobManager
    from qchem_workbench.jobs.targets import AutomationConfig

    cluster, hub = remote_world
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "automation_key")
    cluster.automation_keys.append(key.convert_to_public())
    hub.hostkeys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    config = slurm_target(cluster, engine="stub", remote_fields={
        "automation": AutomationConfig(host="127.0.0.1", port=cluster.port,
                                       identity_file=str(tmp_path / "automation_key"),
                                       source_addresses=("127.0.0.1",))})
    hub.set_config(config)
    executor = SlurmExecutor("hpc", hub, manager_env.storage.bundle_dir,
                             clock=manager_env.clock)
    manager = JobManager(manager_env.storage, {"hpc": executor}, {"hpc": config},
                         clock=manager_env.clock, tz=MST, free_bytes=lambda path: 10 * 2**30,
                         tick_seconds=5.0)
    manager.reconcile_at_startup()
    return cluster, hub, manager, login


def test_a_job_with_an_agent_actor_label_never_runs_through_an_automation_host(
        manager_env, remote_world, tmp_path):
    from qchem_workbench.jobs.model import JobState

    cluster, hub, manager, login = _automation_world(manager_env, remote_world, tmp_path)
    # One agent job submitted while the researcher is logged in, which then logs out...
    login(hub, "hpc")
    early = manager.submit(manager_env.request(target="hpc", actor="claude-code"))[0]
    manager_env.tick(manager)
    agent_slurm_id = cluster.slurm_id_of(early.spec.job_id)
    hub.disconnect("hpc")
    # ...one agent job and one job of the researcher's own submitted while logged out.
    late = manager.submit(manager_env.request(target="hpc", actor="claude-code"))[0]
    own = manager.submit(manager_env.request(target="hpc"))[0]
    for _ in range(40):
        manager_env.tick(manager, seconds=30)
    automation = cluster.commands("automation")
    assert any(c.startswith("sbatch") and own.spec.job_id in c for c in automation)
    for agent_job in (early.spec.job_id, late.spec.job_id):
        assert not any(agent_job in c for c in automation)
    assert not any(c == f"scancel {agent_slurm_id}" or f"-j {agent_slurm_id}" in c
                   for c in automation)
    late_view = manager.view(late.spec.job_id)
    assert late_view.status.state == JobState.QUEUED
    assert [h.code for h in late_view.holds] == ["interactive_login"]
    assert manager.view(early.spec.job_id).unconfirmed_reason.startswith(
        "This job carries an actor label")


def test_the_app_runs_only_whitelisted_commands_on_an_automation_host(
        manager_env, remote_world, tmp_path):
    from qchem_workbench.remote.commands import allowed_on_automation

    cluster, hub, manager, _ = _automation_world(manager_env, remote_world, tmp_path)
    first = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    for step in range(30):
        manager_env.tick(manager, seconds=60)
        if step == 3:
            cluster.finish(cluster.slurm_id_of(first), write_result=False)
        if step == 10:
            second = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
        if step == 14:
            manager.cancel(second, route="interface")
    automation = cluster.commands("automation")
    assert automation and not any(c.startswith("REFUSED") for c in automation)
    assert all(allowed_on_automation(c.split(" "), "/home/clg_test/qcw", "clg_test")
               for c in automation)


def test_credentials_and_authentication_prompts_are_never_written_to_disk_logs_or_results(
        api_remote, tmp_path, caplog):
    """Spec section 7: a full remote job (login answered in the browser, submission, approval,
    polling, collection) leaves neither the password nor the Duo prompt's text in any file of
    the data folder or the project folder, in the log, or in a published event."""
    import logging

    from conftest import browser_login, hpc_body
    from remote_fakes import DUO_INSTRUCTIONS, PASSWORD

    caplog.set_level(logging.DEBUG)
    env, cluster = api_remote
    browser = env.browser()
    browser.post("/api/v1/targets", json=hpc_body(cluster))
    browser.post("/api/v1/targets/hpc/connect")
    browser_login(browser, "hpc")
    job_id = env.submit(target="hpc")["jobs"][0]["job_id"]
    browser.post(f"/api/v1/approvals/{job_id}/approve")
    env.tick()
    cluster.finish(cluster.slurm_id_of(job_id), write_result=False)
    for _ in range(8):
        env.tick(seconds=120)
    job = env.client.get(f"/api/v1/jobs/{job_id}", headers=env.auth()).json()
    assert (job["state"], job["outcome"]) == ("finished", "completed")
    secrets = [PASSWORD, DUO_INSTRUCTIONS]
    for folder in (env.ctx.home.root, tmp_path / "project"):
        for path in folder.rglob("*"):
            if path.is_file():
                data = path.read_bytes()
                assert not any(s.encode() in data for s in secrets), path
    assert not any(s in caplog.text for s in secrets)
    assert not any(s in str(env.published) for s in secrets)


def test_a_request_with_an_agent_actor_label_never_runs_through_an_automation_host(
        manager_env, remote_world, tmp_path):
    """Plan 3 review, round 2 (I2): routing follows the request's actor label as well as the
    job's. An agent's cancel, reschedule or priority change of the researcher's own job waits
    for the researcher's login while only the automation host is open, and is never sent
    there."""
    from datetime import timedelta

    from qchem_workbench.jobs.manager import InvalidOperation
    from qchem_workbench.jobs.model import JobState

    cluster, hub, manager, login = _automation_world(manager_env, remote_world, tmp_path)
    later = manager_env.clock() + timedelta(hours=2)
    own = manager.submit(manager_env.request(target="hpc", not_before=later))[0]
    job_id = own.spec.job_id
    for _ in range(4):  # handed to Slurm early, with --begin, over the automation host
        manager_env.tick(manager, seconds=30)
    slurm_id = cluster.slurm_id_of(job_id)
    assert manager.view(job_id).status.state == JobState.SUBMITTED
    before = list(cluster.commands("automation"))
    with pytest.raises(InvalidOperation, match="carries the actor label 'agent-1'"):
        manager.set_priority(job_id, -5, route="cli", actor="agent-1")
    with pytest.raises(InvalidOperation, match="carries the actor label 'agent-1'"):
        manager.reschedule(job_id, None, route="cli", actor="agent-1")
    manager.cancel(job_id, route="cli", actor="agent-1")
    for _ in range(10):
        manager_env.tick(manager, seconds=30)
    view = manager.view(job_id)
    assert (view.status.state, view.status.cancel_requested,
            view.status.cancel_requested_by) == (JobState.SUBMITTED, True, "agent-1")
    sent = cluster.commands("automation")[len(before):]
    assert not any(c.startswith(("scancel", "scontrol update")) for c in sent)
    assert cluster.jobs[slurm_id].state == "PENDING"
    login(hub, "hpc")
    for _ in range(4):
        manager_env.tick(manager, seconds=30)
    assert manager.view(job_id).status.state == JobState.CANCELLED
    assert f"scancel {slurm_id}" in cluster.commands("interactive")
    assert f"scancel {slurm_id}" not in cluster.commands("automation")


def test_the_researchers_own_cancel_still_uses_the_automation_host(
        manager_env, remote_world, tmp_path):
    from datetime import timedelta

    from qchem_workbench.jobs.model import JobState

    cluster, hub, manager, _ = _automation_world(manager_env, remote_world, tmp_path)
    later = manager_env.clock() + timedelta(hours=2)
    job_id = manager.submit(manager_env.request(target="hpc", not_before=later))[0].spec.job_id
    for _ in range(4):
        manager_env.tick(manager, seconds=30)
    slurm_id = cluster.slurm_id_of(job_id)
    manager.cancel(job_id, route="cli")
    for _ in range(4):
        manager_env.tick(manager, seconds=30)
    assert manager.view(job_id).status.state == JobState.CANCELLED
    assert f"scancel {slurm_id}" in cluster.commands("automation")


def test_polling_never_runs_more_often_than_every_two_minutes_while_an_image_builds(
        manager_env, remote_world, stepped_wait):
    """Plan 3 review, round 2 (I4): the image-build watcher's checks go through the target's
    own PollGate, so with a job polled and an image built at the same time, no two checks of
    the target (an squeue poll, or a check of the build job) are less than two minutes apart;
    the watcher and the job poll take turns, so both go on; and the watcher sends only sacct
    for the build job, and its exit file once it ended.

    The test drives both sides on the test clock as the service does in real time: a pass of
    the job manager every 30 s and a check of the watcher every 120 s (its check_seconds), with
    the manager's pass first whenever both fall at the same moment. A first build makes the
    image that the job needs; the job runs while a second build is followed."""
    from conftest import IMAGE_ID, local_docker

    from qchem_workbench.jobs.model import JobState
    from qchem_workbench.remote.images import ImageProvisioner, build_state

    sif = "/home/clg_test/qcw/images/qcw-engine-cccccccccccc.sif"
    cluster, hub, manager = _slurm_manager(manager_env, remote_world)
    job = manager.submit(manager_env.request(target="hpc"))[0].spec.job_id
    docker = local_docker(b"docker archive bytes")
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=120,
                                   clock=manager_env.clock, wait=stepped_wait)
    provisioner.start("hpc", "qcw-engine:0.1.0")
    stepped_wait.paused()
    cluster.complete_image_build(sif, IMAGE_ID)
    manager_env.clock.advance(seconds=120)
    stepped_wait.step()
    assert build_state(hub, "hpc").state == "ready"
    for _ in range(8):
        manager_env.tick(manager, seconds=30)
    cluster.start_job(cluster.slurm_id_of(job))

    provisioner.start("hpc", "qcw-engine:0.1.0")  # the second build, beside the running job
    stepped_wait.paused()
    build_id = build_state(hub, "hpc").build_job
    since = len(cluster.calls)
    for step in range(1, 241):  # two hours in 30-second passes
        manager_env.tick(manager, seconds=30)
        if step % 4 == 0:
            stepped_wait.step()
        if step == 100:
            cluster.complete_image_build(sif, IMAGE_ID)
    calls = cluster.calls[since:]
    assert (build_state(hub, "hpc").state, manager.view(job).status.state) == (
        "ready", JobState.RUNNING)
    build_checks = [c for c in calls if c.command.startswith(
        (f"sacct -j {build_id} ", f"scontrol -o show job {build_id}"))]
    job_polls = [c for c in calls if c.command.startswith("squeue")]
    building = [c for c in job_polls if c.at < build_checks[-1].at]
    checks = sorted({c.at for c in job_polls} | {c.at for c in build_checks})
    gaps = [(b - a).total_seconds() for a, b in pairwise(checks)]
    assert len(build_checks) >= 2 and len(building) >= 2 and min(gaps) >= 120
    exit_reads = [c for c in calls if c.command.startswith("cat ")
                  and "/images/build-" in c.command]
    assert len(exit_reads) == 1  # only once Slurm reported the build job ended


def test_molecule_names_are_sent_to_pubchem_only_when_name_lookup_is_enabled(api_env, tmp_path):
    import httpx

    from qchem_workbench.chem.pubchem import PubChemClient

    sent = []
    api_env.ctx.pubchem = PubChemClient(tmp_path / "c.json", transport=httpx.MockTransport(
        lambda r: sent.append(r) or httpx.Response(404, json={})))
    api_env.ctx.settings.update(name_lookup=False)
    api_env.client.get("/api/v1/lookup/name", params={"q": "benzene"}, headers=api_env.auth())
    api_env.browser().get("/api/v1/lookup/name", params={"q": "benzene"})
    assert sent == []


def test_a_name_lookup_sends_nothing_but_the_name_typed(api_env, tmp_path):
    import httpx

    from qchem_workbench.chem.pubchem import PubChemClient

    sent = []
    api_env.ctx.pubchem = PubChemClient(tmp_path / "c.json", transport=httpx.MockTransport(
        lambda r: sent.append(r) or httpx.Response(404, json={})))
    api_env.client.get("/api/v1/lookup/name", params={"q": "benzene"}, headers=api_env.auth())
    (request,) = sent
    assert request.url.host == "pubchem.ncbi.nlm.nih.gov" and request.url.scheme == "https"
    assert request.content == b"name=benzene" and request.url.query == b""
    secrets = (api_env.ctx.credentials.token, "Test", api_env.project_id)
    assert not any(s in str(request.headers) + str(request.url) for s in secrets)


def test_every_decisions_md_section_that_the_code_cites_exists_as_a_heading():
    import re
    from pathlib import Path

    root = Path(__file__).parents[2]
    headings = {re.sub(r"^#+\s*", "", line).strip()
                for line in (root / "docs" / "decisions.md").read_text("utf-8").splitlines()
                if line.startswith("#")}
    # A citation is decisions.md, "Name" or decisions.md section "Name"; a name may wrap onto
    # the next comment line.
    citation = re.compile(r'decisions\.md(?:,|\s+section)\s+"([^"]+)"')
    folders = ["src", "scripts", "web/app/src", "web/app/scripts", "web/editor/src",
               "web/editor/demo", "web/editor/e2e", "web/editor/scripts", "web/scripts"]
    suffixes = {".py", ".ts", ".tsx", ".mjs", ".css", ".md", ".toml"}
    cited, missing = 0, []
    for folder in folders:
        for path in sorted((root / folder).rglob("*")):
            if path.suffix not in suffixes or "node_modules" in path.parts:
                continue
            for match in citation.finditer(path.read_text("utf-8", errors="replace")):
                name = " ".join(re.sub(r"\s*(?:#|//|\*)\s*", " ", match.group(1)).split())
                cited += 1
                if name not in headings:
                    missing.append(f"{path.relative_to(root).as_posix()}: {name}")
    assert cited > 10 and missing == []


def test_no_api_operation_is_both_browser_only_and_editor_window_only():
    from qchem_workbench.cli.coverage import BROWSER_ONLY, WINDOW_ONLY

    assert (len(BROWSER_ONLY), len(WINDOW_ONLY), BROWSER_ONLY & WINDOW_ONLY) == (12, 4, set())


# Launches that may start a child without hidden_window_options, each with its reason.
_WINDOW_ALLOWED = {
    ("cli/main.py", "_stream_docker"): "qcw engine build runs only in the researcher's own "
    "terminal, where docker pull or docker build shares that terminal's console, so Ctrl+C "
    "reaches it and no new window opens",
    ("validation/jobs.py", "run_command"): "the validation suite runs in the researcher's own "
    "terminal and starts qcw run in a new process group that shares that terminal's console, so "
    "that CTRL_BREAK reaches qcw run and it cancels its jobs; CREATE_NO_WINDOW would give the "
    "child a console of its own and the interrupt would not arrive",
}


def test_on_windows_no_child_process_of_the_service_opens_a_console_window():
    """Every process launch in src/qchem_workbench passes **hidden_window_options() (which asks
    Windows for CREATE_NO_WINDOW), or is listed in _WINDOW_ALLOWED with its reason. A launch is a
    call of a subprocess, asyncio or os process function, or a call of a parameter whose default
    is one of them (popen=subprocess.Popen) or of a self attribute set from such a parameter.
    Any other use of a launch function, and any import that renames one, fails the check."""
    import ast
    from pathlib import Path

    import qchem_workbench

    functions = {"subprocess": {"run", "Popen", "call", "check_call", "check_output",
                                "getoutput", "getstatusoutput"},
                 "asyncio": {"create_subprocess_exec", "create_subprocess_shell"},
                 "os": {"system", "popen", "startfile", "posix_spawn", "posix_spawnp"}}

    def is_launcher(node):
        if not (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)):
            return False
        module, name = node.value.id, node.attr
        return name in functions.get(module, ()) or (
            module == "os" and name.startswith(("spawn", "exec")))

    def hidden(call):
        return any(k.arg is None and isinstance(k.value, ast.Call)
                   and ast.unparse(k.value.func).endswith("hidden_window_options")
                   for k in call.keywords)

    root = Path(qchem_workbench.__file__).parent
    sites, problems = set(), []
    for path in sorted(root.rglob("*.py")):
        name = path.relative_to(root).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"))
        parents = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}

        def where(node, parents=parents):
            while node in parents and not isinstance(node, (ast.FunctionDef,
                                                            ast.AsyncFunctionDef)):
                node = parents[node]
            return getattr(node, "name", "<module>")

        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module in functions:
                problems.append(f"{name}: imports from {node.module}; use {node.module}.<name>")
            if isinstance(node, ast.Import) and any(a.name in functions and a.asname
                                                    for a in node.names):
                problems.append(f"{name}: renames a module that starts processes")
        injected = set()
        for fn in (n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef,
                                                               ast.AsyncFunctionDef))):
            positional = fn.args.posonlyargs + fn.args.args
            pairs = list(zip(positional[len(positional) - len(fn.args.defaults):],
                             fn.args.defaults, strict=True))
            pairs += [(a, d) for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults,
                                             strict=True) if d]
            injected |= {a.arg for a, d in pairs if is_launcher(d)}
        defaults = {id(d) for fn in ast.walk(tree)
                    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
                    for d in fn.args.defaults + [d for d in fn.args.kw_defaults if d]}
        assigned = []  # (target, value) pairs, with a, b = c, d taken element by element
        for n in (n for n in ast.walk(tree) if isinstance(n, ast.Assign)):
            for t in n.targets:
                if (isinstance(t, ast.Tuple) and isinstance(n.value, ast.Tuple)
                        and len(t.elts) == len(n.value.elts)):
                    assigned += zip(t.elts, n.value.elts, strict=True)
                else:
                    assigned.append((t, n.value))
        attributes = {t.attr for t, value in assigned if isinstance(t, ast.Attribute)
                      and any(isinstance(v, ast.Name) and v.id in injected
                              for v in ast.walk(value))}
        calls = set()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            if not (is_launcher(func)
                    or (isinstance(func, ast.Name) and func.id in injected)
                    or (isinstance(func, ast.Attribute) and func.attr in attributes
                        and isinstance(func.value, ast.Name) and func.value.id == "self")):
                continue
            calls.add(id(func))
            site = (name, where(node))
            sites.add(site)
            if not hidden(node) and site not in _WINDOW_ALLOWED:
                problems.append(f"{name}:{node.lineno} {ast.unparse(func)}() in {site[1]} "
                                "passes no **hidden_window_options()")
        for node in ast.walk(tree):
            if is_launcher(node) and id(node) not in calls and id(node) not in defaults:
                problems.append(f"{name}:{node.lineno} uses {ast.unparse(node)} other than by "
                                "calling it or as a parameter default")
    assert problems == []
    # The check found every launch site the workbench has; a new one is added here on purpose.
    assert sites == {("cli/client.py", "start_detached"),
                     ("cli/interface_build.py", "ensure_current"),
                     ("cli/main.py", "_docker_text"),
                     ("cli/main.py", "_stream_docker"),
                     ("executors/local.py", "_default_runner"),
                     ("remote/images.py", "_check_disk"),
                     ("remote/images.py", "_export_local"),
                     ("remote/images.py", "_image_environment"),
                     ("remote/images.py", "_local_image_id"),
                     ("remote/images.py", "_local_arch"),
                     ("remote/images.py", "_local_variant"),
                     ("remote/images.py", "_pull_local"),
                     ("remote/images.py", "_run_stoppable"),
                     ("runner/device.py", "probe_gpu_detailed"),
                     ("runner/script.py", "_start_and_wait"),
                     ("service/autostart.py", "apply_plan"),
                     ("service/inhibit.py", "_set_active"),
                     ("validation/batch.py", "run_on_host"),
                     ("validation/jobs.py", "run_command"),
                     ("validation/service.py", "_run"),
                     ("remote/local_session.py", "_spawn")}
    assert set(_WINDOW_ALLOWED) <= sites


def test_interrupting_qcw_run_on_windows_cancels_its_jobs(tmp_path):
    """The real `qcw run` is started in its own process group against a real demo service,
    sent CTRL_BREAK (the interrupt a parent sends a child on Windows), and cancels its job
    through the service and exits 130."""
    import signal
    import sys

    from helpers import interrupt_a_real_qcw_run

    if sys.platform != "win32":
        pytest.skip("CTRL_BREAK_EVENT exists only on Windows")
    code, states = interrupt_a_real_qcw_run(tmp_path, lambda child: child.send_signal(
        signal.CTRL_BREAK_EVENT))
    assert code == 130 and states == ["cancelled"]


def test_stopping_qcw_start_never_cancels_a_running_job(tmp_path, job_spec):
    """qcw start's Ctrl+C path (a warning, then a second Ctrl+C) stops a real service while a
    job runs. The job is still running afterwards, with no cancel requested, and its
    container was never cancelled."""
    import threading
    import time

    from conftest import FakeExecutor

    from qchem_workbench.cli.activity import StopGuard
    from qchem_workbench.cli.client import connect
    from qchem_workbench.cli.start_cmd import fetch_pending
    from qchem_workbench.jobs.model import JobState
    from qchem_workbench.service.home import Home
    from qchem_workbench.service.host import run_service
    from qchem_workbench.storage.folders import FolderStorage

    home = Home(tmp_path / "home")
    home.ensure()
    store = FolderStorage(home.index, home.registry)
    project = store.create_project("P", tmp_path / "p", route="cli")
    spec = job_spec(project_id=project.record.project_id)
    store.create_jobs([spec])
    store.close()
    executor = FakeExecutor()
    service = threading.Thread(target=run_service, args=(home,), daemon=True, kwargs={
        "executors": {"local": executor}, "tick_seconds": 0.05,
        "signin_folder": tmp_path / "signin"})
    service.start()
    try:
        deadline = time.monotonic() + 30
        client = None
        while client is None and time.monotonic() < deadline:
            try:
                client = connect(home, None, autostart=False)
            except Exception:
                time.sleep(0.1)
        assert client is not None
        while (client.get(f"/jobs/{spec.job_id}")["state"] != "running"
               and time.monotonic() < deadline):
            time.sleep(0.05)
        printed = []
        guard = StopGuard(lambda: fetch_pending(client), lambda: client.post("/service/stop"),
                          printed.append)
        guard.interrupt()
        assert service.is_alive() and "1 job is running" in printed[0]
        guard.interrupt()
        service.join(timeout=30)
        assert not service.is_alive()
    finally:
        if service.is_alive():
            connect(home, None, autostart=False).post("/service/stop")
            service.join(timeout=30)
    store = FolderStorage(home.index, home.registry)
    status = store.status(spec.job_id)
    store.close()
    assert status.state == JobState.RUNNING and status.cancel_requested is False
    assert executor.cancelled == []


def test_progress_recording_never_changes_a_result_or_fails_a_job(tmp_path, monkeypatch):
    """The runner records progress through core/progress.py, whose writer and the optimisation
    callback never raise. The same job is run with a writable progress file and with a folder
    in its place, so every progress write fails; both jobs complete with the same result,
    trajectory included, apart from the result ID and the times. The engine suite checks
    the same with PySCF (tests/engine/test_engine_progress.py)."""
    from datetime import UTC, datetime
    from types import SimpleNamespace

    import numpy as np

    from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
    from qchem_workbench.core.molecule import Molecule
    from qchem_workbench.core.progress import PROGRESS_FILE
    from qchem_workbench.core.result import read_result
    from qchem_workbench.runner import run
    from qchem_workbench.runner.optimise import step_callback

    def fake_execute(bundle, device, fields, progress):
        steps = fields["optimisation_trajectory"] = []
        progress.stage("optimisation")
        callback = step_callback(progress, bundle.calculation, steps)
        for cycle, energy in ((1, -1.10), (2, -1.117)):
            callback({"self": SimpleNamespace(cycle=cycle), "energy": energy,
                      "gradients": np.array([[0.0, 0.0, 1e-3], [0.0, 0.0, -1e-3]]),
                      "g_scanner": SimpleNamespace(converged=True)})
        fields["optimisation_converged"] = True
        progress.stage("final_scf")
        fields["energy_hartree"] = -1.117
        fields["scf_converged"] = True

    monkeypatch.setattr(run, "_execute", fake_execute)
    digest = "sha256:" + "d" * 64
    image = EngineImage(reference="img", digest=digest)
    results = {}
    for name, blocked in (("recorded", False), ("blocked", True)):
        directory = tmp_path / name
        bundle = JobBundle(job_id="j1", created_at=datetime.now(UTC),
                           molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
                           calculation=resolve(CalculationRequest(
                               task="opt", method="hf", basis="sto-3g", device="cpu")),
                           image=image)
        bundle.write(directory)
        out = directory / OUTPUT_DIR
        out.mkdir()
        if blocked:
            (out / PROGRESS_FILE).mkdir()
        assert run._run(bundle, image, out) == 0
        results[name] = read_result(out / RESULT_FILE)
    assert results["blocked"].optimisation_steps == 2

    def comparable(result):
        data = result.model_dump(mode="json", exclude={"result_id"})
        for key in ("started_at", "finished_at"):
            data["provenance"].pop(key)
        return data

    assert comparable(results["recorded"]) == comparable(results["blocked"])
    assert results["blocked"].status == "completed"


def test_the_engine_skips_launch_blocking_only_when_the_libxc_host_memory_patch_is_installed():
    from qchem_workbench.core.gpu import launch_mode
    from qchem_workbench.core.result import EnginePatch, GpuInfo

    patched = (EnginePatch(name="libxc-host-memory", sha256="a" * 64,
                           source_commit="ec51bd32dcac670abf01a41001239c6b968d6381",
                           libxc_commit="f1eb21e8d6743ed5ba519b8950c1ae02c3f5acd9"),)
    other = (patched[0].model_copy(update={"name": "another-patch"}),)
    for concurrent in (True, False):
        gpu = GpuInfo(name="GPU", compute_capability="8.6", total_memory_bytes=1,
                      concurrent_managed_access=concurrent, driver_version=13030,
                      runtime_version=12080)
        for patches in ((), other, patched):
            expected = "normal" if concurrent or patches == patched else "synchronous"
            assert launch_mode(gpu, patches) == expected, (concurrent, patches)


def test_a_structure_with_overlapping_atoms_is_never_prepared_or_run():
    from qchem_workbench.chem.prepare import prepare_molecule
    from qchem_workbench.core.errors import InputError

    overlapping = "2\nsquashed\nO 0 0 0\nC 0.4 0 0\n"
    with pytest.raises(InputError, match="atom 1 .O. and atom 2 .C. are 0.40 angstrom apart"):
        prepare_molecule("xyz", overlapping)


def test_separate_molecules_without_a_shared_3d_frame_are_never_reported_as_one_structure():
    from qchem_workbench.chem.prepare import prepare_molecule

    for fmt, text in (("smiles", "O.C"), ("smiles", "[Na+].[Cl-]"), ("smiles", "CCO.CCO")):
        prepared = prepare_molecule(fmt, text)
        assert prepared.together_geometry is False, text
        assert len(prepared.fragments) == 2, text


def test_a_job_input_never_runs_a_smiles_string_of_several_molecules(tmp_path):
    from qchem_workbench.chem.materialise import build_molecules
    from qchem_workbench.core.errors import InputError
    from qchem_workbench.core.inputfile import load_job_input

    for smiles in ("O.C", "c1ccccc1.O", "CC(=O)[O-].[NH4+]"):
        path = tmp_path / "job.toml"
        path.write_text('[calculation]\ntask = "opt"\n[[molecule]]\nname = "x"\n'
                        f'smiles = "{smiles}"\n', encoding="utf-8")
        with pytest.raises(InputError, match="several molecules"):
            build_molecules(load_job_input(path))


def test_a_rerun_job_never_carries_the_researchers_measured_peaks_or_factor(api_env):
    job_id = api_env.submit(1)["jobs"][0]["job_id"]
    body = {"peaks": [{"wavenumber": 1715, "label": "C=O", "intensity": "s"}], "trace": None,
            "scale_factor": 0.95, "fwhm": 12.0, "base_updated_at": None}
    api_env.client.put(f"/api/v1/jobs/{job_id}/ir-annotations", json=body, headers=api_env.auth())
    rerun = api_env.client.post(f"/api/v1/jobs/{job_id}/rerun", json={},
                                headers=api_env.auth()).json()["jobs"][0]["job_id"]
    record = api_env.client.get(f"/api/v1/jobs/{rerun}/ir-annotations",
                                headers=api_env.auth()).json()
    assert (record["peaks"], record["scale_factor"], record["updated_at"]) == ([], None, None)


def test_no_published_scale_factor_is_used_without_the_program_its_authors_used():
    import tomllib

    from qchem_workbench.core.scale_factors import PUBLISHED_FACTORS_FILE, published_factors

    rows = tomllib.loads(PUBLISHED_FACTORS_FILE.read_text("utf-8"))["factor"]
    offered = [f for r in {(r["method"], r["basis"]) for r in rows} for f in published_factors(*r)]
    assert offered and all(f.program and "not stated" not in f.program for f in offered)


def test_a_save_of_ir_data_never_overwrites_a_later_save_it_did_not_see(tmp_path):
    from datetime import UTC, datetime

    import pytest

    from qchem_workbench.storage.annotations import IrAnnotations, IrAnnotationStore, StaleRecord

    store = IrAnnotationStore(tmp_path)
    store.save(IrAnnotations(scale_factor=0.95, updated_at=datetime(2026, 11, 28, 9, tzinfo=UTC)),
               base=None)
    with pytest.raises(StaleRecord):
        store.save(IrAnnotations(scale_factor=0.9), base=None)
    assert store.load().scale_factor == 0.95


def test_every_uv_vis_method_records_its_source_citations_caveats_and_gpu_evidence():
    for name, m in UV_VIS_METHODS.items():
        assert m.source.strip() and m.notes.strip(), name
        assert m.gpu_source.strip() and m.pcm_gpu_source.strip(), name
        assert all(k in CITATIONS for k in m.citations), name


def test_every_ground_state_method_either_maps_to_a_uv_vis_method_or_says_why_not():
    for name, spec in METHODS.items():
        assert (spec.uv_vis in UV_VIS_METHODS) != bool(spec.uv_vis_refusal.strip()), name


def test_every_excited_states_result_records_the_structure_it_was_computed_at_and_that_is_the_final_structure(water):  # noqa: E501
    block = excited_block(water, [excited_state()])
    assert uv_result_for(water, block).excited_states.molecule_hash == water.content_hash
    elsewhere = excited_block(water, [excited_state()], molecule_hash="sha256:" + "b" * 64)
    with pytest.raises(ValidationError):
        uv_result_for(water, elsewhere)


def test_a_completed_result_never_shows_states_that_did_not_converge(water):
    with pytest.raises(ValidationError):
        uv_result_for(water, excited_block(water, [excited_state(converged=False)]))


def test_a_failed_job_never_ranks_even_when_it_keeps_its_ground_state_energy(completed_result):
    from helpers import step_failed_result

    from qchem_workbench.core.isomers import result_isomer_input

    kept = step_failed_result(completed_result)
    row = result_isomer_input("job-1", "water", "hf", "def2-svp", kept)
    assert kept.energy_hartree == -76.41888582246563 and kept.keeps_ground_state
    assert (row.energy_hartree, row.elements) == (None, None)


def test_every_uv_vis_methods_paragraph_states_its_broadening_width_and_any_energy_shift(
    uv_result_cam,
):
    for display in (UvVisDisplay(), UvVisDisplay(0.4, 0.15)):
        text = methods_paragraph(uv_result_cam, display)
        assert f"{display.fwhm_ev:g} eV full width at half maximum" in text
        assert (f"{display.shift_ev:+g} eV" in text) == (display.shift_ev != 0)


def test_every_result_states_the_phase_of_each_of_its_calculations(uv_result_cam, uv_result_pcm):
    assert uv_result_cam.phase == "gas" and uv_result_pcm.phase == "gas"
    assert "gas phase" in methods_paragraph(uv_result_cam)
    from qchem_workbench.core.methods_text import set_methods_paragraph

    gas_set = set_methods_paragraph([("water", uv_result_cam, None)])
    assert "all are gas-phase calculations" in gas_set and "gas phase" in gas_set
    pcm_set = set_methods_paragraph([("water", uv_result_pcm, None)])
    assert "the ground-state calculations are gas-phase calculations" in pcm_set
    assert "all are gas-phase calculations" not in pcm_set
    assert "Solvent effects of ethanol" in pcm_set
    assert "ethanol" in methods_paragraph(uv_result_pcm)
    assert uv_result_pcm.excited_states.solvation.solvent == "ethanol"


def test_every_uv_vis_spectrum_exported_states_its_broadening_width_and_any_energy_shift(
        api_env_with_uv_result):
    env, job_id = api_env_with_uv_result
    base = None
    for fwhm, shift, line in ((0.3, 0.0, "# No energy shift"),
                              (0.5, -0.2, "# Uniform energy shift -0.2 eV (an empirical "
                                          "adjustment)")):
        saved = env.client.put(
            f"/api/v1/jobs/{job_id}/uv-vis-annotations", headers=env.auth(),
            json={"bands": [], "trace": None, "fwhm_ev": fwhm, "shift_ev": shift,
                  "axis": "nm", "base_updated_at": base}).json()
        base = saved["updated_at"]
        for fmt in ("csv", "jcamp"):
            text = env.client.get(f"/api/v1/jobs/{job_id}/spectrum", headers=env.auth(),
                                  params={"kind": "uv-vis", "format": fmt}).text
            assert f"FWHM {fwhm:g} eV" in text or f"##$QCW BROADENING={fwhm:g} eV" in text
            assert (line in text) if fmt == "csv" else (f"##$QCW SHIFT={shift:g} eV" in text)


def test_no_uv_vis_file_is_written_for_a_result_without_finished_excited_states(
        completed_result, uv_result_cam):
    import zipfile

    from helpers import step_failed_result

    from qchem_workbench.storage.paper import PaperEntry, paper_zip

    for result in (completed_result, step_failed_result(uv_result_cam)):
        entry = PaperEntry(job_id="job-water", name="water", task="opt", method="hf",
                           basis="def2-svp", result=result)
        archive = paper_zip([entry], set_name=None)
        assert not [n for n in zipfile.ZipFile(archive.file).namelist() if "uv-vis" in n]


def test_a_structure_is_presented_as_a_transition_state_only_with_exactly_one_imaginary_frequency_and_a_stationary_gradient():  # noqa: E501
    from qchem_workbench.core.stationary import classify_stationary_point

    for freqs, stationary, expected in (
        ((-1199.7, 2267.3), True, True),
        ((-1199.7, -30.0), True, False),
        ((-1199.7, 2267.3), False, False),
        ((2267.3,), True, False),
    ):
        assert (classify_stationary_point(freqs, stationary) == "first-order saddle") is expected


def test_thermochemistry_at_a_transition_state_leaves_out_the_imaginary_mode():
    from helpers import ts_result

    r = ts_result(frequencies=(-1199.7, 2267.3, 2902.4), thermochemistry=True)
    assert r.thermochemistry.excluded_imaginary_cm1 == r.vibrations.frequencies_cm1[0] < 0


def test_a_methods_paragraph_never_says_a_transition_state_connects_a_reactant_and_product_by_itself():  # noqa: E501
    from helpers import ts_result

    for irc in (False, True):
        assert "correspond to the reactant and product" not in methods_paragraph(
            ts_result(frequencies=(-1199.7, 2267.3, 2902.4), irc=irc))


def test_a_barrier_is_computed_only_from_jobs_at_the_same_method_basis_set_and_grid_level():
    from helpers import hcn_set, minimum_result

    from qchem_workbench.core.reaction_sets import Choices, barrier_table

    for change in ({"method": "b3lyp-d3bj", "basis": "def2-svp"}, {"basis": "def2-tzvp"}):
        members = hcn_set()
        members[0] = (members[0][0], minimum_result("HCN", -92.8013889099, **change), "HCN",
                      "completed")
        assert barrier_table("s", members, Choices()).rows == ()


def test_a_transition_state_is_described_as_connecting_a_reactant_and_a_product_only_after_an_irc_and_an_end_point_comparison():  # noqa: E501
    from helpers import hcn_set

    from qchem_workbench.core.reaction_sets import Choices, barrier_table

    t = barrier_table("s", hcn_set(irc=False), Choices())
    assert t.connection.verdict == "not checked"
    assert "correspond to the reactant and product" not in t.methods_sentences


def test_every_nmr_method_records_its_source_citations_caveats_and_gpu_evidence():
    for name, m in NMR_METHODS.items():
        assert m.source.strip() and m.notes.strip() and m.gpu_source.strip(), name
        assert all(k in CITATIONS for k in m.citations), name
        assert m.gpu_supported or not m.gpu_enabled, name


def test_every_ground_state_method_either_maps_to_an_nmr_method_or_says_why_not():
    for name, spec in METHODS.items():
        assert (spec.nmr in NMR_METHODS) != bool(spec.nmr_refusal.strip()), name


def test_every_nmr_result_records_the_structure_it_was_computed_at_and_that_is_the_final_structure(
    water,
):
    isos = [330.0, 31.0, 31.0]
    assert nmr_result_for(water, nmr_block(water, isos)).nmr.molecule_hash == water.content_hash
    with pytest.raises(ValidationError):
        nmr_result_for(water, nmr_block(water, isos, molecule_hash="sha256:" + "b" * 64))


def test_a_tms_reference_is_reused_only_at_the_same_level():
    from qchem_workbench.core.nmr_level import level_of_calculation, same_level

    def level(**nmr):
        return level_of_calculation(resolve(CalculationRequest(task=Task.OPT, nmr=nmr)))

    assert same_level(level(), level())
    for change in ({"basis": "pcsseg-1"}, {"method": "pbe0"}, {"grid_level": 4}):
        assert not same_level(level(), level(**change)), change


def _acetone_shifts(tms_level="B3LYP/pcSseg-2 at r2SCAN-3c structures"):
    from qchem_workbench.chem.nmr_equivalence import equivalence_groups
    from qchem_workbench.chem.smiles import molecule_from_smiles
    from qchem_workbench.core.nmr_shifts import TmsConversion, shifts_for

    acetone = molecule_from_smiles("CC(C)=O", name="acetone")
    result = nmr_result_for(acetone, nmr_block(
        acetone, [180.0, 0.0, 180.0, -400.0, 29.9, 29.9, 29.9, 29.9, 29.9, 30.2]))
    tms = TmsConversion(job_id="J-TMS", result_id="R-TMS", level=tms_level, sigma_h_ppm=31.8,
                        sigma_c_ppm=184.0)
    return shifts_for(result, {"H": tms, "C": tms}, equivalence_groups(acetone).groups,
                      job_id="J1")


def test_every_chemical_shift_records_the_conversion_that_produced_it():
    s = _acetone_shifts()
    for a in s.atoms:
        if a.shift_ppm is not None:
            assert a.element in s.conversions


def test_a_shift_is_never_computed_from_a_tms_reference_at_a_different_level():
    with pytest.raises(ValueError):
        _acetone_shifts("PBE0/pcSseg-2 at r2SCAN-3c structures")


def test_every_published_nmr_regression_names_its_source_and_the_program_its_authors_used():
    import tomllib

    from qchem_workbench.core.nmr_regressions import PUBLISHED_REGRESSIONS_FILE

    rows = tomllib.loads(PUBLISHED_REGRESSIONS_FILE.read_text("utf-8")).get("regression", [])
    assert all(r["source"].strip() and r["citation"].strip() and r["program"].strip()
               and "not stated" not in r["program"] for r in rows)


def test_every_shift_shown_is_labelled_as_a_gas_phase_value():
    s = _acetone_shifts()
    assert s.phase == "gas" and any("gas-phase" in n for n in s.notes)


def test_every_nmr_methods_paragraph_states_the_conversion_of_each_nucleus():
    from qchem_workbench.chem.smiles import molecule_from_smiles
    from qchem_workbench.core.nmr_shifts import NmrDisplay, RegressionConversion, TmsConversion

    m = molecule_from_smiles("CC(C)=O", name="acetone")
    result = nmr_result_for(m, nmr_block(m, [30.0] * len(m.elements)))
    tms = TmsConversion(job_id="J", result_id="R", level="B3LYP/pcSseg-2 at r2SCAN-3c structures",
                        sigma_h_ppm=31.8, sigma_c_ppm=184.0)
    reg = RegressionConversion(kind="regression", nucleus="H", slope=-1.05, intercept=31.9,
                               rmsd_ppm=0.1, source="fit")
    assert "tetramethylsilane" in methods_paragraph(
        result, nmr_display=NmrDisplay(conversions={"H": tms, "C": tms}))
    text = methods_paragraph(result, nmr_display=NmrDisplay(conversions={"H": reg, "C": tms}))
    assert "linear regression" in text and "13C chemical shifts were obtained relative to" in text


def test_a_conformer_average_never_weights_a_conformer_twice():
    from nmr_set_cases import GROUPS, TMS_BOTH, two_conformers

    from qchem_workbench.core.nmr_sets import average_candidate

    avg = average_candidate("butanol", two_conformers(0.1, same_structure=True), TMS_BOTH, GROUPS)
    assert sum(r.weight or 0 for r in avg.conformers) == pytest.approx(1.0)
    assert sum(1 for r in avg.conformers if r.weight) == 1


def test_a_saved_script_never_names_the_target_the_actor_or_a_path(water):
    import re

    from conftest import make_provenance

    from qchem_workbench.core.bundle import EngineEnvironment, EngineImage
    from qchem_workbench.core.result import Result
    from qchem_workbench.saved_script import save_as_script

    digest = "sha256:" + "a" * 64
    places = [{"image": EngineImage(reference="/project/private/engine.sif", digest=digest)},
              {"image": EngineImage(reference="registry.private/engine:1", digest=digest)},
              {"image": None, "environment": EngineEnvironment(
                  modules=("private/1.0",), path="/home/private/venv",
                  python="/home/private/venv/bin/python",
                  packages={"pyscf": "2.15.1+private"})}]
    for place in places:
        for device in ("cpu", "gpu"):
            for method in METHODS:
                record = make_provenance(water, task=Task.SINGLE_POINT, method=method).model_copy(
                    update={"target": "private-cluster", "actor": "private-agent", "ecp": {},
                            "device": device, "engine_versions": {"pyscf": "2.15.1+private"},
                            **place})
                result = Result(result_id="r", job_id="j", status="completed", energy_hartree=-1.0,
                                final_molecule=water, scf_converged=True, provenance=record)
                text = save_as_script("water", water, result).text
                assert "private" not in text
                assert not re.search(r"[A-Za-z]:\\\\|/(?:home|project|scratch|users)/", text, re.I)


# Setting up a cluster from its address (docs/decisions.md) ------------------------------------

def _look_without(failing):
    """The proposal for the recorded cluster when every command of the checks in `failing`
    fails."""
    import shlex

    from remote_fakes import discovery_answers, discovery_reply

    from qchem_workbench.remote.discovery import CHECKS, run_check
    from qchem_workbench.remote.proposal import propose

    answers = {k: v for k, v in discovery_answers("slurm-26.05").items()
               if k.split("/")[0] not in failing}
    found = {c.id: run_check(c, lambda command, seconds: discovery_reply(
        answers, shlex.split(command)[2])) for c in CHECKS}
    return found, propose(found)


def test_a_check_that_fails_never_stops_the_look_at_a_cluster():
    from qchem_workbench.remote.discovery import CHECKS

    whole, _ = _look_without(())
    ids = [c.id for c in CHECKS]
    for failing in ids:
        found, proposal = _look_without((failing,))
        assert found[failing].state == "unknown" and found[failing].reason
        assert {k: v for k, v in found.items() if k != failing} == {
            k: v for k, v in whole.items() if k != failing}
        assert all(s.reason for s in proposal.settings)
    _, proposal = _look_without(ids)
    assert all(s.reason for s in proposal.settings)


def test_a_request_with_an_actor_label_never_uses_or_ends_a_cluster_setup(api_setup):
    from conftest import open_setup, setup_body

    env, cluster = api_setup
    agent, base = env.auth("agent-1"), "/api/v1/cluster-setups"
    assert env.client.post(base, json=setup_body(cluster), headers=agent).status_code == 403
    assert env.ctx.remote.hub.broker.pending() == []
    open_setup(env, cluster)
    sent = len(cluster.commands())
    script = env.client.post(f"{base}/hpc/test-script", json={}, headers=agent).json()
    for method, path, body in (
            ("POST", "/connect", None), ("POST", "/check", None), ("POST", "/accept", {}),
            ("POST", "/test", {"script_sha256": script["sha256"]}), ("DELETE", "", None)):
        r = env.client.request(method, f"{base}/hpc{path}", json=body, headers=agent)
        assert r.status_code == 403, path
    assert len(cluster.commands()) == sent and cluster.submitted == []
    assert "hpc" in env.ctx.remote.setups and "hpc" not in env.ctx.manager.targets


def test_a_cluster_test_job_is_never_submitted_with_a_script_the_researcher_did_not_see(
        api_setup):
    from conftest import open_setup

    env, cluster = api_setup
    browser, _ = open_setup(env, cluster)
    base = "/api/v1/cluster-setups/hpc"
    shown = browser.post(f"{base}/test-script", json={}).json()
    r = browser.post(f"{base}/test", json={"settings": {"account": None},
                                           "script_sha256": shown["sha256"]})
    assert r.status_code == 409 and cluster.submitted == []
    r = browser.post(f"{base}/test", json={"script_sha256": shown["sha256"]})
    assert r.status_code == 202 and cluster.submitted == [shown["script"]]
