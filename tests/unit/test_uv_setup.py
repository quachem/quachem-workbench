"""The uv setup of a cluster target's ~/quachem/env (remote/environment.py, propose_uv_setup):
the commands, the reasons it is refused, the check lines it reads, the status when the
environment was made the other way, the lock files that travel with the runner, and the record
of the setup in provenance and the unvalidated note."""

import io
import tarfile
from datetime import UTC, datetime

from qchem_workbench import __version__
from qchem_workbench.core.bundle import EngineEnvironment
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.result import Provenance
from qchem_workbench.core.validation_status import environment_note
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig
from qchem_workbench.remote.environment import (
    check_command,
    parse_check,
    propose_setup,
    status,
)
from qchem_workbench.remote.jobscript import RunSpec, slurm_script
from qchem_workbench.remote.runner_files import engine_locks, runner_archive

WHEN = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
LOCKS = f"/home/u/quachem/runner/{__version__}/locks"

UV_HOST = """home=/home/u
machine=x86_64
glibc=2.28
downloader=curl
reach_github=200
reach_pypi=200
environment=/home/u/quachem/env
"""

READY_PACKAGES = """environment_exists=1
env_python=3.12.16
package=pyscf=2.15.1
package=geometric=1.1.1
package=pyscf-dispersion=1.7.0
package=pydantic=2.14.4
package=basis-set-exchange=0.8.13
package=numpy=2.2.6
package=scipy=1.15.3
"""


def _target(setup="uv", gpus=0, **remote) -> TargetConfig:
    return TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        host="hpc.example.org", username="u", remote_root="/home/u/scratch/qcw",
        runtime="cluster", slurm=SlurmConfig(gpus_per_job=gpus), setup=setup, **remote))


def _plan(output=UV_HOST, **target):
    return propose_setup(parse_check(output, WHEN), _target(**target))


# The commands -----------------------------------------------------------------------------------

def test_the_uv_setup_on_x86_64_with_curl_runs_these_commands():
    plan = _plan()
    assert (plan.setup, plan.problem, plan.modules) == ("uv", None, ())
    assert plan.commands == (
        "mkdir -p /home/u/quachem/bin",
        "curl -fsSL -o /home/u/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz "
        "https://github.com/astral-sh/uv/releases/download/0.13.15/"
        "uv-x86_64-unknown-linux-gnu.tar.gz",
        "echo '0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab  "
        "/home/u/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz' | sha256sum -c -",
        "tar -xzf /home/u/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz -C /home/u/quachem/bin "
        "--strip-components=1",
        "rm /home/u/quachem/bin/uv-x86_64-unknown-linux-gnu.tar.gz",
        "export UV_PYTHON_INSTALL_DIR=/home/u/quachem/python UV_CACHE_DIR=/home/u/quachem/cache "
        "UV_NO_CONFIG=1",
        "/home/u/quachem/bin/uv venv --managed-python --python 3.12 --clear /home/u/quachem/env",
        "/home/u/quachem/bin/uv pip install --python /home/u/quachem/env --require-hashes "
        f"--no-deps -r {LOCKS}/build.lock",
        "/home/u/quachem/bin/uv pip install --python /home/u/quachem/env --require-hashes "
        f"--no-deps --no-build-isolation -r {LOCKS}/requirements.lock",
        "/home/u/quachem/bin/uv cache clean",
    )


def test_the_uv_setup_on_aarch64_with_wget_fetches_the_aarch64_build_and_checks_its_hash():
    output = UV_HOST.replace("machine=x86_64", "machine=aarch64").replace(
        "downloader=curl", "downloader=wget").replace("=200", "=wget0")
    commands = _plan(output).commands
    assert commands[1] == (
        "wget -q -O /home/u/quachem/bin/uv-aarch64-unknown-linux-gnu.tar.gz "
        "https://github.com/astral-sh/uv/releases/download/0.13.15/"
        "uv-aarch64-unknown-linux-gnu.tar.gz")
    assert commands[2].startswith(
        "echo '9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767  ")


def test_the_uv_setup_runs_when_the_reachability_was_not_tested():
    output = UV_HOST.replace("reach_github=200\nreach_pypi=200\n", "")
    assert _plan(output).problem is None


# The refusals -----------------------------------------------------------------------------------

def test_the_uv_setup_is_refused_for_a_gpu_target():
    plan = _plan(gpus=1)
    assert plan.commands == ()
    assert plan.problem == ("The uv setup installs the CPU packages only for now. For GPU jobs, "
                            "use the cluster's packages or an environment of your own.")


def test_the_uv_setup_is_refused_on_a_machine_uv_has_no_build_for():
    plan = _plan(UV_HOST.replace("machine=x86_64", "machine=ppc64le"))
    assert plan.problem == ("The uv setup runs on x86_64 and aarch64 Linux, and this host "
                            "reports ppc64le.")


def test_the_uv_setup_is_refused_below_glibc_2_17():
    plan = _plan(UV_HOST.replace("glibc=2.28", "glibc=2.12"))
    assert plan.problem == ("The uv setup needs glibc 2.17 or later, and this host has 2.12. "
                            "Use the cluster's packages.")


def test_the_uv_setup_is_refused_without_curl_or_wget():
    plan = _plan(UV_HOST.replace("downloader=curl\n", ""))
    assert plan.problem == ("The uv setup downloads uv with curl or wget, and the host has "
                            "neither.")


def test_the_uv_setup_is_refused_when_the_login_node_cannot_reach_pypi():
    plan = _plan(UV_HOST.replace("reach_pypi=200", "reach_pypi=000"))
    assert plan.problem == ("The login node could not reach pypi.org, which the uv setup "
                            "downloads from. Use the cluster's packages, or ask the cluster's "
                            "support whether the login node can reach them.")


def test_the_uv_setup_names_both_hosts_when_neither_answers():
    output = UV_HOST.replace("downloader=curl", "downloader=wget").replace(
        "reach_github=200", "reach_github=wget4").replace("reach_pypi=200", "reach_pypi=wget4")
    assert _plan(output).problem.startswith("The login node could not reach github.com or "
                                            "pypi.org,")


# The check --------------------------------------------------------------------------------------

def test_the_check_reads_the_machine_glibc_downloader_and_reachability():
    facts = parse_check(UV_HOST + "env_base=/home/u/quachem/python/cpython-3.12.16\n", WHEN)
    assert (facts.machine, facts.glibc, facts.downloader) == ("x86_64", "2.28", "curl")
    assert (facts.reaches_github, facts.reaches_pypi) == (True, True)
    assert facts.python_base == "/home/u/quachem/python/cpython-3.12.16"


def test_curl_000_is_unreachable_and_an_http_error_still_reached_the_host():
    facts = parse_check("reach_github=000\nreach_pypi=403\n", WHEN)
    assert (facts.reaches_github, facts.reaches_pypi) == (False, True)


def test_wget_exit_8_reached_the_host_and_exit_4_did_not():
    facts = parse_check("reach_github=wget8\nreach_pypi=wget4\n", WHEN)
    assert (facts.reaches_github, facts.reaches_pypi) == (True, False)


def test_the_check_command_tests_both_hosts_with_curl_or_wget():
    command = check_command(_target())
    assert "https://github.com/astral-sh/uv/releases" in command
    assert "https://pypi.org/simple/pyscf/" in command
    assert "echo downloader=curl" in command and "echo downloader=wget" in command
    assert "env_base=" in command and "sys.base_prefix" in command


# The status -------------------------------------------------------------------------------------

UV_ENV = "env_base=/home/u/quachem/python/cpython-3.12.16-linux-x86_64-gnu\n"
MODULE_ENV = "env_base=/cvmfs/soft.example.org/python/3.12.4\n"


def test_a_ready_uv_environment_reads_ready_with_its_python_and_pyscf():
    facts = parse_check(UV_HOST + READY_PACKAGES + UV_ENV, WHEN)
    current = status(_target(), facts)
    assert (current.state, current.message) == (
        "ready", "Ready: uv environment, Python 3.12.16, PySCF 2.15.1.")


def test_an_environment_from_the_clusters_packages_is_not_set_up_for_uv():
    facts = parse_check(UV_HOST + READY_PACKAGES + MODULE_ENV, WHEN)
    current = status(_target(), facts)
    assert (current.state, current.message) == (
        "not_set_up", "/home/u/quachem/env was made from the cluster's packages. Set it up "
                      "again to use uv.")


def test_an_environment_made_with_uv_is_not_set_up_for_the_clusters_packages():
    facts = parse_check(UV_HOST + READY_PACKAGES + UV_ENV, WHEN)
    current = status(_target(setup="cluster"), facts)
    assert (current.state, current.message) == (
        "not_set_up", "/home/u/quachem/env was made with uv. Set it up again to use the "
                      "cluster's packages.")


def test_an_environment_of_your_own_is_used_whatever_the_setup_says():
    facts = parse_check(UV_HOST.replace("/home/u/quachem/env", "/home/u/myenv")
                        + READY_PACKAGES + MODULE_ENV, WHEN)
    current = status(_target(environment="/home/u/myenv"), facts)
    assert current.state == "ready" and current.plan is None


# The lock files ---------------------------------------------------------------------------------

def test_the_runner_archive_carries_the_engine_images_lock_files_in_its_checksums():
    archive, _ = runner_archive()
    locks = engine_locks()
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        for name, data in locks.items():
            assert tar.extractfile(f"locks/{name}").read() == data
        sums = tar.extractfile("SHA256SUMS").read().decode()
    assert "  locks/build.lock" in sums and "  locks/requirements.lock" in sums


def test_the_requirements_lock_pins_every_package_by_hash():
    text = engine_locks()["requirements.lock"].decode()
    pins = [line for line in text.splitlines() if "==" in line and not line.startswith("#")]
    assert any(line.startswith("pyscf==2.15.1") for line in pins)
    assert "--hash=sha256:" in text


# The record of the setup -----------------------------------------------------------------------

UV_RAN_IN = EngineEnvironment(path="/home/u/quachem/env", setup="uv",
                              python_version="3.12.16", packages={"pyscf": "2.15.1"})


def test_a_uv_job_script_exports_the_setup_for_the_runner():
    spec = RunSpec(job_id="0f8fad5b-d9cb-469f-a165-70867728950e", root="/home/u/scratch/qcw",
                   cpus=8, image=None, engine="real", runtime="cluster", environment=UV_RAN_IN,
                   runner_dir=f"/home/u/quachem/runner/{__version__}")
    script = slurm_script(spec, SlurmConfig(), begin_seconds=None, gpus=0, version=__version__)
    assert "QCW_ENVIRONMENT_SETUP=uv" in script


def test_a_uv_environment_describes_itself_as_made_with_uv():
    assert UV_RAN_IN.describe() == "the venv /home/u/quachem/env made with uv, Python 3.12.16"


def test_a_result_from_a_uv_environment_carries_the_uv_unvalidated_note():
    prov = Provenance(workbench_version=__version__, engine_versions={"pyscf": "2.15.1"},
                      task=Task.SINGLE_POINT, settings={}, device="cpu", gpu=None,
                      gpu_mode=None, molecule_hash="h", target="hpc", route="cli", actor=None,
                      started_at=WHEN, finished_at=WHEN, environment=UV_RAN_IN)
    assert environment_note(prov) == ("Results from PySCF 2.15.1 installed with uv on the "
                                       "cluster are unvalidated. Please check your work.")
