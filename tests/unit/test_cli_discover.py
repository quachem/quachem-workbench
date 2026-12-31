"""qcw targets discover on a fake cluster (cli/discover_cmds.py)."""

import json

import pytest
from conftest import open_setup, point_cli_at
from typer.testing import CliRunner

from qchem_workbench.cli import main as cli
from qchem_workbench.cli.common import EXIT_INPUT

runner = CliRunner()


@pytest.fixture
def cli_setup(api_setup, monkeypatch):
    env, cluster = api_setup
    point_cli_at(env, monkeypatch)
    open_setup(env, cluster)
    return env, cluster


def _discover(*args):
    result = runner.invoke(cli.app, ["targets", "discover", *args, "--json"])
    return result.exit_code, json.loads(result.stdout)


def test_the_researcher_submits_the_shown_test_job_and_accepts_the_cluster(cli_setup):
    env, cluster = cli_setup
    _, shown = _discover("test", "hpc", "--show")
    assert cluster.submitted == []
    code, body = _discover("test", "hpc", "--submit", shown["sha256"])
    assert (code, body["setup"]["test"]["state"]) == (0, "waiting")
    assert cluster.submitted == [shown["script"]]
    code, body = _discover("accept", "hpc", "--time-limit", "06:00:00")
    assert code == 0
    assert body["target"]["config"]["remote"]["slurm"]["time_limit"] == "06:00:00"


def test_a_test_job_is_not_submitted_when_nobody_can_answer_the_question(cli_setup):
    _, cluster = cli_setup
    code, body = _discover("test", "hpc")
    assert code == EXIT_INPUT and "--submit" in body["error"]
    assert cluster.submitted == []


def test_no_partition_leaves_the_partition_out_of_the_test_script(cli_setup):
    _, shown = _discover("test", "hpc", "--no-partition", "--show")
    assert "--partition" not in shown["script"]


def test_an_actor_label_refuses_the_commands_that_use_the_login(cli_setup):
    env, cluster = cli_setup
    sent = len(cluster.commands())
    for args in (("start", "x", "--host", "h", "--user", "u"), ("connect", "hpc"),
                 ("check", "hpc"), ("test", "hpc"), ("accept", "hpc"), ("cancel", "hpc")):
        assert _discover(*args, "--actor", "agent-1")[0] == EXIT_INPUT
    assert len(cluster.commands()) == sent
    assert "hpc" in env.ctx.remote.setups


def test_show_prints_every_setting_with_its_reason(cli_setup):
    result = runner.invoke(cli.app, ["targets", "discover", "show", "hpc"])
    assert result.exit_code == 0
    assert "  Partition: compute\n    " in result.stdout
