"""The checks on a cluster's login node and the settings proposed from them
(remote/discovery.py, remote/proposal.py), on the output in tests/fixtures/cluster-discovery."""

import os
import shlex
import shutil
import subprocess
from datetime import UTC, datetime

import pytest
from remote_fakes import READY_ENVIRONMENT, discovery_answers, discovery_reply

from qchem_workbench.jobs.targets import TargetConfig
from qchem_workbench.remote.discovery import CHECKS, CheckResult, run_check, time_text
from qchem_workbench.remote.environment import parse_check
from qchem_workbench.remote.gpu_models import gpu_support
from qchem_workbench.remote.proposal import (
    ChoiceNeeded,
    ClusterSettings,
    propose,
    settings_config,
)

AT = datetime(2026, 12, 24, 16, 0, tzinfo=UTC)
NO_ENVIRONMENT = tuple(line for line in READY_ENVIRONMENT
                       if not line.startswith(("environment_exists", "env_", "package=")))
DRAFT = TargetConfig.model_validate({
    "name": "hpc", "kind": "slurm", "cpus_per_job": 8,
    "remote": {"host": "hpc.example.org", "username": "clg_test", "runtime": "cluster",
               "remote_root": "/home/clg_test/qcw", "slurm": {}}})


def software(*lines, home="/home/clg_test"):
    facts = parse_check("\n".join([f"home={home}", *(lines or NO_ENVIRONMENT)]), AT)
    return CheckResult("software", "Python and PySCF", False, "known", facts,
                       "environment check")


def results(answers, environment=None):
    if isinstance(answers, str):
        answers = discovery_answers(answers)

    def run(command, seconds):
        return discovery_reply(answers, shlex.split(command)[2])
    found = {c.id: run_check(c, run) for c in CHECKS}
    return found | {"software": environment or software()}


def value(proposal, key):
    return proposal.get(key).value


# The recorded cluster ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def recorded():
    return propose(results("slurm-26.05"))


def test_a_scratch_variable_that_names_a_missing_folder_is_not_proposed(recorded):
    assert value(recorded, "remote_root") == "/home/clg_test/scratch/qcw"
    assert recorded.notes == ("$SCRATCH names /scratch/clg_test, which does not exist.",)


def test_the_default_partition_is_proposed_over_one_that_shares_its_nodes(recorded):
    assert value(recorded, "partition") == "compute"


def test_an_infinite_partition_limit_keeps_the_workbenchs_24_hours(recorded):
    assert value(recorded, "time_limit") == "24:00:00"


def test_gpus_below_the_compute_capability_gpu4pyscf_needs_give_cpu_jobs_with_the_reason(recorded):
    assert (value(recorded, "gpus_per_job"), value(recorded, "gpu_type")) == (0, None)
    assert recorded.get("gpus_per_job").reason == (
        "The GPUs here (gtx1080) are too old for GPU4PySCF: they have compute capability 6.1, "
        "and it needs 7.0 or later. Jobs use CPUs.")


def test_the_only_account_is_proposed(recorded):
    assert value(recorded, "account") == "main"


def test_a_missing_quota_command_and_a_failing_one_leave_the_quota_unknown_with_both_reasons():
    quota = results("slurm-26.05")["quota"]
    assert quota.state == "unknown"
    assert quota.failed == (
        ("quota", "the command is not on this cluster"),
        ("diskusage_report", "ERROR: Did not find any supported filesystems. Exiting."))


def test_shared_gpu_slices_are_not_counted_as_gpus_of_their_own():
    [gpu] = results("slurm-26.05")["partitions"].value[1].gpus
    assert (gpu.type, gpu.count) == ("gtx1080", 4)


def test_a_down_node_is_left_out_and_a_memory_with_a_plus_is_read_as_its_smallest_value():
    login = results("slurm-26.05")["partitions"].value[0]
    assert [g.memory_mb for g in login.up_nodes] == [128000, 128000, 32094, 128000]
    assert [g.memory_mb for g in login.nodes if not g.up] == [32093]


def test_the_proposed_target_runs_the_clusters_own_software_without_an_image(recorded):
    config = settings_config(DRAFT, recorded, ClusterSettings())
    remote = config.remote
    assert (remote.runtime, remote.setup, remote.image) == ("cluster", "cluster", None)
    assert remote.modules == ("python/3.12.4", "scipy-stack")
    assert (remote.slurm.account, remote.slurm.partition) == ("main", "compute")


# Other clusters ------------------------------------------------------------------------------

def test_a_small_node_lowers_the_cpus_and_memory_to_what_it_has():
    p = propose(results("slurm-23.11"))
    assert (value(p, "account"), value(p, "partition")) == ("qcw", "compute")
    assert (value(p, "cpus_per_job"), value(p, "mem_per_job")) == (4, "1800M")


def test_with_several_accounts_the_researcher_must_choose_and_other_clusters_are_left_out():
    p = propose(results("several-accounts"))
    account = p.get("account")
    assert (account.value, account.needs_choice) == (None, True)
    assert [o.value for o in account.options] == ["def-lee", "rrg-lee"]
    with pytest.raises(ChoiceNeeded, match="Account to charge"):
        settings_config(DRAFT, p, ClusterSettings())


def test_a_chosen_account_brings_its_own_time_limit():
    checks = results("several-accounts")
    assert value(propose(checks, {"account": "def-lee"}), "time_limit") == "12:00:00"
    assert value(propose(checks, {"account": "rrg-lee"}), "time_limit") == "06:00:00"


def test_a_partition_closed_to_the_account_is_not_offered():
    checks = results("several-accounts")
    names = lambda a: [o.value for o in propose(checks, {"account": a})  # noqa: E731
                       .get("partition").options]
    assert names("def-lee") == ["cpu", "gpu", None]
    assert names("rrg-lee") == ["cpu", "gpu", "lee", None]


def test_supported_gpus_in_another_partition_are_offered_with_that_partition():
    p = propose(results("several-accounts"), {"account": "def-lee"})
    gpus = p.get("gpus_per_job")
    assert gpus.value == 0
    assert [(o.value, dict(o.also)) for o in gpus.options] == [
        (0, {"gpu_type": None}),
        (1, {"gpu_type": "a100", "partition": "gpu"}),
        (1, {"gpu_type": "nvidia_h100_80gb_hbm3_1g.10gb", "partition": "gpu"})]


def test_a_partition_with_supported_gpus_gives_gpu_jobs():
    pypi = [line for line in NO_ENVIRONMENT if not line.startswith("wheelhouse")]
    p = propose(results("several-accounts", software(*pypi)),
                {"account": "def-lee", "partition": "gpu"})
    assert (value(p, "gpus_per_job"), value(p, "gpu_type")) == (1, "a100")


def test_without_an_accounting_database_the_test_without_an_account_decides():
    checks = results("no-accounting")
    assert checks["accounts"].source == "test-only"
    account = propose(checks).get("account")
    assert (account.value, account.needs_choice) == (None, False)
    assert account.reason == "Slurm accepts your jobs without an account."


def test_when_sinfo_fails_the_partition_comes_from_scontrol():
    p = propose(results("no-accounting"))
    assert (value(p, "partition"), value(p, "cpus_per_job")) == ("batch", 8)


def test_when_the_folder_check_fails_the_home_folder_is_still_checked():
    checks = results("no-accounting")
    assert checks["folders"].failed == (("all", "the command is not on this cluster"),)
    assert value(propose(checks), "remote_root") == "/home/clg_test/qcw"


def test_without_a_default_partition_the_researcher_chooses_from_those_open_to_them():
    partition = propose(results("no-default-partition")).get("partition")
    assert (partition.value, partition.needs_choice) == (None, True)
    assert [o.value for o in partition.options] == ["short", "long"]


def test_a_chosen_partitions_shorter_limit_becomes_the_time_limit():
    checks = results("no-default-partition")
    assert value(propose(checks, {"partition": "short"}), "time_limit") == "04:00:00"
    assert value(propose(checks, {"partition": "long"}), "time_limit") == "24:00:00"


def test_when_every_check_fails_there_is_still_a_proposal_that_says_what_is_missing():
    lost = CheckResult("software", "Python and PySCF", False, "unknown")
    p = propose(results({}, lost))
    assert p.missing == ("The workbench found no working Slurm commands on the login node.",)
    assert value(p, "time_limit") == "24:00:00"
    assert p.get("remote_root").needs_choice


@pytest.mark.parametrize("failure", [TimeoutError("too slow"), OSError("lost"), ValueError(),
                                     KeyError("x")])
def test_a_check_whose_command_raises_is_unknown_and_never_raises(failure):
    def run(command, seconds):
        raise failure
    for check in CHECKS:
        assert run_check(check, run).state == "unknown"


def test_a_cut_off_answer_is_not_read_as_a_whole_one():
    accounts = next(c for c in CHECKS if c.id == "accounts")
    result = run_check(accounts, lambda command, seconds: "QCW-BEGIN\nhpc|main||normal||||\n")
    assert result.state == "unknown"


# Software ------------------------------------------------------------------------------------

def test_uv_is_proposed_when_the_sites_packages_cannot_make_an_environment():
    old = software("system_python=3.9.18", "machine=x86_64", "glibc=2.28", "downloader=curl",
                   "reach_github=200", "reach_pypi=200")
    setup = propose(results("slurm-26.05", old)).get("setup")
    assert setup.value == "uv"
    assert setup.reason.startswith("The host has no python module, and its python3 is 3.9.18.")


def test_a_python_that_is_too_old_without_internet_is_reported_as_missing():
    old = software("system_python=3.9.18", "machine=x86_64", "glibc=2.28", "downloader=curl",
                   "reach_github=000", "reach_pypi=000")
    [missing] = propose(results("slurm-26.05", old)).missing
    assert "The runner needs Python 3.12 or later" in missing


def test_python_seen_without_the_module_check_never_claims_that_software_is_missing():
    seen = CheckResult("software", "Python and PySCF", False, "known",
                       parse_check("home=/home/clg_test\nsystem_python=3.9.18", AT), "python3")
    assert propose(results("slurm-26.05", seen)).missing == ()


# Values and names ----------------------------------------------------------------------------

@pytest.mark.parametrize("name, state", [
    ("gtx1080", "too_old"), ("p100", "too_old"), ("tesla_p40", "too_old"), ("k80", "too_old"),
    ("NVIDIA GeForce GTX 1080 Ti", "too_old"),
    ("v100", "supported"), ("v100l", "supported"), ("t4", "supported"), ("a100", "supported"),
    ("a100_3g.20gb", "supported"), ("nvidia_h100_80gb_hbm3_1g.10gb", "supported"),
    ("l40s", "supported"), ("a5000", "unknown"), ("rtxa5000", "supported"),
    ("Tesla V100-SXM2-16GB", "supported"), ("mi210", "not_nvidia"), ("mi300a", "not_nvidia"),
    ("gpu_large", "unknown"), (None, "unknown")])
def test_a_gpu_name_is_supported_only_when_its_model_is_known_to_be(name, state):
    assert gpu_support(name).state == state


@pytest.mark.parametrize("minutes, text", [
    (2, "00:02:00"), (90, "01:30:00"), (1440, "24:00:00"), (1500, "1-01:00:00"),
    (10080, "7-00:00:00")])
def test_a_time_limit_is_written_as_sbatch_reads_it(minutes, text):
    assert time_text(minutes) == text


def test_a_setting_with_shell_characters_is_refused():
    for field in ({"account": "a;rm"}, {"partition": "$(id)"}, {"remote_root": "/a b"},
                  {"qos": "x\n#SBATCH"}, {"time_limit": "1 --wrap"}):
        with pytest.raises(ValueError):
            ClusterSettings.model_validate(field)


# The real shell lines ------------------------------------------------------------------------

@pytest.mark.skipif(shutil.which("bash") is None, reason="needs bash")
def test_the_folder_check_reports_missing_and_writable_folders_in_a_real_shell(tmp_path):
    bash = shutil.which("bash")
    if os.name == "nt" and "system32" in bash.lower():
        pytest.skip("the bash on PATH is the WSL launcher")
    (tmp_path / "scratch").mkdir()
    attempt = next(c for c in CHECKS if c.id == "folders").attempts[0]
    script = attempt.command("folders").removeprefix("bash -lc ")
    text = shlex.split(script)[0]
    out = subprocess.run([bash, "-c", text], capture_output=True, text=True, timeout=60,
                         env={**os.environ, "HOME": tmp_path.as_posix(),
                              "SCRATCH": "/no-such-scratch/me", "PROJECT": "", "WORK": ""})
    # Git for Windows gives HOME to bash as /c/... or /tmp/..., so only the last part is compared.
    rows = [line.split("|") for line in out.stdout.splitlines() if line.startswith("folder=")]
    seen = [(label, path.rsplit("/", 1)[1], exists, writable)
            for label, path, exists, writable, *_ in rows]
    assert ("folder=home", tmp_path.name, "yes", "yes") in seen
    assert ("folder=$SCRATCH", "me", "no", "no") in seen
    assert ("folder=scratch", "scratch", "yes", "yes") in seen
    assert out.stdout.endswith("QCW-EXIT 0\n")
