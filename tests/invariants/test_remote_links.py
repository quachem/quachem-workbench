"""Spec sections 3 and 7: the guarantees of the connection hub, one test each.

The executor-level invariants (a dropped connection never fails a job, polling never runs more
often than every two minutes, agent jobs and whitelisted commands end to end) are added with
the executors in Tasks 9 and 11.
"""

import time

import asyncssh
import pytest
from conftest import login, slurm_target

from qchem_workbench.executors.base import NeedsInteractiveLogin
from qchem_workbench.jobs.targets import AutomationConfig
from qchem_workbench.remote.commands import scancel, squeue
from qchem_workbench.remote.hub import NotConnected


def _automation(hub, cluster, tmp_path):
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "automation_key")
    cluster.automation_keys.append(key.convert_to_public())
    hub.hostkeys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    return AutomationConfig(host="127.0.0.1", port=cluster.port,
                            identity_file=str(tmp_path / "automation_key"),
                            source_addresses=("127.0.0.1",))


def _record_prompts(hub):
    seen = []
    hub.broker.listeners.append(lambda target: seen.extend(hub.broker.pending()))
    return seen


def _wait(condition, seconds=10.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline and not condition():
        time.sleep(0.01)


def test_the_workbench_holds_one_authenticated_interactive_connection_per_target(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    hub.connect("hpc", requested_by="interface")
    for _ in range(3):
        hub.run("hpc", squeue("clg_test"), agent=False)
    assert cluster.logins == ["interactive"]


def test_an_agent_labelled_command_never_uses_the_automation_host_or_causes_a_prompt(
        hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    prompts = _record_prompts(hub)
    for command in (squeue("clg_test"), scancel("4242")):
        with pytest.raises(NeedsInteractiveLogin):
            hub.run("hpc", command, agent=True)
    assert cluster.logins == [] and cluster.commands() == []
    assert prompts == [] and hub.broker.pending() == []


def test_a_command_outside_the_automation_grammar_is_never_sent_to_an_automation_host(
        hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    hub.run("hpc", squeue("clg_test"), agent=False)  # the automation session is open
    for command in (["rm", "-rf", "/home/clg_test"], "bash -lc 'echo hi'",
                    ["squeue", "-u", "someone_else", "-h", "-o", "%i:%j:%T:%r"]):
        with pytest.raises(NotConnected):
            hub.run("hpc", command, agent=False)
    assert cluster.commands("automation") == ["squeue -u clg_test -h -o %i:%j:%T:%r"]


def test_after_a_drop_the_workbench_opens_no_interactive_connection_unless_auto_reconnect_is_on(
        hub, cluster):
    hub.retry_delays = (0.01,)
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    cluster.drop_connections()
    _wait(lambda: not hub.interactive_open("hpc"))
    time.sleep(0.5)
    assert cluster.logins == ["interactive"]
    assert cluster.refused_connections == 0 and not hub.interactive_open("hpc")


def test_an_automatic_reconnect_never_shows_a_login_prompt(hub, cluster):
    hub.retry_delays = (0.01,)
    hub.set_config(slurm_target(cluster, remote_fields={"auto_reconnect": True}))
    login(hub, "hpc")
    prompts = _record_prompts(hub)
    cluster.drop_connections()
    _wait(lambda: (hub.snapshot("hpc").last_error or "").startswith(
        "The login to 127.0.0.1 asks for a password or code"))
    assert "asks for a password or code" in hub.snapshot("hpc").last_error
    assert prompts == [] and hub.broker.pending() == []
    assert cluster.logins == ["interactive"]
