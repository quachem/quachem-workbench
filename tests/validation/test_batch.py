import json
from dataclasses import replace
from pathlib import Path

import pytest
from helpers import nmr_block, nmr_result_for

from qchem_workbench.core.molecule import Molecule
from qchem_workbench.validation import batch
from qchem_workbench.validation.__main__ import main
from qchem_workbench.validation.fetch import Fetcher
from qchem_workbench.validation.jobs import JobSpec
from qchem_workbench.validation.profiles import PROFILES

# The smoke profile's NMR tier A0 only (one molecule, one method); tier C has tests of its own.
SMOKE = replace(PROFILES["smoke"], nmr_c_compounds=())


def _plan(tmp_path):
    return batch.plan(SMOKE, Fetcher(tmp_path / "cache"), ("nmr",), tmp_path / "runs")


def _save(folder: Path, shieldings: list[float], device: str) -> None:
    """Write a completed outcome with an NMR block for the molecule the planned job holds."""
    spec = batch.read_spec(folder)
    block = nmr_block(spec.molecule, shieldings).model_copy(update={"device": device})
    result = nmr_result_for(spec.molecule, block)
    result = result.model_copy(update={"provenance": result.provenance.model_copy(
        update={"device": device})})
    out = folder / "bundle" / "output"
    out.mkdir(parents=True)
    (out / "result.json").write_text(result.model_dump_json(), encoding="utf-8")
    (folder / batch.OUTCOME_FILE).write_text(json.dumps(
        {"status": "completed", "result": "bundle/output/result.json", "failure": None}),
        encoding="utf-8")


def test_plan_lists_the_smoke_nmr_jobs_one_on_the_cpu_and_one_on_the_gpu(tmp_path):
    document = _plan(tmp_path)
    assert [(j["label"], j["device"]) for j in document["to_do"]] == [
        ("methane b3lyp cpu", "cpu"), ("methane b3lyp gpu", "gpu")]
    runs = tmp_path / "runs"
    assert len((runs / "todo-cpu.txt").read_text().split()) == 1
    assert len((runs / "todo-gpu.txt").read_text().split()) == 1


def test_a_planned_job_holds_fixed_coordinates_and_not_the_smiles(tmp_path):
    _plan(tmp_path)
    [key] = (tmp_path / "runs" / "todo-cpu.txt").read_text().split()
    text = (tmp_path / "runs" / "jobs" / key / "input.toml").read_text()
    assert "smiles" not in text and 'xyz = """\n5\n' in text


def test_planning_again_keeps_the_structure_a_job_was_first_given(tmp_path):
    _plan(tmp_path)
    [key] = (tmp_path / "runs" / "todo-cpu.txt").read_text().split()
    path = tmp_path / "runs" / "jobs" / key / "input.toml"
    path.write_text(path.read_text().replace("methane b3lyp cpu", "kept"), encoding="utf-8")
    _plan(tmp_path)
    assert "kept" in path.read_text()


def test_both_devices_of_a_molecule_get_the_same_coordinates(tmp_path):
    _plan(tmp_path)
    runs = tmp_path / "runs"
    [cpu] = (runs / "todo-cpu.txt").read_text().split()
    [gpu] = (runs / "todo-gpu.txt").read_text().split()
    a, b = (batch.read_spec(runs / "jobs" / k).molecule for k in (cpu, gpu))
    assert a.coordinates_angstrom == b.coordinates_angstrom


def test_a_job_with_an_outcome_leaves_the_to_do_list(tmp_path):
    _plan(tmp_path)
    runs = tmp_path / "runs"
    [key] = (runs / "todo-cpu.txt").read_text().split()
    _save(runs / "jobs" / key, [195.5610] + [31.4320] * 4, "cpu")
    document = _plan(tmp_path)
    assert document["done"] == 1
    assert (runs / "todo-cpu.txt").read_text() == ""


def test_gather_compares_the_saved_cpu_and_gpu_shieldings(tmp_path):
    _plan(tmp_path)
    runs = tmp_path / "runs"
    for device, values in (("cpu", [195.5610] + [31.4320] * 4),
                           ("gpu", [195.5612] + [31.4318] * 4)):
        [key] = (runs / f"todo-{device}.txt").read_text().split()
        _save(runs / "jobs" / key, values, device)
    results = batch.gather(SMOKE, Fetcher(tmp_path / "cache"), ("nmr",), runs)
    [row] = results["tiers"]["nmr"]["a0"]["rows"]
    assert row["passed"] is True
    assert row["max_difference_ppm"] == pytest.approx(2e-4, abs=1e-12)
    assert results["batch"] == {"jobs_done": 2, "jobs_not_run": 0}


def test_gather_reports_a_job_without_an_outcome_as_not_run(tmp_path):
    _plan(tmp_path)
    results = batch.gather(SMOKE, Fetcher(tmp_path / "cache"), ("nmr",), tmp_path / "runs")
    [row] = results["tiers"]["nmr"]["a0"]["rows"]
    assert row["passed"] is False and "the cpu job has not run yet" in row["problem"]


def test_an_array_task_takes_its_slice_of_the_to_do_list(tmp_path):
    todo = tmp_path / "todo.txt"
    todo.write_text("a\nb\nc\nd\ne\n")
    assert batch.todo_keys(tmp_path, todo, 1, 2) == ["c", "d"]
    assert batch.todo_keys(tmp_path, todo, 2, 2) == ["e"]
    assert batch.todo_keys(tmp_path, todo, None, 2) == ["a", "b", "c", "d", "e"]


class _Engine:
    def __init__(self):
        self.ran = []

    def run(self, folder, spec, log):
        self.ran.append(spec.label)
        return {"status": "failed", "result": None,
                "failure": {"reason": "scf_not_converged", "message": "no"}}


def test_run_jobs_saves_each_outcome_and_skips_a_failed_job_unless_asked(tmp_path):
    _plan(tmp_path)
    runs = tmp_path / "runs"
    keys = (runs / "todo-cpu.txt").read_text().split()
    engine = _Engine()
    assert batch.run_jobs(runs, keys, engine, log=lambda _: None) == 1
    assert batch.run_jobs(runs, keys, engine, log=lambda _: None) == 1
    assert batch.run_jobs(runs, keys, engine, retry_failed=True, log=lambda _: None) == 1
    assert engine.ran == ["methane b3lyp cpu", "methane b3lyp cpu"]
    saved = json.loads((runs / "jobs" / keys[0] / "outcome.json").read_text())
    assert saved["failure"]["reason"] == "scf_not_converged"


def test_a_spec_read_back_from_its_folder_writes_the_same_input(tmp_path):
    molecule = Molecule(name="h2", elements=["H", "H"],
                        coordinates_angstrom=[[0.0, 0.0, 0.0], [0.0, 0.0, 0.74]])
    spec = JobSpec.make("nmr", "h2", molecule, nmr={"method": "b3lyp"},
                        task="single-point", method="hf", basis="pcsseg-1")
    folder = tmp_path / "job"
    batch.write_job(folder, spec)
    assert batch.read_spec(folder).input_toml() == spec.input_toml()


def test_a_planned_uv_vis_job_keeps_its_settings_and_its_device(tmp_path):
    water = Molecule.from_xyz("3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692\n")
    spec = JobSpec.make("uv-vis", "water gpu", water, task="single-point", device="gpu",
                        uv_vis={"method": "b3lyp", "states": 5})
    folder = tmp_path / batch.batch_key(spec)
    batch.write_job(folder, spec)
    planned = batch.read_spec(folder)
    assert dict(planned.uv_vis) == {"method": "b3lyp", "states": 5}
    assert (planned.device, planned.nmr) == ("gpu", None)


def test_plan_takes_the_uv_vis_tier_options_of_run(tmp_path, monkeypatch):
    seen = {}
    monkeypatch.setattr(batch, "plan", lambda profile, *_, **__: seen.update(profile=profile) or {
        "done": 0, "to_do": []})
    assert main(["plan", "--profile", "workstation", "--tiers", "uv-vis", "--uv-vis-a-only",
                 "--runs", str(tmp_path)]) == 0
    assert (seen["profile"].name, seen["profile"].uv_vis_b, seen["profile"].uv_vis_c) == (
        "workstation-a-only", (), ())


@pytest.mark.parametrize("command", ["plan", "gather"])
def test_plan_and_gather_hand_the_uv_vis_device_to_the_suite(tmp_path, monkeypatch, command):
    seen = {}

    def stop(*_, uv_vis_device=None, **__):
        seen.update(device=uv_vis_device)
        raise SystemExit(0)

    monkeypatch.setattr(batch, command, stop)
    with pytest.raises(SystemExit):
        main([command, "--profile", "workstation", "--tiers", "uv-vis", "--uv-vis-tiers", "b",
              "--uv-vis-device", "cpu", "--runs", str(tmp_path)])
    assert seen == {"device": "cpu"}


def test_the_command_line_plans_and_gathers_with_exit_code_3_for_jobs_not_run(tmp_path, capsys,
                                                                             monkeypatch):
    monkeypatch.setitem(PROFILES, "smoke", SMOKE)
    runs, cache = str(tmp_path / "runs"), str(tmp_path / "cache")
    assert main(["plan", "--profile", "smoke", "--tiers", "nmr", "--runs", runs,
                 "--cache", cache]) == 0
    assert "1 CPU jobs" in capsys.readouterr().out
    assert main(["gather", "--profile", "smoke", "--tiers", "nmr", "--runs", runs,
                 "--cache", cache]) == 3
    assert (tmp_path / "runs" / "results-smoke.json").is_file()


def test_a_host_run_writes_a_bundle_for_this_environment_and_saves_the_runner_result(
        tmp_path, monkeypatch):
    from qchem_workbench.core.bundle import JobBundle

    _plan(tmp_path)
    runs = tmp_path / "runs"
    [key] = (runs / "todo-cpu.txt").read_text().split()
    seen = {}

    def fake_runner(args, env, **_):
        bundle_dir = Path(args[-1])
        bundle = JobBundle.read(bundle_dir)
        seen.update(env_path=env["QCW_ENVIRONMENT_PATH"], threads=env["OMP_NUM_THREADS"],
                    device=bundle.calculation.value("device"),
                    nmr=bundle.calculation.nmr["method"].value,
                    environment=bundle.environment.path)
        block = nmr_block(bundle.molecule, [195.0] + [31.0] * 4)
        out = bundle_dir / "output"
        out.mkdir()
        (out / "result.json").write_text(nmr_result_for(bundle.molecule, block)
                                         .model_dump_json(), encoding="utf-8")
        return type("Done", (), {"returncode": 0, "stdout": ""})()

    monkeypatch.setattr(batch.subprocess, "run", fake_runner)
    monkeypatch.setenv("SLURM_CPUS_PER_TASK", "8")
    monkeypatch.delenv("OMP_NUM_THREADS", raising=False)
    assert batch.run_jobs(runs, [key], log=lambda _: None) == 0
    import sys
    assert seen == {"env_path": sys.prefix, "threads": "8", "device": "cpu", "nmr": "b3lyp",
                    "environment": sys.prefix}
    saved = json.loads((runs / "jobs" / key / "outcome.json").read_text())
    assert saved == {"status": "completed", "result": "bundle/output/result.json",
                     "failure": None}


def test_tier_c_single_points_are_planned_once_their_optimisations_have_outcomes(tmp_path):
    profile = replace(PROFILES["smoke"], nmr_a0_methods=(), nmr_c_compounds=("acetone",),
                      nmr_c_levels=(("b3lyp", "pcsseg-2"), ("pbe0", "pcsseg-2")))
    runs = tmp_path / "runs"
    first = batch.plan(profile, Fetcher(tmp_path / "cache"), ("nmr",), runs)
    assert [j["label"] for j in first["to_do"]] == ["tms b3lyp/pcsseg-2 opt",
                                                     "acetone b3lyp/pcsseg-2 opt"]
    for job in first["to_do"]:
        folder = runs / "jobs" / job["key"]
        _save(folder, [30.0] * len(batch.read_spec(folder).molecule.elements), "cpu")
    second = batch.plan(profile, Fetcher(tmp_path / "cache"), ("nmr",), runs)
    assert [j["label"] for j in second["to_do"]] == ["tms pbe0/pcsseg-2 single-point",
                                                      "acetone pbe0/pcsseg-2 single-point"]
    assert second["done"] == 2


COMMIT = "4eee5a430fb47eca5962f36fdcaf75c2b87e7ede"


def _save_in_environment(folder: Path, device: str, commits: dict, path="/cluster/env"):
    from qchem_workbench.core.bundle import EngineEnvironment

    _save(folder, [195.0] + [31.0] * 4, device)
    result_path = folder / "bundle" / "output" / "result.json"
    from qchem_workbench.core.result import read_result

    result = read_result(result_path)
    provenance = result.provenance.model_copy(update={
        "image": None, "environment": EngineEnvironment(path=path), "engine_commits": commits})
    result_path.write_text(result.model_copy(update={"provenance": provenance})
                           .model_dump_json(), encoding="utf-8")


def _two_saved(tmp_path, cpu_commits, gpu_commits, gpu_path="/cluster/env"):
    _plan(tmp_path)
    runs = tmp_path / "runs"
    [cpu] = (runs / "todo-cpu.txt").read_text().split()
    [gpu] = (runs / "todo-gpu.txt").read_text().split()
    _save_in_environment(runs / "jobs" / cpu, "cpu", cpu_commits)
    _save_in_environment(runs / "jobs" / gpu, "gpu", gpu_commits, gpu_path)
    return runs, cpu, gpu


SUPPLIED = batch.SuppliedCommit("pyscf-properties", COMMIT, "/cluster/env",
                                "direct_url.json of the environment, read 2026-12-24")


def test_a_supplied_commit_fills_in_results_from_its_environment_and_is_recorded(tmp_path):
    runs, cpu, _ = _two_saved(tmp_path, {}, {}, gpu_path="/other/env")
    runner = batch.BatchRunner(runs, SUPPLIED)
    outcome = runner._supply(cpu, batch.read_outcome(runs / "jobs" / cpu))
    assert outcome.result.provenance.engine_commits == {"pyscf-properties": COMMIT}
    results = batch.gather(SMOKE, Fetcher(tmp_path / "cache"), ("nmr",), runs, SUPPLIED)
    assert results["batch"]["supplied_commit"]["jobs"] == 1  # the other environment's job not


def test_a_supplied_commit_never_replaces_a_recorded_one(tmp_path):
    other = "0123456789abcdef0123456789abcdef01234567"
    runs, cpu, _ = _two_saved(tmp_path, {"pyscf-properties": other}, {})
    runner = batch.BatchRunner(runs, SUPPLIED)
    outcome = runner._supply(cpu, batch.read_outcome(runs / "jobs" / cpu))
    assert outcome.result.provenance.engine_commits == {"pyscf-properties": other}


def test_a_supplied_commit_must_be_a_full_commit_with_its_source():
    with pytest.raises(ValueError, match="40 lower-case"):
        batch.SuppliedCommit("pyscf-properties", "4eee5a43", "/env", "somewhere")
    with pytest.raises(ValueError, match="where the supplied commit was read"):
        batch.SuppliedCommit("pyscf-properties", COMMIT, "/env", " ")


def test_a_later_workbench_version_still_finds_the_jobs_its_runs_folder_was_planned_with(
        tmp_path, monkeypatch):
    _plan(tmp_path)
    runs = tmp_path / "runs"
    [key] = (runs / "todo-cpu.txt").read_text().split()
    _save(runs / "jobs" / key, [195.0] + [31.0] * 4, "cpu")
    monkeypatch.setattr("qchem_workbench.validation.jobs.__version__", "99.0.0")
    document = _plan(tmp_path)
    assert document["done"] == 1 and document["workbench_version"] != "99.0.0"
