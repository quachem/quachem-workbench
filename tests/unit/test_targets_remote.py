import pytest
from pydantic import ValidationError

from qchem_workbench.jobs.targets import (
    AutomationConfig,
    MailConfig,
    RemoteConfig,
    SlurmConfig,
    TargetConfig,
    load_targets,
    save_targets,
)

HPC = RemoteConfig(host="hpc.example.org", username="clg_test",
                      remote_root="/home/clg_test/qcw", slurm=SlurmConfig(partition="compute"))


def _slurm(**fields):
    fields.setdefault("remote", HPC)
    return TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, **fields)


def test_a_slurm_target_with_its_settings_saves_and_loads_unchanged(tmp_path):
    target = _slurm(remote=HPC.model_copy(update={
        "slurm": SlurmConfig(partition="compute", account="def-lab", time_limit="2-00:00:00",
                             mem_per_job="16G", gpus_per_job=1, gpu_type="a100",
                             mail=MailConfig(user="researcher@example.org"),
                             extra_directives=("--qos=normal",)),
        "automation": AutomationConfig(host="robot.example.org",
                                       identity_file="/keys/qcw-automation",
                                       source_addresses=("203.0.113.*",))}))
    save_targets(tmp_path / "targets.json", {"hpc": target})
    assert load_targets(tmp_path / "targets.json") == {"hpc": target}


def test_a_local_target_has_no_remote_settings_and_the_real_engine():
    local = TargetConfig(name="local")
    assert (local.kind, local.engine, local.remote) == ("local-docker", "real", None)


def test_a_local_target_runs_the_stub_engine_through_its_kind_not_its_engine():
    assert TargetConfig(name="stub", kind="stub").kind == "stub"
    with pytest.raises(ValidationError, match="kind stub, not engine stub"):
        TargetConfig(name="local", engine="stub")


def test_a_slurm_target_hands_delayed_jobs_to_slurm_early_unless_the_researcher_chooses():
    assert SlurmConfig().delayed_handover == "early"
    assert SlurmConfig(delayed_handover="at_start").delayed_handover == "at_start"
    with pytest.raises(ValidationError):
        SlurmConfig(delayed_handover="never")


def test_each_handover_choice_states_its_caveat_in_plain_words():
    from qchem_workbench.jobs.targets import DELAYED_HANDOVER_CAVEATS

    assert "starts even if this computer is off or asleep" in DELAYED_HANDOVER_CAVEATS["early"]
    assert "counts against this target's limit" in DELAYED_HANDOVER_CAVEATS["early"]
    assert "must be on, awake and running the workbench" in DELAYED_HANDOVER_CAVEATS["at_start"]


def test_a_remote_target_without_remote_settings_is_rejected():
    with pytest.raises(ValidationError, match="needs its remote settings"):
        TargetConfig(name="hpc", kind="slurm", cpus_per_job=8)


def test_a_slurm_target_without_slurm_settings_is_rejected():
    with pytest.raises(ValidationError, match="needs its Slurm settings"):
        _slurm(remote=HPC.model_copy(update={"slurm": None}))


def test_a_slurm_target_must_set_the_cpus_for_each_job():
    with pytest.raises(ValidationError, match="cpus_per_job"):
        TargetConfig(name="hpc", kind="slurm", remote=HPC)


def test_a_slurm_target_refuses_the_docker_runtime():
    with pytest.raises(ValidationError, match="runs the engine with Apptainer or with Pyxis"):
        _slurm(remote=HPC.model_copy(update={"runtime": "docker"}))


def test_a_slurm_target_accepts_the_enroot_runtime():
    target = _slurm(remote=HPC.model_copy(update={"runtime": "enroot"}))
    assert target.remote.runtime == "enroot"


def test_an_ssh_target_refuses_the_enroot_runtime():
    remote = RemoteConfig(host="ws.example.org", username="alex", remote_root="/home/alex/qcw",
                          runtime="enroot")
    with pytest.raises(ValidationError, match="Pyxis and enroot run jobs only through Slurm"):
        TargetConfig(name="ws", kind="ssh", remote=remote)


def test_a_slurm_target_cannot_share_gpus_between_jobs_because_the_cluster_allocates_them():
    with pytest.raises(ValidationError, match="jobs_per_gpu"):
        _slurm(jobs_per_gpu=2)


def test_a_slurm_target_cannot_list_gpu_devices_because_the_cluster_allocates_them():
    with pytest.raises(ValidationError, match="gpus_per_job"):
        _slurm(gpu_devices=("0",))


def test_an_ssh_target_cannot_name_an_automation_host():
    remote = RemoteConfig(host="ws.example.org", username="alex", remote_root="/home/alex/qcw",
                          runtime="docker",
                          automation=AutomationConfig(host="ws.example.org",
                                                      identity_file="/keys/k",
                                                      source_addresses=("203.0.113.7",)))
    with pytest.raises(ValidationError, match="only a Slurm target"):
        TargetConfig(name="ws", kind="ssh", remote=remote)


@pytest.mark.parametrize("root", ["home/clg_test/qcw", "/home/clg test/qcw", "/home/../etc",
                                  "/home/clg_test/qcw/", "~/qcw", "/home/$USER/qcw"])
def test_a_remote_root_must_be_a_plain_absolute_path(root):
    with pytest.raises(ValidationError, match="remote_root"):
        RemoteConfig.model_validate({**HPC.model_dump(), "remote_root": root})


def test_polling_more_often_than_every_two_minutes_is_rejected():
    with pytest.raises(ValidationError, match="greater than or equal to 120"):
        RemoteConfig(host="h", username="u", remote_root="/r", poll_seconds=60)


def test_a_backoff_limit_below_the_polling_interval_is_rejected():
    with pytest.raises(ValidationError, match="max_poll_seconds"):
        RemoteConfig(host="h", username="u", remote_root="/r", poll_seconds=300,
                      max_poll_seconds=200)


@pytest.mark.parametrize("directive", ["--output=/tmp/x", "--begin=now", "--job-name=x",
                                       "--chdir=/tmp", "--wrap=ls", "--export=NONE"])
def test_an_extra_directive_that_the_workbench_sets_itself_is_rejected(directive):
    with pytest.raises(ValidationError, match="the workbench sets"):
        SlurmConfig(extra_directives=(directive,))


@pytest.mark.parametrize("directive", ["--qos normal", "--qos=a;rm", "-q=x", "--qos=a b"])
def test_an_extra_directive_must_be_one_long_option_with_a_plain_value(directive):
    with pytest.raises(ValidationError, match="--name=value"):
        SlurmConfig(extra_directives=(directive,))


@pytest.mark.parametrize("limit", ["30", "4:00:00", "2-00:00:00", "1-12"])
def test_slurm_time_limits_in_sbatch_formats_are_accepted(limit):
    assert SlurmConfig(time_limit=limit).time_limit == limit


def test_a_mail_address_with_a_comma_is_rejected():
    with pytest.raises(ValidationError, match="user"):
        MailConfig(user="a@example.org,b@example.org")


def test_a_configured_slurm_target_gets_no_executor_and_starts_no_local_container():
    from qchem_workbench.jobs.targets import build_executors

    executors = build_executors({"local": TargetConfig(name="local"), "hpc": _slurm()},
                                "qcw-engine:test")
    assert set(executors) == {"local"}


def test_with_the_service_hub_slurm_and_ssh_targets_get_their_remote_executors(tmp_path):
    from qchem_workbench.executors.local import LocalDockerExecutor
    from qchem_workbench.executors.slurm import SlurmExecutor
    from qchem_workbench.executors.ssh import SshWorkstationExecutor
    from qchem_workbench.jobs.targets import RemoteConfig, build_executors
    from qchem_workbench.remote.hub import ConnectionHub

    workstation = TargetConfig(name="ws", kind="ssh", remote=RemoteConfig(
        host="ws.example.org", username="alex", remote_root="/home/alex/qcw", runtime="docker",
        image="qcw-engine:0.1.0"))
    hub = ConnectionHub(tmp_path / "remote", user_known_hosts=None)
    try:
        executors = build_executors({"local": TargetConfig(name="local"), "hpc": _slurm(),
                                     "ws": workstation}, "qcw-engine:test", hub=hub,
                                    bundle_dir_of=lambda job_id: tmp_path / job_id)
        assert isinstance(executors["local"], LocalDockerExecutor)
        assert isinstance(executors["hpc"], SlurmExecutor)
        assert isinstance(executors["ws"], SshWorkstationExecutor)
        assert hub.names() == ["hpc", "ws"]  # the hub holds their settings
        assert not hub.loop.started  # building them opens no connection
    finally:
        hub.close()


def test_a_remote_executor_without_the_service_hub_is_refused():
    from qchem_workbench.jobs.targets import build_executor

    with pytest.raises(ValueError, match="the service needs its connection hub"):
        build_executor(_slurm(), "qcw-engine:test")


@pytest.mark.parametrize("address", ["203.0.113.7", "203.0.113.*", "203.0.113.0/24",
                                     "203.0.113.16/28", "2001:db8::7", "2001:db8::/120"])
def test_a_source_address_no_wider_than_256_addresses_is_accepted(address):
    assert AutomationConfig(host="robot.example.org", identity_file="/k",
                            source_addresses=(address,)).source_addresses == (address,)


@pytest.mark.parametrize("address", ["*", "203.0.*.*", "203.*", "203.0.113.0/23",
                                     "10.0.0.0/8", "2001:db8::/64", "2001:db8::/119",
                                     "203.0.113.300", "2001:db8::*"])
def test_a_source_address_wider_than_x_y_z_star_is_refused(address):
    with pytest.raises(ValidationError, match="no wider than x.y.z"):
        AutomationConfig(host="robot.example.org", identity_file="/k",
                         source_addresses=(address,))


@pytest.mark.parametrize("directive", ["--array=1-10", "--clusters=cedar", "--uid=1000",
                                       "--requeue=1", "--no-requeue=1", "--test-only=1",
                                       "--wait=1", "--cluster-constraint=x", "--gid=100"])
def test_a_directive_that_reruns_a_job_or_hides_it_from_squeue_is_refused(directive):
    with pytest.raises(ValidationError, match="sets an option that the workbench"):
        SlurmConfig(extra_directives=(directive,))
