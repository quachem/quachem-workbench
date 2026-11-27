import time

import pytest
from conftest import IMAGE_ID, login, slurm_target, ssh_target
from conftest import local_docker as _local_docker
from remote_fakes import PASSWORD

from qchem_workbench.executors.base import EngineUnavailable
from qchem_workbench.remote.images import (
    BuildNotRunning,
    BuildRunning,
    ImageProvisioner,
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
        "4", "8G", "2:00:00", "compute")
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
    assert "sacct -j 4242 -X -n -P -o JobID,JobName,State,ExitCode,Reason" in cluster.commands()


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
        "SIF file, and 1.0 GB more. Free some space there, or choose a remote_root on a "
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
