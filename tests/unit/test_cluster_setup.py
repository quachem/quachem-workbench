"""Setting up a cluster from its address, on a fake login node (remote/cluster_setup.py): the
checks after the sign-in, the short test job and the support report."""

import time

import pytest
from conftest import login, slurm_target
from remote_fakes import READY_ENVIRONMENT, discovery_answers

from qchem_workbench.remote.cluster_setup import (
    ClusterSetupService,
    ScriptChanged,
    SetupBusy,
)
from qchem_workbench.remote.cluster_test import refusal
from qchem_workbench.remote.environment import EnvironmentService
from qchem_workbench.remote.hub import NotConnected
from qchem_workbench.remote.proposal import ClusterSettings

KEEP = ClusterSettings()
ROOT = "/home/clg_test/scratch/qcw"
NODE_OUTPUT = "\n".join([
    "qcw_test=started", "home=/home/clg_test", *READY_ENVIRONMENT, "reach_github=000",
    "reach_pypi=000", "qcw_test=finished", ""])


@pytest.fixture
def service(hub, remote_clock):
    return ClusterSetupService(hub, EnvironmentService(hub, clock=remote_clock),
                               clock=remote_clock, watch=False)


def checked(service, name="hpc"):
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        shot = service.snapshot(name)
        if shot.checked_at is not None and not shot.running:
            return shot
        time.sleep(0.02)
    raise AssertionError("the checks did not end")


@pytest.fixture
def ready(service, hub, cluster):
    """A setup of the recorded cluster whose checks have ended."""
    service.create(slurm_target(cluster, remote_fields={"runtime": "cluster"}))
    login(hub, "hpc")
    checked(service)
    return service


def submit(service, changes=KEEP):
    service.start_test("hpc", changes, service.preview("hpc", changes).sha256)
    return service.snapshot("hpc").test


def ended(service, cluster, clock, output, seconds=20):
    """The test job ends, and the workbench reads it at its next allowed check."""
    test = service.snapshot("hpc").test
    cluster.end_setup_job(test.slurm_id, output)
    clock.advance(seconds=seconds)
    service.check_test("hpc")
    return service.snapshot("hpc").test


# The checks ----------------------------------------------------------------------------------

def test_the_checks_start_after_the_sign_in_and_give_a_proposal(ready):
    values = {s.key: s.value for s in ready.proposal("hpc").settings}
    assert (values["account"], values["partition"], values["remote_root"]) == (
        "main", "compute", ROOT)


def test_the_checks_send_only_commands_that_read(ready, cluster):
    sent = " ".join(c for c in cluster.commands() if "# qcw-discover" in c)
    assert sent
    assert cluster.jobs == {} and cluster.submitted == []
    for word in ("mkdir", "scancel", " rm ", "sbatch --parsable", "scontrol update"):
        assert word not in sent


def test_a_connection_lost_during_the_checks_leaves_the_rest_unknown(service, hub, cluster):
    cluster.drop_during = "bash -lc '# qcw-discover partitions/"
    service.create(slurm_target(cluster, remote_fields={"runtime": "cluster"}))
    login(hub, "hpc")
    checks = checked(service).checks
    assert checks["accounts"].state == "known"
    assert checks["partitions"].state == checks["folders"].state == "unknown"


def test_the_checks_need_the_login(service, cluster):
    service.create(slurm_target(cluster, remote_fields={"runtime": "cluster"}))
    with pytest.raises(NotConnected):
        service.start_checks("hpc")


# The test job --------------------------------------------------------------------------------

def test_the_script_asks_for_one_cpu_two_minutes_and_little_memory(ready):
    lines = ready.preview("hpc", KEEP).script.splitlines()
    assert [line for line in lines if line.startswith("#SBATCH")] == [
        "#SBATCH --job-name=qcw-setup-test", "#SBATCH --nodes=1", "#SBATCH --ntasks=1",
        "#SBATCH --no-requeue", "#SBATCH --cpus-per-task=1", "#SBATCH --time=00:02:00",
        "#SBATCH --mem=500M", "#SBATCH --partition=compute", "#SBATCH --account=main",
        f"#SBATCH --output={ROOT}/setup-test/test-%j.out"]


def test_looking_at_the_script_submits_nothing(ready, cluster):
    ready.preview("hpc", KEEP)
    assert cluster.submitted == []


def test_exactly_the_script_that_was_shown_is_submitted(ready, cluster):
    shown = ready.preview("hpc", KEEP)
    ready.start_test("hpc", KEEP, shown.sha256)
    assert cluster.submitted == [shown.script]


def test_a_script_other_than_the_one_shown_is_never_submitted(ready, cluster):
    shown = ready.preview("hpc", KEEP)
    with pytest.raises(ScriptChanged):
        ready.start_test("hpc", ClusterSettings(partition="login"), shown.sha256)
    assert cluster.submitted == []


def test_a_second_test_job_is_refused_while_one_waits(ready, cluster):
    submit(ready)
    with pytest.raises(SetupBusy):
        submit(ready)
    assert len(cluster.submitted) == 1


def test_a_finished_test_job_reports_what_the_node_has(ready, cluster, remote_clock):
    submit(ready)
    test = ended(ready, cluster, remote_clock, NODE_OUTPUT)
    assert test.state == "passed"
    assert test.findings[1:] == (
        "The node has Python 3.12.4 and PySCF 2.14.0 in ~/quachem/env.",
        "Compute nodes do not reach the internet. Jobs do not need it.")


def test_the_test_job_is_read_no_more_often_than_every_two_minutes(ready, cluster, remote_clock):
    submit(ready)
    asked = []
    for _ in range(60):
        remote_clock.advance(seconds=10)
        if ready.check_test("hpc"):
            asked.append(remote_clock())
    gaps = [(b - a).total_seconds() for a, b in zip(asked, asked[1:], strict=False)]
    assert len(asked) >= 2 and min(gaps) >= 120


def test_a_node_without_the_python_module_fails_the_test_and_names_it(ready, cluster,
                                                                      remote_clock):
    submit(ready)
    test = ended(ready, cluster, remote_clock, "\n".join([
        "qcw_test=started", "home=/home/clg_test", "module_system=lmod",
        "python_module=python/3.10.13", "qcw_test=finished"]))
    assert test.state == "failed"
    assert test.missing == ("The compute node does not list the module python/3.12.4.",)


def test_a_job_whose_output_never_appears_says_that_the_folder_may_not_be_shared(
        ready, cluster, remote_clock):
    submit(ready)
    assert ended(ready, cluster, remote_clock, None).state == "waiting"
    remote_clock.advance(seconds=300)
    ready.check_test("hpc")
    test = ready.snapshot("hpc").test
    assert test.state == "failed"
    assert "may not share that folder" in test.message


def test_a_gpu_the_node_reports_as_too_old_fails_the_test(ready, cluster, remote_clock):
    submit(ready, ClusterSettings(gpus_per_job=1))
    assert "#SBATCH --gres=gpu:1" in cluster.submitted[0]
    test = ended(ready, cluster, remote_clock,
                 NODE_OUTPUT.replace("qcw_test=finished",
                                     "gpu_name=NVIDIA GeForce GTX 1080\nqcw_test=finished"))
    assert test.missing == (
        "The node's GPU is NVIDIA GeForce GTX 1080, which GPU4PySCF does not support.",)


# Refusals ------------------------------------------------------------------------------------

INVALID_ACCOUNT = ("allocation failure: Invalid account or account/partition combination "
                   "specified\n")


def test_settings_slurm_would_refuse_submit_no_job_and_offer_the_next_account(
        service, hub, cluster):
    cluster.discovery = discovery_answers("several-accounts")
    service.create(slurm_target(cluster, remote_fields={"runtime": "cluster"}))
    login(hub, "hpc")
    checked(service)
    cluster.test_only_error = INVALID_ACCOUNT
    test = submit(service, ClusterSettings(account="def-lee"))
    assert (test.state, cluster.submitted) == ("refused", [])
    assert test.message == "Slurm did not accept this account with this partition."
    assert test.slurm_message == INVALID_ACCOUNT.strip()
    assert test.alternative.changes == {"account": "rrg-lee"}


def test_a_refused_change_is_answered_with_the_proposed_partition_first(ready, cluster):
    cluster.test_only_error = "sbatch: error: invalid partition specified: nosuch\n"
    test = submit(ready, ClusterSettings(partition="nosuch"))
    assert (test.state, test.alternative.changes["partition"]) == ("refused", "compute")


def test_an_alternative_that_was_refused_is_not_offered_again(service, hub, cluster):
    cluster.discovery = discovery_answers("several-accounts")
    service.create(slurm_target(cluster, remote_fields={"runtime": "cluster"}))
    login(hub, "hpc")
    checked(service)
    cluster.test_only_error = INVALID_ACCOUNT
    submit(service, ClusterSettings(account="def-lee"))
    test = submit(service, ClusterSettings(account="rrg-lee"))
    assert "account" not in test.alternative.changes
    assert test.alternative.changes["partition"] == "gpu"


@pytest.mark.parametrize("message, kind", [
    ("Invalid account or account/partition combination specified", "account"),
    ("sbatch: error: You must specify an account with --account", "account"),
    ("Invalid partition name specified", "partition"),
    ("User's group not permitted to use this partition", "partition"),
    ("No partition specified or system default partition", "partition"),
    ("Requested time limit is invalid (missing or exceeds some limit)", "time"),
    ("Requested node configuration is not available", "size"),
    ("Memory specification can not be satisfied", "memory"),
    ("Invalid generic resource (gres) specification", "gpu"),
    ("Invalid qos specification", "qos"),
    ("Job violates accounting/QOS policy (job submit limit, user's size and/or time limits)",
     "policy"),
    ("Unable to contact slurm controller (connect failure)", "controller"),
    ("Something new", "other")])
def test_each_slurm_refusal_is_recognised(message, kind):
    assert refusal(message).kind == kind


# The support report --------------------------------------------------------------------------

def test_no_report_is_written_when_nothing_is_missing(ready):
    assert ready.report("hpc") is None


def test_a_report_never_names_the_user_the_host_the_home_folder_or_an_address(ready, cluster):
    cluster.test_only_error = ("sbatch: error: clg_test on 127.0.0.1 may not use "
                               "/home/clg_test/scratch (server 10.1.2.3:6819)\n")
    submit(ready)
    report = ready.report("hpc")
    assert "sbatch: error: <user> on <login node> may not use ~/scratch (server <address>)" \
        in report
    for private in ("clg_test", "127.0.0.1", "10.1.2.3", "/home/", "SCRATCH"):
        assert private not in report


def test_a_report_names_what_is_missing_and_what_was_found(ready, cluster, remote_clock):
    submit(ready)
    ended(ready, cluster, remote_clock,
          "qcw_test=started\nhome=/home/clg_test\nqcw_test=finished\n")
    report = ready.report("hpc")
    assert "- The compute node has no module command, which the login node has." in report
    assert "- Slurm 26.05.4\n- Partition: compute\n- Account: main\n" in report
