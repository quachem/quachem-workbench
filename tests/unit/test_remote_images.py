import io
import json
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

import pytest
from conftest import IMAGE_ID, login, slurm_target, ssh_target
from conftest import local_docker as _local_docker
from remote_fakes import PASSWORD

from qchem_workbench.executors.base import EngineUnavailable
from qchem_workbench.remote.images import (
    BuildNotRunning,
    BuildRunning,
    ImageProvisioner,
    _enroot_build_script,
    build_state,
    engine_image,
    managed_sif,
)

ROOT = "/home/clg_test/qcw"


def _docker(archive: bytes, *args, **options) -> dict:
    """The stand-in docker CLI (conftest.local_docker) as ImageProvisioner's run and popen."""
    docker = _local_docker(archive, *args, **options)
    return {"run": docker, "popen": docker.popen}


def _complete(fake, rc=0):
    """A build that ends with exit code rc on the fake host."""
    return lambda seconds: fake.complete_image_build(SIF, IMAGE_ID, rc=rc)


def _later(fake, then=None):
    """A wait between two checks of a build: the clock moves past the target's poll interval,
    as it would in real time, then `then` runs."""
    def wait(seconds):
        fake.clock.advance(seconds=600)
        if then is not None:
            then(seconds)
    return wait
SIF = f"{ROOT}/images/qcw-engine-cccccccccccc.sif"
TAR = f"{ROOT}/images/qcw-engine-cccccccccccc.tar"


def _cluster(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")


def _provisioner(hub, cluster, archive=b"docker archive bytes", *, rc=0, **options):
    def finish(seconds):
        cluster.complete_image_build(SIF, IMAGE_ID, rc=rc)
    return ImageProvisioner(hub, **_docker(archive), check_seconds=0, wait=_later(cluster, finish),
                            **options)


def test_a_cluster_image_is_uploaded_built_in_a_slurm_job_and_recorded_by_image_id(
        hub, cluster):
    _cluster(hub, cluster)
    saved = []
    provisioner = ImageProvisioner(hub, **_docker(b"docker archive bytes", saved),
                                   check_seconds=0,
                                   wait=_later(cluster, _complete(cluster)))
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", SIF, IMAGE_ID)
    build = next(j for j in cluster.jobs.values() if j.name == "qcw-image-cccccccccccc")
    assert (build.directives["--cpus-per-task"], build.directives["--mem"],
            build.directives["--time"], build.directives["--partition"]) == (
        "4", "16G", "2:00:00", "compute")
    script = cluster.path(build.script).read_text(encoding="utf-8")
    assert f"apptainer build --force {SIF}.partial docker-archive://{TAR}" in script
    image = engine_image(hub, "hpc")  # the provisioner probed again when the build ended
    assert (image.reference, image.digest) == (SIF, IMAGE_ID)
    assert saved and not saved[0].exists()  # the local archive is removed after the upload


def test_the_upload_is_checked_by_its_sha256_on_the_cluster_before_the_build(
        hub, cluster, monkeypatch):
    _cluster(hub, cluster)
    real_run = hub.run

    def corrupt(name, command, **kwargs):
        if command[:1] == ["sha256sum"] and command[1].endswith(".tar.partial"):
            cluster.path(command[1]).write_bytes(b"damaged in transit")
        return real_run(name, command, **kwargs)
    monkeypatch.setattr(hub, "run", corrupt)
    state = _provisioner(hub, cluster).start("hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed"
    assert state.message.startswith(f"The upload of qcw-engine:0.1.0 to 127.0.0.1 arrived "
                                    f"damaged: {TAR}.partial has the SHA-256 ")
    assert not any(j.name.startswith("qcw-image-") for j in cluster.jobs.values())


def test_a_failed_build_reports_the_exit_code_and_its_log_and_leaves_no_sif(hub, cluster):
    _cluster(hub, cluster)
    state = _provisioner(hub, cluster, rc=255).start("hpc", "qcw-engine:0.1.0",
                                                     background=False)
    assert state.state == "failed"
    assert state.message.startswith("apptainer build exited with code 255 on 127.0.0.1. Its "
                                    f"output is in {ROOT}/images/build-cccccccccccc-")
    assert build_state(hub, "hpc").state == "failed"
    assert not cluster.path(SIF).exists() and hub.image_path("hpc") is None


def test_a_rebuild_never_reads_the_exit_file_of_an_earlier_build(hub, cluster):
    _cluster(hub, cluster)
    assert _provisioner(hub, cluster, rc=255).start(
        "hpc", "qcw-engine:0.1.0", background=False).state == "failed"
    checks = []

    def finish_on_second_check(seconds):
        checks.append(seconds)
        if len(checks) == 2:
            cluster.complete_image_build(SIF, IMAGE_ID)
    provisioner = ImageProvisioner(hub, **_docker(b"docker archive bytes"),
                                   check_seconds=0, wait=_later(cluster, finish_on_second_check))
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "ready" and len(checks) == 2


def test_a_sif_that_changed_after_it_was_built_is_refused_before_a_job_uses_it(hub, cluster):
    _cluster(hub, cluster)
    assert _provisioner(hub, cluster).start("hpc", "qcw-engine:0.1.0",
                                            background=False).state == "ready"
    cluster.path(SIF).write_bytes(b"something else entirely, and longer")
    hub.refresh_facts("hpc")
    with pytest.raises(EngineUnavailable, match="differs from the one the workbench built"):
        engine_image(hub, "hpc")


def test_a_stalled_upload_fails_the_build_plainly_and_starts_no_job(hub, cluster):
    _cluster(hub, cluster)
    cluster.slow_upload = (20.0, 2)
    state = _provisioner(hub, cluster, archive=b"x" * (4 * 2**20)).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed" and "made no progress for 120 s" in state.message
    assert not any(j.name.startswith("qcw-image-") for j in cluster.jobs.values())


def test_a_docker_workstation_loads_the_image_and_checks_its_image_id(hub, workstation):
    hub.set_config(ssh_target(workstation))
    login(hub, "ws", {"Password: ": PASSWORD})
    ready = []
    provisioner = ImageProvisioner(
        hub, **_docker(f"qcw-engine:0.1.0|{IMAGE_ID}|layers".encode()),
        check_seconds=0, on_ready=lambda name, ref: ready.append((name, ref)))
    state = provisioner.start("ws", "qcw-engine:0.1.0", background=False)
    assert state.state == "ready" and ready == [("ws", "qcw-engine:0.1.0")]
    assert workstation.docker_images["qcw-engine:0.1.0"] == IMAGE_ID


def test_a_docker_workstation_that_loads_a_different_image_fails_the_build(hub, workstation):
    hub.set_config(ssh_target(workstation))
    login(hub, "ws", {"Password: ": PASSWORD})
    provisioner = ImageProvisioner(
        hub, **_docker(b"qcw-engine:0.1.0|sha256:" + b"d" * 64 + b"|layers"),
        check_seconds=0)
    state = provisioner.start("ws", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed" and "has the image ID sha256:dddd" in state.message


def test_building_needs_the_interactive_login(hub, cluster):
    hub.set_config(slurm_target(cluster))
    state = ImageProvisioner(hub, **_docker(b"x")).start("hpc", "qcw-engine:0.1.0",
                                                                 background=False)
    assert state.state == "failed"
    assert state.message.startswith("Not connected to 127.0.0.1")


def test_a_build_never_uses_the_automation_host(hub, cluster, tmp_path):
    import asyncssh

    from qchem_workbench.jobs.targets import AutomationConfig

    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "automation_key")
    cluster.automation_keys.append(key.convert_to_public())
    hub.hostkeys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    hub.set_config(slurm_target(cluster, remote_fields={"automation": AutomationConfig(
        host="127.0.0.1", port=cluster.port, identity_file=str(tmp_path / "automation_key"),
        source_addresses=("127.0.0.1",))}))
    state = _provisioner(hub, cluster).start("hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed" and "interactive login" in state.message
    assert cluster.logins == [] and cluster.commands() == []


def test_the_managed_sif_is_named_by_the_first_twelve_hex_digits_of_the_image_id():
    assert managed_sif(ROOT, IMAGE_ID) == SIF


def test_every_value_in_the_build_script_is_checked_before_it_is_written():
    from qchem_workbench.remote.commands import UnsafeCommand
    from qchem_workbench.remote.images import _build_script

    token = "cccccccccccc-abcd1234"
    with pytest.raises(UnsafeCommand, match="module"):
        _build_script(ROOT, token, IMAGE_ID, TAR, SIF, None, ("apptainer; rm -rf ~",))
    with pytest.raises(UnsafeCommand, match="SIF path"):
        _build_script(ROOT, token, IMAGE_ID, TAR, SIF + " $(id)", None, ())
    with pytest.raises(ValueError, match="image ID"):
        _build_script(ROOT, token, "sha256:$(id)", TAR, SIF, None, ())


def test_an_apptainer_workstation_builds_the_image_detached_and_records_it(hub, workstation):
    from conftest import ssh_target as target

    hub.set_config(target(workstation, remote_fields={"runtime": "apptainer", "image": None}))
    login(hub, "ws", {"Password: ": PASSWORD})
    sif = f"{ROOT}/images/qcw-engine-cccccccccccc.sif"
    provisioner = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                                   wait=_later(workstation, lambda s: workstation
                                               .complete_image_build(sif, IMAGE_ID)))
    state = provisioner.start("ws", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", sif, IMAGE_ID)
    assert workstation.image_builds and workstation.image_builds[0].startswith(
        f"nohup sh {ROOT}/images/build-cccccccccccc-")
    assert not [j for j in workstation.jobs.values()]  # no Slurm on a workstation


# Disk space, the build job's own state, cancel and restart (Plan 3, Task 13) ----------------

class _ServiceStopped(BaseException):
    """Ends a provisioning thread the way a stopping service does, leaving its record."""


def _until(check, what, seconds=20.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if value := check():
            return value
        time.sleep(0.01)
    raise AssertionError(f"{what} did not happen within {seconds} s")


def _build_job(cluster):
    return next(j for j in cluster.jobs.values() if j.name.startswith("qcw-image-"))


def _stop_once_building(seconds):
    raise _ServiceStopped()


def test_docker_save_is_refused_when_the_local_disk_lacks_room_for_the_image_and_a_margin(
        hub, cluster):
    _cluster(hub, cluster)
    docker = _local_docker(b"archive", size=4 * 2**30)
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                                   free_bytes=lambda path: 2 * 2**30)
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed"
    assert state.message == (
        f"docker save needs about 5.0 GB free on the disk that holds {hub.target_dir('hpc')}: "
        "the image takes about 4.0 GB, and the workbench keeps 1.0 GB more free. The disk has "
        "2.0 GB free. Free some space there and build the image again.")
    assert not [c for c in docker.calls if c[1] == "save"]
    assert not [c for c in cluster.commands() if c.startswith("sh -c")]


def test_a_build_job_cancelled_outside_the_workbench_ends_the_wait_as_cancelled(hub, cluster):
    _cluster(hub, cluster)

    def cancel_on_the_cluster(seconds):
        _build_job(cluster).state = "CANCELLED"
    provisioner = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                                   wait=_later(cluster, cancel_on_the_cluster))
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.build_job) == ("cancelled", "4242")
    assert state.message == ("The image build job 4242 on 127.0.0.1 was cancelled outside the "
                             "workbench before it finished. Build the image again.")
    assert "sacct -j 4242 -n -P -o JobID,JobName,State,ExitCode,Reason" in cluster.commands()


def test_a_build_job_that_slurm_stopped_at_its_time_limit_is_recorded_as_failed(hub, cluster):
    _cluster(hub, cluster)

    def time_out(seconds):
        _build_job(cluster).state = "TIMEOUT"
    state = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                             wait=_later(cluster, time_out)).start("hpc", "qcw-engine:0.1.0",
                                                                    background=False)
    assert state.state == "failed"
    assert state.message.startswith("The image build job 4242 on 127.0.0.1 ended as TIMEOUT "
                                    "before the build finished (its time limit is 2:00:00). "
                                    f"Its output is in {ROOT}/images/build-cccccccccccc-")


def test_a_build_job_that_slurm_no_longer_knows_is_recorded_as_failed(hub, cluster):
    _cluster(hub, cluster)
    state = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                             wait=_later(cluster, lambda s: cluster.purge(
                                 _build_job(cluster).slurm_id))).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.message) == (
        "failed", "Slurm no longer knows the image build job 4242 on 127.0.0.1, and the build "
                  "left no exit code. Build the image again.")


def test_cancelling_a_cluster_build_cancels_its_slurm_job_and_records_the_cancel(hub, cluster):
    _cluster(hub, cluster)
    provisioner = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                                   wait=_later(cluster, lambda s: time.sleep(0.01)))
    provisioner.start("hpc", "qcw-engine:0.1.0")
    _until(lambda: build_state(hub, "hpc").build_job, "the build job")
    provisioner.cancel("hpc")
    state = _until(lambda: (s := build_state(hub, "hpc")).state == "cancelled" and s,
                   "the cancel")
    assert state.message == "You cancelled the image build (Slurm job 4242) on 127.0.0.1."
    assert _build_job(cluster).state == "CANCELLED" and "scancel 4242" in cluster.commands()


def test_cancelling_during_the_upload_stops_it_and_starts_no_build_job(hub, cluster):
    _cluster(hub, cluster)
    cluster.slow_upload = (20.0, None)
    provisioner = ImageProvisioner(hub, **_docker(b"x" * (8 * 2**20)), check_seconds=0,
                                   wait=_later(cluster, lambda s: time.sleep(0.01)))
    before = cluster.clock()
    provisioner.start("hpc", "qcw-engine:0.1.0")
    _until(lambda: cluster.clock() > before, "the first piece of the upload")
    provisioner.cancel("hpc")
    state = _until(lambda: (s := build_state(hub, "hpc")).state == "cancelled" and s,
                   "the cancel")
    assert state.message == "You cancelled the image build during the upload to 127.0.0.1."
    assert not [j for j in cluster.jobs.values() if j.name.startswith("qcw-image-")]
    # The partial file is removed before the cancel is recorded, over the same login.
    assert f"rm -f {TAR}.partial" in cluster.commands()
    assert hub.interactive_open("hpc") and len(cluster.logins) == 1


def test_a_second_build_while_one_runs_is_refused_until_the_first_ends(hub, cluster):
    _cluster(hub, cluster)
    provisioner = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                                   wait=_later(cluster, lambda s: time.sleep(0.01)))
    provisioner.start("hpc", "qcw-engine:0.1.0")
    _until(lambda: build_state(hub, "hpc").build_job, "the build job")
    with pytest.raises(BuildRunning, match="cancel it first with: qcw targets image cancel"):
        provisioner.start("hpc", "qcw-engine:0.1.0")
    provisioner.cancel("hpc")
    _until(lambda: build_state(hub, "hpc").state == "cancelled", "the cancel")


def test_cancelling_when_no_build_runs_is_refused(hub, cluster):
    _cluster(hub, cluster)
    with pytest.raises(BuildNotRunning, match="its engine image is missing"):
        ImageProvisioner(hub, **_docker(b"archive")).cancel("hpc")


def test_after_a_restart_a_build_recorded_as_building_is_followed_to_its_end(hub, cluster):
    _cluster(hub, cluster)
    first = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                             wait=_stop_once_building)
    with pytest.raises(_ServiceStopped):
        first.start("hpc", "qcw-engine:0.1.0", background=False)
    recorded = build_state(hub, "hpc")
    assert (recorded.state, recorded.build_job) == ("building", "4242")
    again = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                             wait=_later(cluster, _complete(cluster)))
    again.resume()
    state = _until(lambda: (s := build_state(hub, "hpc")).state == "ready" and s,
                   "the followed build to end")
    assert (state.reference, state.digest) == (SIF, IMAGE_ID)


def test_after_a_restart_an_upload_that_was_cut_off_is_recorded_as_failed(hub, cluster):
    _cluster(hub, cluster)
    docker = _local_docker(b"archive")

    def stop_during_save(args, **kwargs):
        raise _ServiceStopped()
    with pytest.raises(_ServiceStopped):
        ImageProvisioner(hub, run=docker, popen=stop_during_save).start(
            "hpc", "qcw-engine:0.1.0", background=False)
    assert build_state(hub, "hpc").state == "uploading"
    ImageProvisioner(hub, run=docker, popen=docker.popen).resume()
    state = build_state(hub, "hpc")
    assert (state.state, state.message) == (
        "failed", "The workbench service stopped during the upload of the engine image. Build "
                  "the image again.")


def test_a_build_that_no_thread_follows_is_cancelled_at_once(hub, cluster):
    _cluster(hub, cluster)
    with pytest.raises(_ServiceStopped):
        ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                         wait=_stop_once_building).start("hpc", "qcw-engine:0.1.0",
                                                         background=False)
    state = ImageProvisioner(hub, **_docker(b"archive")).cancel("hpc")
    assert (state.state, state.message) == (
        "cancelled", "You cancelled the image build (Slurm job 4242) on 127.0.0.1.")
    assert _build_job(cluster).state == "CANCELLED"


def test_a_cancel_that_cannot_reach_the_cluster_leaves_the_build_running(hub, cluster,
                                                                         stepped_wait):
    from qchem_workbench.remote.hub import NotConnected

    _cluster(hub, cluster)
    provisioner = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                                   wait=stepped_wait)
    provisioner.start("hpc", "qcw-engine:0.1.0")
    stepped_wait.paused()
    assert build_state(hub, "hpc").build_job == "4242"
    hub.disconnect("hpc")
    with pytest.raises(NotConnected):
        provisioner.cancel("hpc")
    assert build_state(hub, "hpc").state == "building"
    assert _build_job(cluster).state == "PENDING"
    cluster.clock.advance(seconds=600)  # the next check is due on the target's poll gate
    stepped_wait.step()
    assert build_state(hub, "hpc").message == (
        f"Building {SIF} on 127.0.0.1; the workbench checks the build again when you connect.")
    login(hub, "hpc")
    cluster.clock.advance(seconds=600)
    stepped_wait.step()
    assert (build_state(hub, "hpc").state, build_state(hub, "hpc").message) == (
        "building", f"Building {SIF} on 127.0.0.1 in Slurm job 4242.")
    provisioner.cancel("hpc")
    stepped_wait.step()
    assert (build_state(hub, "hpc").state, _build_job(cluster).state) == (
        "cancelled", "CANCELLED")


# Review fixes, round 2: references, remote disk, partial files, rebuilds, docker save ---------

def test_an_image_reference_that_could_read_as_an_option_never_reaches_docker(hub, cluster):
    _cluster(hub, cluster)
    docker = _local_docker(b"archive")
    with pytest.raises(ValueError, match="is not a local Docker image reference"):
        ImageProvisioner(hub, run=docker, popen=docker.popen).start("hpc", "-v=/:/host")
    assert docker.calls == [] and build_state(hub, "hpc").state == "missing"


def test_an_upload_is_refused_plainly_when_the_host_disk_lacks_room(hub, cluster):
    _cluster(hub, cluster)
    cluster.df_free_kb = 1024 * 1024  # 1 GB free
    state = _provisioner(hub, cluster, archive=b"x" * 2**20).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.message) == ("failed", (
        f"The disk that holds {ROOT}/images on 127.0.0.1 has 1.0 GB free, and the upload and "
        "the build need about 1.0 GB: 0.0 GB for the archive, about as much again for the "
        "image file, and 1.0 GB more. Free some space there, or choose a remote_root on a "
        "larger disk, and build the image again."))
    assert not any(c.startswith("sh -c") for c in cluster.commands())


def test_a_stalled_upload_leaves_no_partial_file_on_the_host(hub, cluster):
    _cluster(hub, cluster)
    cluster.slow_upload = (20.0, 2)
    state = _provisioner(hub, cluster, archive=b"x" * (4 * 2**20)).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed"
    assert f"rm -f {TAR}.partial" in cluster.commands()
    assert not cluster.path(f"{TAR}.partial").exists()


def test_a_failed_rebuild_keeps_the_verified_image_in_use(hub, cluster):
    _cluster(hub, cluster)
    assert _provisioner(hub, cluster).start("hpc", "qcw-engine:0.1.0",
                                            background=False).state == "ready"
    during = []
    rebuild = ImageProvisioner(hub, **_docker(b"docker archive bytes"), check_seconds=0,
                               wait=_later(cluster, lambda s: (
                                   during.append(hub.image_path("hpc")),
                                   cluster.complete_image_build(SIF, IMAGE_ID, rc=255))))
    assert rebuild.start("hpc", "qcw-engine:0.1.0", background=False).state == "failed"
    assert during == [SIF]  # still in use while the rebuild ran
    assert hub.image_path("hpc") == SIF
    image = engine_image(hub, "hpc")
    assert (image.reference, image.digest) == (SIF, IMAGE_ID)


def test_a_cancel_stops_docker_save_and_leaves_no_archive(hub, cluster):
    import threading

    _cluster(hub, cluster)
    saved, never = [], threading.Event()
    docker = _local_docker(b"archive", saved, save_waits=never)
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen)
    provisioner.start("hpc", "qcw-engine:0.1.0")
    _until(lambda: [c for c in docker.calls if c[1] == "save"], "docker save")
    provisioner.cancel("hpc")
    state = _until(lambda: (s := build_state(hub, "hpc")).state == "cancelled" and s,
                   "the cancel")
    assert state.message == ("You cancelled the image build while docker save wrote "
                             "qcw-engine:0.1.0.")
    assert saved == [] and not list(hub.target_dir("hpc").glob("upload-*.tar"))


def test_a_docker_save_that_never_ends_is_stopped_at_its_time_limit(hub, cluster, monkeypatch):
    import threading

    from qchem_workbench.remote import images

    _cluster(hub, cluster)
    monkeypatch.setattr(images, "SAVE_TIMEOUT_SECONDS", 0.3)
    docker = _local_docker(b"archive", save_waits=threading.Event())
    state = ImageProvisioner(hub, run=docker, popen=docker.popen).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.message) == ("failed", (
        "docker save qcw-engine:0.1.0 did not finish within 0.3 s, so the workbench stopped "
        "it. Build the image again."))


# Pyxis and enroot -------------------------------------------------------------------------

SQSH = f"{ROOT}/images/qcw-engine-cccccccccccc.sqsh"
ROOTFS_TAR = f"{ROOT}/images/qcw-engine-cccccccccccc.rootfs.tar"
ENV_FILE = f"{ROOT}/images/qcw-engine-cccccccccccc.env"


def _enroot_cluster(hub, cluster):
    hub.set_config(slurm_target(cluster, remote_fields={"runtime": "enroot"}))
    login(hub, "hpc")


def test_an_enroot_image_is_exported_uploaded_with_its_environment_and_built_with_mksquashfs(
        hub, cluster):
    from conftest import ENROOT_ENVIRONMENT

    _enroot_cluster(hub, cluster)
    saved = []
    docker = _local_docker(b"flat root filesystem", saved)
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                                   wait=_later(cluster, lambda s: cluster.complete_image_build(
                                       SQSH, IMAGE_ID)))
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", SQSH, IMAGE_ID)
    build = _build_job(cluster)
    token = build.script.rsplit("/build-", 1)[1].removesuffix(".sh")
    container = f"qcw-export-hpc-{token}"
    assert [c[1:] for c in docker.calls if c[1] in ("create", "export", "rm", "save")] == [
        ["create", "--name", container, "qcw-engine:0.1.0"],
        ["export", "-o", str(saved[0]), container],
        ["rm", "-f", container]]
    assert saved[0].name == "upload-cccccccccccc.rootfs.tar" and not saved[0].exists()
    assert cluster.path(ENV_FILE).read_text(encoding="utf-8") == ENROOT_ENVIRONMENT
    script = cluster.path(build.script).read_text(encoding="utf-8")
    assert f"tar -xf {ROOTFS_TAR} -C \"$ROOTFS\"" in script
    assert (f'mksquashfs "$ROOTFS" {SQSH}.partial -noappend -all-root -comp zstd '
            "-processors 4 -mem 4G") in script
    assert hub.image_path("hpc") == SQSH
    image = engine_image(hub, "hpc")
    assert (image.reference, image.digest) == (SQSH, IMAGE_ID)


def test_an_image_environment_value_with_shell_characters_stops_the_build_before_the_upload(
        hub, cluster):
    _enroot_cluster(hub, cluster)
    docker = _local_docker(b"archive", env=["PATH=/usr/bin", "GREETING=$(id)"])
    state = ImageProvisioner(hub, run=docker, popen=docker.popen).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.message) == ("failed", (
        "The engine image qcw-engine:0.1.0 cannot be built for enroot: the image's environment "
        "variable 'GREETING' is not a plain NAME=value pair (a value may hold letters, digits "
        "and _@%+=:,./- only), so the workbench does not write it into the enroot image."))
    assert not [c for c in docker.calls if c[1] in ("create", "export")]
    assert not [c for c in cluster.commands() if c.startswith("sh -c")]


def test_an_enroot_build_on_a_node_without_mksquashfs_says_so(hub, cluster):
    _enroot_cluster(hub, cluster)
    docker = _local_docker(b"archive")
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                             wait=_later(cluster, lambda s: cluster.complete_image_build(
                                 SQSH, IMAGE_ID, rc=96))).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed"
    assert state.message.startswith(
        "mksquashfs is not on the compute node, so the image could not be built on 127.0.0.1. "
        "Ask the site for squashfs-tools on its compute nodes, or use the Apptainer runtime if "
        f"the cluster offers it. The build's output is in {ROOT}/images/build-cccccccccccc-")
    assert hub.image_path("hpc") is None


def test_a_cancel_stops_docker_export_and_removes_its_container(hub, cluster):
    import threading

    _enroot_cluster(hub, cluster)
    saved, never = [], threading.Event()
    docker = _local_docker(b"archive", saved, save_waits=never)
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen)
    provisioner.start("hpc", "qcw-engine:0.1.0")
    _until(lambda: [c for c in docker.calls if c[1] == "export"], "docker export")
    provisioner.cancel("hpc")
    state = _until(lambda: (s := build_state(hub, "hpc")).state == "cancelled" and s,
                   "the cancel")
    assert state.message == ("You cancelled the image build while docker export wrote "
                             "qcw-engine:0.1.0.")
    created = next(c for c in docker.calls if c[1] == "create")[3]
    assert docker.calls[-1][1:] == ["rm", "-f", created]
    assert saved == [] and not list(hub.target_dir("hpc").glob("upload-*.tar"))


def test_builds_for_two_targets_use_their_own_export_containers_and_remove_only_their_own(
        hub, cluster):
    import re

    for name in ("hpc", "hpc2"):
        hub.set_config(slurm_target(cluster, name=name, remote_fields={"runtime": "enroot"}))
        login(hub, name)
    docker = _local_docker(b"archive")
    for name in ("hpc", "hpc2"):
        ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                         wait=_later(cluster, lambda s: cluster.complete_image_build(
                             SQSH, IMAGE_ID))).start(name, "qcw-engine:0.1.0", background=False)
    calls = [c[1:] for c in docker.calls if c[1] in ("create", "rm")]
    names = [c[2] for c in calls if c[0] == "create"]
    assert [bool(re.fullmatch(rf"qcw-export-{t}-cccccccccccc-[0-9a-f]{{8}}", n))
            for t, n in zip(("hpc", "hpc2"), names, strict=True)] == [True, True]
    assert calls == [["create", "--name", names[0], "qcw-engine:0.1.0"],
                     ["rm", "-f", names[0]],
                     ["create", "--name", names[1], "qcw-engine:0.1.0"],
                     ["rm", "-f", names[1]]]


def test_the_image_environment_leaves_out_the_nvidia_variables_and_sets_home_to_tmp():
    from conftest import ENGINE_ENV, ENROOT_ENVIRONMENT

    from qchem_workbench.remote.images import image_environment

    assert image_environment(json.dumps(ENGINE_ENV)) == ENROOT_ENVIRONMENT
    assert image_environment('["EMPTY="]') == "EMPTY=\nHOME=/tmp\n"
    assert image_environment("null") == "HOME=/tmp\n"


@pytest.mark.parametrize("entry", ['A=`id`', 'A="quoted"', "A=back\\slash", "1A=x", "NOVALUE",
                                   "A=line\nbreak", "A=semi;colon", "A=with space",
                                   "A=less<than"])
def test_the_image_environment_refuses_an_entry_that_is_not_a_plain_name_value_pair(entry):
    import json

    from qchem_workbench.remote.images import image_environment

    with pytest.raises(ValueError, match="is not a plain NAME=value pair"):
        image_environment(json.dumps([entry]))


def test_every_value_in_the_enroot_build_script_is_checked_before_it_is_written():
    from qchem_workbench.remote.commands import UnsafeCommand
    from qchem_workbench.remote.images import _enroot_build_script

    token = "cccccccccccc-abcd1234"
    with pytest.raises(UnsafeCommand, match="environment file path"):
        _enroot_build_script(ROOT, token, IMAGE_ID, ROOTFS_TAR, ENV_FILE + ";id", SQSH, None,
                             ())
    with pytest.raises(UnsafeCommand, match="image path"):
        _enroot_build_script(ROOT, token, IMAGE_ID, ROOTFS_TAR, ENV_FILE, SQSH + " $(id)",
                             None, ())


SH = shutil.which("sh")
# The programs the enroot build script runs besides mksquashfs, and sleep for the tests.
BUILD_TOOLS = ("rm", "mkdir", "tar", "grep", "cp", "chmod", "mv", "cat", "sleep")
POSIX_TOOLS = SH is not None and all(shutil.which(tool) for tool in BUILD_TOOLS)


def _posix(path) -> str:
    text = Path(path).as_posix()
    return "/" + text[0].lower() + text[2:] if text[1:2] == ":" else text  # Git for Windows


def _enroot_build(tmp_path, environment: str, mksquashfs: bool | str):
    """Run the real enroot build script with sh on a small root filesystem. Only the given
    programs are on PATH, each a wrapper around the real one, and mksquashfs is a stand-in
    that writes the listing of the folder it packs and the files the build prepared. With
    mksquashfs "hang" it writes part of the image and waits, and the build is sent SIGTERM
    then, as scancel and the time limit send it to every process of the job; the exit code
    is then the script's own, as it writes no exit file."""
    root = _posix(tmp_path / "qcw")
    images = tmp_path / "qcw" / "images"
    images.mkdir(parents=True)
    with tarfile.open(images / "qcw-engine-cccccccccccc.rootfs.tar", "w") as tar:
        for name, text in (("etc/fstab", "/dev/cdrom /media/cdrom auto ro 0 0\n"),
                           ("etc/environment", "OLD=1\n"), ("opt/venv/bin/python", "")):
            info = tarfile.TarInfo(name)
            info.size = len(text)
            tar.addfile(info, io.BytesIO(text.encode()))
        locked = tarfile.TarInfo("usr/share/locked")  # unpacked without write permission
        locked.type, locked.mode = tarfile.DIRTYPE, 0o555
        tar.addfile(locked)
    (images / "qcw-engine-cccccccccccc.env").write_text(environment, encoding="utf-8",
                                                        newline="\n")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in BUILD_TOOLS:
        real = _posix(shutil.which(tool))
        (bin_dir / tool).write_text(f'#!/bin/sh\nexec "{real}" "$@"\n', encoding="utf-8",
                                    newline="\n")
    if mksquashfs == "hang":
        (bin_dir / "mksquashfs").write_text(
            '#!/bin/sh\necho partial > "$2"\necho $$ > "$2.pid"\nexec sleep 60\n',
            encoding="utf-8", newline="\n")
    elif mksquashfs:
        (bin_dir / "mksquashfs").write_text(
            '#!/bin/sh\n{ echo "$*"; cd "$1" && for d in */ */*/ */*/*/; do echo "$d"; done; '
            'cat etc/fstab etc/environment qcw-image; } > "$2"\n', encoding="utf-8",
            newline="\n")
    for script in bin_dir.iterdir():
        script.chmod(0o755)
    token = "cccccccccccc-abcd1234"
    sqsh = f"{root}/images/qcw-engine-cccccccccccc.sqsh"
    script = _enroot_build_script(root, token, IMAGE_ID,
                                  f"{root}/images/qcw-engine-cccccccccccc.rootfs.tar",
                                  f"{root}/images/qcw-engine-cccccccccccc.env", sqsh, None, ())
    (images / "build.sh").write_text(script, encoding="utf-8", newline="\n")
    scratch = tmp_path / "node-tmp"
    scratch.mkdir()
    env = {"PATH": _posix(bin_dir), "SLURM_TMPDIR": _posix(scratch)}
    if mksquashfs == "hang":
        pid_file = f"{sqsh}.partial.pid"
        driver = (f'"{_posix(SH)}" {_posix(images / "build.sh")} & pid=$!\n'
                  f"while [ ! -s {pid_file} ]; do sleep 0.1; done\n"
                  f'kill -TERM "$(cat {pid_file})" "$pid"; wait "$pid"; echo "$?"\n')
        proc = subprocess.run([SH, "-c", driver], capture_output=True, text=True, env=env,
                              timeout=60)
        (images / "qcw-engine-cccccccccccc.sqsh.partial.pid").unlink()
        return proc, images, scratch, proc.stdout.strip()
    proc = subprocess.run([SH, str(images / "build.sh")], capture_output=True, text=True,
                          env=env)
    exit_file = images / f"build-{token}.exit"
    return proc, images, scratch, exit_file.read_text(encoding="utf-8").strip()


@pytest.mark.skipif(not POSIX_TOOLS, reason="needs a POSIX sh and its tools")
def test_the_enroot_build_script_prepares_the_root_filesystem_packs_it_and_cleans_up(tmp_path):
    proc, images, scratch, code = _enroot_build(
        tmp_path, "PATH=/opt/venv/bin:/usr/bin\nHOME=/home/qcw\n", mksquashfs=True)
    assert proc.returncode == 0 and code == "0", proc.stderr
    work = f"{_posix(scratch)}/qcw-image-cccccccccccc-abcd1234"
    sqsh = images / "qcw-engine-cccccccccccc.sqsh"
    assert sqsh.read_text(encoding="utf-8") == (
        f"{work} {_posix(sqsh)}.partial -noappend -all-root -comp zstd -processors 4 -mem 4G\n"
        "bundle/\ncache/\netc/\nopt/\nusr/\nopt/venv/\nusr/share/\nopt/venv/bin/\n"
        f"usr/share/locked/\nPATH=/opt/venv/bin:/usr/bin\nHOME=/home/qcw\n{IMAGE_ID}\n")
    assert (images / "qcw-engine-cccccccccccc.sqsh.digest").read_text() == IMAGE_ID + "\n"
    assert sorted(p.name for p in images.iterdir()) == [
        "build-cccccccccccc-abcd1234.exit", "build.sh", "qcw-engine-cccccccccccc.sqsh",
        "qcw-engine-cccccccccccc.sqsh.digest"]
    assert list(scratch.iterdir()) == []


@pytest.mark.skipif(not POSIX_TOOLS, reason="needs a POSIX sh and its tools")
def test_the_enroot_build_script_exits_96_when_mksquashfs_is_missing(tmp_path):
    proc, images, scratch, code = _enroot_build(tmp_path, "HOME=/home/qcw\n", mksquashfs=False)
    assert (proc.returncode, code) == (96, "96")
    assert "mksquashfs is not on the compute node." in proc.stderr
    assert sorted(p.name for p in images.iterdir()) == [
        "build-cccccccccccc-abcd1234.exit", "build.sh"]


@pytest.mark.skipif(not POSIX_TOOLS, reason="needs a POSIX sh and its tools")
def test_the_enroot_build_script_refuses_an_environment_file_with_a_shell_line(tmp_path):
    proc, images, scratch, code = _enroot_build(tmp_path, "HOME=/home/qcw\nA=$(id)\n",
                                                mksquashfs=True)
    assert (proc.returncode, code) == (95, "95")
    assert not (images / "qcw-engine-cccccccccccc.sqsh").exists()
    assert list(scratch.iterdir()) == []


@pytest.mark.skipif(not POSIX_TOOLS, reason="needs a POSIX sh and its tools")
def test_the_enroot_build_script_removes_its_work_when_slurm_stops_it_mid_build(tmp_path):
    proc, images, scratch, code = _enroot_build(tmp_path, "HOME=/tmp\n", mksquashfs="hang")
    assert code == "143", proc.stderr
    assert sorted(p.name for p in images.iterdir()) == ["build.sh"]
    assert list(scratch.iterdir()) == []


def _log_then(cluster, then):
    """Before `then`, write the build job's output where its #SBATCH --output names it."""
    def wait(seconds):
        build = _build_job(cluster)
        script = cluster.path(build.script).read_text(encoding="utf-8")
        output = next(line.split("=", 1)[1] for line in script.splitlines()
                      if line.startswith("#SBATCH --output="))
        cluster.path(output).write_text("Parallel mksquashfs: Using 4 processors\nKilled\n",
                                        encoding="utf-8")
        then(seconds)
    return wait


def test_a_failed_enroot_build_copies_the_end_of_its_output_into_the_targets_folder(
        hub, cluster):
    _enroot_cluster(hub, cluster)
    docker = _local_docker(b"archive")
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                             wait=_later(cluster, _log_then(cluster, lambda s: (
                                 cluster.complete_image_build(SQSH, IMAGE_ID, rc=137))))).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    copies = list(hub.target_dir("hpc").glob("image-build-*.out"))
    assert len(copies) == 1
    assert copies[0].read_text(encoding="utf-8") == (
        "Parallel mksquashfs: Using 4 processors\nKilled\n")
    assert state.state == "failed"
    assert state.message.startswith(
        "The enroot image build exited with code 137 on 127.0.0.1. Code 137 means it was "
        "killed, which Slurm does when a job uses more than its memory (16G for an image "
        "build). Its output is in ")
    assert state.message.endswith(f" The workbench copied the end of that output to {copies[0]}.")


def test_a_build_job_slurm_ended_out_of_memory_says_so_and_copies_its_output(hub, cluster):
    _cluster(hub, cluster)

    def out_of_memory(seconds):
        _build_job(cluster).state = "OUT_OF_MEMORY"
    state = ImageProvisioner(hub, **_docker(b"archive"), check_seconds=0,
                             wait=_later(cluster, _log_then(cluster, out_of_memory))).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    copy = next(hub.target_dir("hpc").glob("image-build-*.out"))
    assert state.state == "failed"
    assert state.message.startswith("The image build job 4242 on 127.0.0.1 ended as "
                                    "OUT_OF_MEMORY before the build finished (it asks Slurm "
                                    "for 16G of memory).")
    assert state.message.endswith(f" The workbench copied the end of that output to {copy}.")


def test_a_failed_build_whose_output_is_missing_still_fails_with_the_remote_path(hub, cluster):
    _cluster(hub, cluster)
    state = _provisioner(hub, cluster, rc=255).start("hpc", "qcw-engine:0.1.0",
                                                     background=False)
    assert state.message.endswith(".out.")
    assert not list(hub.target_dir("hpc").glob("image-build-*.out"))


def _facts(arch, gpus=()):
    from qchem_workbench.remote.commands import RemoteFacts

    return RemoteFacts(user="u", cpus=8, tools=frozenset(), gpus=gpus, arch=arch)


def test_an_automatic_variant_follows_the_workstations_architecture_and_gpus(workstation):
    from qchem_workbench.remote.images import target_variant

    config = ssh_target(workstation)
    assert target_variant(config, _facts("x86_64", ("0",))).variant == "gpu"
    assert target_variant(config, _facts("x86_64")).variant == "cpu"
    # Without a release record the Dockerfile's images count, and it builds the GH200 gpu image.
    arm = target_variant(config, _facts("aarch64", ("0",)))
    assert arm.variant == "gpu" and arm.note is None


def test_an_automatic_variant_with_a_release_record_follows_the_images_it_publishes(
        workstation):
    from qchem_workbench.remote.images import target_variant

    config = ssh_target(workstation)
    record = _record()
    arm = target_variant(config, _facts("aarch64", ("0",)), record)
    assert arm.variant == "cpu" and "not published for arm64" in arm.note
    record["images"].append(dict(record["images"][2], arch="arm64"))
    assert target_variant(config, _facts("aarch64", ("0",)), record).variant == "gpu"


def test_an_automatic_variant_on_a_cluster_follows_whether_its_jobs_ask_for_gpus(cluster):
    from qchem_workbench.jobs.targets import SlurmConfig
    from qchem_workbench.remote.images import target_variant

    gpus = slurm_target(cluster, remote_fields={"slurm": SlurmConfig(gpus_per_job=2)})
    assert target_variant(gpus, _facts("x86_64")).variant == "gpu"
    assert target_variant(slurm_target(cluster), _facts("x86_64")).variant == "cpu"


def test_a_named_variant_is_kept_and_an_automatic_one_waits_for_the_probe(workstation):
    from qchem_workbench.remote.images import target_variant

    named = ssh_target(workstation, remote_fields={"image_variant": "cpu-full"})
    assert target_variant(named, None).variant == "cpu-full"
    assert target_variant(ssh_target(workstation), None) is None
    assert target_variant(ssh_target(workstation), _facts(None)) is None


# Engine images from GHCR (docs/decisions.md, "Engine images on remote targets") --------------

AMD64_MANIFEST, AMD64_IMAGE_ID = "sha256:" + "a" * 64, "sha256:" + "b" * 64
ARM64_MANIFEST, ARM64_IMAGE_ID = "sha256:" + "1" * 64, "sha256:" + "2" * 64
GPU_MANIFEST, GPU_IMAGE_ID = "sha256:" + "e" * 64, "sha256:" + "f" * 64
GHCR = "ghcr.io/quachem/engine"


def _record():
    from qchem_workbench import ENGINE_VERSION

    def entry(variant, arch, manifest, image_id):
        return {"variant": variant, "arch": arch, "tag": f"{ENGINE_VERSION}-{variant}",
                "gpu": variant.startswith("gpu"), "manifest_digest": manifest,
                "image_id": image_id, "index_digest": None}
    return {"schema": "qcw.engine-images.v1", "workbench_version": "0.6.0",
            "engine_version": ENGINE_VERSION, "repository": GHCR,
            "images": [entry("cpu", "amd64", AMD64_MANIFEST, AMD64_IMAGE_ID),
                       entry("cpu", "arm64", ARM64_MANIFEST, ARM64_IMAGE_ID),
                       entry("gpu", "amd64", GPU_MANIFEST, GPU_IMAGE_ID)]}


def _no_record():
    from qchem_workbench.executors.release_images import ReleaseRecordError

    raise ReleaseRecordError("The release record of version 0.6.0 could not be downloaded "
                             "from GitHub: offline")


def _ghcr_workstation(hub, workstation, arch="x86_64", registry="200"):
    """A Docker workstation whose probe reports its architecture and GHCR's answer; it has two
    GPUs, so its automatic variant is gpu where one is published."""
    workstation.probe_extra = [f"arch={arch}", f"registry={registry}"]
    hub.set_config(ssh_target(workstation))
    login(hub, "ws", {"Password: ": PASSWORD})


def _history(provisioner, hub, name):
    states = []
    provisioner.listeners.append(lambda n: states.append(build_state(hub, n)))
    return states


def test_a_docker_workstation_that_reaches_ghcr_pulls_the_image_by_digest(hub, workstation):
    from qchem_workbench import ENGINE_VERSION
    from qchem_workbench.remote.images import image_variant

    _ghcr_workstation(hub, workstation)
    workstation.registry[f"{GHCR}@{GPU_MANIFEST}"] = (GPU_IMAGE_ID, "amd64")
    docker, ready = _local_docker(b"unused"), []
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                                   record=_record, on_ready=lambda n, ref: ready.append(ref))
    state = provisioner.start("ws", "qcw-engine:0.1.0", background=False)
    tag = f"qcw-engine:{ENGINE_VERSION}-gpu-amd64"
    assert (state.state, state.reference, state.digest) == ("ready", tag, GPU_IMAGE_ID)
    assert f"docker pull --platform linux/amd64 {GHCR}@{GPU_MANIFEST}" in workstation.commands()
    assert f"docker tag {GHCR}@{GPU_MANIFEST} {tag}" in workstation.commands()
    assert not any(c[1] in ("save", "export") for c in docker.calls)
    assert ready == [tag] and image_variant(hub, "ws", GPU_IMAGE_ID) == "gpu"


def test_a_docker_workstation_whose_pull_fails_gets_the_upload_instead(hub, workstation):
    _ghcr_workstation(hub, workstation)
    workstation.pull_error = ("Error response from daemon: Get \"https://ghcr.io/v2/\": dial "
                              "tcp: lookup ghcr.io: no such host\n")
    docker = _local_docker(f"qcw-engine:0.1.0|{IMAGE_ID}|layers".encode(), variant="gpu")
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                                   record=_record)
    history = _history(provisioner, hub, "ws")
    state = provisioner.start("ws", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", "qcw-engine:0.1.0",
                                                            IMAGE_ID)
    assert history[-2].message == (
        "The target could not pull the image from GHCR (Error response from daemon: Get "
        "\"https://ghcr.io/v2/\": dial tcp: lookup ghcr.io: no such host); uploading it from "
        "this computer instead.")
    assert any(c[1] == "save" for c in docker.calls)


def test_a_pulled_image_whose_id_differs_from_the_record_fails_the_build(hub, workstation):
    _ghcr_workstation(hub, workstation)
    workstation.registry[f"{GHCR}@{GPU_MANIFEST}"] = ("sha256:" + "d" * 64, "amd64")
    docker = _local_docker(b"unused")
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, record=_record).start(
        "ws", "qcw-engine:0.1.0", background=False)
    assert state.state == "failed"
    assert state.message == (
        f"The image that 127.0.0.1 pulled has the ID sha256:{'d' * 64}, which differs from the "
        f"image the release records ({GPU_IMAGE_ID}). Build the image again.")
    assert not any(c[1] in ("save", "export") for c in docker.calls)


def test_an_upload_to_a_target_of_another_architecture_sends_the_published_image_for_it(
        hub, workstation):
    from qchem_workbench import ENGINE_VERSION

    _ghcr_workstation(hub, workstation, arch="aarch64", registry="000")
    tag = f"qcw-engine:{ENGINE_VERSION}-cpu-arm64"
    docker = _local_docker(f"{tag}|{ARM64_IMAGE_ID}|layers".encode(), variant="gpu",
                           registry={f"{GHCR}@{ARM64_MANIFEST}": (ARM64_IMAGE_ID, "arm64",
                                                                  "cpu")})
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                             record=_record).start("ws", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", tag, ARM64_IMAGE_ID)
    assert ["docker", "pull", "--platform", "linux/arm64", f"{GHCR}@{ARM64_MANIFEST}"] in \
        docker.calls
    assert ["docker", "tag", f"{GHCR}@{ARM64_MANIFEST}", tag] in docker.calls
    assert [c[-1] for c in docker.calls if c[1] == "save"] == [tag]
    assert not any(c.startswith("docker pull") for c in workstation.commands())


def test_an_upload_of_a_local_image_for_another_architecture_without_a_record_is_refused(
        hub, workstation):
    _ghcr_workstation(hub, workstation, arch="aarch64", registry="000")
    docker = _local_docker(b"unused")
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, record=_no_record).start(
        "ws", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.message) == ("failed", (
        "The local engine image qcw-engine:0.1.0 is for amd64, and 127.0.0.1 runs arm64 "
        "images. The release record of version 0.6.0 could not be downloaded from GitHub: "
        "offline"))
    assert not any(c[1] in ("save", "export") for c in docker.calls)


def test_a_variant_named_for_the_build_is_pulled_instead_of_the_automatic_one(hub, workstation):
    _ghcr_workstation(hub, workstation)
    workstation.registry[f"{GHCR}@{AMD64_MANIFEST}"] = (AMD64_IMAGE_ID, "amd64")
    docker = _local_docker(b"unused")
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, record=_record).start(
        "ws", "qcw-engine:0.1.0", variant="cpu", background=False)
    assert (state.state, state.digest) == ("ready", AMD64_IMAGE_ID)


AMD64_SIF = f"{ROOT}/images/qcw-engine-bbbbbbbbbbbb.sif"


def test_an_apptainer_build_job_pulls_the_sif_by_manifest_digest():
    from qchem_workbench.remote.images import RegistrySource, _build_script

    script = _build_script(ROOT, "bbbbbbbbbbbb-abcd1234", AMD64_IMAGE_ID, None, AMD64_SIF, None,
                           (), source=RegistrySource(AMD64_MANIFEST, AMD64_IMAGE_ID))
    assert (f"apptainer pull --disable-cache {AMD64_SIF}.partial "
            f"docker://{GHCR}@{AMD64_MANIFEST}") in script
    assert "curl -s -o /dev/null --max-time 10 https://ghcr.io/v2/" in script
    assert "docker-archive" not in script


def _registry_cluster(hub, cluster, registry: str | None = "200", runtime="apptainer"):
    """A Slurm cluster whose probe reports x86_64 and GHCR's answer (none without curl)."""
    cluster.probe_extra = ["arch=x86_64"] + ([] if registry is None else
                                             [f"registry={registry}"])
    hub.set_config(slurm_target(cluster, remote_fields={"runtime": runtime}))
    login(hub, "hpc")


def _builds(cluster):
    return [j for j in cluster.jobs.values() if j.name.startswith("qcw-image-")]


def test_a_registry_build_that_exits_75_is_restarted_as_an_upload(hub, cluster):
    _registry_cluster(hub, cluster)
    docker = _local_docker(b"docker archive bytes")

    def finish(seconds):  # the registry build finds no network; the upload's build succeeds
        if len(_builds(cluster)) == 1:
            cluster.complete_image_build(AMD64_SIF, AMD64_IMAGE_ID, rc=75)
        else:
            cluster.complete_image_build(SIF, IMAGE_ID)
    provisioner = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                                   wait=_later(cluster, finish), record=_record)
    history = _history(provisioner, hub, "hpc")
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", SIF, IMAGE_ID)
    assert history[0].message == "Preparing the engine image for 127.0.0.1."
    states = [s.state for s in history[1:]]
    assert [s for i, s in enumerate(states) if i == 0 or s != states[i - 1]] == [
        "building", "uploading", "building", "ready"]
    first = cluster.path(_builds(cluster)[0].script).read_text(encoding="utf-8")
    assert f"apptainer pull --disable-cache {AMD64_SIF}.partial" in first
    fallback = next(s for s in history[1:] if s.state == "uploading")
    assert fallback.message == ("The build job on 127.0.0.1 could not download the image from "
                                "GHCR; uploading it from this computer instead.")
    assert [c[1] for c in docker.calls if c[1] == "save"] == ["save"]


def test_a_registry_build_is_recorded_by_the_image_id_the_release_records(hub, cluster):
    from qchem_workbench.remote.images import image_variant

    _registry_cluster(hub, cluster, registry=None)  # no curl on the login node: unknown
    docker = _local_docker(b"unused")
    provisioner = ImageProvisioner(
        hub, run=docker, popen=docker.popen, check_seconds=0, record=_record,
        wait=_later(cluster, lambda s: cluster.complete_image_build(AMD64_SIF, AMD64_IMAGE_ID)))
    state = provisioner.start("hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", AMD64_SIF, AMD64_IMAGE_ID)
    assert not any(c[1] in ("save", "export") for c in docker.calls)
    assert not any(".tar.partial" in c for c in cluster.commands())
    assert image_variant(hub, "hpc", AMD64_IMAGE_ID) == "cpu"
    assert engine_image(hub, "hpc").digest == AMD64_IMAGE_ID


def test_a_cluster_whose_login_node_cannot_reach_ghcr_gets_the_upload_at_once(hub, cluster):
    _registry_cluster(hub, cluster, registry="000")
    state = _provisioner(hub, cluster, record=_record).start("hpc", "qcw-engine:0.1.0",
                                                            background=False)
    assert (state.state, state.reference) == ("ready", SIF)
    assert len(_builds(cluster)) == 1


def test_after_a_restart_a_registry_build_that_exits_75_asks_for_a_new_build(hub, cluster):
    _registry_cluster(hub, cluster)
    stop = _ServiceStopped()

    def stop_once_building(seconds):
        raise stop
    first = ImageProvisioner(hub, **_docker(b"unused"), check_seconds=0,
                             wait=stop_once_building, record=_record)
    with pytest.raises(_ServiceStopped):
        first.start("hpc", "qcw-engine:0.1.0", background=False)
    cluster.complete_image_build(AMD64_SIF, AMD64_IMAGE_ID, rc=75)
    second = ImageProvisioner(hub, **_docker(b"unused"), check_seconds=0,
                              wait=_later(cluster), record=_record)
    second.resume()
    state = _until(lambda: (s := build_state(hub, "hpc")).state == "failed" and s,
                   "the resumed build to end")
    assert state.message == (
        "The build job on 127.0.0.1 could not download the image from GHCR. Build the image "
        "again: the workbench then uploads it from this computer when the cluster still "
        "cannot reach GHCR.")


APPTAINER_TOOLS = ("rm", "mv", "cat", "grep")
APPTAINER_POSIX = SH is not None and all(shutil.which(tool) for tool in APPTAINER_TOOLS)


def _registry_build(tmp_path, curl: str, apptainer: str):
    """Run the real Apptainer registry build script with sh, with stand-ins for curl and
    apptainer: each is a shell body; apptainer pull gets the SIF path as $3."""
    from qchem_workbench.remote.images import RegistrySource, _build_script

    root = _posix(tmp_path / "qcw")
    images = tmp_path / "qcw" / "images"
    images.mkdir(parents=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in APPTAINER_TOOLS:
        (bin_dir / tool).write_text(f'#!/bin/sh\nexec "{_posix(shutil.which(tool))}" "$@"\n',
                                    encoding="utf-8", newline="\n")
    for tool, body in (("curl", curl), ("apptainer", apptainer)):
        (bin_dir / tool).write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8", newline="\n")
    for script in bin_dir.iterdir():
        script.chmod(0o755)
    token = "bbbbbbbbbbbb-abcd1234"
    sif = f"{root}/images/qcw-engine-bbbbbbbbbbbb.sif"
    script = _build_script(root, token, AMD64_IMAGE_ID, None, sif, None, (),
                           source=RegistrySource(AMD64_MANIFEST, AMD64_IMAGE_ID))
    (images / "build.sh").write_text(script, encoding="utf-8", newline="\n")
    proc = subprocess.run([SH, str(images / "build.sh")], capture_output=True, text=True,
                          env={"PATH": _posix(bin_dir)})
    code = (images / f"build-{token}.exit").read_text(encoding="utf-8").strip()
    return proc, images, code


@pytest.mark.skipif(not APPTAINER_POSIX, reason="needs a POSIX sh and its tools")
def test_the_registry_build_script_writes_the_sif_and_the_records_image_id(tmp_path):
    proc, images, code = _registry_build(tmp_path, "exit 0", 'echo SIF > "$3"')
    assert code == "0", proc.stdout + proc.stderr
    assert (images / "qcw-engine-bbbbbbbbbbbb.sif").read_text() == "SIF\n"
    assert (images / "qcw-engine-bbbbbbbbbbbb.sif.digest").read_text() == AMD64_IMAGE_ID + "\n"
    assert sorted(p.name for p in images.iterdir()) == [
        "build-bbbbbbbbbbbb-abcd1234.exit", "build.sh", "qcw-engine-bbbbbbbbbbbb.sif",
        "qcw-engine-bbbbbbbbbbbb.sif.digest"]


@pytest.mark.skipif(not APPTAINER_POSIX, reason="needs a POSIX sh and its tools")
def test_the_registry_build_script_exits_75_when_ghcr_does_not_answer(tmp_path):
    proc, images, code = _registry_build(tmp_path, "exit 28", "exit 99")
    assert (proc.returncode, code) == (75, "75")
    assert "cannot reach ghcr.io" in proc.stderr


@pytest.mark.skipif(not APPTAINER_POSIX, reason="needs a POSIX sh and its tools")
def test_the_registry_build_script_exits_75_when_the_pull_fails_on_the_network(tmp_path):
    proc, images, code = _registry_build(
        tmp_path, "exit 0",
        'echo "FATAL: dial tcp: lookup pkg-containers.githubusercontent.com: no such host" >&2; '
        "exit 255")
    assert code == "75"
    assert not (images / "qcw-engine-bbbbbbbbbbbb.sif").exists()


@pytest.mark.skipif(not APPTAINER_POSIX, reason="needs a POSIX sh and its tools")
def test_a_registry_build_that_fails_for_another_reason_keeps_its_exit_code(tmp_path):
    proc, images, code = _registry_build(tmp_path, "exit 0",
                                         'echo "FATAL: no space left on device" >&2; exit 255')
    assert code == "255" and "no space left on device" in proc.stdout + proc.stderr


AMD64_SQSH = f"{ROOT}/images/qcw-engine-bbbbbbbbbbbb.sqsh"


def test_an_enroot_registry_build_job_runs_the_fetch_script_it_was_sent_with(hub, cluster):
    from qchem_workbench.remote.images import fetch_script, image_variant

    _registry_cluster(hub, cluster, runtime="enroot")
    docker = _local_docker(b"unused")
    seen = {}

    def finish(seconds):
        job = _builds(cluster)[0]
        token = job.script.rsplit("/build-", 1)[1].removesuffix(".sh")
        seen["fetch"] = cluster.path(f"{ROOT}/images/fetch-{token}.sh").read_text(
            encoding="utf-8")
        seen["script"] = cluster.path(job.script).read_text(encoding="utf-8")
        cluster.complete_image_build(AMD64_SQSH, AMD64_IMAGE_ID)
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                             wait=_later(cluster, finish), record=_record).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", AMD64_SQSH,
                                                            AMD64_IMAGE_ID), state.message
    assert seen["fetch"] == fetch_script()
    assert (f"https://ghcr.io quachem/engine {AMD64_MANIFEST} {AMD64_IMAGE_ID} "
            '"$ROOTFS" "$ROOTFS.env"') in seen["script"]
    assert not any(c[1] in ("save", "export", "create") for c in docker.calls)
    assert image_variant(hub, "hpc", AMD64_IMAGE_ID) == "cpu"


def test_an_enroot_registry_build_that_exits_75_is_restarted_as_an_upload(hub, cluster):
    _registry_cluster(hub, cluster, runtime="enroot")
    docker = _local_docker(b"flat root filesystem")

    def finish(seconds):
        if len(_builds(cluster)) == 1:
            cluster.complete_image_build(AMD64_SQSH, AMD64_IMAGE_ID, rc=75)
        else:
            cluster.complete_image_build(SQSH, IMAGE_ID)
    state = ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                             wait=_later(cluster, finish), record=_record).start(
        "hpc", "qcw-engine:0.1.0", background=False)
    assert (state.state, state.reference, state.digest) == ("ready", SQSH, IMAGE_ID)
    assert [c[1] for c in docker.calls if c[1] in ("create", "export")] == ["create", "export"]


def _enroot_registry_build(tmp_path, fetch_body: str):
    """Run the real enroot registry build script with sh, with a stand-in fetch script (the real
    one is tested in test_fetch_image_script.py) and a stand-in mksquashfs that writes the
    listing of the root and the files the build prepared."""
    from qchem_workbench.remote.images import RegistrySource

    root = _posix(tmp_path / "qcw")
    images = tmp_path / "qcw" / "images"
    images.mkdir(parents=True)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for tool in BUILD_TOOLS + ("sh",):
        (bin_dir / tool).write_text(f'#!/bin/sh\nexec "{_posix(shutil.which(tool))}" "$@"\n',
                                    encoding="utf-8", newline="\n")
    (bin_dir / "mksquashfs").write_text(
        '#!/bin/sh\n{ cd "$1" && for d in */; do echo "$d"; done; '
        'cat etc/fstab etc/environment qcw-image; } > "$2"\n', encoding="utf-8", newline="\n")
    for script in bin_dir.iterdir():
        script.chmod(0o755)
    token = "bbbbbbbbbbbb-abcd1234"
    (images / f"fetch-{token}.sh").write_text(f"#!/bin/sh\n{fetch_body}\n", encoding="utf-8",
                                              newline="\n")
    sqsh = f"{root}/images/qcw-engine-bbbbbbbbbbbb.sqsh"
    script = _enroot_build_script(root, token, AMD64_IMAGE_ID, None, None, sqsh, None, (),
                                  source=RegistrySource(AMD64_MANIFEST, AMD64_IMAGE_ID))
    (images / "build.sh").write_text(script, encoding="utf-8", newline="\n")
    scratch = tmp_path / "node-tmp"
    scratch.mkdir()
    proc = subprocess.run([SH, str(images / "build.sh")], capture_output=True, text=True,
                          env={"PATH": _posix(bin_dir), "SLURM_TMPDIR": _posix(scratch)})
    code = (images / f"build-{token}.exit").read_text(encoding="utf-8").strip()
    return proc, images, scratch, code


# The stand-in fetch: $5 is the root and $6 the environment file.
FETCHED = ('mkdir -p "$5/etc" "$5/opt" && echo "/dev/cdrom /media auto ro 0 0" > "$5/etc/fstab" '
           '&& printf "PATH=/opt/venv/bin:/usr/bin\nHOME=/tmp\n" > "$6"')


@pytest.mark.skipif(not POSIX_TOOLS, reason="needs a POSIX sh and its tools")
def test_the_enroot_registry_build_packs_the_fetched_root_and_cleans_up(tmp_path):
    proc, images, scratch, code = _enroot_registry_build(tmp_path, FETCHED)
    assert (proc.returncode, code) == (0, "0"), proc.stderr
    assert (images / "qcw-engine-bbbbbbbbbbbb.sqsh").read_text(encoding="utf-8") == (
        f"bundle/\ncache/\netc/\nopt/\nPATH=/opt/venv/bin:/usr/bin\nHOME=/tmp\n{AMD64_IMAGE_ID}\n")
    assert sorted(p.name for p in images.iterdir()) == [
        "build-bbbbbbbbbbbb-abcd1234.exit", "build.sh", "qcw-engine-bbbbbbbbbbbb.sqsh",
        "qcw-engine-bbbbbbbbbbbb.sqsh.digest"]
    assert list(scratch.iterdir()) == []


@pytest.mark.skipif(not POSIX_TOOLS, reason="needs a POSIX sh and its tools")
def test_the_enroot_registry_build_passes_on_the_fetch_scripts_75(tmp_path):
    proc, images, scratch, code = _enroot_registry_build(tmp_path, "exit 75")
    assert (proc.returncode, code) == (75, "75")
    assert sorted(p.name for p in images.iterdir()) == ["build-bbbbbbbbbbbb-abcd1234.exit",
                                                        "build.sh"]


@pytest.mark.skipif(not POSIX_TOOLS, reason="needs a POSIX sh and its tools")
def test_the_enroot_registry_build_refuses_a_fetched_environment_with_a_shell_line(tmp_path):
    proc, images, scratch, code = _enroot_registry_build(
        tmp_path, 'mkdir -p "$5/etc" && echo "A=$(id)x" > "$6" && echo \'B=$(id)\' >> "$6"')
    assert code == "95"
    assert not (images / "qcw-engine-bbbbbbbbbbbb.sqsh").exists()
