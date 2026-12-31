"""qcw targets discover: set up a Slurm cluster from its address (docs/decisions.md, "Setting up
a cluster from its address")."""

import time
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

import typer

from . import common, interaction
from .common import (
    EXIT_ENGINE,
    EXIT_INPUT,
    EXIT_TIMEOUT,
    ActorOption,
    JsonOption,
    api,
    emit,
    fail,
)
from .documents import document

discover_app = typer.Typer(no_args_is_help=True, help="Set up a Slurm cluster from its address: "
                           "the workbench looks at the login node with read-only commands and "
                           "proposes the settings.")
POLL_SECONDS = 0.5  # the service answers from its own state and never asks the cluster
ACTOR_REFUSED = ("this command does not run with an actor label, because it uses the "
                 "researcher's login. Run it without QCW_ACTOR or --actor.")
STATE_WORDS = {"known": "found", "unknown": "unknown", "waiting": "waiting",
               "running": "looking"}

Name = Annotated[str, typer.Argument(help="The cluster's name in the workbench: lower-case "
                                          "letters, digits, - and _")]
Wait = Annotated[float, typer.Option("--wait", min=0, help="Seconds to wait for the sign-in and "
                                     "the checks; 0 returns at once")]
Account = Annotated[str | None, typer.Option("--account", help="Account to charge")]
Partition = Annotated[str | None, typer.Option("--partition", help="Partition")]
NoPartition = Annotated[bool, typer.Option("--no-partition", help="Let Slurm choose the "
                                                                  "partition")]
Qos = Annotated[str | None, typer.Option("--qos", help="QOS, a class of job")]
Root = Annotated[str | None, typer.Option("--root", help="The workbench's folder on the "
                                                         "cluster, an absolute path")]
TimeLimit = Annotated[str | None, typer.Option("--time-limit", help="Time limit per job, for "
                                                                    "example 24:00:00")]
Cpus = Annotated[int | None, typer.Option("--cpus-per-job", help="CPUs per job")]
Mem = Annotated[str | None, typer.Option("--mem", help="Memory per job, for example 16G")]
Gpus = Annotated[int | None, typer.Option("--gpus", help="GPUs per job")]
GpuType = Annotated[str | None, typer.Option("--gpu-type", help="GPU type, for example a100")]
Setup = Annotated[str | None, typer.Option("--setup", help="How the workbench sets up Python "
                                           "and PySCF: cluster or uv")]
MaxConcurrent = Annotated[int | None, typer.Option("--max-concurrent", help="Jobs at once")]


def _quoted(name: str) -> str:
    return quote(name, safe="")


def _changes(as_json: bool, account, partition, no_partition, qos, root, time_limit, cpus, mem,
             gpus, gpu_type, setup, max_concurrent) -> dict:
    """The settings given as options; the proposal fills the rest."""
    if partition is not None and no_partition:
        fail("give --partition or --no-partition, not both", EXIT_INPUT, as_json)
    given = {"account": account, "partition": partition, "qos": qos, "remote_root": root,
             "time_limit": time_limit, "cpus_per_job": cpus, "mem_per_job": mem,
             "gpus_per_job": gpus, "gpu_type": gpu_type, "setup": setup,
             "max_concurrent": max_concurrent}
    changes = {key: value for key, value in given.items() if value is not None}
    return {**changes, "partition": None} if no_partition else changes


def _print_proposal(name: str, proposal: dict) -> None:
    typer.echo("Proposed settings:")
    for s in proposal["settings"]:
        value = "choose one" if s["needs_choice"] else s["value"]
        typer.echo(f"  {s['label']}: {'not set' if value is None else value}")
        typer.echo(f"    {s['reason']}")
        others = [o for o in s["options"] if s["needs_choice"] or o["value"] != s["value"]]
        for option in others:
            typer.echo(f"    - {option['label']}")
    for line in proposal["missing"]:
        typer.echo(f"Missing: {line}")
    for line in proposal["notes"]:
        typer.echo(line)
    typer.echo(f"Look at the short test job with: qcw targets discover test {name} --show")
    typer.echo(f"Save the cluster with: qcw targets discover accept {name}")


def _print_setup(s: dict) -> None:
    connection, test = s["connection"], s["test"]
    typer.echo(f"{s['name']}: {s['username']} on {s['portal_url'] or s['host']}, being set up")
    typer.echo(f"  {connection['summary'].replace('_', ' ')}: {connection['message']}")
    if connection["waiting_prompts"]:
        typer.echo("  a login prompt waits for your answer in the workbench window (qcw open)")
    if connection["last_error"]:
        typer.echo(f"  last error: {connection['last_error']}")
    if s["checking"] or s["checked_at"]:
        for c in s["checks"]:
            source = f" ({c['source']})" if c["source"] else ""
            typer.echo(f"  {c['label']}: {STATE_WORDS[c['state']]}{source}")
            if c["reason"]:
                typer.echo(f"    {c['reason']}")
    if s["proposal"] is not None:
        _print_proposal(s["name"], s["proposal"])
    if test["state"] != "none":
        typer.echo(f"Test job {test['state']}: {test['message']}")
        for line in [*test["findings"], *test["missing"]]:
            typer.echo(f"  {line}")
        if test["slurm_message"]:
            typer.echo(f"  Slurm's message: {test['slurm_message']}")
        if test["alternative"]:
            typer.echo(f"  {test['alternative']['text']}")
    if s["report"]:
        typer.echo("\nA text you can send to the cluster's support:\n")
        typer.echo(s["report"])


def _emit_setup(setup: dict, as_json: bool) -> None:
    emit(document("qcw.cluster-setup.v1", setup=setup), as_json, lambda: _print_setup(setup))


def _follow(client, setup: dict, wait: float, as_json: bool) -> dict:
    """Wait for the sign-in and the checks."""
    name, deadline, told = setup["name"], time.monotonic() + wait, False
    checked = setup["checked_at"]
    while wait and (setup["checking"] or setup["checked_at"] == checked):
        connection = setup["connection"]
        if connection["summary"] == "disconnected":
            reason = connection["last_error"] or connection["message"]
            fail(f"the login to {name} did not succeed: {reason}", EXIT_ENGINE, as_json)
        if connection["waiting_prompts"] and not told and not as_json:
            typer.echo("a login prompt waits for your answer in the workbench window (qcw open)",
                       err=True)
            told = True
        if time.monotonic() >= deadline:
            fail(f"the workbench has not finished looking at {name}; stopped waiting after "
                 f"{wait:g} s. Follow it with: qcw targets discover show {name}", EXIT_TIMEOUT,
                 as_json)
        time.sleep(POLL_SECONDS)
        setup = api(as_json, lambda: client.get(f"/cluster-setups/{_quoted(name)}"))
    return setup


def _mine(actor: str | None, as_json: bool):
    if actor:
        fail(ACTOR_REFUSED, EXIT_INPUT, as_json)
    return common.service(None, as_json)


@discover_app.command("start", help="Sign in to a Slurm cluster and find its settings. The login "
                      "prompt appears in the workbench window, never here. Does not run with an "
                      "actor label. Example: qcw targets discover start hpc --host "
                      "hpc.example.org --user you --wait 300")
def start(name: Name,
          user: Annotated[str, typer.Option("--user", help="Your user name on the cluster")],
          host: Annotated[str | None, typer.Option("--host", help="Host name or address")] = None,
          portal: Annotated[str | None, typer.Option("--portal", help="The address of the "
                            "cluster's Open OnDemand website, in place of --host. You sign in "
                            "there in a browser window that opens")] = None,
          portal_description: Annotated[Path | None, typer.Option(
              "--portal-description", exists=True, dir_okay=False, resolve_path=True,
              help="With --portal: your own description of its version (qcw portal check "
                   "--save)")] = None,
          port: Annotated[int, typer.Option(help="SSH port")] = 22,
          key: Annotated[str | None, typer.Option("--key", help="Private key file for the "
                                                                "login")] = None,
          no_agent: Annotated[bool, typer.Option("--no-agent", help="Do not use the SSH agent")
                              ] = False,
          no_ssh_config: Annotated[bool, typer.Option("--no-ssh-config", help="Do not read "
                                                      "~/.ssh/config")] = False,
          wait: Wait = 0, actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if (host is None) == (portal is None):
        fail("give --host or --portal", EXIT_INPUT, as_json)
    client = _mine(actor, as_json)
    setup = api(as_json, lambda: client.post("/cluster-setups", {
        "name": name, "host": host, "portal_url": portal,
        "portal_description": str(portal_description) if portal_description else None,
        "port": port, "username": user, "identity_file": key,
        "use_agent": not no_agent, "use_ssh_config": not no_ssh_config}))
    _emit_setup(_follow(client, setup, wait, as_json), as_json)


@discover_app.command("list", help="List the clusters that are being set up. Example: qcw "
                      "targets discover list")
def list_setups(as_json: JsonOption = False) -> None:
    client = common.service(None, as_json)
    setups = api(as_json, lambda: client.get("/cluster-setups"))
    emit(document("qcw.cluster-setups.v1", setups=setups), as_json,
         lambda: [_print_setup(s) for s in setups] or typer.echo("no cluster is being set up"))


@discover_app.command("show", help="Show what the workbench found and proposes. With settings, "
                      "show the proposal that follows from them; nothing changes. Example: qcw "
                      "targets discover show hpc --partition gpu")
def show(name: Name, account: Account = None, partition: Partition = None,
         no_partition: NoPartition = False, qos: Qos = None, root: Root = None,
         time_limit: TimeLimit = None, cpus_per_job: Cpus = None, mem: Mem = None,
         gpus: Gpus = None, gpu_type: GpuType = None, setup: Setup = None,
         max_concurrent: MaxConcurrent = None, as_json: JsonOption = False) -> None:
    changes = _changes(as_json, account, partition, no_partition, qos, root, time_limit,
                       cpus_per_job, mem, gpus, gpu_type, setup, max_concurrent)
    client = common.service(None, as_json)
    found = api(as_json, lambda: client.get(f"/cluster-setups/{_quoted(name)}"))
    if changes:
        proposal = api(as_json, lambda: client.post(
            f"/cluster-setups/{_quoted(name)}/proposal", changes))
        for s in proposal["settings"]:
            if s["key"] in changes:
                s.update(value=changes[s["key"]], needs_choice=False,
                         reason="You chose this value.")
        found = {**found, "proposal": proposal}
    _emit_setup(found, as_json)


@discover_app.command("connect", help="Sign in again, for example after a refused password; the "
                      "checks run again. Does not run with an actor label. Example: qcw targets "
                      "discover connect hpc")
def connect(name: Name, wait: Wait = 0, actor: ActorOption = None, as_json: JsonOption = False
            ) -> None:
    client = _mine(actor, as_json)
    setup = api(as_json, lambda: client.post(f"/cluster-setups/{_quoted(name)}/connect"))
    _emit_setup(_follow(client, setup, wait, as_json), as_json)


@discover_app.command("check", help="Look at the cluster again with the read-only commands. Does "
                      "not run with an actor label. Example: qcw targets discover check hpc")
def check(name: Name, wait: Wait = 0, actor: ActorOption = None, as_json: JsonOption = False
          ) -> None:
    client = _mine(actor, as_json)
    setup = api(as_json, lambda: client.post(f"/cluster-setups/{_quoted(name)}/check"))
    _emit_setup(_follow(client, setup, wait, as_json), as_json)


@discover_app.command("test", help="Show the short test job (1 CPU, 2 minutes) and submit it once "
                      "you agree. A script gives --submit with the sha256 that --show printed, "
                      "so only a script you saw is submitted. Submitting does not run with an "
                      "actor label. Example: qcw targets discover test hpc --show")
def test(name: Name, account: Account = None, partition: Partition = None,
         no_partition: NoPartition = False, qos: Qos = None, root: Root = None,
         time_limit: TimeLimit = None, cpus_per_job: Cpus = None, mem: Mem = None,
         gpus: Gpus = None, gpu_type: GpuType = None, setup: Setup = None,
         max_concurrent: MaxConcurrent = None,
         only_show: Annotated[bool, typer.Option("--show", help="Show the script and submit "
                                                                "nothing")] = False,
         submit: Annotated[str | None, typer.Option("--submit", help="Submit the script with this "
                                                    "sha256, as --show printed it")] = None,
         actor: ActorOption = None, as_json: JsonOption = False) -> None:
    if only_show and submit is not None:
        fail("give --show or --submit, not both", EXIT_INPUT, as_json)
    changes = _changes(as_json, account, partition, no_partition, qos, root, time_limit,
                       cpus_per_job, mem, gpus, gpu_type, setup, max_concurrent)
    client = common.service(actor, as_json) if only_show else _mine(actor, as_json)
    if submit is None:
        shown = api(as_json, lambda: client.post(
            f"/cluster-setups/{_quoted(name)}/test-script", changes))

        def text() -> None:
            typer.echo(shown["script"])
            typer.echo(f"The job writes its output to {shown['folder']}.")
            typer.echo(f"sha256: {shown['sha256']}")
        if only_show:
            emit(document("qcw.test-script.v1", **shown), as_json, text)
            return
        if not as_json:
            text()
        agreed = interaction.ask("Submit this test job?", actor=actor, as_json=as_json)
        if agreed is None:
            fail(f"no question can be asked here. Look at the script with: qcw targets discover "
                 f"test {name} --show, then submit it with --submit and its sha256", EXIT_INPUT,
                 as_json)
        if not agreed:
            typer.echo("No job was submitted.")
            return
        submit = shown["sha256"]
    found = api(as_json, lambda: client.post(f"/cluster-setups/{_quoted(name)}/test",
                                             {"settings": changes, "script_sha256": submit}))
    _emit_setup(found, as_json)


@discover_app.command("accept", help="Save the cluster as a target with the proposed settings "
                      "and your changes. Does not run with an actor label. Example: qcw targets "
                      "discover accept hpc --account def-lee")
def accept(name: Name, account: Account = None, partition: Partition = None,
           no_partition: NoPartition = False, qos: Qos = None, root: Root = None,
           time_limit: TimeLimit = None, cpus_per_job: Cpus = None, mem: Mem = None,
           gpus: Gpus = None, gpu_type: GpuType = None, setup: Setup = None,
           max_concurrent: MaxConcurrent = None, actor: ActorOption = None,
           as_json: JsonOption = False) -> None:
    from .admin_cmds import _print_target  # that module imports this one

    changes = _changes(as_json, account, partition, no_partition, qos, root, time_limit,
                       cpus_per_job, mem, gpus, gpu_type, setup, max_concurrent)
    client = _mine(actor, as_json)
    target = api(as_json, lambda: client.post(f"/cluster-setups/{_quoted(name)}/accept", changes))
    emit(document("qcw.target.v1", target=target), as_json, lambda: _print_target(target))


@discover_app.command("cancel", help="Stop setting up a cluster and close its login. Does not run "
                      "with an actor label. Example: qcw targets discover cancel hpc")
def cancel(name: Name, actor: ActorOption = None, as_json: JsonOption = False) -> None:
    client = _mine(actor, as_json)
    api(as_json, lambda: client.delete(f"/cluster-setups/{_quoted(name)}"))
    emit(document("qcw.target-removed.v1", name=name), as_json,
         lambda: typer.echo(f"stopped setting up {name}"))
