"""The Slurm executor against the containerised Slurm test cluster: real sbatch, squeue, sacct,
scontrol and scancel over a real sshd, through the workbench's own hub and executor (spec
section 7, integration tests). Skipped unless the cluster is up (tests/slurm_cluster/conftest.py).
"""

import io
import tarfile
import time
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from conftest import make_bundle, make_script_bundle

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE
from qchem_workbench.core.result import is_stub, read_result
from qchem_workbench.executors.base import ExecutionState, Submission, TargetFailure
from qchem_workbench.remote import commands as rc
from qchem_workbench.remote.slurm import parse_scontrol

from .conftest import TARGET, cluster_available, connect, remote_shell, target

pytestmark = [
    pytest.mark.slurm_cluster,
    pytest.mark.skipif(not cluster_available(),
                       reason="no Slurm test cluster (scripts/slurm-test-cluster.sh up)"),
]

FINAL = {ExecutionState.COMPLETED, ExecutionState.FAILED, ExecutionState.CANCELLED,
         ExecutionState.GONE}
# Slurm prints times in the controller's time zone, which is UTC in the test cluster's image.
SLURM_TIME = "%Y-%m-%dT%H:%M:%S"


def submit(world, begin_at=None):
    job_id = str(uuid.uuid4())
    make_bundle(world.bundles / job_id, job_id=job_id, target=TARGET)
    return world.executor.submit(world.bundles / job_id, begin_at=begin_at)


def state_file(world, submission, name):
    return (world.bundles / submission.job_id / "qcw-state" / name).read_text().strip()


def slurm_time(text: str) -> datetime:
    return datetime.strptime(text, SLURM_TIME).replace(tzinfo=UTC)


def wait_in_accounting(world, submission, state: str, seconds: float = 90) -> None:
    """Wait until sacct, read outside the workbench, shows the job in `state`."""
    deadline = time.monotonic() + seconds
    while state not in world.shell(f"sacct -j {world.slurm_id(submission)} -X -n -P -o State"):
        assert time.monotonic() < deadline, f"the job did not reach {state} on the cluster"
        time.sleep(2)


# Target check ---------------------------------------------------------------------------------

def test_connecting_probes_the_login_node_and_finds_every_slurm_tool(world):
    facts = world.hub.facts(TARGET)
    assert facts.user == world.info.username
    assert {"sbatch", "squeue", "sacct", "scancel", "scontrol", "srun", "tar", "apptainer",
            "mksquashfs"} <= facts.tools
    assert world.executor.capacity().cpus == 4
    assert world.executor.image_reference().reference == "qcw-stub-engine"


@pytest.mark.parametrize("engine_world", [{}], indirect=True)
def test_a_real_engine_target_reads_its_image_digest_from_the_digest_file(engine_world):
    image = engine_world.executor.image_reference()
    assert image.reference == f"{engine_world.root}/images/engine.sif"
    assert image.digest == "sha256:" + "ab" * 32


# Submit, poll, stage-out --------------------------------------------------------------------

def test_a_stub_job_completes_from_sacct_and_its_folder_and_result_come_back(world):
    submission = submit(world)
    assert world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    assert world.source(submission) == "sacct"
    world.executor.stage_out(submission, world.bundles / submission.job_id)
    assert state_file(world, submission, "exit_code") == "0"
    assert state_file(world, submission, "slurm_job_id") == world.slurm_id(submission)
    result = read_result(world.bundles / submission.job_id / OUTPUT_DIR / RESULT_FILE)
    assert is_stub(result) and result.status == "completed"
    assert world.executor.failure(submission) is None


def test_sbatch_takes_the_job_scripts_directives(world):
    submission = submit(world, begin_at=world.clock.now + timedelta(hours=1))
    fields = world.job_fields(submission)
    assert fields["JobName"] == f"qcw-{submission.job_id}"
    assert fields["Partition"] == world.info.partition
    assert fields["TimeLimit"] == "00:05:00"
    assert fields["NumCPUs"] == "1"
    assert fields["Requeue"] == "0"
    assert fields["WorkDir"] == f"{world.root}/jobs/{submission.job_id}"
    assert fields["StdOut"] == (f"{world.root}/jobs/{submission.job_id}/qcw-state/"
                                f"slurm-{world.slurm_id(submission)}.out")
    world.executor.cancel(submission)


def test_the_scontrol_record_of_a_real_job_parses_with_its_name_state_and_reason(world):
    # The executor reads scontrol only on a cluster without accounting; this checks the parser
    # on Slurm 23.11's own output.
    submission = submit(world, begin_at=world.clock.now + timedelta(hours=1))
    record = parse_scontrol(world.shell(" ".join(rc.scontrol_show(world.slurm_id(submission)))))
    assert (record.slurm_id, record.name, record.state, record.reason, record.exit_code) == (
        world.slurm_id(submission), f"qcw-{submission.job_id}", "PENDING", "BeginTime", "0:0")
    world.executor.cancel(submission)


def test_a_job_with_a_later_start_waits_in_the_queue_with_slurms_begin_time_reason(world):
    submission = submit(world, begin_at=world.clock.now + timedelta(hours=1))
    assert world.poll_until(submission, ExecutionState.QUEUED, timeout=5) == \
        ExecutionState.QUEUED
    assert world.source(submission) == "squeue"
    assert world.job_fields(submission)["Reason"] == "BeginTime"
    world.executor.cancel(submission)
    assert world.poll_until(submission, FINAL) == ExecutionState.CANCELLED
    assert world.source(submission) == "sacct"


def test_reschedule_and_set_priority_change_a_held_job_in_slurm(world):
    submission = submit(world, begin_at=world.clock.now + timedelta(hours=1))
    start = slurm_time(world.job_fields(submission)["StartTime"])
    assert abs(start - (datetime.now(UTC) + timedelta(hours=1))) < timedelta(seconds=30)
    world.executor.reschedule(submission, world.clock.now + timedelta(hours=3))
    world.executor.set_priority(submission, -5)
    fields = world.job_fields(submission)
    moved = slurm_time(fields["StartTime"])
    assert abs(moved - (datetime.now(UTC) + timedelta(hours=3))) < timedelta(seconds=30)
    assert fields["Nice"] == "5"
    world.executor.cancel(submission)


# Cancel ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("engine_world", [{"sleep": 300}], indirect=True)
def test_cancelling_a_running_job_from_the_workbench_ends_it_as_cancelled(engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, ExecutionState.RUNNING) == ExecutionState.RUNNING
    engine_world.executor.cancel(submission)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.CANCELLED
    assert engine_world.source(submission) == "sacct"


@pytest.mark.parametrize("engine_world", [{"sleep": 300}], indirect=True)
def test_a_job_cancelled_outside_the_workbench_reports_cancelled(engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, ExecutionState.RUNNING) == ExecutionState.RUNNING
    engine_world.shell(f"scancel {engine_world.slurm_id(submission)}")
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.CANCELLED
    assert engine_world.source(submission) == "sacct"


def test_cancelling_a_job_that_already_ended_succeeds(world):
    submission = submit(world)
    assert world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    world.executor.cancel(submission)  # scancel's answer for an ended job is not an error


# Scheduler kills and failures ----------------------------------------------------------------

@pytest.mark.parametrize("engine_world", [{"sleep": 600, "time_limit": "1"}], indirect=True)
def test_a_job_slurm_stops_at_its_time_limit_fails_with_the_time_limit_reason(engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, FINAL, timeout=240) == ExecutionState.FAILED
    assert engine_world.source(submission) == "sacct"
    failure = engine_world.executor.failure(submission)
    assert failure.reason == "scheduler_time_limit"


@pytest.mark.parametrize("engine_world", [{"exit": 3}], indirect=True)
def test_an_engine_exit_status_other_than_0_or_2_fails_the_job_with_its_exit_code(engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.FAILED
    assert engine_world.source(submission) == "sacct"
    failure = engine_world.executor.failure(submission)
    assert failure.reason == "scheduler_failed"
    assert "exit code 3:0" in failure.message


@pytest.mark.parametrize("engine_world", [{"exit": 2}], indirect=True)
def test_an_engine_exit_status_of_2_completes_the_job_for_the_workbench_to_read(engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    assert engine_world.source(submission) == "sacct"
    engine_world.executor.stage_out(submission, engine_world.bundles / submission.job_id)
    assert state_file(engine_world, submission, "exit_code") == "2"


@pytest.mark.parametrize("engine_world", [{}], indirect=True)
def test_the_job_script_runs_apptainer_with_the_bundle_bound_and_no_network(engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    engine_world.executor.stage_out(submission, engine_world.bundles / submission.job_id)
    argv = (engine_world.bundles / submission.job_id / OUTPUT_DIR /
            "apptainer-argv.txt").read_text().split("\n")
    folder = f"{engine_world.root}/jobs/{submission.job_id}"
    assert argv[:6] == ["--containall", "--cleanenv", "--net", "--network", "none", "--bind"]
    assert f"{folder}:/bundle" in argv
    assert f"{engine_world.root}/cache:/cache" in argv
    assert "OMP_NUM_THREADS=1" in argv
    assert argv[-3:] == [f"{engine_world.root}/images/engine.sif", "/bundle", ""]


def submit_script(world):
    job_id = str(uuid.uuid4())
    make_script_bundle(world.bundles / job_id, job_id=job_id, target=TARGET)
    return world.executor.submit(world.bundles / job_id)


@pytest.mark.parametrize("engine_world", [{}], indirect=True)
def test_a_script_job_runs_apptainer_with_the_bundle_read_only_and_its_files_uploaded(
        engine_world):
    submission = submit_script(engine_world)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    engine_world.executor.stage_out(submission, engine_world.bundles / submission.job_id)
    argv = (engine_world.bundles / submission.job_id / OUTPUT_DIR /
            "apptainer-argv.txt").read_text().split("\n")
    folder = f"{engine_world.root}/jobs/{submission.job_id}"
    listed = engine_world.shell(f"cd {folder} && cat inputs/a.csv && ls script && ls structure")
    assert argv[:9] == ["--containall", "--cleanenv", "--net", "--network", "none",
                        "--bind", f"{folder}:/bundle:ro", "--bind",
                        f"{folder}/output:/bundle/output"]
    assert ("HOME=/tmp" in argv, any(a.endswith(":/cache") for a in argv)) == (True, False)
    assert listed.split() == ["x,y", "1,2", "run.py", "structure.json", "structure.xyz"]


@pytest.mark.parametrize("engine_world", [{}], indirect=True)
def test_a_script_jobs_output_files_come_back_and_its_bundle_on_the_cluster_is_unchanged(
        engine_world):
    # The apptainer shim writes output/files/out.txt for a script job, as a script would.
    local = engine_world.bundles
    submission = submit_script(engine_world)
    folder = f"{engine_world.root}/jobs/{submission.job_id}"
    sums = "sha256sum bundle.json inputs/a.csv script/run.py"
    before = engine_world.shell(f"cd {folder} && {sums}")
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    engine_world.executor.stage_out(submission, local / submission.job_id)
    argv = (local / submission.job_id / OUTPUT_DIR / "apptainer-argv.txt").read_text()
    assert f"--bind\n{folder}:/bundle:ro\n--bind\n{folder}/output:/bundle/output\n" in argv
    assert (local / submission.job_id / OUTPUT_DIR / "files" / "out.txt").read_bytes() == b"abc"
    assert engine_world.shell(f"cd {folder} && {sums}") == before


@pytest.mark.parametrize("engine_world", [{"runtime": "enroot"}], indirect=True)
def test_a_script_job_runs_srun_with_the_bundle_mounted_read_only(engine_world):
    submission = submit_script(engine_world)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    engine_world.executor.stage_out(submission, engine_world.bundles / submission.job_id)
    argv = (engine_world.bundles / submission.job_id / OUTPUT_DIR /
            "srun-argv.txt").read_text().split("\n")
    folder = f"{engine_world.root}/jobs/{submission.job_id}"
    assert (f"--container-mounts=/etc/slurm,{folder}:/bundle:ro,{folder}/output:/bundle/output"
            in argv, "--container-unshare=net" in argv) == (True, True)


# Dropped connections and restarts -----------------------------------------------------------

@pytest.mark.parametrize("engine_world", [{"sleep": 45}], indirect=True)
def test_a_dropped_connection_gives_unknown_and_reconnecting_reconciles_from_sacct(
        engine_world):
    w = engine_world
    submission = submit(w)
    assert w.poll_until(submission, ExecutionState.RUNNING) == ExecutionState.RUNNING
    w.relay.cut()
    deadline = time.monotonic() + 30
    while w.hub.interactive_open(TARGET) and time.monotonic() < deadline:
        time.sleep(0.1)
    assert not w.hub.interactive_open(TARGET)
    w.clock.advance()
    assert w.executor.status(submission) == ExecutionState.UNKNOWN
    # The job goes on without the workbench and ends while it is disconnected.
    wait_in_accounting(w, submission, "COMPLETED")
    assert connect(w.hub, w.info) == "open"
    assert w.poll_until(submission, FINAL, timeout=10) == ExecutionState.COMPLETED
    assert w.source(submission) == "sacct"
    w.executor.stage_out(submission, w.bundles / submission.job_id)
    assert state_file(w, submission, "exit_code") == "0"


def test_a_new_executor_finds_a_submitted_job_by_its_name_after_a_restart(world):
    begin_at = world.clock.now + timedelta(hours=1)
    submission = submit(world, begin_at=begin_at)
    restarted = world.new_executor()
    world.clock.advance()
    found = restarted.find_submission(submission.job_id)
    assert found.handle == submission.handle
    assert found.begin_at == begin_at  # from the folder's qcw-state/begin_at, in UTC
    assert world.poll_until(found, ExecutionState.QUEUED, executor=restarted, timeout=5) == \
        ExecutionState.QUEUED
    restarted.cancel(found)


def test_a_new_executor_reconciles_a_job_that_ended_while_it_was_away_from_sacct(world):
    submission = submit(world)
    wait_in_accounting(world, submission, "COMPLETED", seconds=60)
    restarted = world.new_executor()
    assert world.poll_until(submission, FINAL, executor=restarted, timeout=10) == \
        ExecutionState.COMPLETED
    assert world.source(submission, restarted) == "sacct"


def test_a_job_that_slurm_does_not_know_is_reconciled_from_its_folder(world):
    # The folder fallback: Slurm (squeue and sacct) has no job with this ID, and the job folder
    # holds the exit code that the job script wrote.
    submission = submit(world)
    wait_in_accounting(world, submission, "COMPLETED", seconds=60)
    unknown = Submission(job_id=submission.job_id, handle="slurm:999999999")
    assert "999999999" not in world.shell("sacct -j 999999999 -X -n -P -o JobID")
    restarted = world.new_executor()
    assert world.poll_until(unknown, FINAL, executor=restarted, timeout=10) == \
        ExecutionState.COMPLETED
    assert world.source(unknown, restarted) == "folder"


def test_a_job_that_neither_slurm_nor_a_folder_knows_is_gone(world):
    job_id = str(uuid.uuid4())
    make_bundle(world.bundles / job_id, job_id=job_id, target=TARGET)
    unknown = Submission(job_id=job_id, handle="slurm:999999998")
    # The workbench checks for MISSING_GRACE (5 minutes of the shifted clock) before it gives up.
    assert world.poll_until(unknown, FINAL, timeout=60) == ExecutionState.GONE
    assert world.executor.failure(unknown).reason == "remote_record_missing"


# Pyxis and enroot ----------------------------------------------------------------------------

def _rootfs_tar() -> bytes:
    """A small flat root filesystem, as docker export writes one."""
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as tar:
        for name, text in (("etc/fstab", "/dev/cdrom /media/cdrom auto ro 0 0\n"),
                           ("etc/environment", "OLD=1\n"), ("opt/venv/bin/python", "")):
            info = tarfile.TarInfo(name)
            info.size = len(text)
            tar.addfile(info, io.BytesIO(text.encode()))
    return buffer.getvalue()


def test_the_enroot_image_build_packs_the_upload_with_mksquashfs_on_the_compute_node(
        cluster_info, hub, relay, clock, remote_root, monkeypatch):
    from conftest import ENROOT_ENVIRONMENT, IMAGE_ID, local_docker

    from qchem_workbench.remote import images

    # The test cluster's compute node has 2000 MB, less than the build job's provisional 8G.
    monkeypatch.setattr(images, "BUILD_MEMORY", "1G")
    hub.set_config(target(cluster_info, relay, remote_root, engine="real", runtime="enroot"))
    assert connect(hub, cluster_info) == "open"
    deadline = time.monotonic() + 300

    def wait(seconds):
        assert time.monotonic() < deadline, "the image build did not end within 300 s"
        clock.advance()
        time.sleep(2)
    docker = local_docker(_rootfs_tar())
    # The build job first runs the layer download, which exits 75 on the test cluster's node
    # (it has no curl), and the workbench then uploads the image.
    provisioner = images.ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                                          wait=wait, record=_release_record)
    states = []
    provisioner.listeners.append(lambda name: states.append(images.build_state(hub, name)))
    state = provisioner.start(TARGET, "qcw-engine:0.1.0", variant="cpu", background=False)
    if hub.facts(TARGET).arch in ("x86_64", "amd64"):
        assert any("could not download the image from GHCR" in s.message for s in states)
    sqsh = f"{remote_root}/images/qcw-engine-{IMAGE_ID.removeprefix('sha256:')[:12]}.sqsh"
    assert (state.state, state.reference, state.digest) == ("ready", sqsh, IMAGE_ID), \
        state.message

    def shell(command):
        return remote_shell(cluster_info, command)
    assert shell(f"unsquashfs -cat {sqsh} qcw-image") == IMAGE_ID + "\n"
    assert shell(f"unsquashfs -cat {sqsh} etc/fstab") == ""
    assert shell(f"unsquashfs -cat {sqsh} etc/environment") == ENROOT_ENVIRONMENT
    assert shell(f"cat {sqsh}.digest") == IMAGE_ID + "\n"
    entries = [line for line in shell(f"unsquashfs -lls {sqsh}").splitlines()
               if "squashfs-root" in line]
    assert all(" root/root " in line for line in entries)
    assert {line.rsplit(" ", 1)[1] for line in entries} >= {
        "squashfs-root/bundle", "squashfs-root/cache", "squashfs-root/qcw-image"}
    left = shell(f"ls {remote_root}/images").split()
    assert not [name for name in left if name.endswith((".tar", ".env", ".partial"))
                or name.startswith("fetch-")]


def _release_record():
    """A release record whose amd64 cpu image the test cluster tries to fetch; its nodes have
    no registry access (the apptainer shim's pull fails as without a network, and the nodes
    have no curl)."""
    from qchem_workbench import ENGINE_VERSION

    return {"schema": "qcw.engine-images.v1", "workbench_version": "0.0.0",
            "engine_version": ENGINE_VERSION, "repository": "ghcr.io/quachem/engine",
            "images": [{"variant": "cpu", "arch": "amd64", "tag": f"{ENGINE_VERSION}-cpu",
                        "gpu": False, "manifest_digest": "sha256:" + "a" * 64,
                        "image_id": "sha256:" + "b" * 64, "index_digest": None}]}


def test_an_apptainer_build_job_that_cannot_reach_ghcr_falls_back_to_the_upload(
        cluster_info, hub, relay, clock, remote_root, monkeypatch):
    from conftest import IMAGE_ID, local_docker

    from qchem_workbench.remote import images

    monkeypatch.setattr(images, "BUILD_MEMORY", "1G")
    hub.set_config(target(cluster_info, relay, remote_root, engine="real", runtime="apptainer"))
    assert connect(hub, cluster_info) == "open"
    if hub.facts(TARGET).arch not in ("x86_64", "amd64"):
        pytest.skip("the release record here lists an amd64 image only")
    deadline = time.monotonic() + 300

    def wait(seconds):
        assert time.monotonic() < deadline, "the image build did not end within 300 s"
        clock.advance()
        time.sleep(2)
    docker = local_docker(b"docker archive bytes")
    provisioner = images.ImageProvisioner(hub, run=docker, popen=docker.popen, check_seconds=0,
                                          wait=wait, record=_release_record)
    states = []
    provisioner.listeners.append(lambda name: states.append(images.build_state(hub, name)))
    state = provisioner.start(TARGET, "qcw-engine:0.1.0", variant="cpu", background=False)
    sif = f"{remote_root}/images/qcw-engine-{IMAGE_ID.removeprefix('sha256:')[:12]}.sif"
    assert (state.state, state.reference, state.digest) == ("ready", sif, IMAGE_ID), \
        state.message
    assert any(s.state == "uploading" and "could not download the image from GHCR" in s.message
               for s in states)
    out = remote_shell(cluster_info, f"cat {remote_root}/images/build-bbbbbbbbbbbb-*.out")
    assert "dial tcp: lookup ghcr.io: no such host" in out
    assert remote_shell(cluster_info, f"cat {sif}.digest") == IMAGE_ID + "\n"
    left = remote_shell(cluster_info, f"ls {remote_root}/images").split()
    assert not [name for name in left if name.endswith((".tar", ".partial", ".pull"))]


@pytest.mark.parametrize("engine_world", [{"runtime": "enroot"}], indirect=True)
def test_an_enroot_job_runs_srun_with_the_container_options_the_job_script_writes(
        engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.COMPLETED
    engine_world.executor.stage_out(submission, engine_world.bundles / submission.job_id)
    argv = (engine_world.bundles / submission.job_id / OUTPUT_DIR /
            "srun-argv.txt").read_text().split("\n")
    root = engine_world.root
    folder = f"{root}/jobs/{submission.job_id}"
    assert argv == [
        "--cpus-per-task=1", f"--container-image={root}/images/engine.sqsh",
        f"--container-mounts=/etc/slurm,{folder}:/bundle,{root}/cache:/cache",
        "--container-workdir=/bundle", "--container-readonly", "--no-container-mount-home",
        "--no-container-remap-root", "--container-unshare=net", "/bin/sh", "-c",
        "[ -e /qcw-image ] || { echo \"The job did not start "
        "inside the engine image.\" >&2; exit 97; }; exec python -m qchem_workbench.runner "
        "/bundle", ""]


@pytest.mark.parametrize("engine_world", [{"runtime": "enroot", "marker": None}], indirect=True)
def test_an_enroot_job_that_ran_outside_the_engine_image_fails_with_exit_code_97(engine_world):
    submission = submit(engine_world)
    assert engine_world.poll_until(submission, FINAL) == ExecutionState.FAILED
    assert engine_world.executor.failure(submission) == TargetFailure(
        "scheduler_failed",
        "The container did not start, so the job ran outside the engine image. The Slurm "
        "output names the reason.")
    engine_world.executor.stage_out(submission, engine_world.bundles / submission.job_id)
    assert state_file(engine_world, submission, "exit_code") == "97"
