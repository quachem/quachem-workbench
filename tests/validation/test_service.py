import json
import subprocess

import pytest

from qchem_workbench.executors.stub import StubExecutor
from qchem_workbench.validation import __main__ as cli
from qchem_workbench.validation.jobs import JobSpec, QcwRunner
from qchem_workbench.validation.service import ServiceError, ServiceSession

IMAGE = "qcw-engine:test"


class FakeQcwCommands:
    """Stands in for the qcw commands the session runs: records each call and its environment,
    and answers with a JSON document, or with an error for the commands in ``fail``."""

    def __init__(self, running=False, fail=()):
        self.running, self.fail, self.calls = running, set(fail), []

    def __call__(self, args, env):
        words = args[3:-1]  # after "-m qchem_workbench.cli.main", before --json
        self.calls.append((words, env))
        if words[:2] == ["service", "status"]:
            return self._done({"schema": "qcw.service.v1", "running": self.running})
        if words[0] in self.fail or tuple(words[:2]) in self.fail:
            return subprocess.CompletedProcess(args, 5, stdout=json.dumps(
                {"schema": "qcw.error.v1", "error": "the workbench service did not start "
                 "within 30 s", "code": 5}), stderr="")
        return self._done({"schema": "qcw.ok.v1"})

    @staticmethod
    def _done(document):
        return subprocess.CompletedProcess([], 0, stdout=json.dumps(document), stderr="")

    @property
    def words(self):
        return [w for w, _ in self.calls]


def _session(tmp_path, commands, **kw):
    return ServiceSession(tmp_path / "home", IMAGE, command=commands, log=lambda m: None, **kw)


def test_the_suite_starts_a_service_with_a_home_of_its_own(tmp_path):
    commands = FakeQcwCommands()
    with _session(tmp_path, commands):
        pass
    start_env = next(e for w, e in commands.calls if w[:2] == ["service", "start"])
    assert start_env["QCW_HOME"] == str((tmp_path / "home").resolve())
    assert (tmp_path / "home").is_dir()


def test_the_suite_sets_the_engine_image_and_turns_desktop_notifications_off(tmp_path):
    commands = FakeQcwCommands()
    with _session(tmp_path, commands):
        pass
    assert ["settings", "set", "--engine-image", IMAGE, "--desktop", "off"] in commands.words


def test_the_suite_sets_the_local_target_to_one_job_at_a_time_by_default(tmp_path):
    commands = FakeQcwCommands()
    with _session(tmp_path, commands):
        pass
    assert ["targets", "set", "local", "--max-concurrent", "1", "--jobs-per-gpu", "1",
            "--all-cpus"] in commands.words


def test_parallel_sets_the_local_target_to_n_jobs_at_once_n_per_gpu_and_cpus_shared(tmp_path):
    commands = FakeQcwCommands()
    with _session(tmp_path, commands, parallel=3):
        pass
    assert ["targets", "set", "local", "--max-concurrent", "3", "--jobs-per-gpu", "3",
            "--all-cpus"] in commands.words


def test_the_commands_that_use_the_service_never_start_one_of_their_own(tmp_path):
    session = _session(tmp_path, FakeQcwCommands())
    assert session.env["QCW_NO_AUTOSTART"] == "1"


def test_the_suite_stops_a_service_it_started(tmp_path):
    commands = FakeQcwCommands()
    with _session(tmp_path, commands):
        assert ["service", "stop"] not in commands.words
    assert commands.words[-1] == ["service", "stop"]


def test_the_suite_stops_its_service_when_the_run_fails_or_is_interrupted(tmp_path):
    for error in (RuntimeError("a tier failed"), KeyboardInterrupt()):
        commands = FakeQcwCommands()
        with pytest.raises(type(error)):
            with _session(tmp_path, commands):
                raise error
        assert commands.words[-1] == ["service", "stop"]


def test_the_suite_leaves_a_service_it_only_found_running(tmp_path):
    commands = FakeQcwCommands(running=True)
    with _session(tmp_path, commands):
        pass
    assert ["service", "start"] not in [w[:2] for w in commands.words]
    assert ["service", "stop"] not in commands.words
    assert ["settings", "set", "--engine-image", IMAGE, "--desktop", "off"] in commands.words


def test_a_service_that_does_not_start_is_an_error_that_says_why(tmp_path):
    commands = FakeQcwCommands(fail={("service", "start")})
    with pytest.raises(ServiceError, match="did not start within 30 s"):
        _session(tmp_path, commands).start()


def test_a_failure_to_set_the_image_stops_the_service_it_started(tmp_path):
    commands = FakeQcwCommands(fail={"settings"})
    with pytest.raises(ServiceError, match="settings set"):
        _session(tmp_path, commands).start()
    assert commands.words[-1] == ["service", "stop"]


def test_the_run_command_exits_4_naming_the_cause_when_the_service_cannot_be_started(
        tmp_path, monkeypatch, capsys):
    class DockerThere:
        def __init__(self, image):
            pass

        def image_reference(self):
            return StubExecutor().image_reference()

    def unavailable(*args, **kwargs):
        raise ServiceError("qcw service start exited with code 5: the workbench service did "
                           "not start within 30 s")

    monkeypatch.setattr("qchem_workbench.executors.local.LocalDockerExecutor", DockerThere)
    monkeypatch.setattr(cli.ServiceSession, "start", unavailable)
    assert cli.main(["run", "--profile", "smoke", "--runs", str(tmp_path)]) == 4
    assert "did not start within 30 s" in capsys.readouterr().err


def test_a_job_runs_through_a_real_demo_service_and_the_service_is_stopped_after(
        tmp_path, water):
    """One real service, with the stub target: results are labelled stand-ins and no
    calculation runs."""
    stub = StubExecutor().image_reference()
    home = tmp_path / "home"
    spec = JobSpec.make("a0", "water stub", water, task="single-point", method="hf",
                        device="cpu")
    with ServiceSession(home, stub.reference, demo=True, log=lambda m: None) as session:
        runner = QcwRunner(tmp_path / "runs", stub.reference, stub.digest, env=session.env,
                           target="stub", log=lambda m: None, timeout_s=120)
        outcome = runner.run(spec)
        assert outcome.status == "completed"
        assert outcome.result.provenance.target == "stub"
        assert outcome.result.provenance.actor == "validation-suite"
        assert (tmp_path / "runs" / "validation-jobs").is_dir()
    status = subprocess.run(
        [*__import__("qchem_workbench.validation.service", fromlist=["QCW"]).QCW,
         "service", "status", "--json"], capture_output=True, text=True, env=session.env,
        timeout=60)
    assert json.loads(status.stdout)["running"] is False


class FakeQcwWithTarget(FakeQcwCommands):
    """Also answers `qcw targets show` for the targets in ``targets``, and fails for others."""

    def __init__(self, targets=("cluster",), **kw):
        super().__init__(**kw)
        self.targets = targets

    def __call__(self, args, env):
        words = args[3:-1]
        if words[:2] == ["targets", "show"]:
            self.calls.append((words, env))
            if words[2] not in self.targets:
                return subprocess.CompletedProcess(args, 2, stdout=json.dumps(
                    {"schema": "qcw.error.v1", "error": f"no target named {words[2]!r}",
                     "code": 2}), stderr="")
            return self._done({"schema": "qcw.target.v1", "target": {"config": {
                "name": words[2], "kind": "slurm", "max_concurrent": 16}}})
        return super().__call__(args, env)


def test_a_named_target_is_checked_and_its_settings_and_the_local_target_are_left_alone(
        tmp_path):
    commands = FakeQcwWithTarget()
    with _session(tmp_path, commands, parallel=40, target="cluster"):
        pass
    assert ["targets", "show", "cluster"] in commands.words
    assert not any(w[:2] == ["targets", "set"] for w in commands.words)


def test_a_target_that_is_not_configured_stops_the_session_with_a_service_error(tmp_path):
    commands = FakeQcwWithTarget()
    with pytest.raises(ServiceError, match="the target 'elsewhere' cannot be used"):
        with _session(tmp_path, commands, target="elsewhere"):
            pass
    assert ["service", "stop"] in commands.words
