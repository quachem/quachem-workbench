import time
from datetime import timedelta

import asyncssh
import pytest
from conftest import login, slurm_target

from qchem_workbench.jobs.targets import AutomationConfig
from qchem_workbench.remote.automation import (
    authorized_keys_line,
    fingerprint,
    generate_automation_key,
    guard_path,
    public_key_line,
)

ROOT = "/home/clg_test/qcw"


def test_a_generated_key_reads_back_and_its_line_carries_the_three_restrictions(tmp_path):
    public = generate_automation_key(tmp_path / "automation_ed25519")
    assert public == public_key_line(tmp_path / "automation_ed25519")
    assert public.startswith("ssh-ed25519 ") and public.endswith(" qchem-workbench automation")
    line = authorized_keys_line(public, root=ROOT, user="clg_test",
                                source_addresses=("203.0.113.*", "2001:db8::/64"))
    assert line == (f'restrict,from="203.0.113.*,2001:db8::/64",command="{ROOT}/bin/'
                    f'qcw-remote-guard {ROOT} clg_test" {public}')
    assert fingerprint(tmp_path / "automation_ed25519").startswith("SHA256:")


def test_generating_a_key_refuses_to_overwrite_an_existing_one(tmp_path):
    generate_automation_key(tmp_path / "automation_ed25519")
    with pytest.raises(FileExistsError):
        generate_automation_key(tmp_path / "automation_ed25519")


def test_the_guard_is_installed_over_the_interactive_login_as_an_executable(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    assert hub.install_guard("hpc") == guard_path(ROOT)
    installed = cluster.path(guard_path(ROOT))
    assert installed.read_text(encoding="utf-8").startswith("#!/bin/sh\n# qcw-remote-guard")
    assert {p.name for p in installed.parent.iterdir()} == {"qcw-remote-guard"}


def test_checking_the_automation_host_asks_about_its_key_then_logs_in_with_the_key(
        hub, cluster, tmp_path):
    import threading

    from conftest import answer_prompts

    generate_automation_key(tmp_path / "automation_ed25519")
    cluster.automation_keys.append(
        asyncssh.read_private_key(tmp_path / "automation_ed25519").convert_to_public())
    hub.set_config(slurm_target(cluster, remote_fields={"automation": AutomationConfig(
        host="127.0.0.1", port=cluster.port, identity_file=str(tmp_path / "automation_ed25519"),
        source_addresses=("127.0.0.1",))}))
    stop = threading.Event()
    thread = threading.Thread(target=answer_prompts, args=(hub.broker, {"host_key": True}, stop),
                              daemon=True)
    thread.start()
    hub.check_automation("hpc", requested_by="interface")
    for _ in range(500):
        if hub.snapshot("hpc").automation == "open":
            break
        time.sleep(0.01)
    hub.wait_until_settled("hpc", 10)  # the check runs its squeue in the background
    stop.set()
    thread.join()
    assert hub.snapshot("hpc").automation == "open"
    assert cluster.logins == ["automation"]
    assert cluster.commands("automation") == ["squeue -u clg_test -h -o %i:%j:%T:%r"]


def _automation_target(hub, cluster, tmp_path):
    generate_automation_key(tmp_path / "automation_ed25519")
    cluster.automation_keys.append(
        asyncssh.read_private_key(tmp_path / "automation_ed25519").convert_to_public())
    hub.hostkeys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    hub.set_config(slurm_target(cluster, remote_fields={"automation": AutomationConfig(
        host="127.0.0.1", port=cluster.port, identity_file=str(tmp_path / "automation_ed25519"),
        source_addresses=("127.0.0.1",))}))


def test_an_automation_login_that_never_completes_is_reported_as_not_connected(
        hub, cluster, tmp_path):
    from qchem_workbench.remote.commands import squeue
    from qchem_workbench.remote.hub import NotConnected

    _automation_target(hub, cluster, tmp_path)
    cluster.hang_logins = True
    hub.automation_login_seconds = 0.5
    with pytest.raises(NotConnected, match="did not complete the login within 0.5 s"):
        hub.run("hpc", squeue("clg_test"), agent=False)
    assert hub.snapshot("hpc").automation != "open"



def test_a_refused_automation_key_makes_the_target_unreachable_until_a_login_works(
        hub, cluster, tmp_path):
    from qchem_workbench.remote.commands import squeue
    from qchem_workbench.remote.hub import NotConnected

    _automation_target(hub, cluster, tmp_path)
    authorized = cluster.automation_keys.pop()
    hub.require_reachable("hpc")  # not tried yet: the automation host may work
    with pytest.raises(NotConnected):
        hub.run("hpc", squeue("clg_test"), agent=False)
    with pytest.raises(NotConnected, match="The automation host 127.0.0.1 could not be used: "):
        hub.require_reachable("hpc")
    with pytest.raises(NotConnected):  # every later check says the same, with no flapping
        hub.require_reachable("hpc")
    cluster.automation_keys.append(authorized)  # the researcher fixes authorized_keys
    hub.run("hpc", squeue("clg_test"), agent=False)
    hub.require_reachable("hpc")

# Uploads have the same progress-based limit as copies of a job's output ----------------------

JOB = "0f8fad5b-d9cb-469f-a165-70867728950e"


def _big_archive():
    import os

    from qchem_workbench.remote.transfer import pack_stage_in

    return pack_stage_in({"big.bin": (os.urandom(8 * 2**20), 0o644)})


def test_a_slow_but_steady_upload_longer_than_ten_minutes_completes(hub, cluster, remote_clock):
    from qchem_workbench.remote.commands import job_dir, mkdir, untar_into

    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    folder = job_dir(ROOT, JOB)
    hub.run("hpc", mkdir(folder), agent=False)
    cluster.slow_upload = (20.0, None)  # 256 KiB every 20 simulated seconds: 640 s for 8 MiB
    started = remote_clock.now
    result = hub.upload("hpc", untar_into(folder), _big_archive(), agent=False,
                        idle_seconds=120)
    assert result.exit_status == 0
    assert (remote_clock.now - started).total_seconds() >= 600
    assert cluster.path(folder + "/big.bin").stat().st_size == 8 * 2**20


def test_an_upload_that_stalls_raises_engine_unavailable_and_keeps_the_login(hub, cluster):
    from qchem_workbench.executors.base import EngineUnavailable
    from qchem_workbench.remote.commands import job_dir, mkdir, untar_into

    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    folder = job_dir(ROOT, JOB)
    hub.run("hpc", mkdir(folder), agent=False)
    cluster.slow_upload = (20.0, 2)  # two pieces, then nothing for 300 s
    with pytest.raises(EngineUnavailable, match="made no progress for 120 s"):
        hub.upload("hpc", untar_into(folder), _big_archive(), agent=False, idle_seconds=120)
    assert hub.interactive_open("hpc")


def _until_finished(hub):
    for _ in range(1000):
        outcome = hub.snapshot("hpc").automation_check
        if outcome is not None and outcome.finished_at is not None:
            return outcome
        time.sleep(0.01)
    raise AssertionError("the check did not finish")


def test_a_check_waits_for_the_host_key_answer_and_then_reports_that_the_host_answered(
        hub, cluster, tmp_path, remote_clock):
    generate_automation_key(tmp_path / "automation_ed25519")
    cluster.automation_keys.append(
        asyncssh.read_private_key(tmp_path / "automation_ed25519").convert_to_public())
    hub.set_config(slurm_target(cluster, remote_fields={"automation": AutomationConfig(
        host="127.0.0.1", port=cluster.port, identity_file=str(tmp_path / "automation_ed25519"),
        source_addresses=("127.0.0.1",))}))
    started = remote_clock.now
    hub.check_automation("hpc", requested_by="interface")
    waiting = hub.snapshot("hpc").automation_check
    assert (waiting.started_at, waiting.finished_at, waiting.ok) == (started, None, None)
    for _ in range(500):  # the host key prompt is open, so the check has not ended
        if hub.broker.pending():
            break
        time.sleep(0.01)
    assert hub.snapshot("hpc").automation_check.finished_at is None
    remote_clock.advance(seconds=7)
    hub.broker.answer_host_key(hub.broker.pending()[0].prompt_id, True)
    done = _until_finished(hub)
    assert (done.ok, done.error, done.started_at, done.finished_at) == (
        True, None, started, started + timedelta(seconds=7))


def test_an_earlier_open_session_no_longer_reports_a_new_failed_check_as_a_success(
        hub, cluster, tmp_path):
    _automation_target(hub, cluster, tmp_path)
    hub.check_automation("hpc", requested_by="interface")
    assert _until_finished(hub).ok is True
    assert hub.snapshot("hpc").automation == "open"
    cluster.automation_keys.clear()  # the cluster now refuses the key
    hub.check_automation("hpc", requested_by="interface")
    assert hub.snapshot("hpc").automation_check.finished_at is None  # the last outcome is cleared
    failed = _until_finished(hub)
    assert failed.ok is False and failed.error


def test_a_squeue_that_fails_on_the_automation_host_is_reported_as_a_failed_check(
        hub, cluster, tmp_path):
    _automation_target(hub, cluster, tmp_path)
    cluster.squeue_error = "squeue: error: Unable to contact slurm controller\n"
    hub.check_automation("hpc", requested_by="interface")
    failed = _until_finished(hub)
    assert (failed.ok, failed.error) == (
        False, "squeue on the automation host 127.0.0.1 failed (exit 1): "
               "squeue: error: Unable to contact slurm controller")
