"""qcw engine build: the pull of the published image and the build from source, with Docker
replaced by a fake that answers the commands the command line runs."""

import json
import subprocess

import pytest
from helpers import runner
from test_release_images import (
    AMD64_IMAGE_ID,
    AMD64_MANIFEST,
    ARM64_IMAGE_ID,
    ARM64_MANIFEST,
    GPU_IMAGE_ID,
    GPU_MANIFEST,
    RECORD,
)

from qchem_workbench import DEFAULT_IMAGE
from qchem_workbench.cli import main as cli
from qchem_workbench.cli.common import EXIT_ENGINE
from qchem_workbench.executors.release_images import ReleaseRecordError

REPOSITORY = "ghcr.io/quachem/engine"


class FakeDocker:
    """Answers docker version, docker image inspect and docker tag through subprocess.run, and
    docker pull and docker build through subprocess.Popen, recording every command."""

    def __init__(self):
        self.commands = []
        self.server_arch = "arm64"
        self.image_id = ARM64_IMAGE_ID
        self.image_arch = "arm64"
        self.pull_code = 0
        self.build_lines, self.build_code = ["#1 [engine-cpu 1/1] FROM x\n"], 0

    def run(self, command, *args, **kwargs):
        self.commands.append(list(command))
        if command[1:3] == ["version", "--format"]:
            return subprocess.CompletedProcess(command, 0, f"{self.server_arch}\n", "")
        if command[1:3] == ["image", "inspect"]:
            fmt = command[command.index("--format") + 1]
            out = (f"{self.image_id} {self.image_arch}" if "Architecture" in fmt
                   else self.image_id)
            return subprocess.CompletedProcess(command, 0, out + "\n", "")
        if command[1] == "tag":
            return subprocess.CompletedProcess(command, 0, "", "")
        raise AssertionError(f"unexpected command {command}")

    def popen(self, command, *args, **kwargs):
        self.commands.append(list(command))
        if command[1] == "pull":
            return _Streamed(["layer 1: Pull complete\n"], self.pull_code)
        return _Streamed(self.build_lines, self.build_code)


class _Streamed:
    def __init__(self, lines, code):
        self.stdout, self._code = iter(lines), code

    def wait(self):
        return self._code

    def terminate(self):
        pass


@pytest.fixture
def fake_docker(monkeypatch):
    docker = FakeDocker()
    monkeypatch.setattr(cli.subprocess, "run", docker.run)
    monkeypatch.setattr(cli.subprocess, "Popen", docker.popen)
    monkeypatch.setattr(cli, "download_record", lambda version: RECORD)
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)
    monkeypatch.setattr(cli, "ENGINE_VERSION", "0.5.0")
    monkeypatch.setattr(cli, "make_executor",
                        lambda image: cli.LocalDockerExecutor(image, gpus=False,
                                                               command_runner=docker.run))
    return docker


def test_engine_build_pulls_this_computers_image_by_digest_and_tags_the_default(fake_docker):
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == 0, result.output
    reference = f"{REPOSITORY}@{ARM64_MANIFEST}"
    assert ["docker", "pull", "--platform", "linux/arm64", reference] in fake_docker.commands
    assert ["docker", "tag", reference, DEFAULT_IMAGE] in fake_docker.commands
    assert json.loads(result.stdout) == {
        "schema": "qcw.engine-build.v1", "image": DEFAULT_IMAGE, "digest": ARM64_IMAGE_ID,
        "source": reference, "architecture": "arm64", "variant": "cpu"}


def test_engine_build_pulls_the_gpu_image_on_amd64_with_an_nvidia_gpu(fake_docker, monkeypatch):
    fake_docker.server_arch, fake_docker.image_arch = "amd64", "amd64"
    fake_docker.image_id = GPU_IMAGE_ID
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/bin/nvidia-smi")
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == 0, result.output
    assert ["docker", "pull", "--platform", "linux/amd64",
            f"{REPOSITORY}@{GPU_MANIFEST}"] in fake_docker.commands
    assert json.loads(result.stdout)["variant"] == "gpu"


def test_engine_build_on_arm64_with_an_nvidia_gpu_pulls_the_cpu_image_and_says_why(
        fake_docker, monkeypatch):
    monkeypatch.setattr(cli.shutil, "which", lambda name: "/usr/bin/nvidia-smi")
    result = runner.invoke(cli.app, ["engine", "build"])
    assert result.exit_code == 0, result.output
    assert "The GPU engine image is not published for arm64 yet" in result.stderr
    assert ["docker", "pull", "--platform", "linux/arm64",
            f"{REPOSITORY}@{ARM64_MANIFEST}"] in fake_docker.commands


def test_engine_build_pulls_the_variant_named_on_the_command_line(fake_docker):
    fake_docker.server_arch, fake_docker.image_arch = "amd64", "amd64"
    fake_docker.image_id = AMD64_IMAGE_ID
    result = runner.invoke(cli.app, ["engine", "build", "--variant", "cpu", "--json"])
    assert result.exit_code == 0, result.output
    assert ["docker", "pull", "--platform", "linux/amd64",
            f"{REPOSITORY}@{AMD64_MANIFEST}"] in fake_docker.commands


def test_engine_build_refuses_a_variant_the_release_does_not_publish(fake_docker):
    result = runner.invoke(cli.app, ["engine", "build", "--variant", "gpu-full", "--json"])
    assert result.exit_code == EXIT_ENGINE
    assert "no gpu-full image for arm64" in json.loads(result.stdout)["error"]
    assert not any(c[1] == "pull" for c in fake_docker.commands)


def test_engine_build_refuses_an_unknown_variant(fake_docker):
    assert runner.invoke(cli.app, ["engine", "build", "--variant", "gh200"]).exit_code == 2


def test_engine_build_refuses_a_pulled_image_whose_id_differs_from_the_release_record(
        fake_docker):
    fake_docker.image_id = "sha256:" + "9" * 64
    result = runner.invoke(cli.app, ["engine", "build"])
    assert result.exit_code == EXIT_ENGINE
    assert "differs from the image the release records" in result.output
    assert not any(c[1] == "tag" for c in fake_docker.commands)


def test_engine_build_refuses_a_pulled_image_for_another_architecture(fake_docker):
    fake_docker.image_arch = "amd64"
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == EXIT_ENGINE
    assert "is for amd64" in json.loads(result.stdout)["error"]


def test_a_failed_pull_exits_4_and_keeps_stdout_clean(fake_docker):
    fake_docker.pull_code = 1
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == EXIT_ENGINE
    assert "docker pull failed with exit code 1" in json.loads(result.stdout)["error"]
    assert "Pull complete" in result.stderr


def test_a_release_record_that_cannot_be_read_exits_4_with_its_message(fake_docker,
                                                                       monkeypatch):
    def missing(version):
        raise ReleaseRecordError(f"The release record of version {version} could not be "
                                 "downloaded from GitHub: HTTP 404. Build from source with: "
                                 "qcw engine build --from-source")

    monkeypatch.setattr(cli, "download_record", missing)
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == EXIT_ENGINE
    assert json.loads(result.stdout)["error"].endswith("qcw engine build --from-source")


def test_a_checkout_whose_engine_version_has_no_published_image_suggests_from_source(
        fake_docker, monkeypatch):
    monkeypatch.setattr(cli, "ENGINE_VERSION", "0.6.0")
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == EXIT_ENGINE
    error = json.loads(result.stdout)["error"]
    assert "engine version 0.6.0" in error and "--from-source" in error


def test_engine_build_from_source_runs_docker_build_with_the_jobs_setting(fake_docker):
    result = runner.invoke(cli.app, ["engine", "build", "--from-source", "--jobs", "1",
                                     "--json"])
    assert result.exit_code == 0, result.output
    builds = [c for c in fake_docker.commands if c[:2] == ["docker", "build"]]
    assert len(builds) == 1 and "BUILD_JOBS=1" in builds[0]
    assert f"ENGINE_VERSION={cli.ENGINE_VERSION}" in builds[0]
    assert builds[0][builds[0].index("--target") + 1] == "engine-cpu"
    assert not any(c[1] == "pull" for c in fake_docker.commands)
    assert json.loads(result.stdout) == {
        "schema": "qcw.engine-build.v1", "image": DEFAULT_IMAGE, "digest": ARM64_IMAGE_ID,
        "source": "from-source", "architecture": "arm64", "variant": "cpu"}


@pytest.mark.parametrize(("server_arch", "nvidia_smi", "variant", "target"), [
    ("amd64", "/usr/bin/nvidia-smi", None, "engine-gpu"),
    ("amd64", None, None, "engine-cpu"),
    ("arm64", "/usr/bin/nvidia-smi", None, "engine-gpu"),
    ("arm64", None, None, "engine-cpu"),
    ("amd64", None, "gpu-full", "engine-gpu-full"),
    ("arm64", None, "cpu-full", "engine-cpu-full"),
])
def test_engine_build_from_source_builds_the_target_of_the_chosen_variant(
        fake_docker, monkeypatch, server_arch, nvidia_smi, variant, target):
    fake_docker.server_arch = server_arch
    monkeypatch.setattr(cli.shutil, "which", lambda name: nvidia_smi)
    args = ["engine", "build", "--from-source", "--json"]
    args += ["--variant", variant] if variant else []
    assert runner.invoke(cli.app, args).exit_code == 0
    build = next(c for c in fake_docker.commands if c[:2] == ["docker", "build"])
    assert build[build.index("--target") + 1] == target


def test_engine_build_from_source_builds_the_gh200_gpu_image_on_arm64(fake_docker):
    result = runner.invoke(cli.app, ["engine", "build", "--from-source", "--variant", "gpu",
                                     "--json"])
    assert result.exit_code == 0, result.output
    build = next(c for c in fake_docker.commands if c[:2] == ["docker", "build"])
    assert build[build.index("--target") + 1] == "engine-gpu"


def test_engine_build_without_docker_says_to_install_it(fake_docker, monkeypatch):
    def missing(command, *args, **kwargs):
        raise FileNotFoundError("docker")

    monkeypatch.setattr(cli.subprocess, "run", missing)
    result = runner.invoke(cli.app, ["engine", "build", "--json"])
    assert result.exit_code == EXIT_ENGINE
    assert "Docker was not found" in json.loads(result.stdout)["error"]



def test_a_failed_build_from_source_exits_4_names_the_step_and_keeps_stdout_clean(fake_docker):
    fake_docker.build_lines = ["#5 [core 3/9] RUN pip install x\n", "#5 ERROR: it broke\n"]
    fake_docker.build_code = 1
    result = runner.invoke(cli.app, ["engine", "build", "--from-source", "--json"])
    assert result.exit_code == EXIT_ENGINE
    error = json.loads(result.stdout)
    assert error["schema"] == "qcw.error.v1"
    assert error["error"] == ("docker build failed with exit code 1 at step: "
                              "#5 [core 3/9] RUN pip install x")
    assert "it broke" in result.stderr
