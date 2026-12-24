import json
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from qchem_workbench.chem.materialise import build_molecules
from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.inputfile import load_job_input
from qchem_workbench.core.result import write_result
from qchem_workbench.validation.jobs import JobRunError, JobSpec, QcwRunner, run_command

DIGEST = "sha256:" + "a" * 64

EXPECTED_INPUT = '''# Written by the qchem-workbench validation suite.
[calculation]
device = "auto"
method = "r2scan-3c"
task = "single-point"

[[molecule]]
name = "ACONF/B_T r2scan-3c"
charge = 0
multiplicity = 1
xyz = """
3
water
O 0.0000000000 0.0000000000 0.1173000000
H 0.0000000000 0.7572000000 -0.4692000000
H 0.0000000000 -0.7572000000 -0.4692000000
"""
'''


def _spec(water):
    return JobSpec.make("gmtkn", "ACONF/B_T r2scan-3c", water, task="single-point",
                        method="r2scan-3c", device="auto")


def test_a_job_input_lists_the_calculation_and_the_molecule_as_inline_xyz(water):
    assert _spec(water).input_toml() == EXPECTED_INPUT


def test_a_job_input_reads_back_through_qcw_as_the_same_molecule(tmp_path, water):
    path = tmp_path / "input.toml"
    path.write_text(_spec(water).input_toml(), encoding="utf-8")
    job = load_job_input(path)
    assert job.calculation.method == "r2scan-3c"
    assert build_molecules(job)[0].content_hash == water.content_hash


def test_a_smiles_job_input_names_the_smiles_string():
    spec = JobSpec.make("a0", "water hf cpu", "O", task="freq", method="hf", device="cpu")
    assert 'smiles = "O"' in spec.input_toml()
    assert "xyz" not in spec.input_toml()


def test_the_job_key_depends_on_the_input_and_the_image_digest(water):
    spec = _spec(water)
    other = JobSpec.make("gmtkn", "ACONF/B_T r2scan-3c", water, task="single-point",
                         method="r2scan-3c", device="cpu")
    assert spec.key(DIGEST) == spec.key(DIGEST)
    assert len(spec.key(DIGEST)) == 20
    assert spec.key(DIGEST) != spec.key("sha256:" + "b" * 64)
    assert spec.key(DIGEST) != other.key(DIGEST)


def no_earlier_jobs(args):
    """`qcw jobs list --json` for a service with no job of an earlier session."""
    return subprocess.CompletedProcess(args, 0, stdout=json.dumps(
        {"schema": "qcw.jobs.v1", "jobs": []}), stderr="")


class FakeQcw:
    """Stands in for `qcw run --json`: writes a result into a new job folder and prints
    qcw.run.v1, or exits with a given code."""

    def __init__(self, result=None, code=0):
        self.result, self.code, self.calls = result, code, []

    def __call__(self, args):
        if args[3:5] == ["jobs", "list"]:  # no job of an earlier session to follow
            return no_earlier_jobs(args)
        self.calls.append(args)
        out = Path(args[args.index("--out") + 1])
        directory = out / "job-0001"
        directory.mkdir(parents=True, exist_ok=True)
        if self.result is not None:
            (directory / OUTPUT_DIR).mkdir(exist_ok=True)
            (directory / OUTPUT_DIR / RESULT_FILE).unlink(missing_ok=True)
            write_result(directory / OUTPUT_DIR / RESULT_FILE, self.result)
        status = "completed" if self.code == 0 else "failed"
        document = {"schema": "qcw.run.v1", "jobs": [{
            "directory": str(directory), "status": status,
            "failure": None if self.code == 0 else {"reason": "scf_not_converged",
                                                    "message": "The SCF did not converge."}}]}
        stdout = json.dumps(document) if self.code in (0, 3) else '{"error": "engine"}'
        return subprocess.CompletedProcess(args, self.code, stdout=stdout, stderr="")


def test_the_runner_calls_the_job_runner_once_and_reuses_the_saved_result(tmp_path, water,
                                                                   make_result):
    qcw = FakeQcw(make_result(-76.4))
    runner = QcwRunner(tmp_path, "qcw-engine:test", DIGEST, command=qcw, log=lambda m: None)
    first = runner.run(_spec(water))
    second = runner.run(_spec(water))
    assert len(qcw.calls) == 1
    assert first.status == second.status == "completed"
    assert second.result.energy_hartree == -76.4
    assert (runner.folder(_spec(water)) / "input.toml").read_text(encoding="utf-8") == \
        EXPECTED_INPUT


def test_the_runner_submits_through_qcw_run_to_the_local_target_without_waiting_for_approval(
        tmp_path, water, make_result):
    qcw = FakeQcw(make_result(-76.4))
    QcwRunner(tmp_path, "qcw-engine:test", DIGEST, command=qcw, log=lambda m: None).run(
        _spec(water))
    args = qcw.calls[0]
    assert args[:4] == [sys.executable, "-m", "qchem_workbench.cli.main", "run"]
    assert args[args.index("--target") + 1] == "local"
    assert args[args.index("--actor") + 1] == "validation-suite"
    assert Path(args[args.index("--out") + 1]) == tmp_path.resolve() / "validation-jobs"
    assert "--no-approval-wait" in args and "--json" in args and "--image" not in args


def test_a_job_whose_provenance_names_another_image_than_the_pinned_one_is_refused(
        tmp_path, water, make_result):
    result = make_result(-76.4)
    other = result.provenance.model_copy(update={"image": result.provenance.image.model_copy(
        update={"digest": "sha256:" + "c" * 64})})
    runner = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(result.model_copy(
        update={"provenance": other})), log=lambda m: None)
    with pytest.raises(JobRunError, match="ran on the engine image sha256:c+, not the pinned"):
        runner.run(_spec(water))


def test_the_runner_hands_its_service_environment_to_the_default_command(tmp_path, water,
                                                                         monkeypatch):
    seen = {}

    def fake_run_command(args, timeout_s, env=None, children=None):
        seen["env"] = env
        raise RuntimeError("stop")

    monkeypatch.setattr("qchem_workbench.validation.jobs.run_command", fake_run_command)
    runner = QcwRunner(tmp_path, "img", DIGEST, log=lambda m: None, env={"QCW_HOME": "x"})
    with pytest.raises(RuntimeError):
        runner.run(_spec(water))
    assert seen["env"] == {"QCW_HOME": "x"}


def test_a_failed_job_is_an_outcome_with_its_failure(tmp_path, water):
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(None, code=3),
                        log=lambda m: None).run(_spec(water))
    assert outcome.status == "failed" and outcome.result is None
    assert outcome.failure["reason"] == "scf_not_converged"


def test_an_engine_that_is_unavailable_stops_the_run_and_caches_nothing(tmp_path, water):
    qcw = FakeQcw(None, code=4)
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None)
    for _ in range(2):
        with pytest.raises(JobRunError, match="exited with code 4"):
            runner.run(_spec(water))
    assert len(qcw.calls) == 2


def test_an_interrupted_qcw_run_interrupts_the_validation_run(tmp_path, water):
    with pytest.raises(KeyboardInterrupt):
        QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(None, code=130),
                  log=lambda m: None).run(_spec(water))


def test_the_runner_records_the_environment_its_results_report(tmp_path, water, make_result):
    runner = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(make_result(-76.4)),
                       log=lambda m: None)
    runner.run(_spec(water))
    assert runner.environment["image"]["digest"] == "sha256:" + "a" * 64
    assert runner.environment["engine_versions"]["pyscf"] == "2.15.1"


def _on_gpu(result, name):
    from qchem_workbench.core.result import GpuInfo

    gpu = GpuInfo(name=name, compute_capability="8.6", total_memory_bytes=8 * 2**30,
                  concurrent_managed_access=False, driver_version=12000, runtime_version=12040)
    provenance = result.provenance.model_copy(update={"gpu": gpu, "gpu_mode": "synchronous"})
    return result.model_copy(update={"provenance": provenance})


def test_the_runner_records_every_gpu_the_jobs_ran_on_and_each_target_once(tmp_path, water,
                                                                           make_result):
    first = _on_gpu(make_result(-76.4), "RTX 3070")
    qcw = FakeQcw(first)
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None)
    runner.run(_spec(water))
    qcw.result = _on_gpu(make_result(-76.5), "A100")
    runner.run(JobSpec.make("gmtkn", "other job", water, task="single-point", method="hf",
                            device="cpu"))
    qcw.result = _on_gpu(make_result(-76.6), "RTX 3070")
    runner.run(JobSpec.make("gmtkn", "third job", water, task="single-point", method="hf",
                            device="gpu"))
    assert [g["name"] for g in runner.environment["gpus"]] == ["RTX 3070", "A100"]
    assert runner.environment["gpu"]["name"] == "RTX 3070"
    assert runner.environment["target"] == "local"


def test_the_runner_records_every_distinct_target(tmp_path, water, make_result):
    result = make_result(-76.4)
    other = result.provenance.model_copy(update={"target": "stub"})
    qcw = FakeQcw(result)
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None)
    runner.run(_spec(water))
    qcw.result = result.model_copy(update={"provenance": other})
    runner.run(JobSpec.make("gmtkn", "other job", water, task="single-point", method="hf",
                            device="cpu"))
    assert runner.environment["target"] == "local, stub"


def test_the_runner_records_each_provisional_setting_with_its_source(tmp_path, water,
                                                                   make_result):
    from qchem_workbench.core.defaults import DEFAULTS

    runner = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(make_result(-76.4)),
                       log=lambda m: None)
    runner.run(_spec(water))
    runner.run(_spec(water))
    found = [p for p in runner.environment["provisional_settings"] if p["setting"] == "basis"]
    assert found == [{"setting": "basis", "value": "def2-tzvp",
                      "source": DEFAULTS["basis"].source, "methods": ["b3lyp-d3bj"]}]


def test_a_resumed_run_that_reuses_every_job_keeps_the_original_compute_times(
        tmp_path, water, make_result):
    from datetime import UTC, datetime

    first = make_result(-76.4)
    provenance = first.provenance.model_copy(update={
        "started_at": datetime(2026, 11, 24, 20, 0, tzinfo=UTC),
        "finished_at": datetime(2026, 11, 24, 20, 30, tzinfo=UTC)})
    result = first.model_copy(update={"provenance": provenance})
    one = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(result), log=lambda m: None)
    one.run(_spec(water))
    two = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(None, code=4),
                    log=lambda m: None)
    two.run(_spec(water))
    assert (one.jobs_run, one.jobs_reused) == (1, 0)
    assert (two.jobs_run, two.jobs_reused) == (0, 1)
    assert two.job_times == one.job_times
    (started, finished), = two.job_times.values()
    assert (finished - started).total_seconds() == 1800


def test_output_that_is_not_json_stops_the_run_and_caches_nothing(tmp_path, water):
    class Garbled(FakeQcw):
        def __call__(self, args):
            proc = super().__call__(args)
            if args[3] == "run":
                proc.stdout = "not json {"
            return proc

    runner = QcwRunner(tmp_path, "img", DIGEST, command=Garbled(None, code=0),
                       log=lambda m: None)
    with pytest.raises(JobRunError, match="not valid JSON"):
        runner.run(_spec(water))
    assert not (runner.folder(_spec(water)) / "qcw-run.json").exists()


def test_a_partly_written_saved_document_is_run_again(tmp_path, water, make_result):
    qcw = FakeQcw(make_result(-76.4))
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None)
    folder = runner.folder(_spec(water))
    folder.mkdir(parents=True)
    (folder / "qcw-run.json").write_text('{"schema": "qcw.run.v1", "jo', encoding="utf-8")
    outcome = runner.run(_spec(water))
    assert len(qcw.calls) == 1
    assert outcome.result.energy_hartree == -76.4


@pytest.mark.parametrize("code", [1, 2, 4])
def test_an_exit_code_that_is_not_a_finished_job_stops_the_run_and_caches_nothing(
        tmp_path, water, code):
    qcw = FakeQcw(None, code=code)
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None)
    with pytest.raises(JobRunError, match=f"exited with code {code}"):
        runner.run(_spec(water))
    assert not (runner.folder(_spec(water)) / "qcw-run.json").exists()


def _runner(tmp_path, qcw, **kw):
    return QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None, **kw)


def _result_file(runner, spec):
    return next((runner.runs_dir / "validation-jobs").rglob("result.json"))


def test_a_saved_job_whose_result_is_missing_is_run_again(tmp_path, water, make_result):
    qcw = FakeQcw(make_result(-76.4))
    runner = _runner(tmp_path, qcw)
    runner.run(_spec(water))
    _result_file(runner, _spec(water)).unlink()
    assert runner.run(_spec(water)).result.energy_hartree == -76.4
    assert len(qcw.calls) == 2


def test_a_saved_job_whose_result_is_corrupt_is_run_again(tmp_path, water, make_result):
    qcw = FakeQcw(make_result(-76.4))
    runner = _runner(tmp_path, qcw)
    runner.run(_spec(water))
    _result_file(runner, _spec(water)).write_text("{broken", encoding="utf-8")
    assert runner.run(_spec(water)).result.energy_hartree == -76.4
    assert len(qcw.calls) == 2


def test_a_saved_job_is_found_again_after_the_runs_folder_moves(tmp_path, water, make_result):
    old = tmp_path / "old"
    _runner(old, FakeQcw(make_result(-76.4))).run(_spec(water))
    new = tmp_path / "new"
    old.rename(new)
    qcw = FakeQcw(make_result(-1.0))
    outcome = _runner(new, qcw).run(_spec(water))
    assert qcw.calls == []
    assert outcome.result.energy_hartree == -76.4
    assert new.resolve() in outcome.directory.parents


def test_a_saved_document_with_an_absolute_directory_is_still_read(tmp_path, water,
                                                                   make_result):
    runner = _runner(tmp_path, FakeQcw(make_result(-76.4)))
    outcome = runner.run(_spec(water))
    path = runner.folder(_spec(water)) / "qcw-run.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["jobs"][0]["directory"] = str(outcome.directory)
    path.write_text(json.dumps(document), encoding="utf-8")
    qcw = FakeQcw(None)
    assert _runner(tmp_path, qcw).run(_spec(water)).result.energy_hartree == -76.4
    assert qcw.calls == []


@pytest.mark.parametrize("text", [
    '{"schema": "qcw.run.v0", "jobs": []}',
    '{"schema": "qcw.run.v1", "jobs": [{"status": "completed"}]}',
    '{"schema": "qcw.run.v1", "jobs": [{"directory": "x", "status": "weird"}]}',
    '[]'])
def test_a_malformed_saved_document_is_run_again(tmp_path, water, make_result, text):
    qcw = FakeQcw(make_result(-76.4))
    runner = _runner(tmp_path, qcw)
    folder = runner.folder(_spec(water))
    folder.mkdir(parents=True)
    (folder / "qcw-run.json").write_text(text, encoding="utf-8")
    assert runner.run(_spec(water)).status == "completed"
    assert len(qcw.calls) == 1


def test_a_failed_outcome_is_reused_unless_retry_failed_is_set(tmp_path, water):
    qcw = FakeQcw(None, code=3)
    _runner(tmp_path, qcw).run(_spec(water))
    again = _runner(tmp_path, qcw).run(_spec(water))
    assert again.status == "failed" and again.failure["reason"] == "scf_not_converged"
    assert len(qcw.calls) == 1
    _runner(tmp_path, qcw, retry_failed=True).run(_spec(water))
    assert len(qcw.calls) == 2


def test_retry_failed_with_reasons_runs_again_only_the_jobs_that_failed_for_them(tmp_path,
                                                                                 water):
    qcw = FakeQcw(None, code=3)  # fails with scf_not_converged
    _runner(tmp_path, qcw).run(_spec(water))
    other = _runner(tmp_path, qcw, retry_failed=frozenset({"scheduler_time_limit"}))
    assert other.run(_spec(water)).failure["reason"] == "scf_not_converged"
    assert len(qcw.calls) == 1
    _runner(tmp_path, qcw, retry_failed=frozenset({"scf_not_converged"})).run(_spec(water))
    assert len(qcw.calls) == 2


def test_a_different_image_digest_runs_the_job_again(tmp_path, water, make_result):
    result = make_result(-76.4)
    other = result.provenance.model_copy(update={"image": result.provenance.image.model_copy(
        update={"digest": "sha256:" + "b" * 64})})
    qcw = FakeQcw(result)
    QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None).run(_spec(water))
    qcw.result = result.model_copy(update={"provenance": other})
    QcwRunner(tmp_path, "img", "sha256:" + "b" * 64, command=qcw,
              log=lambda m: None).run(_spec(water))
    assert len(qcw.calls) == 2


def test_a_non_finite_setting_is_refused_with_its_name(water):
    spec = JobSpec.make("a0", "x", water, task="single-point", conv_tol=float("nan"))
    with pytest.raises(ValueError, match="conv_tol"):
        spec.input_toml()


CHILD = textwrap.dedent("""
    import signal, sys, time
    def stop(*a):
        print("cancelled", flush=True)
        sys.exit(130)
    signal.signal(signal.SIGINT, stop)
    if hasattr(signal, "SIGBREAK"):
        signal.signal(signal.SIGBREAK, stop)
    print("started", flush=True)
    for _ in range(int({sleep} * 10)):
        time.sleep(0.1)
""")


def _child(tmp_path, sleep):
    script = tmp_path / "child.py"
    script.write_text(CHILD.format(sleep=sleep), encoding="utf-8")
    return [sys.executable, str(script)]


def test_run_command_interrupts_a_child_that_passes_its_timeout(tmp_path):
    marker = tmp_path / "marker"
    script = tmp_path / "marking.py"
    script.write_text(
        "import signal, sys, time, pathlib\n"
        "def stop(*a):\n"
        f"    pathlib.Path({str(marker)!r}).write_text('cancelled')\n"
        "    sys.exit(130)\n"
        "signal.signal(signal.SIGINT, stop)\n"
        "if hasattr(signal, 'SIGBREAK'):\n"
        "    signal.signal(signal.SIGBREAK, stop)\n"
        "print('up', flush=True)\n"
        "for _ in range(300):\n"
        "    time.sleep(0.1)\n", encoding="utf-8")
    with pytest.raises(subprocess.TimeoutExpired):
        run_command([sys.executable, str(script)], timeout_s=1.5, grace_s=10)
    assert marker.read_text() == "cancelled"


def test_run_command_kills_a_child_that_ignores_the_interrupt(tmp_path):
    script = tmp_path / "stubborn.py"
    script.write_text("import signal, time\n"
                      "signal.signal(signal.SIGINT, signal.SIG_IGN)\n"
                      "if hasattr(signal, 'SIGBREAK'):\n"
                      "    signal.signal(signal.SIGBREAK, signal.SIG_IGN)\n"
                      "print('up', flush=True)\ntime.sleep(30)\n", encoding="utf-8")
    with pytest.raises(subprocess.TimeoutExpired):
        run_command([sys.executable, str(script)], timeout_s=1.5, grace_s=0.5)


def test_run_command_returns_the_output_and_code_of_a_child_that_finishes(tmp_path):
    proc = run_command(_child(tmp_path, 0), timeout_s=30)
    assert proc.returncode == 0 and proc.stdout.strip() == "started"


def test_a_job_that_passes_its_timeout_is_a_run_error_naming_the_job(tmp_path, water):
    def slow(args):
        raise subprocess.TimeoutExpired(args, 1)

    runner = QcwRunner(tmp_path, "img", DIGEST, command=slow, log=lambda m: None,
                       timeout_s=1)
    with pytest.raises(JobRunError, match="ACONF/B_T r2scan-3c.*timeout of 1 s"):
        runner.run(_spec(water))


def _device_spec(water, device):
    return JobSpec.make("uv-vis-a0", f"water b3lyp gas {device}", water, task="single-point",
                        method="b3lyp", device=device)


def test_the_runner_submits_to_the_target_it_was_given(tmp_path, water, make_result):
    qcw = FakeQcw(make_result(-76.4))
    QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None,
              target="cluster").run(_spec(water))
    assert qcw.calls[0][qcw.calls[0].index("--target") + 1] == "cluster"


def test_with_devices_cpu_a_gpu_job_is_not_run_and_reads_as_failed_with_reason_not_run(
        tmp_path, water, make_result):
    qcw = FakeQcw(make_result(-76.4))
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None,
                       devices=frozenset({"cpu"}))
    gpu = runner.run(_device_spec(water, "gpu"))
    cpu = runner.run(_device_spec(water, "cpu"))
    assert [c[c.index("run") + 1] for c in qcw.calls] == [
        str(runner.folder(_device_spec(water, "cpu")) / "input.toml")]
    assert gpu.status == "failed" and gpu.result is None
    assert gpu.failure["reason"] == "not-run"
    assert cpu.status == "completed"
    assert runner.not_run == {"uv-vis-a0 water b3lyp gas gpu"}
    assert (runner.jobs_run, runner.jobs_reused) == (1, 0)
    assert not runner.folder(_device_spec(water, "gpu")).exists()


def test_with_devices_cpu_a_saved_gpu_outcome_from_an_earlier_run_is_still_used(
        tmp_path, water, make_result):
    QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(make_result(-76.4)),
              log=lambda m: None).run(_device_spec(water, "gpu"))
    qcw = FakeQcw(make_result(-1.0))
    runner = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None,
                       devices=frozenset({"cpu"}))
    outcome = runner.run(_device_spec(water, "gpu"))
    assert outcome.status == "completed" and outcome.result.energy_hartree == -76.4
    assert qcw.calls == [] and runner.not_run == set()


def test_with_devices_cpu_a_job_that_names_no_device_runs(tmp_path, water, make_result):
    qcw = FakeQcw(make_result(-76.4))
    spec = JobSpec.make("a0", "water hf", water, task="single-point", method="hf")
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=qcw, log=lambda m: None,
                        devices=frozenset({"cpu"})).run(spec)
    assert outcome.status == "completed" and len(qcw.calls) == 1


class FakeService:
    """Stands in for `qcw jobs list`, `qcw jobs wait` and `qcw run`: ``jobs`` are the service's
    jobs, and `jobs wait` ends each named one as finished with ``result`` in its folder."""

    def __init__(self, tmp_path, jobs, result):
        self.tmp_path, self.jobs, self.result, self.calls = tmp_path, jobs, result, []

    def __call__(self, args):
        words = args[3:]
        self.calls.append(words[:2])
        if words[:2] == ["jobs", "list"]:
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(
                {"schema": "qcw.jobs.v1", "jobs": self.jobs}), stderr="")
        if words[:2] == ["jobs", "wait"]:
            job = next(j for j in self.jobs if j["job_id"] == words[2])
            self._finish(job)
            return subprocess.CompletedProcess(args, 0, stdout=json.dumps(
                {"schema": "qcw.wait.v1", "jobs": [job], "timed_out": False}), stderr="")
        raise AssertionError(f"unexpected qcw {words[:2]}")

    def _finish(self, job):
        out = Path(job["bundle_dir"]) / OUTPUT_DIR
        out.mkdir(parents=True, exist_ok=True)
        write_result(out / RESULT_FILE, self.result)
        job.update(state="finished", outcome="completed")


def _service_job(runs, label, state, job_id="j1", folder="validation-jobs", digest=None,
                 calculation=None):
    """A job the service lists; its record holds ``calculation``, by default the resolved
    input of _spec."""
    if calculation is None:
        calculation = _resolved(task="single-point", method="r2scan-3c", device="auto")
    bundle = runs.resolve() / folder / "jobs" / job_id / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    if calculation:
        (bundle.parent / "job.json").write_text(json.dumps({"calculation": calculation}),
                                                encoding="utf-8")
    if digest is not None:
        (bundle / "bundle.json").write_text(json.dumps(
            {"image": {"reference": "img", "digest": digest}}), encoding="utf-8")
    return {"job_id": job_id, "name": label, "state": state, "outcome": None,
            "actor": "validation-suite", "bundle_dir": str(bundle), "failure": None}


def test_a_job_an_earlier_session_left_running_is_followed_and_not_submitted_again(
        tmp_path, water, make_result):
    spec = _spec(water)
    service = FakeService(tmp_path, [_service_job(tmp_path, spec.label, "running")],
                          make_result(-76.4))
    runner = QcwRunner(tmp_path, "img", DIGEST, command=service, log=lambda m: None)
    outcome = runner.run(spec)
    assert service.calls == [["jobs", "list"], ["jobs", "wait"]]
    assert outcome.status == "completed" and outcome.result.energy_hartree == -76.4
    assert runner.run(spec).result.energy_hartree == -76.4  # saved, so reused
    assert service.calls == [["jobs", "list"], ["jobs", "wait"]]


def test_a_job_an_earlier_session_saw_finish_but_did_not_save_is_used_without_running(
        tmp_path, water, make_result):
    spec = _spec(water)
    job = _service_job(tmp_path, spec.label, "running")
    service = FakeService(tmp_path, [job], make_result(-76.4))
    service._finish(job)
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=service,
                        log=lambda m: None).run(spec)
    assert service.calls == [["jobs", "list"]]
    assert outcome.status == "completed"


@pytest.mark.parametrize("state,folder", [("cancelled", "validation-jobs"),
                                          ("running", "another-project")])
def test_a_cancelled_job_or_one_of_another_runs_folder_is_not_followed(
        tmp_path, water, make_result, state, folder):
    spec = _spec(water)
    service = FakeService(tmp_path, [_service_job(tmp_path, spec.label, state, folder=folder)],
                          make_result(-1.0))
    submitted = FakeQcw(make_result(-76.4))

    def command(args):
        if args[3] == "run":
            return submitted(args)
        return service(args)
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=command, log=lambda m: None).run(spec)
    assert len(submitted.calls) == 1 and outcome.result.energy_hartree == -76.4


def test_a_job_of_an_earlier_session_on_another_engine_image_is_not_followed(
        tmp_path, water, make_result):
    spec = _spec(water)
    other_image = _service_job(tmp_path, spec.label, "finished", digest="sha256:" + "c" * 64)
    service = FakeService(tmp_path, [other_image], make_result(-1.0))
    submitted = FakeQcw(make_result(-76.4))

    def command(args):
        if args[3] == "run":
            return submitted(args)
        return service(args)
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=command, log=lambda m: None).run(spec)
    assert len(submitted.calls) == 1 and outcome.result.energy_hartree == -76.4


def test_a_job_whose_result_names_another_image_is_never_saved(tmp_path, water, make_result):
    result = make_result(-76.4)
    other = result.provenance.model_copy(update={"image": result.provenance.image.model_copy(
        update={"digest": "sha256:" + "c" * 64})})
    runner = QcwRunner(tmp_path, "img", DIGEST, command=FakeQcw(result.model_copy(
        update={"provenance": other})), log=lambda m: None)
    with pytest.raises(JobRunError, match="not the pinned"):
        runner.run(_spec(water))
    assert not (runner.folder(_spec(water)) / "qcw-run.json").exists()


def _resolved(**settings):
    """A job record's resolved calculation, as the service writes it in job.json."""
    task = settings.pop("task")
    return {"task": task, "settings": {k: {"value": v, "origin": "user"}
                                       for k, v in settings.items()}}


def test_an_earlier_job_of_the_same_name_but_another_input_is_not_followed(
        tmp_path, water, make_result):
    spec = _spec(water)  # r2scan-3c single point on device auto
    other = _service_job(tmp_path, spec.label, "finished", calculation=_resolved(
        task="single-point", method="b3lyp-d3bj", device="auto"))
    service = FakeService(tmp_path, [other], make_result(-1.0))
    submitted = FakeQcw(make_result(-76.4))

    def command(args):
        if args[3] == "run":
            return submitted(args)
        return service(args)
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=command, log=lambda m: None).run(spec)
    assert len(submitted.calls) == 1 and outcome.result.energy_hartree == -76.4


def test_an_earlier_job_whose_recorded_input_matches_is_followed(tmp_path, water, make_result):
    spec = _spec(water)
    same = _service_job(tmp_path, spec.label, "running", calculation=_resolved(
        task="single-point", method="r2scan-3c", device="auto"))
    service = FakeService(tmp_path, [same], make_result(-76.4))
    outcome = QcwRunner(tmp_path, "img", DIGEST, command=service,
                        log=lambda m: None).run(spec)
    assert service.calls == [["jobs", "list"], ["jobs", "wait"]]
    assert outcome.status == "completed"
