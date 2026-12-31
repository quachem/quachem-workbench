"""The quachem-engine module that a cluster's operators install for every user: the files they
install it from (cluster-module/, scripts/cluster_module.py), how the environment check finds
it, the status of a target that uses it, its proposal in a cluster's setup, and the record in
job scripts and results."""

import importlib.util
import os
import shutil
import subprocess
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError
from test_cluster_discovery import DRAFT, results, software

from qchem_workbench import ENGINE_VERSION, __version__
from qchem_workbench.core.bundle import EngineEnvironment
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig
from qchem_workbench.remote.environment import (
    EnvironmentFacts,
    check_lines,
    parse_check,
    propose_setup,
    status,
)
from qchem_workbench.remote.jobscript import RunSpec, slurm_script
from qchem_workbench.remote.proposal import (
    ChoiceNeeded,
    ClusterSettings,
    propose,
    settings_config,
)

ROOT = Path(__file__).resolve().parents[2]
WHEN = datetime(2026, 12, 31, 12, 0, tzinfo=UTC)
MODULE = "quachem-engine/0.11.0"
VERSIONS = {"pyscf": "2.15.1", "geometric": "1.1.1", "pyscf-dispersion": "1.7.0",
            "pydantic": "2.14.4", "basis-set-exchange": "0.12", "numpy": "2.2.6",
            "scipy": "1.18.1"}

spec = importlib.util.spec_from_file_location("cluster_module", ROOT / "scripts/cluster_module.py")
cluster_module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cluster_module)


def lines(key, packages):
    return "".join(f"{key}={name}={version}\n" for name, version in packages.items())


LOADED = (f"home=/home/u\nengine_module={MODULE}\nloaded_module={MODULE}\nenvironment_exists=1\n"
          "env_python=3.12.16\nenvironment=/apps/quachem/0.11.0\n" + lines("package", VERSIONS))


def target(gpus=0, **remote) -> TargetConfig:
    fields = {"setup": "module", "engine_module": MODULE, **remote}
    return TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        host="hpc.example.org", username="u", remote_root="/home/u/scratch/qcw",
        runtime="cluster", slurm=SlurmConfig(gpus_per_job=gpus), **fields))


# The files operators install from ----------------------------------------------------------------

def test_the_published_package_list_matches_the_lock_files():
    written = (ROOT / "cluster-module" / "packages.md").read_text(encoding="utf-8")
    assert written == cluster_module.package_list(), (
        "run python scripts/cluster_module.py --write")


def test_the_archive_holds_the_locks_the_version_and_an_executable_script(tmp_path):
    archive = cluster_module.write_archive(tmp_path)
    folder = f"quachem-engine-module-{ENGINE_VERSION}"
    assert archive.name == f"{folder}.tar.gz"
    with tarfile.open(archive) as tar:
        assert sorted(tar.getnames()) == [f"{folder}/{name}" for name in (
            "README.md", "VERSION", "build.lock", "gpu.lock", "install.sh", "packages.md",
            "quachem-engine.tcl", "requirements.lock")]
        assert tar.extractfile(f"{folder}/VERSION").read().decode() == f"{ENGINE_VERSION}\n"
        assert tar.getmember(f"{folder}/install.sh").mode == 0o755


def test_the_same_files_always_give_the_same_archive(tmp_path):
    first = cluster_module.write_archive(tmp_path / "a").read_bytes()
    assert cluster_module.write_archive(tmp_path / "b").read_bytes() == first


@pytest.mark.skipif(os.name == "nt", reason="runs install.sh with bash")
def test_a_dry_run_lists_every_package_and_command_and_writes_nothing(tmp_path):
    with tarfile.open(cluster_module.write_archive(tmp_path)) as tar:
        tar.extractall(tmp_path, filter="data")
    python = tmp_path / "python3.12"  # the script asks it only for its version
    python.write_text("#!/bin/sh\nexit 0\n")
    python.chmod(0o755)
    done = subprocess.run(
        [shutil.which("bash"), str(tmp_path / f"quachem-engine-module-{ENGINE_VERSION}"
                                   / "install.sh"),
         "--prefix", "/nonexistent/quachem", "--python", str(python), "--dry-run"],
        capture_output=True, text=True)
    assert (done.returncode, done.stderr) == (0, "")
    assert "  pyscf 2.15.1\n" in done.stdout and "psutil" not in done.stdout
    commands = [line for line in done.stdout.splitlines() if line.startswith("+")]
    assert len(commands) == 6
    assert sum("--require-hashes" in line and "--no-deps" in line for line in commands) == 2
    assert not Path("/nonexistent").exists()


# The check --------------------------------------------------------------------------------------

def test_the_check_of_a_target_with_a_shared_module_loads_it_and_activates_nothing():
    text = "\n".join(check_lines(target(modules=("python/3.12.4",))))
    assert f"module load {MODULE} " in text
    assert "module load python/3.12.4" not in text and "bin/activate" not in text


def test_the_check_reads_the_modules_and_what_the_newest_one_holds():
    facts = parse_check("home=/home/u\nengine_module=quachem-engine/0.9.0\n"
                        f"engine_module={MODULE}\nengine_python=3.12.16\n"
                        "engine_package=pyscf=2.15.1\npackage=pyscf=2.14.0\n", WHEN)
    assert facts.engine_modules == ("quachem-engine/0.9.0", MODULE)
    assert (facts.newest_engine_python, facts.newest_engine_packages) == (
        "3.12.16", {"pyscf": "2.15.1"})
    assert facts.packages == {"pyscf": "2.14.0"}


def test_a_saved_check_with_modules_reads_back_the_same():
    facts = parse_check(LOADED, WHEN)
    assert EnvironmentFacts.from_json(facts.to_json()) == facts


@pytest.mark.skipif(os.name == "nt", reason="runs the check's lines with bash")
def test_the_check_finds_the_newest_of_several_modules_in_either_module_systems_list(tmp_path):
    fake = """module() {
  if [ "$1 $2" = "-t avail" ] && [ "$3" = quachem-engine ]; then
    printf '%s\\n' /apps/modulefiles: quachem-engine/ quachem-engine/0.10.0 \\
      'quachem-engine/0.9.0(default)' >&2
  elif [ "$1" = load ]; then echo "loaded=$2"; fi
}
"""
    script = fake + "\n".join(check_lines(target(setup="cluster", engine_module=None)))
    out = subprocess.run([shutil.which("bash"), "-c", script], capture_output=True, text=True,
                         env={"PATH": os.environ["PATH"], "HOME": str(tmp_path)}).stdout
    assert parse_check(out, WHEN).engine_modules == (
        "quachem-engine/0.9.0", "quachem-engine/0.10.0")


# The status -------------------------------------------------------------------------------------

def test_a_target_whose_module_loads_is_ready_and_names_the_module():
    current = status(target(), parse_check(LOADED, WHEN))
    assert (current.state, current.message, current.plan) == (
        "ready", f"Ready: {MODULE}, Python 3.12.16, PySCF 2.15.1.", None)


def test_an_older_module_is_ready_and_lists_what_it_cannot_run():
    current = status(target(), parse_check(LOADED.replace("pyscf=2.15.1", "pyscf=2.14.0"), WHEN))
    assert current.state == "ready"
    assert any("PySCF 2.15" in limit for limit in current.limits)


def test_a_module_that_does_not_load_is_a_problem():
    facts = parse_check(f"home=/home/u\nloaded_module={MODULE}\n"
                        f"problem=module {MODULE} could not be loaded\n", WHEN)
    assert status(target(), facts).message == (
        f"The cluster's PySCF could not be loaded: module {MODULE} could not be loaded.")


def test_a_module_without_gpu_packages_is_not_ready_for_gpu_jobs():
    current = status(target(gpus=1), parse_check(LOADED, WHEN))
    assert current.state == "problem" and "gpu4pyscf" in current.message.lower()


def test_a_target_that_changes_to_or_from_the_module_must_be_checked_again():
    before = parse_check("home=/home/u\nenvironment=/home/u/quachem/env\n", WHEN)
    assert status(target(), before).message == (
        f"The workbench has not checked the module {MODULE} yet.")
    back = status(target(setup="cluster"), parse_check(LOADED, WHEN))
    assert back.state == "unchecked"


def test_nothing_is_set_up_for_a_target_that_loads_the_module():
    plan = propose_setup(parse_check(LOADED, WHEN), target())
    assert plan.commands == () and "nothing to set up" in plan.problem


def test_the_module_setup_needs_the_modules_name():
    with pytest.raises(ValidationError, match="setup module needs engine_module"):
        target(engine_module=None)


# The proposal for a new cluster -------------------------------------------------------------------

def shared(packages=VERSIONS, *more):
    from test_cluster_discovery import NO_ENVIRONMENT

    return software(*NO_ENVIRONMENT, f"engine_module={MODULE}", "engine_python=3.12.16",
                    *lines("engine_package", packages).splitlines(), *more)


def test_a_working_module_is_proposed_first_and_the_target_loads_it():
    proposal = propose(results("slurm-23.11", shared()))
    setup = proposal.get("setup")
    assert (setup.value, setup.options[0].value) == ("module", "module")
    assert setup.reason == (
        f"The cluster's operators installed {MODULE} for every user, with PySCF 2.15.1. Jobs "
        "load it, and the workbench installs nothing but its job runner in your home folder.")
    remote = settings_config(DRAFT, proposal, ClusterSettings()).remote
    assert (remote.setup, remote.engine_module, remote.modules) == ("module", MODULE, ())


def test_the_researcher_can_still_choose_the_clusters_own_packages():
    proposal = propose(results("slurm-23.11", shared()))
    remote = settings_config(DRAFT, proposal, ClusterSettings(setup="cluster")).remote
    assert (remote.setup, remote.engine_module) == ("cluster", None)


def test_a_module_that_cannot_run_jobs_is_named_and_not_offered():
    old = shared({**VERSIONS, "pyscf": "2.9.0"})
    setup = propose(results("slurm-23.11", old)).get("setup")
    assert setup.value == "cluster" and "module" not in [o.value for o in setup.options]
    assert f"{MODULE}, which cannot run jobs" in setup.reason


def test_the_module_is_refused_on_a_cluster_that_has_none():
    proposal = propose(results("slurm-23.11"))
    with pytest.raises(ChoiceNeeded, match="no quachem-engine module"):
        settings_config(DRAFT, proposal, ClusterSettings(setup="module"))


# The job and its record --------------------------------------------------------------------------

RAN_IN = EngineEnvironment(path="/apps/quachem/0.11.0", modules=(MODULE,), kind="module",
                           setup="module", python_version="3.12.16",
                           packages={"pyscf": "2.15.1"})


def test_the_job_script_loads_the_module_and_activates_no_environment():
    run = RunSpec(job_id="0f8fad5b-d9cb-469f-a165-70867728950e", root="/home/u/scratch/qcw",
                  cpus=8, image=None, engine="real", runtime="cluster", environment=RAN_IN,
                  runner_dir=f"/home/u/quachem/runner/{__version__}")
    script = slurm_script(run, SlurmConfig(), begin_seconds=None, gpus=0, version=__version__)
    assert f"module load {MODULE} " in script
    assert "bin/activate" not in script and "conda" not in script
    assert "QCW_ENVIRONMENT_KIND=module" in script and "QCW_ENVIRONMENT_SETUP=module" in script


def test_a_result_names_the_module_it_ran_with():
    assert RAN_IN.describe() == f"the cluster's module {MODULE}, Python 3.12.16"
