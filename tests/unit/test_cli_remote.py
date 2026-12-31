import json
import threading
import time

import pytest
from conftest import IMAGE_ID
from helpers import plain_text
from remote_fakes import DUO_PROMPT, PASSCODE, PASSWORD
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.common import EXIT_ENGINE, EXIT_INPUT, EXIT_TIMEOUT

runner = CliRunner()
ROOT = "/home/clg_test/qcw"


@pytest.fixture
def cli_remote(api_remote, monkeypatch):
    from conftest import point_cli_at

    env, cluster = api_remote
    point_cli_at(env, monkeypatch)
    return env, cluster


def _invoke(*args):
    result = runner.invoke(cli.app, [*args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def _add(cluster, *extra):
    return _invoke("targets", "add-slurm", "hpc", "--host", "127.0.0.1", "--port",
                   str(cluster.port), "--user", "clg_test", "--root", ROOT,
                   "--no-agent", "--no-ssh-config", "--partition", "compute", "--stub", *extra)


class _Answering:
    """Answer the login prompts of hpc in the browser on a thread, as the researcher would,
    until the test leaves the block; the thread ends before the test's service closes."""

    def __init__(self, env, answers=None):
        self.browser, self.answers = env.browser(), answers or {"Password: ": PASSWORD,
                                                                DUO_PROMPT: PASSCODE}
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self.stop.is_set():
            for prompt in self.browser.get("/api/v1/auth/prompts").json():
                body = ({"accept_host_key": True} if prompt["kind"] == "host_key" else
                        {"responses": [self.answers[f["text"]] for f in prompt["fields"]]})
                self.browser.post(f"/api/v1/auth/prompts/{prompt['prompt_id']}/answer",
                                  json=body)
            time.sleep(0.02)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *exc):
        self.stop.set()
        self.thread.join(10)


def _until(check, what, seconds=20.0):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if value := check():
            return value
        time.sleep(0.02)
    raise AssertionError(f"{what} did not happen within {seconds} s")


# Adding, changing and removing targets --------------------------------------------------------

def test_add_slurm_creates_the_target_with_its_slurm_options(cli_remote):
    env, cluster = cli_remote
    code, body = _add(cluster, "--mail", "researcher@example.org", "--mail-type", "END",
                      "--gpus", "1", "--directive", "--qos=normal")
    assert code == 0
    assert body["schema"] == "qcw.target.v1"
    remote = body["target"]["config"]["remote"]
    assert (remote["slurm"]["mail"], remote["slurm"]["gpus_per_job"],
            remote["slurm"]["extra_directives"], remote["slurm"]["delayed_handover"]) == (
        {"user": "researcher@example.org", "types": ["END"]}, 1, ["--qos=normal"], "early")
    assert (body["target"]["config"]["cpus_per_job"], body["target"]["config"]["engine"]) == (
        8, "stub")


def test_add_slurm_asks_for_16g_per_job_unless_told_otherwise(cli_remote):
    _, cluster = cli_remote
    code, body = _add(cluster)
    assert (code, body["target"]["config"]["remote"]["slurm"]["mem_per_job"]) == (0, "16G")
    _invoke("targets", "remove", "hpc")
    code, body = _add(cluster, "--mem", "32G")
    assert body["target"]["config"]["remote"]["slurm"]["mem_per_job"] == "32G"
    _invoke("targets", "remove", "hpc")
    code, body = _add(cluster, "--no-mem")
    assert body["target"]["config"]["remote"]["slurm"]["mem_per_job"] is None


def test_targets_set_changes_and_clears_the_memory_per_job_of_a_slurm_target(cli_remote):
    _, cluster = cli_remote
    _add(cluster, "--no-mem")
    code, body = _invoke("targets", "set", "hpc", "--mem", "24G")
    assert (code, body["target"]["config"]["remote"]["slurm"]["mem_per_job"]) == (0, "24G")
    code, body = _invoke("targets", "set", "hpc", "--no-mem")
    assert (code, body["target"]["config"]["remote"]["slurm"]["mem_per_job"]) == (0, None)


def test_targets_set_records_the_uv_setup_and_refuses_another_word(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "set", "hpc", "--setup", "uv")
    assert (code, body["target"]["config"]["remote"]["setup"]) == (0, "uv")
    code, body = _invoke("targets", "set", "hpc", "--setup", "conda")
    assert (code, body["error"]) == (EXIT_INPUT, "--setup is cluster, uv or module")


def test_targets_set_uses_a_named_module_and_asks_for_the_name_when_none_was_found(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "set", "hpc", "--setup", "module")
    assert code == EXIT_INPUT and "found no quachem-engine module" in body["error"]
    code, body = _invoke("targets", "set", "hpc", "--setup", "module", "--engine-module",
                         "quachem-engine/0.11.0")
    remote = body["target"]["config"]["remote"]
    assert (code, remote["setup"], remote["engine_module"]) == (
        0, "module", "quachem-engine/0.11.0")


def test_targets_set_refuses_memory_per_job_for_a_target_that_is_not_slurm(cli_remote):
    code, body = _invoke("targets", "set", "local", "--mem", "16G")
    assert (code, body["error"]) == (
        EXIT_INPUT, "--mem and --no-mem are for a Slurm target, and 'local' is not one")


def test_a_slurm_target_without_memory_per_job_is_shown_with_a_warning(cli_remote):
    _, cluster = cli_remote
    _add(cluster, "--no-mem")
    text = plain_text(runner.invoke(cli.app, ["targets", "show", "hpc"]).stdout)
    assert ("warning: jobs ask Slurm for no memory, so each gets the cluster's default, which "
            "can be as little as 500 MB. Set it with: qcw targets set hpc --mem 16G") in text


def test_add_slurm_records_the_at_start_handover_choice(cli_remote):
    _, cluster = cli_remote
    code, body = _add(cluster, "--delayed-handover", "at-start")
    assert code == 0
    assert body["target"]["config"]["remote"]["slurm"]["delayed_handover"] == "at_start"


def test_add_slurm_runs_jobs_with_the_clusters_own_software_unless_a_runtime_is_given(cli_remote):
    _, cluster = cli_remote
    code, body = _add(cluster)
    assert (code, body["target"]["config"]["remote"]["runtime"]) == (0, "cluster")
    _invoke("targets", "remove", "hpc")
    code, body = _add(cluster, "--runtime", "enroot")
    assert (code, body["target"]["config"]["remote"]["runtime"]) == (0, "enroot")


def test_add_slurm_refuses_the_docker_runtime(cli_remote):
    _, cluster = cli_remote
    code, body = _add(cluster, "--runtime", "docker")
    assert (code, body["code"]) == (EXIT_INPUT, EXIT_INPUT)
    assert body["error"] == "--runtime is cluster, apptainer or enroot"


def test_add_slurm_refuses_a_handover_choice_it_does_not_know(cli_remote):
    _, cluster = cli_remote
    code, body = _add(cluster, "--delayed-handover", "later")
    assert (code, body["code"]) == (EXIT_INPUT, EXIT_INPUT)


def test_the_add_slurm_help_states_the_caveat_of_each_handover_choice():
    from qchem_workbench.jobs.targets import DELAYED_HANDOVER_CAVEATS

    text = plain_text(runner.invoke(cli.app, ["targets", "add-slurm", "--help"]).stdout)
    for caveat in DELAYED_HANDOVER_CAVEATS.values():
        assert plain_text(caveat) in text


def test_the_actor_help_says_an_actor_label_keeps_the_job_off_automation_hosts():
    result = runner.invoke(cli.app, ["submit", "--help"])
    assert "never uses a cluster's automation host" in plain_text(result.stdout)


def test_add_ssh_creates_a_docker_workstation_target(cli_remote, workstation):
    _, _ = cli_remote
    code, body = _invoke("targets", "add-ssh", "ws", "--host", "127.0.0.1", "--port",
                         str(workstation.port), "--user", "alex", "--root", "/home/alex/qcw",
                         "--runtime", "docker", "--image", "qcw-engine:0.1.0", "--no-agent")
    assert code == 0
    config = body["target"]["config"]
    assert (config["kind"], config["remote"]["runtime"], config["remote"]["image"],
            config["max_concurrent"]) == ("ssh", "docker", "qcw-engine:0.1.0", 1)


def test_a_setting_the_service_refuses_is_an_input_error_with_its_reason(cli_remote):
    _, cluster = cli_remote
    code, body = _add(cluster, "--time-limit", "12h")
    assert code == EXIT_INPUT
    assert "time_limit" in body["error"]


def test_remove_deletes_a_target_without_jobs(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "remove", "hpc")
    assert (code, body) == (0, {"schema": "qcw.target-removed.v1", "name": "hpc"})
    assert "hpc" not in env.ctx.manager.targets


def test_set_changes_the_engine_and_the_remote_settings_from_a_file(cli_remote, tmp_path):
    env, cluster = cli_remote
    _, body = _add(cluster)
    remote = {**body["target"]["config"]["remote"], "poll_seconds": 300.0,
              "max_poll_seconds": 900.0}
    path = tmp_path / "remote.json"
    path.write_text(json.dumps(remote), encoding="utf-8")
    code, body = _invoke("targets", "set", "hpc", "--engine", "real", "--remote-file",
                         str(path))
    assert code == 0
    config = body["target"]["config"]
    assert (config["engine"], config["remote"]["poll_seconds"]) == ("real", 300.0)


def test_set_refuses_a_remote_file_that_is_not_json(cli_remote, tmp_path):
    _, cluster = cli_remote
    _add(cluster)
    path = tmp_path / "remote.json"
    path.write_text("host = hpc", encoding="utf-8")
    code, body = _invoke("targets", "set", "hpc", "--remote-file", str(path))
    assert code == EXIT_INPUT and "is not a JSON document" in body["error"]


# Connecting -----------------------------------------------------------------------------------

def test_connect_waits_for_the_browser_login_and_never_prints_a_prompt(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    with _Answering(env):
        result = runner.invoke(cli.app, ["targets", "connect", "hpc", "--wait", "20"])
    assert result.exit_code == 0, result.stdout + result.stderr
    out = result.stdout + result.stderr
    assert "Connected to 127.0.0.1 as clg_test" in out
    assert "Passcode" not in out and "Password" not in out and "SHA256" not in out


def test_connect_with_json_returns_the_connected_target_without_prompt_text(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    with _Answering(env):
        code, body = _invoke("targets", "connect", "hpc", "--wait", "20")
    assert code == 0
    assert body["target"]["connection"]["summary"] == "connected"
    text = json.dumps(body)
    assert "Passcode" not in text and "Password" not in text


def test_connect_with_an_actor_label_is_refused_before_the_service_is_asked(cli_remote,
                                                                          monkeypatch):
    env, cluster = cli_remote
    _add(cluster)
    monkeypatch.setenv("QCW_ACTOR", "agent-1")
    result = runner.invoke(cli.app, ["targets", "connect", "hpc"])
    assert result.exit_code == EXIT_INPUT
    assert ("qcw targets connect does not run with an actor label: a login may put a password "
            "or Duo prompt in front of the researcher. Run it without QCW_ACTOR or --actor."
            ) in " ".join((result.stdout + result.stderr).split())
    assert env.ctx.remote.hub.broker.pending() == [] and cluster.logins == []


def test_connect_that_is_not_answered_in_time_exits_with_the_timeout_code(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    result = runner.invoke(cli.app, ["targets", "connect", "hpc", "--wait", "3"])
    assert result.exit_code == EXIT_TIMEOUT
    out = " ".join((result.stdout + result.stderr).split())
    assert "1 login prompt for hpc waits for your answer in the workbench window" in out
    assert "SHA256" not in out


def test_connect_whose_login_is_refused_exits_with_the_engine_code_and_the_reason(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    with _Answering(env, {"Password: ": "wrong-password", DUO_PROMPT: PASSCODE}):
        code, body = _invoke("targets", "connect", "hpc", "--wait", "20")
    assert code == EXIT_ENGINE
    assert body["error"].startswith("the login to hpc did not succeed: ")
    assert "wrong-password" not in json.dumps(body)


def test_connect_without_wait_returns_at_once_while_the_login_waits(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "connect", "hpc")
    assert code == 0
    assert body["target"]["connection"]["summary"] in ("connecting", "waiting_for_you")


def test_show_gives_a_count_of_waiting_prompts_and_never_their_text(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    runner.invoke(cli.app, ["targets", "connect", "hpc"])
    _until(lambda: env.ctx.remote.hub.broker.pending(), "a waiting prompt")
    result = runner.invoke(cli.app, ["targets", "show", "hpc"])
    assert result.exit_code == 0
    out = " ".join(result.stdout.split())
    assert "1 login prompt waits for your answer in the workbench window" in out
    assert "SHA256" not in out and "host key" not in out.lower()


def test_show_names_a_stub_targets_engine_image_in_words(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    result = runner.invoke(cli.app, ["targets", "show", "hpc"])
    assert result.exit_code == 0
    assert ("  engine image stand-in: This target runs the stand-in engine, so it needs no "
            "engine image. Its jobs get labelled stand-in results; no calculation is run."
            ) in result.stdout.splitlines()


def test_disconnect_closes_the_login(cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    with _Answering(env):
        _invoke("targets", "connect", "hpc", "--wait", "20")
    code, body = _invoke("targets", "disconnect", "hpc")
    assert (code, body["target"]["connection"]["summary"]) == (0, "disconnected")


# Automation host and engine image -------------------------------------------------------------

def test_automation_key_prints_the_restricted_authorized_keys_line(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "automation", "key", "hpc", "--host",
                         "robot.example.org", "--source", "203.0.113.*", "--ipv4")
    assert code == 0
    assert body["schema"] == "qcw.automation.v1"
    assert body["automation"]["authorized_keys_line"].startswith(
        f'restrict,from="203.0.113.*",command="{ROOT}/bin/qcw-remote-guard {ROOT} clg_test" ')
    assert "PRIVATE KEY" not in json.dumps(body)


def test_automation_key_refuses_both_address_families(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "automation", "key", "hpc", "--host", "robot.example.org",
                         "--source", "203.0.113.*", "--ipv4", "--ipv6")
    assert (code, body["error"]) == (EXIT_INPUT, "choose --ipv4 or --ipv6, not both")


def test_automation_check_with_an_actor_label_is_refused_before_the_service_is_asked(
        cli_remote):
    env, cluster = cli_remote
    _add(cluster)
    result = runner.invoke(cli.app, ["targets", "automation", "check", "hpc", "--actor",
                                     "agent-1"])
    assert result.exit_code == EXIT_INPUT
    assert "qcw targets automation check does not run with an actor label" in " ".join(
        (result.stdout + result.stderr).split())
    assert env.ctx.remote.hub.broker.pending() == []


def test_automation_guard_needs_the_interactive_login(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    _invoke("targets", "automation", "key", "hpc", "--host", "robot.example.org",
            "--source", "203.0.113.*")
    code, body = _invoke("targets", "automation", "guard", "hpc")
    assert code == EXIT_ENGINE and "interactive login" in body["error"]


def test_image_build_of_a_stub_target_is_refused_as_an_input_error(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "image", "build", "hpc")
    assert (code, body["error"]) == (
        EXIT_INPUT, "target hpc runs the stub engine, which needs no image")


def test_image_build_then_cancel_cancels_the_slurm_build_job(cli_remote):
    env, cluster = cli_remote
    code, _ = _invoke("targets", "add-slurm", "hpc", "--host", "127.0.0.1", "--port",
                      str(cluster.port), "--user", "clg_test", "--root", ROOT, "--no-agent",
                      "--no-ssh-config", "--partition", "compute")
    assert code == 0
    with _Answering(env):
        assert _invoke("targets", "connect", "hpc", "--wait", "20")[0] == 0
    code, body = _invoke("targets", "image", "build", "hpc", "--image", "qcw-engine:0.1.0")
    # The reply reads the target after the background upload starts, so a fast run can show it
    # already building.
    assert code == 0 and body["target"]["image"]["state"] in ("uploading", "building")
    _until(lambda: _invoke("targets", "show", "hpc")[1]["target"]["image"]["build_job"],
           "the build job")
    code, body = _invoke("targets", "image", "build", "hpc")
    assert code == EXIT_INPUT and "cancel it first with: qcw targets image cancel" in (
        body["error"])
    code, body = _invoke("targets", "image", "cancel", "hpc")
    assert code == 0
    image = _until(lambda: (i := _invoke("targets", "show", "hpc")[1]["target"]["image"])
                   ["state"] == "cancelled" and i, "the cancel")
    assert image["message"] == "You cancelled the image build (Slurm job 4242) on 127.0.0.1."
    assert IMAGE_ID == image["digest"]


def test_image_cancel_with_no_build_running_is_an_input_error(cli_remote):
    _, cluster = cli_remote
    _add(cluster)
    code, body = _invoke("targets", "image", "cancel", "hpc")
    assert code == EXIT_INPUT and "No image build runs for target hpc" in body["error"]


def test_no_targets_command_reads_from_the_terminal(cli_remote):
    result = runner.invoke(cli.app, ["targets", "add-slurm", "hpc", "--host", "127.0.0.1",
                                     "--user", "clg_test", "--json"], input="")
    assert result.exit_code == 2
    assert "--root" in result.stdout + result.stderr


def test_targets_show_names_an_outdated_automation_guard_and_how_to_reinstall_it(capsys):
    from qchem_workbench.cli.admin_cmds import _print_target

    target = {"name": "hpc", "available": True, "unavailable_reason": None,
              "checking": False, "checked_at": None, "running": 1, "queued": 0,
              "config": {"kind": "slurm", "max_concurrent": 4, "cpus_per_job": None,
                         "gpu_devices": None, "run_windows": [], "min_free_disk_mb": 1024},
              "connection": None, "image": None,
              "automation_guard": {"installed_version": 1, "required_version": 2,
                                   "outdated": True, "message": "Reinstall it."}}
    _print_target(target)
    assert capsys.readouterr().out.splitlines()[-1] == (
        "  automation guard version 1 is outdated (version 2 needed): Reinstall it.")


def test_targets_show_says_no_gpus_for_a_slurm_target_whose_jobs_ask_for_none(capsys):
    from qchem_workbench.cli.admin_cmds import _print_target

    target = {"name": "hpc", "available": True, "unavailable_reason": None,
              "checking": False, "checked_at": None, "running": 0, "queued": 0,
              "config": {"kind": "slurm", "max_concurrent": 4, "cpus_per_job": 8,
                         "gpu_devices": None, "run_windows": [], "min_free_disk_mb": 1024,
                         "remote": {"slurm": {"gpus_per_job": 0}}},
              "connection": None, "image": None, "automation_guard": None}
    _print_target(target)
    out = capsys.readouterr().out
    assert "GPUs: none" in out and "every GPU" not in out


def test_targets_show_reports_the_last_automation_check_in_words(capsys):
    from qchem_workbench.cli.admin_cmds import _print_target

    connection = {"summary": "connected", "message": "Connected.", "waiting_prompts": 0,
                  "last_checked_at": None, "last_error": None,
                  "automation_check": {"started_at": "2026-11-27T10:00:00Z",
                                       "finished_at": "2026-11-27T10:00:03Z", "ok": False,
                                       "error": "The key was refused."}}
    target = {"name": "hpc", "available": True, "unavailable_reason": None,
              "checking": False, "checked_at": None, "running": 0, "queued": 0,
              "config": {"kind": "slurm", "max_concurrent": 4, "cpus_per_job": None,
                         "gpu_devices": None, "run_windows": [], "min_free_disk_mb": 1024,
                         "remote": {"automation": {"host": "robot.hpc.example"}}},
              "connection": connection, "image": None, "automation_guard": None}
    _print_target(target)
    assert capsys.readouterr().out.splitlines()[-1] == (
        "  last check of the automation host: the automation host robot.hpc.example did not "
        "answer: The key was refused.")


def test_image_build_asks_for_the_variant_given_with_variant(cli_remote, monkeypatch):
    env, cluster = cli_remote
    code, _ = _invoke("targets", "add-slurm", "hpc", "--host", "127.0.0.1", "--port",
                      str(cluster.port), "--user", "clg_test", "--root", ROOT, "--no-agent",
                      "--no-ssh-config", "--partition", "compute")
    assert code == 0
    asked = []
    monkeypatch.setattr(env.ctx.remote.images, "start",
                        lambda name, image, variant="auto": asked.append((name, variant)))
    assert _invoke("targets", "image", "build", "hpc", "--variant", "cpu-full")[0] == 0
    assert _invoke("targets", "image", "build", "hpc")[0] == 0
    assert asked == [("hpc", "cpu-full"), ("hpc", "auto")]
