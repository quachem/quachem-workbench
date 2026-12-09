import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest

from qchem_workbench.core.bundle import EngineImage, JobBundle
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.molecule import Molecule
from qchem_workbench.core.script import ScriptRequest, resolve_script
from qchem_workbench.executors.base import (
    Allocation,
    Capacity,
    EngineUnavailable,
    ExecutionState,
    Submission,
    SubmissionFailed,
)
from qchem_workbench.executors.local import LocalDockerExecutor, default_run_as


class FakeDocker:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, args):
        self.calls.append(args)
        is_setup = args[1] == "run" and "--entrypoint" in args and "sh" in args
        if is_setup:
            resp = self.responses.get("setup", ("", 0))
        else:
            resp = self.responses.get((args[1], args[2]) if len(args) > 2 else None,
                                      self.responses.get(args[1], ("", 0)))
        out, code = resp[0], resp[1]
        err = resp[2] if len(resp) > 2 else ""
        if callable(out):
            out = out()
        return subprocess.CompletedProcess(args, code, stdout=out, stderr=err)

    def ran_all(self, verb):
        return [c for c in self.calls if c[1] == verb]

    def ran(self, verb):
        """The calls of one verb, without the kernel cache setup container."""
        return [c for c in self.ran_all(verb) if "--entrypoint" not in c or "sh" not in c]


DIGEST = "sha256:" + "a" * 64


def _inspect_ok():
    return FakeDocker({"image": (DIGEST + "\n", 0)})


def test_run_command_is_exactly_the_documented_docker_invocation_with_gpus(tmp_path):
    ex = LocalDockerExecutor("qcw-engine:0.1.0", gpus=True, cpus=8, run_as=None,
                             command_runner=_inspect_ok())
    assert ex.build_run_command(tmp_path, "qcw-job", gpus=True, job_id="job-1") == [
        "docker", "run", "-d", "--name", "qcw-job", "--network", "none",
        "--label", "qcw.job_id=job-1",
        "--label", "qcw.cpus=8",
        "--label", "qcw.gpu_device=all",
        "-v", f"{tmp_path.resolve()}:/bundle",
        "-v", "qcw-cupy-cache:/cache",
        "--cpus", "8",
        "-e", "OMP_NUM_THREADS=8",
        "-e", "QCW_IMAGE_REFERENCE=qcw-engine:0.1.0",
        "-e", f"QCW_IMAGE_DIGEST={DIGEST}",
        "--gpus", "all",
        DIGEST, "/bundle",
    ]


def test_run_command_runs_as_the_given_user(tmp_path):
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as="1000:1000",
                             command_runner=_inspect_ok())
    cmd = ex.build_run_command(tmp_path, "n", gpus=False)
    assert cmd[cmd.index("--user") + 1] == "1000:1000"


def test_the_container_runs_as_the_host_user_only_on_linux(monkeypatch):
    monkeypatch.setattr(os, "getuid", lambda: 1000, raising=False)
    monkeypatch.setattr(os, "getgid", lambda: 1001, raising=False)
    assert default_run_as("linux") == "1000:1001"
    assert default_run_as("win32") is None
    assert default_run_as("darwin") is None


def test_run_command_omits_gpus_without_an_nvidia_gpu(tmp_path):
    ex = LocalDockerExecutor("img", gpus=False, cpus=4, command_runner=_inspect_ok())
    assert "--gpus" not in ex.build_run_command(tmp_path, "n", gpus=False)


def test_digest_is_looked_up_with_docker_image_inspect_of_the_image_reference(tmp_path):
    fake = _inspect_ok()
    LocalDockerExecutor("img:1", gpus=False, cpus=1,
                        command_runner=fake).build_run_command(tmp_path, "n", gpus=False)
    assert fake.calls[0] == ["docker", "image", "inspect", "--format", "{{.Id}}", "img:1"]


def test_run_command_for_a_missing_image_names_the_image(tmp_path):
    ex = LocalDockerExecutor("img:1", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": ("", 1, "No such image")}))
    with pytest.raises(EngineUnavailable, match="img:1"):
        ex.build_run_command(tmp_path, "n", gpus=False)


def test_empty_image_id_raises_engine_unavailable(tmp_path):
    ex = LocalDockerExecutor("img:1", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": ("\n", 0)}))
    with pytest.raises(EngineUnavailable, match="img:1"):
        ex.build_run_command(tmp_path, "n", gpus=False)


def test_submit_with_a_missing_image_never_runs_docker_run(tmp_path):
    fake = FakeDocker({"image": ("", 1, "No such image")})
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=fake)
    with pytest.raises(EngineUnavailable, match="img"):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran("run") == [] and fake.ran("rm") == []


@pytest.mark.parametrize("inspect_output, expected", [
    ("created 0", ExecutionState.QUEUED),
    ("running 0", ExecutionState.RUNNING),
    ("exited 0", ExecutionState.COMPLETED),
    ("exited 2", ExecutionState.COMPLETED),
    ("exited 139", ExecutionState.FAILED),
])
def test_container_state_maps_to_execution_state(inspect_output, expected):
    ex = LocalDockerExecutor("img", gpus=False, cpus=1,
                             command_runner=FakeDocker({"inspect": (inspect_output, 0)}))
    assert ex.status(Submission(job_id="j", handle="qcw-j")) == expected


def test_missing_image_raises_engine_unavailable_with_the_build_command():
    ex = LocalDockerExecutor("qcw-engine:0.1.0", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": ("", 1)}))
    with pytest.raises(EngineUnavailable, match="qcw engine build"):
        ex.image_reference()


def test_image_reference_records_the_image_id_as_digest():
    ex = LocalDockerExecutor("img", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": (DIGEST + "\n", 0)}))
    ref = ex.image_reference()
    assert ref.reference == "img" and ref.digest == DIGEST


@pytest.mark.parametrize("image_id", ["sha256:abc", "sha256:" + "A" * 64, "sha256:" + "a" * 65,
                                      "md5:" + "a" * 64])
def test_an_image_id_that_is_not_a_full_sha256_digest_raises_engine_unavailable(image_id):
    ex = LocalDockerExecutor("img", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": (image_id + "\n", 0)}))
    with pytest.raises(EngineUnavailable, match="did not report an image ID"):
        ex.image_reference()


def test_run_to_completion_saves_the_container_log_and_removes_the_container(tmp_path):
    job = tmp_path / "job"
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(task=Task.SINGLE_POINT)),
              image=EngineImage(reference="img", digest="sha256:" + "c" * 64)).write(job)
    states = iter(["running 0", "exited 0"])
    fake = FakeDocker({"image": (DIGEST, 0), "run": ("cid\n", 0),
                       "inspect": (lambda: next(states), 0),
                       "logs": ("engine output\n", 0), "rm": ("", 0)})
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=fake)
    assert ex.run_to_completion(job, poll_seconds=0) == ExecutionState.COMPLETED
    assert (job / "output" / "container.log").read_text() == "engine output\n"
    cmd = fake.ran("run")[0]
    assert cmd[cmd.index("--name") + 1] == "qcw-j1"  # docker run -d --name qcw-<job id>
    assert fake.calls[-1][1:] == ["rm", "-f", "qcw-j1"]


HANDLE = Submission(job_id="j", handle="qcw-j")


def _executor(responses, **kw):
    fake = FakeDocker({"image": (DIGEST, 0), **responses})
    return LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=fake, **kw), fake


def _write_bundle(tmp_path, **request):
    job = tmp_path / "job"
    request = {"task": Task.SINGLE_POINT, **request}
    JobBundle(job_id="j1", created_at=datetime.now(UTC),
              molecule=Molecule.from_xyz("H 0 0 0\nH 0 0 0.74"),
              calculation=resolve(CalculationRequest(**request)),
              image=EngineImage(reference="img", digest="sha256:" + "c" * 64)).write(job)
    return job


def test_dead_container_is_failed_even_with_exit_code_0():
    ex, _ = _executor({"inspect": ("dead 0", 0)})
    assert ex.status(HANDLE) == ExecutionState.FAILED


def test_submit_with_missing_docker_raises_engine_unavailable(tmp_path):
    def runner(args):
        raise FileNotFoundError(args[0])
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner)
    with pytest.raises(EngineUnavailable, match="Docker was not found"):
        ex.submit(_write_bundle(tmp_path))


def test_rejected_docker_run_raises_submission_failed(tmp_path):
    ex, _ = _executor({"run": ("", 125, "name already in use")})
    with pytest.raises(SubmissionFailed, match="name already in use"):
        ex.submit(_write_bundle(tmp_path))


def test_container_is_removed_when_writing_the_log_fails(tmp_path, monkeypatch):
    ex, fake = _executor({"logs": ("out", 0), "rm": ("", 0)})

    def boom(self, *a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(Path, "write_text", boom)
    with pytest.raises(OSError, match="disk full"):
        ex.stage_out(HANDLE, tmp_path)
    assert fake.ran("rm")


def test_failed_log_read_is_noted_in_the_log_file(tmp_path):
    ex, _ = _executor({"logs": ("", 1, "daemon exploded"), "rm": ("", 0)})
    ex.stage_out(HANDLE, tmp_path)
    text = (tmp_path / "output" / "container.log").read_text()
    assert "could not be read" in text and "daemon exploded" in text


def test_interrupted_run_removes_the_container(tmp_path):
    def interrupt():
        raise KeyboardInterrupt
    ex, fake = _executor({"run": ("cid", 0), "inspect": (interrupt, 0), "rm": ("", 0)})
    with pytest.raises(KeyboardInterrupt):
        ex.run_to_completion(_write_bundle(tmp_path), poll_seconds=0)
    assert fake.ran("rm")


def _flaky_inspect(failures, then):
    seq = iter([("", 1, "Cannot connect to the Docker daemon")] * failures + then)

    def runner(args):
        if args[1] == "image":
            return subprocess.CompletedProcess(args, 0, stdout=DIGEST, stderr="")
        if args[1] == "inspect":
            out, code, *err = next(seq)
            return subprocess.CompletedProcess(args, code, stdout=out,
                                               stderr=err[0] if err else "")
        return subprocess.CompletedProcess(args, 0, stdout="x", stderr="")
    return runner


def test_three_transient_inspect_errors_are_tolerated(tmp_path):
    runner = _flaky_inspect(3, [("exited 0", 0)])
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner)
    result = ex.run_to_completion(_write_bundle(tmp_path), poll_seconds=0)
    assert result == ExecutionState.COMPLETED


def test_a_fourth_consecutive_inspect_error_propagates_and_removes_the_container(tmp_path):
    calls = []
    inner = _flaky_inspect(4, [])

    def runner(args):
        calls.append(args)
        return inner(args)
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner)
    with pytest.raises(EngineUnavailable):
        ex.run_to_completion(_write_bundle(tmp_path), poll_seconds=0)
    assert any(c[1:3] == ["rm", "-f"] for c in calls)


def test_rejected_docker_run_removes_a_container_that_never_started(tmp_path):
    ex, fake = _executor({"run": ("", 125, "OCI runtime create failed"),
                          "inspect": ("created\n", 0)})
    with pytest.raises(SubmissionFailed):
        ex.submit(_write_bundle(tmp_path))
    assert ["docker", "rm", "-f", "qcw-j1"] in fake.calls


def test_name_conflict_never_removes_the_existing_container(tmp_path):
    stderr = ('Conflict. The container name "/qcw-j1" is already in use by '
              'container "abc123". You have to remove that container.')
    ex, fake = _executor({"run": ("", 125, stderr), "inspect": ("running\n", 0)})
    with pytest.raises(SubmissionFailed, match="qcw-j1"):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran("rm") == []


def test_rejected_run_leaves_a_started_container_alone(tmp_path):
    ex, fake = _executor({"run": ("", 125, "OCI runtime start failed"),
                          "inspect": ("running\n", 0)})
    with pytest.raises(SubmissionFailed):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran("rm") == []


def test_cleanup_failure_does_not_replace_submission_failed(tmp_path):
    def runner(args):
        if args[1] in ("image", "volume"):
            return subprocess.CompletedProcess(args, 0, stdout=DIGEST, stderr="")
        if args[1] == "run" and "--entrypoint" in args:
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        if args[1] == "run":
            return subprocess.CompletedProcess(args, 125, stdout="", stderr="OCI runtime failed")
        raise EngineUnavailable("Docker daemon stopped")
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner)
    with pytest.raises(SubmissionFailed, match="OCI runtime failed"):
        ex.submit(_write_bundle(tmp_path))


def test_interrupt_is_re_raised_even_if_cleanup_fails(tmp_path):
    def runner(args):
        if args[1] == "image":
            return subprocess.CompletedProcess(args, 0, stdout=DIGEST, stderr="")
        if args[1] == "run":
            return subprocess.CompletedProcess(args, 0, stdout="cid", stderr="")
        if args[1] == "inspect":
            raise KeyboardInterrupt
        if args[1] == "rm":
            raise EngineUnavailable("Docker daemon stopped")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner)
    with pytest.raises(KeyboardInterrupt):
        ex.run_to_completion(_write_bundle(tmp_path), poll_seconds=0)


def test_removing_container_is_failed():
    ex, _ = _executor({"inspect": ("removing 0", 0)})
    assert ex.status(HANDLE) == ExecutionState.FAILED


def _gpu_executor(responses):
    fake = FakeDocker({"image": (DIGEST, 0), **responses})
    return LocalDockerExecutor("img", gpus=True, cpus=1, run_as=None, command_runner=fake), fake


def test_docker_runs_the_image_by_its_recorded_id(tmp_path):
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, method="b3lyp-d3bj", basis="def2-svp"))
    cmd = fake.ran("run")[0]
    assert cmd[-2:] == [DIGEST, "/bundle"]
    assert f"QCW_IMAGE_DIGEST={DIGEST}" in cmd


def test_a_cpu_job_starts_without_the_gpu_flag(tmp_path):
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, device="cpu"))
    assert "--gpus" not in fake.ran("run")[0]


def test_an_auto_job_for_a_gpu_enabled_method_starts_with_the_gpu_flag(tmp_path):
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, method="b3lyp-d3bj", basis="def2-svp"))
    assert fake.ran("run")[0][-4:-2] == ["--gpus", "all"]


def test_a_cpu_request_for_a_wb97x_v_optimisation_keeps_the_gpu_flag_to_explain_its_refusal(
    tmp_path,
):
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, task=Task.OPT, method="wb97x-v", device="cpu"))
    assert "--gpus" in fake.ran("run")[0]


NO_RUNTIME = ('docker: Error response from daemon: could not select device driver "" with '
              'capabilities: [[gpu]]')


def _job_runs(calls):
    return [c for c in calls if c[1] == "run" and "--entrypoint" not in c]


def _no_gpu_runtime_docker():
    """docker run fails with the no-runtime error when --gpus is passed and starts otherwise."""
    calls = []

    def runner(args):
        calls.append(args)
        if args[1] == "image":
            return subprocess.CompletedProcess(args, 0, stdout=DIGEST, stderr="")
        if args[1] == "run" and "--gpus" in args:
            return subprocess.CompletedProcess(args, 125, stdout="", stderr=NO_RUNTIME)
        if args[1] == "inspect":
            return subprocess.CompletedProcess(args, 0, stdout="created\n", stderr="")
        return subprocess.CompletedProcess(args, 0, stdout="cid", stderr="")
    return runner, calls


def test_an_auto_job_falls_back_to_the_cpu_when_docker_has_no_gpu_runtime(tmp_path, capsys):
    runner, calls = _no_gpu_runtime_docker()
    ex = LocalDockerExecutor("img", gpus=True, cpus=1, command_runner=runner)
    bundle = _write_bundle(tmp_path, method="b3lyp-d3bj", basis="def2-svp")
    assert ex.submit(bundle).handle == "qcw-j1"
    runs = _job_runs(calls)
    assert ["--gpus" in c for c in runs] == [True, False]
    assert ["docker", "rm", "-f", "qcw-j1"] in calls  # the created container is removed
    assert "Docker has no GPU runtime" in capsys.readouterr().err
    assert ex.gpu_runtime_missing is True


def test_a_later_auto_job_skips_the_gpu_flag_once_docker_has_shown_it_has_no_gpu_runtime(
    tmp_path,
):
    runner, calls = _no_gpu_runtime_docker()
    ex = LocalDockerExecutor("img", gpus=True, cpus=1, command_runner=runner)
    ex.gpu_runtime_missing = True
    ex.submit(_write_bundle(tmp_path, method="b3lyp-d3bj", basis="def2-svp"))
    assert ["--gpus" in c for c in _job_runs(calls)] == [False]


def test_a_gpu_job_without_a_docker_gpu_runtime_raises_engine_unavailable(tmp_path):
    runner, calls = _no_gpu_runtime_docker()
    ex = LocalDockerExecutor("img", gpus=True, cpus=1, command_runner=runner)
    with pytest.raises(EngineUnavailable, match="Docker has no GPU runtime"):
        ex.submit(_write_bundle(tmp_path, device="gpu"))
    assert len(_job_runs(calls)) == 1


def test_a_failed_removal_of_a_container_that_never_started_is_reported_on_stderr(
    tmp_path, capsys,
):
    ex, _ = _executor({"run": ("", 125, "OCI runtime create failed"),
                       "inspect": ("created\n", 0), "rm": ("", 1, "daemon busy")})
    with pytest.raises(SubmissionFailed):
        ex.submit(_write_bundle(tmp_path))
    assert "daemon busy" in capsys.readouterr().err


def test_a_failed_removal_of_a_finished_container_is_reported_on_stderr(tmp_path, capsys):
    ex, _ = _executor({"logs": ("out", 0), "rm": ("", 1, "removal of container qcw-j failed")})
    ex.stage_out(HANDLE, tmp_path)
    assert "removal of container qcw-j failed" in capsys.readouterr().err


def test_a_cleanup_exception_after_an_interrupt_is_reported_on_stderr(tmp_path, capsys):
    def runner(args):
        if args[1] in ("image", "volume"):
            return subprocess.CompletedProcess(args, 0, stdout=DIGEST, stderr="")
        if args[1] == "run":
            return subprocess.CompletedProcess(args, 0, stdout="cid", stderr="")
        if args[1] == "inspect":
            raise KeyboardInterrupt
        raise EngineUnavailable("Docker daemon stopped")
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner)
    with pytest.raises(KeyboardInterrupt):
        ex.run_to_completion(_write_bundle(tmp_path), poll_seconds=0)
    assert "Docker daemon stopped" in capsys.readouterr().err


PROBE_LINE = ('{"available": true, "name": "NVIDIA GeForce RTX 3070", "compute_capability": "8.6", '
              '"total_memory_bytes": 8589410304, "concurrent_managed_access": false, '
              '"driver_version": 13030, "runtime_version": 12080}')


def test_gpu_probe_runs_in_the_engine_image_by_id_with_no_network_and_the_gpu_flag():
    ex, fake = _gpu_executor({"run": (PROBE_LINE + "\n", 0)})
    probe = ex.probe_gpu()
    assert fake.ran("run")[0] == [
        "docker", "run", "--rm", "--network", "none", "--gpus", "all",
        "--entrypoint", "python", DIGEST, "-m", "qchem_workbench.runner.gpuprobe"]
    assert probe.gpu.name == "NVIDIA GeForce RTX 3070"
    assert probe.gpu.concurrent_managed_access is False


def test_gpu_probe_reports_a_missing_docker_gpu_runtime():
    ex, _ = _gpu_executor({"run": ("", 125, NO_RUNTIME)})
    probe = ex.probe_gpu()
    assert probe.gpu is None and probe.reason.startswith("Docker has no GPU runtime")


def test_gpu_probe_without_nvidia_smi_says_containers_start_without_the_gpu_flag():
    no_gpu = '{"available": false, "reason": "CUDARuntimeError: no device"}'
    ex, fake = _executor({"run": (no_gpu + "\n", 0)})
    probe = ex.probe_gpu()
    assert "--gpus" not in fake.ran("run")[0]
    assert probe.reason == ("CUDARuntimeError: no device; nvidia-smi was not found on this "
                            "computer, so containers start without --gpus")


def test_an_auto_r2scan3c_job_starts_without_the_gpu_flag(tmp_path):
    # r2SCAN-3c is not enabled on the GPU, so an auto job runs on the CPU.
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, method="r2scan-3c"))
    assert fake.ran("run")[0] == [
        "docker", "run", "-d", "--name", "qcw-j1", "--network", "none",
        "--label", "qcw.job_id=j1",
        "--label", "qcw.cpus=1",
        "--label", "qcw.gpu_device=none",
        "-v", f"{(tmp_path / 'job').resolve()}:/bundle",
        "-v", "qcw-cupy-cache:/cache",
        "--cpus", "1",
        "-e", "OMP_NUM_THREADS=1",
        "-e", "QCW_IMAGE_REFERENCE=img",
        "-e", f"QCW_IMAGE_DIGEST={DIGEST}",
        DIGEST, "/bundle",
    ]


def test_an_explicit_gpu_request_for_r2scan3c_keeps_the_gpu_flag_to_explain_its_refusal(
    tmp_path,
):
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, method="r2scan-3c", device="gpu"))
    assert fake.ran("run")[0][-4:-2] == ["--gpus", "all"]


def test_a_cpu_fallback_whose_leftover_container_cannot_be_removed_names_the_container(
    tmp_path, capsys,
):
    def runner(args):
        if args[1] == "image":
            return subprocess.CompletedProcess(args, 0, stdout=DIGEST, stderr="")
        if args[1] == "run" and "--entrypoint" in args:
            return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
        if args[1] == "run":
            return subprocess.CompletedProcess(args, 125, stdout="", stderr=NO_RUNTIME)
        if args[1] == "inspect":
            return subprocess.CompletedProcess(args, 0, stdout="created\n", stderr="")
        if args[1] == "rm":
            return subprocess.CompletedProcess(args, 1, stdout="", stderr="device busy")
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")
    ex = LocalDockerExecutor("img", gpus=True, cpus=1, command_runner=runner)
    with pytest.raises(SubmissionFailed) as caught:
        ex.submit(_write_bundle(tmp_path, method="b3lyp-d3bj", basis="def2-svp"))
    message = str(caught.value)
    assert "the container qcw-j1, which never started, could not be removed" in message
    assert "device busy" in message and "already exists" not in message
    assert "could not remove the container qcw-j1" in capsys.readouterr().err


def test_submit_passes_the_allocated_cpus_gpu_device_and_job_label(tmp_path):
    ex, fake = _gpu_executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path, method="b3lyp-d3bj", basis="def2-svp"),
              allocation=Allocation(cpus=4, gpu_device="1"))
    cmd = fake.ran("run")[0]
    assert cmd[cmd.index("--cpus") + 1] == "4"
    assert "OMP_NUM_THREADS=4" in cmd
    assert cmd[cmd.index("--gpus") + 1] == "device=1"
    assert cmd[cmd.index("--label") + 1] == "qcw.job_id=j1"


def test_without_an_allocation_a_job_gets_every_cpu_that_docker_reports(tmp_path):
    fake = FakeDocker({"image": (DIGEST, 0), "info": ("6\n", 0), "run": ("cid", 0)})
    ex = LocalDockerExecutor("img", gpus=False, command_runner=fake)
    ex.submit(_write_bundle(tmp_path))
    assert "OMP_NUM_THREADS=6" in fake.ran("run")[0]
    assert ["docker", "info", "--format", "{{.NCPU}}"] in fake.calls


def test_capacity_lists_the_gpu_indices_that_nvidia_smi_reports():
    fake = FakeDocker({"--query-gpu=index": ("0\n1\n", 0)})
    ex = LocalDockerExecutor("img", gpus=True, cpus=8, command_runner=fake)
    assert ex.capacity() == Capacity(cpus=8, gpu_devices=("0", "1"), gpu_runtime=True)


def test_capacity_lists_no_gpu_on_a_host_without_nvidia_smi():
    ex = LocalDockerExecutor("img", gpus=False, cpus=8, command_runner=FakeDocker({}))
    assert ex.capacity() == Capacity(cpus=8, gpu_devices=())


def test_a_failed_docker_info_raises_engine_unavailable():
    fake = FakeDocker({"info": ("", 1, "Cannot connect to the Docker daemon")})
    with pytest.raises(EngineUnavailable, match="docker info failed"):
        LocalDockerExecutor("img", gpus=False, command_runner=fake).capacity()


def test_a_vanished_container_reports_gone():
    ex, _ = _executor({"inspect": ("", 1, "Error: No such object: qcw-j")})
    assert ex.status(HANDLE) == ExecutionState.GONE


def test_a_vanished_container_reports_gone_when_docker_writes_the_error_in_lower_case():
    # Text printed by Docker 29.5.2 for `docker inspect` of a removed container.
    ex, _ = _executor({"inspect": ("", 1, "error: no such object: qcw-j")})
    assert ex.status(HANDLE) == ExecutionState.GONE


def test_an_unreachable_docker_daemon_reports_unknown_with_the_error():
    ex, _ = _executor({"inspect": ("", 1, "Cannot connect to the Docker daemon")})
    assert ex.status(HANDLE) == ExecutionState.UNKNOWN
    assert ex.last_error == ("docker inspect failed: Docker is not running or cannot be "
                             "reached (Cannot connect to the Docker daemon). Start Docker "
                             "Desktop; waiting jobs start once it is back.")


@pytest.mark.parametrize("out", ["running", "running 0 extra", "exited abc"])
def test_malformed_inspect_output_reports_unknown(out):
    ex, _ = _executor({"inspect": (out, 0)})
    assert ex.status(HANDLE) == ExecutionState.UNKNOWN
    assert ex.last_error.startswith("unexpected docker inspect output")


def test_a_cancelled_container_reports_gone_because_the_executor_keeps_no_cancel_memory():
    ex, fake = _executor({"rm": ("", 0), "inspect": ("", 1, "Error: No such object: qcw-j")})
    ex.cancel(HANDLE)
    assert ["docker", "rm", "-f", "qcw-j"] in fake.calls
    assert ex.status(HANDLE) == ExecutionState.GONE
    assert not hasattr(ex, "_cancelled")


def test_cancelling_a_container_that_no_longer_exists_succeeds():
    ex, _ = _executor({"rm": ("", 1, "Error response from daemon: No such container: qcw-j")})
    ex.cancel(HANDLE)


def test_cancelling_while_the_daemon_is_unreachable_raises_engine_unavailable():
    ex, _ = _executor({"rm": ("", 1, "Cannot connect to the Docker daemon")})
    with pytest.raises(EngineUnavailable, match="docker rm failed"):
        ex.cancel(HANDLE)


def test_find_submission_returns_the_container_labelled_with_the_job_id_and_its_allocation():
    ex, fake = _executor({"ps": ("qcw-j1\t4\t1\n", 0)})
    assert ex.find_submission("j1") == Submission(
        job_id="j1", handle="qcw-j1", allocation=Allocation(cpus=4, gpu_device="1"))
    assert fake.ran("ps")[0] == [
        "docker", "ps", "-a", "--filter", "label=qcw.job_id=j1", "--format",
        '{{.Names}}\t{{.Label "qcw.cpus"}}\t{{.Label "qcw.gpu_device"}}']


def test_find_submission_reads_a_container_started_without_a_gpu():
    ex, _ = _executor({"ps": ("qcw-j1\t8\tnone\n", 0)})
    assert ex.find_submission("j1").allocation == Allocation(cpus=8, gpu_device=None)


def test_find_submission_reports_an_unknown_allocation_for_a_container_without_its_labels():
    ex, _ = _executor({"ps": ("qcw-j1\t\t\n", 0)})
    assert ex.find_submission("j1") == Submission(job_id="j1", handle="qcw-j1", allocation=None)


def test_a_submitted_container_carries_its_allocation_in_labels(tmp_path):
    ex, fake = _executor({})
    ex.submit(_write_bundle(tmp_path), allocation=Allocation(cpus=3, gpu_device=None))
    [run] = fake.ran("run")
    at = run.index("qcw.cpus=3")
    assert run[at - 1:at + 3] == ["--label", "qcw.cpus=3", "--label", "qcw.gpu_device=none"]


def test_find_submission_returns_none_when_no_container_carries_the_label():
    ex, _ = _executor({"ps": ("", 0)})
    assert ex.find_submission("j1") is None


def test_a_conflict_about_something_other_than_the_name_is_a_plain_refusal(tmp_path):
    ex, fake = _executor({"run": ("", 125, "Conflict. The volume is in use"),
                          "inspect": ("created\n", 0)})
    with pytest.raises(SubmissionFailed, match="docker run failed: Conflict. The volume"):
        ex.submit(_write_bundle(tmp_path))
    assert ["docker", "rm", "-f", "qcw-j1"] in fake.calls


def test_run_to_completion_settles_a_vanished_container_from_its_result_file(tmp_path):
    job = _write_bundle(tmp_path)
    (job / "output").mkdir()
    (job / "output" / "result.json").write_text("{}", encoding="utf-8")
    ex, _ = _executor({"run": ("cid", 0), "inspect": ("", 1, "Error: No such object: qcw-j1")})
    assert ex.run_to_completion(job, poll_seconds=0) == ExecutionState.COMPLETED


def test_run_to_completion_reports_a_vanished_container_without_a_result_as_failed(tmp_path):
    ex, _ = _executor({"run": ("cid", 0), "inspect": ("", 1, "Error: No such object: qcw-j1")})
    assert ex.run_to_completion(_write_bundle(tmp_path), poll_seconds=0) == ExecutionState.FAILED


def test_submit_refuses_a_delayed_start_because_the_local_target_does_not_own_them(tmp_path):
    ex, _ = _executor({})
    with pytest.raises(ValueError, match="does not own delayed starts"):
        ex.submit(_write_bundle(tmp_path), begin_at=datetime(2026, 11, 25, tzinfo=UTC))



def test_a_missing_cache_volume_is_created_and_set_to_mode_1777_before_the_first_job(tmp_path):
    fake = FakeDocker({"image": (DIGEST, 0), "run": ("cid", 0),
                       ("volume", "inspect"): ("", 1, "No such volume: qcw-cupy-cache")})
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, run_as=None, command_runner=fake)
    ex.submit(_write_bundle(tmp_path))
    assert ["docker", "volume", "create", "qcw-cupy-cache"] in fake.calls
    init, job = fake.ran_all("run")
    assert init == _CACHE_SETUP
    assert "--label" in job


_CACHE_SETUP = ["docker", "run", "--rm", "--network", "none", "--user", "0",
                "--entrypoint", "sh", "-v", "qcw-cupy-cache:/cache", DIGEST, "-c",
                "mkdir -p /cache/cupy && chmod 1777 /cache /cache/cupy"]


def test_the_cache_setup_runs_once_per_executor_even_when_the_volume_exists(tmp_path):
    ex, fake = _executor({"run": ("cid", 0)})
    ex.submit(_write_bundle(tmp_path / "first"))
    ex.submit(_write_bundle(tmp_path / "second"))
    assert ["docker", "volume", "create", "qcw-cupy-cache"] not in fake.calls
    assert fake.ran_all("run").count(_CACHE_SETUP) == 1


def test_a_failed_volume_create_raises_engine_unavailable_and_starts_no_job(tmp_path):
    fake = FakeDocker({"image": (DIGEST, 0), "volume": ("", 1, "daemon exploded")})
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=fake)
    with pytest.raises(EngineUnavailable, match="could not be created"):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran_all("run") == []


def test_a_failed_cache_setup_container_raises_engine_unavailable_and_starts_no_job(tmp_path):
    ex, fake = _executor({"setup": ("", 125, "cannot start")})
    with pytest.raises(EngineUnavailable, match="could not be set up: cannot start"):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran_all("run") == [_CACHE_SETUP]


def test_a_cache_setup_that_failed_runs_again_on_the_next_submit(tmp_path):
    outcomes = iter([("", 125, "cannot start"), ("", 0)])
    class Flaky(FakeDocker):
        def __call__(self, args):
            if args[1] == "run" and "--entrypoint" in args and "sh" in args:
                self.calls.append(args)
                out, code, *err = next(outcomes)
                return subprocess.CompletedProcess(args, code, stdout=out,
                                                   stderr=err[0] if err else "")
            return super().__call__(args)
    flaky = Flaky({"image": (DIGEST, 0), "run": ("cid", 0)})
    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=flaky)
    with pytest.raises(EngineUnavailable):
        ex.submit(_write_bundle(tmp_path / "first"))
    assert ex.submit(_write_bundle(tmp_path / "second")).handle == "qcw-j1"
    assert flaky.ran_all("run").count(_CACHE_SETUP) == 2


def test_cpus_below_one_is_rejected():
    with pytest.raises(ValueError, match="cpus must be at least 1"):
        LocalDockerExecutor("img", gpus=False, cpus=0)


# Docker Desktop on Windows, with its engine stopped (docker CLI 27).
WINDOWS_DAEMON_DOWN = ('docker: error during connect: Head "http://%2F%2F.%2Fpipe%2F'
                       'dockerDesktopLinuxEngine/_ping": open //./pipe/dockerDesktopLinuxEngine: '
                       'The system cannot find the file specified.')
# The Docker CLI on Linux with the daemon stopped.
LINUX_DAEMON_DOWN = ("Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the "
                     "docker daemon running?")


def test_a_docker_run_that_cannot_reach_the_daemon_raises_engine_unavailable(tmp_path):
    ex, fake = _executor({"run": ("", 125, WINDOWS_DAEMON_DOWN)})
    with pytest.raises(EngineUnavailable, match="Docker is not running or cannot be reached"):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran("rm") == []


def test_image_reference_reports_an_unreachable_daemon_rather_than_a_missing_image():
    ex = LocalDockerExecutor("qcw-engine:1", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": ("", 1, LINUX_DAEMON_DOWN)}))
    with pytest.raises(EngineUnavailable) as info:
        ex.image_reference()
    assert str(info.value) == (
        "docker image inspect failed: Docker is not running or cannot be reached ("
        + LINUX_DAEMON_DOWN + "). Start Docker Desktop; waiting jobs start once it is back.")


def test_image_reference_names_the_missing_image_and_dockers_error():
    ex = LocalDockerExecutor("qcw-engine:1", gpus=False, cpus=1, command_runner=FakeDocker(
        {"image": ("", 1, "Error: No such image: qcw-engine:1")}))
    with pytest.raises(EngineUnavailable) as info:
        ex.image_reference()
    assert str(info.value) == ("The engine image qcw-engine:1 was not found (Error: No such "
                               "image: qcw-engine:1). Build it with: qcw engine build")


def test_a_docker_command_that_times_out_reports_unknown_and_never_a_failure():
    from qchem_workbench.executors.local import CommandTimedOut

    def runner(args):
        raise CommandTimedOut("docker inspect did not finish within 60 s")

    ex = LocalDockerExecutor("img", gpus=False, cpus=1, command_runner=runner)
    assert ex.status(HANDLE) == ExecutionState.UNKNOWN
    assert ex.last_error == "Docker did not answer: docker inspect did not finish within 60 s"
    with pytest.raises(EngineUnavailable, match="did not answer"):
        ex.cancel(HANDLE)


@pytest.mark.parametrize("args, seconds", [
    (["docker", "run", "-d", "--name", "qcw-j"], 60.0),
    (["docker", "run", "--rm", "img"], 300.0),
    (["docker", "inspect", "qcw-j"], 60.0),
    (["docker", "ps", "-a"], 60.0),
    (["docker", "build", "."], 3600.0),
    (["docker", "pull", "img"], 3600.0),
    (["nvidia-smi", "--query-gpu=index"], 60.0),
])
def test_each_docker_command_has_a_timeout(args, seconds):
    from qchem_workbench.executors.local import command_timeout

    assert command_timeout(args) == seconds


def test_the_default_runner_turns_a_timeout_into_command_timed_out(monkeypatch):
    from qchem_workbench.executors import local

    def slow(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs["timeout"])

    monkeypatch.setattr(local.subprocess, "run", slow)
    with pytest.raises(local.CommandTimedOut, match="docker inspect did not finish within 60 s"):
        local._default_runner(["docker", "inspect", "qcw-j"])


def test_a_failed_gpu_listing_is_asked_again_on_the_next_call():
    answers = [("", 9, "NVIDIA-SMI has failed"), ("0\n", 0, "")]

    def runner(args):
        out, code, err = answers.pop(0)
        return subprocess.CompletedProcess(args, code, stdout=out, stderr=err)

    ex = LocalDockerExecutor("img", gpus=True, cpus=8, command_runner=runner)
    assert ex.capacity().gpu_devices == ()
    assert ex.capacity().gpu_devices == ("0",)


DOCKER_29_UNREACHABLE = (
    "failed to connect to the docker API at npipe:////./pipe/qcw_no_such_pipe; check if the "
    "path is correct and if the daemon is running: open //./pipe/qcw_no_such_pipe: The system "
    "cannot find the file specified.")


def test_submit_while_docker_29_cannot_reach_the_daemon_raises_engine_unavailable(tmp_path):
    ex, _ = _executor({"run": ("", 1, DOCKER_29_UNREACHABLE)})
    with pytest.raises(EngineUnavailable, match="not running or cannot be reached"):
        ex.submit(_write_bundle(tmp_path))


def test_status_while_docker_29_cannot_reach_the_daemon_is_unknown_and_never_failed():
    ex, _ = _executor({"inspect": ("", 1, DOCKER_29_UNREACHABLE)})
    assert ex.status(HANDLE) == ExecutionState.UNKNOWN


def test_image_reference_while_docker_29_cannot_reach_the_daemon_says_docker_is_unreachable():
    ex = LocalDockerExecutor("img", gpus=False, cpus=1,
                             command_runner=FakeDocker({"image": ("", 1, DOCKER_29_UNREACHABLE)}))
    with pytest.raises(EngineUnavailable, match="not running or cannot be reached") as raised:
        ex.image_reference()
    assert "was not found" not in str(raised.value)


def test_daemon_unreachable_text_is_recognised_in_any_letter_case():
    ex, _ = _executor({"inspect": ("", 1, "CANNOT CONNECT TO THE DOCKER DAEMON at unix:///x")})
    assert ex.status(HANDLE) == ExecutionState.UNKNOWN


def test_a_name_conflict_in_the_current_docker_text_never_removes_the_existing_container(
    tmp_path,
):
    stderr = ('docker: Error response from daemon: Conflict. The container name '
              '"/qcw-dup-probe" is already in use by container '
              '"57ea8e175eb3d5bb2f8f466ddf484d1773a208ddb4767128c7b737c4c42ca75f". You have to '
              'remove (or rename) that container to be able to reuse that name.')
    ex, fake = _executor({"run": ("", 125, stderr), "inspect": ("running", 0)})
    with pytest.raises(SubmissionFailed, match="already exists"):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran("rm") == []


def test_a_name_conflict_is_recognised_in_any_letter_case(tmp_path):
    stderr = 'CONFLICT. THE CONTAINER NAME "/qcw-j1" IS ALREADY IN USE BY CONTAINER "abc".'
    ex, fake = _executor({"run": ("", 125, stderr), "inspect": ("running", 0)})
    with pytest.raises(SubmissionFailed, match="qcw-j1"):
        ex.submit(_write_bundle(tmp_path))
    assert fake.ran("rm") == []


def test_the_local_executor_reads_the_progress_records_written_since_the_last_read(tmp_path):
    from qchem_workbench.core.progress import PROGRESS_FILE, ProgressRecord

    def record(stage):
        return (ProgressRecord(at=datetime(2026, 11, 26, 12, tzinfo=UTC), stage=stage)
                .model_dump_json() + "\n").encode()

    out = tmp_path / "bundle" / "output"  # the folder bind-mounted into the container
    out.mkdir(parents=True)
    (out / PROGRESS_FILE).write_bytes(record("optimisation") + record("final_scf"))
    ex = LocalDockerExecutor("qcw-engine:test", command_runner=FakeDocker({}))
    submission = Submission(job_id="j1", handle="qcw-j1")
    first = ex.read_progress(submission, tmp_path / "bundle", 0)
    assert [r.stage for r in first.records] == ["optimisation", "final_scf"]
    with open(out / PROGRESS_FILE, "ab") as fh:
        fh.write(record("hessian"))
    second = ex.read_progress(submission, tmp_path / "bundle", first.offset)
    assert [r.stage for r in second.records] == ["hessian"]
    assert second.offset == (out / PROGRESS_FILE).stat().st_size


def test_the_local_executor_reads_no_progress_for_a_job_that_has_written_none(tmp_path):
    ex = LocalDockerExecutor("qcw-engine:test", command_runner=FakeDocker({}))
    read = ex.read_progress(Submission(job_id="j1", handle="qcw-j1"), tmp_path, 0)
    assert (read.records, read.offset) == ((), 0)


def _write_script_bundle(tmp_path, device="cpu"):
    job = tmp_path / "job"
    script = resolve_script(ScriptRequest(file="run.py", device=device), "print(1)\n", {})
    JobBundle(job_id="j1", created_at=datetime.now(UTC), molecule=None, calculation=None,
              script=script,
              image=EngineImage(reference="img", digest="sha256:" + "c" * 64)).write(job)
    return job


def test_a_script_job_runs_with_a_read_only_bundle_a_writable_output_and_no_cache(tmp_path):
    ex = LocalDockerExecutor("qcw-engine:0.1.0", gpus=True, cpus=8, run_as=None,
                             command_runner=_inspect_ok())
    assert ex.build_run_command(tmp_path, "qcw-job", gpus=False, job_id="job-1",
                                script=True) == [
        "docker", "run", "-d", "--name", "qcw-job", "--network", "none",
        "--label", "qcw.job_id=job-1",
        "--label", "qcw.cpus=8",
        "--label", "qcw.gpu_device=none",
        "--label", "qcw.kind=script",
        "--read-only", "--tmpfs", "/tmp:rw,exec,size=8g",
        "--pids-limit", "4096", "--cap-drop", "ALL", "--security-opt", "no-new-privileges",
        "-v", f"{tmp_path.resolve()}:/bundle:ro",
        "-v", f"{(tmp_path / 'output').resolve()}:/bundle/output",
        "--cpus", "8",
        "-e", "OMP_NUM_THREADS=8",
        "-e", "HOME=/tmp",
        "-e", "CUPY_CACHE_DIR=/tmp/qcw-cupy",
        "-e", "QCW_IMAGE_REFERENCE=qcw-engine:0.1.0",
        "-e", f"QCW_IMAGE_DIGEST={DIGEST}",
        DIGEST, "/bundle",
    ]


def test_a_script_job_runs_as_the_given_user_with_the_same_isolation(tmp_path):
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as="1000:1000",
                             command_runner=_inspect_ok())
    cmd = ex.build_run_command(tmp_path, "n", gpus=False, script=True)
    assert (cmd[cmd.index("--user") + 1], "--read-only" in cmd,
            f"{tmp_path.resolve()}:/bundle:ro" in cmd,
            any(part.endswith(":/cache") for part in cmd)) == ("1000:1000", True, True, False)


def test_a_script_job_does_not_set_up_the_shared_kernel_cache(tmp_path):
    fake = _inspect_ok()
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as=None, command_runner=fake)
    ex.submit(_write_script_bundle(tmp_path))
    run = fake.ran("run")[0]
    assert (not [c for c in fake.calls if c[1] == "volume"], fake.ran_all("run") == [run],
            "qcw.kind=script" in run, "--network" in run and run[run.index("--network") + 1]
            ) == (True, True, True, "none")


def test_a_script_job_creates_its_output_folder_before_the_container_starts(tmp_path):
    bundle = _write_script_bundle(tmp_path)
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as=None, command_runner=_inspect_ok())
    ex.submit(bundle)
    assert (bundle / "output").is_dir()


def test_a_gpu_script_job_gets_the_gpu_it_was_allocated(tmp_path):
    fake = _inspect_ok()
    ex = LocalDockerExecutor("img", gpus=True, cpus=2, run_as=None, command_runner=fake)
    ex.submit(_write_script_bundle(tmp_path, device="gpu"), Allocation(cpus=2, gpu_device="0"))
    assert fake.ran("run")[0][-4:-2] == ["--gpus", "device=0"]


def test_a_preset_job_still_sets_up_the_kernel_cache_and_mounts_it(tmp_path):
    fake = _inspect_ok()
    ex = LocalDockerExecutor("img", gpus=False, cpus=2, run_as=None, command_runner=fake)
    ex.submit(_write_bundle(tmp_path))
    run = fake.ran("run")[0]
    assert ([c[1:3] for c in fake.calls if c[1] == "volume"], "qcw-cupy-cache:/cache" in run,
            "--read-only" in run) == ([["volume", "inspect"]], True, False)
