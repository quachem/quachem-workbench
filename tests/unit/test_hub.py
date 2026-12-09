import time

import asyncssh
import pytest
from conftest import login, slurm_target

from qchem_workbench.executors.base import NeedsInteractiveLogin
from qchem_workbench.jobs.targets import AutomationConfig
from qchem_workbench.remote.commands import squeue
from qchem_workbench.remote.hub import NotConnected

JOB_DIR = "/home/clg_test/qcw/jobs/0f8fad5b-d9cb-469f-a165-70867728950e"


def _automation(hub, cluster, tmp_path):
    """An automation key the fake accepts, and its host key already trusted (Task 11 adds the
    browser step that trusts an automation host's key)."""
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "automation_key")
    cluster.automation_keys.append(key.convert_to_public())
    hub.hostkeys.trust("127.0.0.1", cluster.port, cluster.host_key.convert_to_public())
    return AutomationConfig(host="127.0.0.1", port=cluster.port,
                            identity_file=str(tmp_path / "automation_key"),
                            source_addresses=("127.0.0.1",))


def _wait_closed(hub, name):
    for _ in range(300):
        if not hub.interactive_open(name):
            return
        time.sleep(0.01)
    raise AssertionError("the hub did not notice the drop")


def test_a_target_starts_disconnected_and_says_what_happens_next(hub, cluster):
    hub.set_config(slurm_target(cluster))
    snap = hub.snapshot("hpc")
    assert (snap.interactive, snap.automation, snap.summary) == (
        "closed", "not_configured", "disconnected")
    assert snap.message == ("Not connected to 127.0.0.1. Jobs keep running there and show "
                            "their last known state; connect to update them.")


def test_connecting_logs_in_once_and_probes_the_host(hub, cluster):
    hub.set_config(slurm_target(cluster))
    snap = login(hub, "hpc")
    assert snap.summary == "connected" and snap.facts.user == "clg_test"
    assert "sbatch" in snap.facts.tools
    assert cluster.logins == ["interactive"]
    assert cluster.commands()[0].startswith("bash -lc '# qcw-probe 1")


def test_commands_reuse_the_one_interactive_connection(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    for _ in range(3):
        assert hub.run("hpc", squeue("clg_test"), agent=False).exit_status == 0
    assert cluster.logins == ["interactive"]


def test_without_any_connection_a_command_raises_not_connected(hub, cluster):
    hub.set_config(slurm_target(cluster))
    with pytest.raises(NotConnected, match="Not connected to 127.0.0.1"):
        hub.run("hpc", squeue("clg_test"), agent=False)
    assert cluster.logins == []


def test_a_drop_closes_the_link_and_the_hub_opens_no_new_interactive_connection(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    cluster.drop_connections()
    _wait_closed(hub, "hpc")
    with pytest.raises(NotConnected):
        hub.run("hpc", squeue("clg_test"), agent=False)
    time.sleep(0.3)
    assert cluster.logins == ["interactive"]
    assert hub.snapshot("hpc").last_error == "The connection to 127.0.0.1 was lost."


def test_with_the_login_closed_a_job_without_a_label_goes_through_the_automation_host(
        hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    result = hub.run("hpc", squeue("clg_test"), agent=False)
    assert (result.exit_status, result.via) == (0, "automation")
    assert cluster.logins == ["automation"]
    assert hub.snapshot("hpc").summary == "automation_only"


def test_an_agent_job_never_goes_through_the_automation_host(hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    with pytest.raises(NeedsInteractiveLogin, match="actor label"):
        hub.run("hpc", ["scancel", "4242"], agent=True)
    assert cluster.logins == []


def test_a_command_outside_the_automation_grammar_is_never_sent_to_the_automation_host(
        hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    with pytest.raises(NotConnected, match="needs your interactive login"):
        hub.run("hpc", ["rm", "-rf", JOB_DIR], agent=False)
    assert cluster.commands("automation") == []


def test_an_interactive_only_command_needs_the_interactive_login(hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    with pytest.raises(NotConnected, match="needs your interactive login"):
        hub.run("hpc", ["mkdir", "-p", JOB_DIR], agent=False, interactive_only=True)


def test_while_a_prompt_waits_the_snapshot_says_it_waits_for_you(hub, cluster):
    hub.set_config(slurm_target(cluster))
    hub.connect("hpc", requested_by="cli")
    for _ in range(300):
        if hub.broker.pending("hpc"):
            break
        time.sleep(0.01)
    snap = hub.snapshot("hpc")
    assert (snap.interactive, snap.summary, snap.waiting_prompts) == (
        "waiting_for_answer", "waiting_for_you", 1)
    assert snap.message == ("The login to 127.0.0.1 waits for your answer in the workbench "
                            "window. Jobs keep running on the host meanwhile.")
    hub.disconnect("hpc")
    assert hub.broker.pending("hpc") == []


def test_listeners_hear_each_change_of_a_link(hub, cluster):
    heard = []
    hub.listeners.append(heard.append)
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    assert "hpc" in heard


def test_auto_reconnect_reopens_a_key_login_after_a_drop_without_any_prompt(
        hub, cluster, tmp_path):
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "id_ed25519")
    cluster.interactive_keys.append(key.convert_to_public())
    cluster.allow_interactive_key_login = True
    hub.retry_delays = (0.05,)
    hub.set_config(slurm_target(cluster, remote_fields={
        "identity_file": str(tmp_path / "id_ed25519"), "auto_reconnect": True}))
    login(hub, "hpc")
    cluster.drop_connections()
    for _ in range(500):
        if len(cluster.logins) == 2 and hub.interactive_open("hpc"):
            break
        time.sleep(0.01)
    assert cluster.logins == ["interactive", "interactive"]
    assert hub.broker.pending() == []


def test_auto_reconnect_stops_at_a_password_prompt_and_waits_for_you(hub, cluster):
    hub.retry_delays = (0.05,)
    hub.set_config(slurm_target(cluster, remote_fields={"auto_reconnect": True}))
    login(hub, "hpc")
    prompts_seen = []
    hub.broker.listeners.append(lambda target: prompts_seen.append(len(hub.broker.pending())))
    cluster.drop_connections()
    expected = ("The login to 127.0.0.1 asks for a password or code, so the workbench did not "
                "reconnect by itself. Connect from the workbench window.")
    for _ in range(1000):  # the attempt fetches the host key and meets the password prompt
        if hub.snapshot("hpc").last_error == expected:
            break
        time.sleep(0.01)
    assert hub.snapshot("hpc").last_error == expected
    assert hub.broker.pending() == [] and not any(prompts_seen)
    assert not hub.interactive_open("hpc")
    assert cluster.logins == ["interactive"]


def _key_login(cluster, tmp_path):
    key = asyncssh.generate_private_key("ssh-ed25519")
    key.write_private_key(tmp_path / "id_ed25519")
    cluster.interactive_keys.append(key.convert_to_public())
    cluster.allow_interactive_key_login = True
    return str(tmp_path / "id_ed25519")


def test_auto_reconnect_tries_again_after_the_next_wait_while_the_host_cannot_be_reached(
        hub, cluster, tmp_path):
    hub.retry_delays = (0.05, 0.1)
    hub.set_config(slurm_target(cluster, remote_fields={
        "identity_file": _key_login(cluster, tmp_path), "auto_reconnect": True}))
    login(hub, "hpc")
    cluster.refuse_connections = True
    cluster.drop_connections()
    for _ in range(1000):
        if cluster.refused_connections >= 2:
            break
        time.sleep(0.01)
    assert cluster.refused_connections >= 2
    cluster.refuse_connections = False
    # Wait for the whole reconnect, its probe included: the fake records a login only after it
    # has sent the success message, so the client can read as open before the record is made.
    assert hub.wait_until_settled("hpc", 10).interactive == "open"
    assert cluster.logins == ["interactive", "interactive"]


def test_disconnecting_stops_automatic_reconnects(hub, cluster, tmp_path):
    hub.retry_delays = (0.2,)
    hub.set_config(slurm_target(cluster, remote_fields={
        "identity_file": _key_login(cluster, tmp_path), "auto_reconnect": True}))
    login(hub, "hpc")
    cluster.drop_connections()
    _wait_closed(hub, "hpc")
    hub.disconnect("hpc")
    time.sleep(0.5)
    assert cluster.logins == ["interactive"]


def test_two_commands_at_once_open_the_automation_host_only_once(hub, cluster, tmp_path):
    import threading

    hub.set_config(slurm_target(cluster, remote_fields={
        "automation": _automation(hub, cluster, tmp_path)}))
    results = []
    threads = [threading.Thread(target=lambda: results.append(
        hub.run("hpc", squeue("clg_test"), agent=False).exit_status)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert results == [0, 0]
    assert cluster.logins == ["automation"]


def test_changing_the_login_settings_closes_the_open_sessions(hub, cluster, tmp_path):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    hub.set_config(slurm_target(cluster, remote_fields={"poll_seconds": 300}))
    assert hub.interactive_open("hpc")
    hub.set_config(slurm_target(cluster, remote_fields={
        "identity_file": _key_login(cluster, tmp_path)}))
    assert not hub.interactive_open("hpc")


def test_the_connected_message_names_the_login_and_the_polling_interval(hub, cluster):
    hub.set_config(slurm_target(cluster))
    snap = login(hub, "hpc")
    assert snap.message == ("Connected to 127.0.0.1 as clg_test since 2026-11-23 05:00 local "
                            "time. The workbench checks this target's jobs no more often than "
                            "every 2 minutes.")


def test_closing_the_hub_leaves_a_loop_it_was_given_running(tmp_path, remote_clock):
    from qchem_workbench.remote.hub import ConnectionHub
    from qchem_workbench.remote.loop import LoopThread

    loop = LoopThread()
    try:
        ConnectionHub(tmp_path / "remote", clock=remote_clock, user_known_hosts=None,
                      loop=loop).close()
        assert loop.run(_answer_after_close(), 5) == "still running"
    finally:
        loop.stop()


async def _answer_after_close():
    return "still running"


def test_a_command_that_hangs_past_its_timeout_is_stopped_and_the_login_stays_open(hub,
                                                                                   cluster):
    from qchem_workbench.remote.session import CommandTimedOut

    hub.set_config(slurm_target(cluster, remote_fields={"command_timeout_seconds": 5}))
    login(hub, "hpc")
    with pytest.raises(CommandTimedOut, match="did not finish within 5 s"):
        hub.run("hpc", ["sleep", "30"], agent=False)
    assert hub.interactive_open("hpc")
    assert len(cluster._conns) == 1 and cluster.logins == ["interactive"]
    assert hub.run("hpc", squeue("clg_test"), agent=False).exit_status == 0
    assert len(cluster._conns) == 1


def test_a_requested_login_reads_as_connecting_before_the_loop_starts_it(hub, cluster):
    hub.set_config(slurm_target(cluster))
    snap = hub.connect("hpc", requested_by="cli")
    assert snap.summary in ("connecting", "waiting_for_you")
    again = hub.connect("hpc", requested_by="cli")  # the same login, not a second one
    assert again.summary in ("connecting", "waiting_for_you")
    hub.disconnect("hpc")
    assert hub.snapshot("hpc").summary == "disconnected" and cluster.logins == []


# Review fixes, round 2 (Plan 3 Tasks 10 to 17) -----------------------------------------------

def _block_the_loop(hub, seconds):
    """Keep the hub's loop thread busy, so a login that connect() requests waits to start."""
    async def busy():
        time.sleep(seconds)  # blocks the loop on purpose
    hub.loop.submit(busy())


def test_disconnecting_before_a_requested_login_starts_stops_it_before_any_prompt(hub, cluster):
    hub.set_config(slurm_target(cluster))
    heard = []
    hub.broker.listeners.append(lambda name: heard.append(len(hub.broker.pending())))
    _block_the_loop(hub, 0.5)
    hub.connect("hpc", requested_by="interface")
    hub.disconnect("hpc")
    time.sleep(1.5)  # the login, had it started, would have reached its prompts by now
    assert hub.snapshot("hpc").summary == "disconnected"
    assert cluster.logins == [] and hub.broker.pending() == []
    assert not any(heard)


def test_removing_a_target_before_its_requested_login_starts_stops_the_login(hub, cluster):
    hub.set_config(slurm_target(cluster))
    _block_the_loop(hub, 0.5)
    hub.connect("hpc", requested_by="interface")
    hub.remove("hpc")
    time.sleep(1.5)
    assert cluster.logins == [] and hub.broker.pending() == [] and hub.names() == []


def test_a_new_automation_host_closes_only_the_automation_session(hub, cluster):
    from qchem_workbench.jobs.targets import AutomationConfig

    config = slurm_target(cluster)
    hub.set_config(config)
    login(hub, "hpc")
    interactive = hub._links["hpc"].interactive
    automation = AutomationConfig(host="127.0.0.1", port=cluster.port, identity_file="/k",
                                  source_addresses=("127.0.0.1",))
    hub.set_config(config.model_copy(update={"remote": config.remote.model_copy(
        update={"automation": automation})}))
    assert hub._links["hpc"].interactive is interactive and hub.interactive_open("hpc")
    assert hub.run("hpc", ["squeue", "-u", "clg_test", "-h", "-o", "%i:%j:%T:%r"],
                   agent=False).exit_status == 0
    assert cluster.logins == ["interactive"]


def test_changing_the_login_user_still_closes_the_interactive_login(hub, cluster):
    config = slurm_target(cluster)
    hub.set_config(config)
    login(hub, "hpc")
    hub.set_config(config.model_copy(update={"remote": config.remote.model_copy(
        update={"username": "someone_else"})}))
    assert not hub.interactive_open("hpc")


def test_an_automation_check_of_a_removed_target_leaves_no_link_behind(hub, cluster):
    from qchem_workbench.jobs.targets import AutomationConfig

    config = slurm_target(cluster)
    automation = AutomationConfig(host="127.0.0.1", port=cluster.port, identity_file="/k",
                                  source_addresses=("127.0.0.1",))
    hub.set_config(config.model_copy(update={"remote": config.remote.model_copy(
        update={"automation": automation})}))
    hub.check_automation("hpc", requested_by="interface")
    deadline = time.monotonic() + 10
    while not hub.broker.pending() and time.monotonic() < deadline:
        time.sleep(0.02)
    assert [p.kind for p in hub.broker.pending()] == ["host_key"]
    hub.remove("hpc")
    time.sleep(0.5)
    assert "hpc" not in hub._links and hub.names() == []


def test_a_probe_for_a_target_removed_during_its_login_does_nothing(hub, cluster):
    hub.set_config(slurm_target(cluster))
    login(hub, "hpc")
    session = hub._links["hpc"].interactive
    hub.remove("hpc")
    assert hub.loop.run(hub._probe("hpc", session), 10) is None


def test_target_folders_from_before_the_targets_subfolder_are_moved_into_it(tmp_path):
    from qchem_workbench.remote.hub import ConnectionHub

    old = tmp_path / "remote" / "hpc"
    old.mkdir(parents=True)
    (old / "image-build.json").write_text('{"state": "failed"}', encoding="utf-8")
    (tmp_path / "remote" / "known_hosts").write_text("", encoding="utf-8")
    hub = ConnectionHub(tmp_path / "remote", user_known_hosts=None)
    try:
        assert (hub.targets_dir / "hpc" / "image-build.json").read_text(
            encoding="utf-8") == '{"state": "failed"}'
        assert not old.exists() and (tmp_path / "remote" / "known_hosts").is_file()
        assert hub.target_dir("hpc") == tmp_path / "remote" / "targets" / "hpc"
    finally:
        hub.close()


def test_a_session_closed_before_its_login_starts_never_logs_in(hub, cluster):
    config = slurm_target(cluster)
    hub.set_config(config)
    session = hub._new_session("hpc", "interactive",
                               hub._endpoint(config, automation=False, unattended=False))
    hub.loop.run(session.close(), 10)
    hub.loop.run(session.open("interface"), 5)
    assert session.state == "closed" and hub.broker.pending() == [] and cluster.logins == []


def test_an_upload_under_way_survives_a_change_of_the_automation_host(hub, cluster):
    import threading

    from qchem_workbench.jobs.targets import AutomationConfig
    from qchem_workbench.remote.commands import mkdir, untar_into
    from qchem_workbench.remote.transfer import pack_stage_in

    config = slurm_target(cluster)
    hub.set_config(config)
    login(hub, "hpc")
    folder = "/home/clg_test/qcw/jobs/0f8fad5b-d9cb-469f-a165-70867728950e"
    hub.run("hpc", mkdir(folder), agent=False)
    archive = pack_stage_in({"big.bin": (b"x" * (2 * 2**20), 0o644)}, folders=False)
    cluster.slow_upload = (5.0, None)
    results = []
    upload = threading.Thread(target=lambda: results.append(hub.upload(
        "hpc", untar_into(folder), archive, agent=False, idle_seconds=120)))
    upload.start()
    time.sleep(0.05)
    automation = AutomationConfig(host="127.0.0.1", port=cluster.port, identity_file="/k",
                                  source_addresses=("127.0.0.1",))
    hub.set_config(config.model_copy(update={"remote": config.remote.model_copy(
        update={"automation": automation})}))
    upload.join(30)
    assert [r.exit_status for r in results] == [0]
    assert cluster.path(folder + "/big.bin").stat().st_size == 2 * 2**20
    assert cluster.logins == ["interactive"]


def test_a_target_that_never_connected_reports_disconnected_with_no_check_yet(hub, cluster):
    hub.set_config(slurm_target(cluster))
    snap = hub.snapshot("hpc")
    assert (snap.summary, snap.last_checked_at, snap.next_check_at) == ("disconnected", None, None)


def test_a_successful_login_checks_the_target_at_once(hub, cluster, remote_clock):
    hub.set_config(slurm_target(cluster))
    opened = []
    hub.connected_listeners.append(opened.append)
    snap = login(hub, "hpc")
    assert (snap.summary, snap.last_checked_at) == ("connected", remote_clock.now)
    assert opened == ["hpc"]
