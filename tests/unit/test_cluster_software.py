"""Targets that run the cluster's own Python and PySCF (runtime "cluster"; docs/decisions.md,
"Cluster software on Slurm"): the job script, the environment check and its setup commands,
the environment check of the runner, the runner's files, the environment record in provenance,
r2SCAN-3c on the GPU without the gcp patch, and the failure codes."""

import hashlib
import io
import tarfile
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import ValidationError

from qchem_workbench.core.bundle import EngineEnvironment, EngineImage, engine_key
from qchem_workbench.core.calculation import CalculationRequest, Task, resolve
from qchem_workbench.core.gpu import calculation_wants_gpu
from qchem_workbench.core.methods import METHODS
from qchem_workbench.core.result import EnginePatch, GpuInfo, Provenance
from qchem_workbench.core.validation_status import environment_note, result_notes
from qchem_workbench.jobs.targets import RemoteConfig, SlurmConfig, TargetConfig
from qchem_workbench.remote.environment import (
    EnvironmentFacts,
    check_command,
    newest_python_module,
    parse_check,
    propose_setup,
    setup_command,
    status,
)
from qchem_workbench.remote.jobscript import (
    RunSpec,
    environment_failure,
    slurm_script,
    workstation_script,
)
from qchem_workbench.remote.runner_files import manifest, runner_archive, runner_files
from qchem_workbench.runner.device import choose_device
from qchem_workbench.runner.envcheck import MISSING_EXIT, TOO_OLD_EXIT, problems, version_tuple
from qchem_workbench.runner.errors import DeviceUnavailable
from qchem_workbench.runner.runtime_patches import HUNKS, krylov_state

JOB = "0f8fad5b-d9cb-469f-a165-70867728950e"
WHEN = datetime(2026, 12, 11, 12, 0, tzinfo=UTC)
ENV = EngineEnvironment(modules=("python/3.12.4", "scipy-stack"), path="/home/u/quachem/env")
RUNNER = "/home/u/quachem/runner/0.8.0"


def _spec(**fields) -> RunSpec:
    values = {"job_id": JOB, "root": "/home/u/scratch/qcw", "cpus": 8, "image": None,
              "engine": "real", "runtime": "cluster", "environment": ENV,
              "runner_dir": RUNNER}
    return RunSpec(**{**values, **fields})


def _slurm_target(**remote) -> TargetConfig:
    return TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        host="hpc.example.org", username="u", remote_root="/home/u/scratch/qcw",
        runtime="cluster", slurm=SlurmConfig(), **remote))


# The job script ------------------------------------------------------------------------------

def test_a_cluster_software_job_script_has_no_container_line():
    script = slurm_script(_spec(), SlurmConfig(), begin_seconds=None, gpus=0, version="0.8.0")
    for word in ("apptainer", "docker", "--container-image", "QCW_IMAGE_DIGEST"):
        assert word not in script


def test_a_cluster_software_job_script_loads_the_modules_and_activates_the_environment():
    script = slurm_script(_spec(), SlurmConfig(), begin_seconds=None, gpus=0, version="0.8.0")
    lines = [line.strip() for line in script.splitlines()]
    assert any(line.startswith("module load python/3.12.4 || ") for line in lines)
    assert any(line.startswith("module load scipy-stack || ") for line in lines)
    assert ". /home/u/quachem/env/bin/activate || { qcw_env_error 92 \"The environment " \
           "/home/u/quachem/env could not be activated.\"; return; }" in lines


def test_a_job_reads_the_login_profile_before_its_first_module_when_module_is_missing():
    script = slurm_script(_spec(), SlurmConfig(), begin_seconds=None, gpus=0, version="0.8.0")
    profile = ("if ! type module >/dev/null 2>&1 && [ -f /etc/profile ]; "
               "then . /etc/profile; fi")
    assert script.index(profile) < script.index("module load python/3.12.4")


def test_a_job_without_a_module_command_says_so_and_does_not_blame_a_module():
    script = slurm_script(_spec(), SlurmConfig(), begin_seconds=None, gpus=0, version="0.8.0")
    assert ("type module >/dev/null 2>&1 || { qcw_env_error 91 \"The cluster's PySCF could not be "
            "loaded: the module command is not available in a batch job.\"; return; }") in script


def test_a_cluster_software_job_script_runs_the_shipped_runner_with_threads_and_cache():
    script = slurm_script(_spec(), SlurmConfig(), begin_seconds=None, gpus=0, version="0.8.0")
    lines = [line.strip() for line in script.splitlines()]
    assert "export PYTHONPATH=/home/u/quachem/runner/0.8.0${PYTHONPATH:+:$PYTHONPATH}" in lines
    assert "export OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8" in lines
    assert 'export CUPY_CACHE_DIR="$JOB/cupy-cache"' in lines
    assert ('export QCW_ENVIRONMENT_PATH=/home/u/quachem/env QCW_ENVIRONMENT_KIND=venv '
            'QCW_ENVIRONMENT_MODULES="python/3.12.4 scipy-stack" '
            'QCW_ENVIRONMENT_SETUP=') in lines
    assert lines.index('python -m qchem_workbench.runner.envcheck "$STATE/env_error" || return') \
        == lines.index('python -m qchem_workbench.runner "$JOB"') - 1


def test_a_cluster_software_job_script_checks_the_runner_files_before_it_runs():
    script = slurm_script(_spec(), SlurmConfig(), begin_seconds=None, gpus=0, version="0.8.0")
    assert ("(cd /home/u/quachem/runner/0.8.0 && sha256sum -c --quiet --status SHA256SUMS)"
            in script)


def test_a_cluster_software_job_script_keeps_the_exit_code_and_state_lines():
    script = slurm_script(_spec(), SlurmConfig(), begin_seconds=None, gpus=0, version="0.8.0")
    tail = script.splitlines()[-8:]
    assert tail[0] == "qcw_run" and tail[1] == "rc=$?"
    assert tail[2] == 'echo "$rc" > "$STATE/exit_code"'
    assert tail[-2:] == ['if [ "$rc" -eq 0 ] || [ "$rc" -eq 2 ]; then exit 0; fi', 'exit "$rc"']


def test_a_gpu_cluster_software_job_marks_the_gpu_as_assigned():
    script = slurm_script(_spec(gpu="all"), SlurmConfig(gpus_per_job=1), begin_seconds=None,
                          gpus=1, version="0.8.0")
    assert "  export QCW_GPU_ASSIGNED=1" in script.splitlines()
    assert "#SBATCH --gres=gpu:1" in script.splitlines()


def test_a_conda_environment_is_activated_with_conda_activate():
    conda = EngineEnvironment(modules=("miniforge3",), path="/project/u/envs/pyscf",
                              kind="conda")
    script = workstation_script(_spec(environment=conda), version="0.8.0")
    assert '  eval "$(conda shell.posix hook)"' in script.splitlines()
    assert "conda activate /project/u/envs/pyscf || " in script


def test_a_cluster_software_job_without_its_runner_folder_is_refused():
    from qchem_workbench.remote.commands import UnsafeCommand

    with pytest.raises(UnsafeCommand, match="environment and runner folder"):
        slurm_script(_spec(runner_dir=None), SlurmConfig(), begin_seconds=None, gpus=0,
                     version="0.8.0")


# Target settings -------------------------------------------------------------------------------

def test_a_slurm_target_accepts_the_cluster_runtime_with_its_own_environment():
    target = _slurm_target(environment="/project/u/envs/pyscf", environment_kind="conda")
    assert (target.remote.runtime, target.remote.environment) == ("cluster",
                                                                  "/project/u/envs/pyscf")


def test_an_environment_path_with_a_dot_dot_part_is_refused():
    with pytest.raises(ValidationError, match="environment must not contain"):
        _slurm_target(environment="/home/u/../v/env")


def test_an_ssh_target_accepts_the_cluster_runtime():
    target = TargetConfig(name="ws", kind="ssh", remote=RemoteConfig(
        host="ws.example.org", username="u", remote_root="/home/u/qcw", runtime="cluster"))
    assert target.remote.runtime == "cluster"


# The environment check ------------------------------------------------------------------------

CHECK_OUTPUT = """home=/home/u
module_system=lmod
python_module=python/3.10.13
python_module=python/3.11.5
python_module=python/3.12.4
python_module=python/3.15.0
stack_module=scipy-stack/2026a
system_python=3.9.18
wheelhouse=avail_wheels
environment=/home/u/quachem/env
environment_exists=1
env_python=3.12.4
package=pyscf=2.14.0
package=gpu4pyscf=1.8.0
package=cupy=14.1.0
package=geometric=1.1
package=pyscf-dispersion=1.3.0
package=pydantic=2.14.4
package=basis-set-exchange=0.8.13
package=numpy=2.2.6
package=scipy=1.15.3
"""


def test_the_environment_check_output_parses_into_its_facts():
    facts = parse_check(CHECK_OUTPUT, WHEN)
    assert facts.home == "/home/u" and facts.module_system == "lmod"
    assert facts.python_modules == ("python/3.10.13", "python/3.11.5", "python/3.12.4",
                                    "python/3.15.0")
    assert facts.stack_modules == ("scipy-stack/2026a",)
    assert (facts.wheelhouse, facts.environment_exists, facts.python_version) == (
        True, True, "3.12.4")
    assert facts.packages["pyscf"] == "2.14.0" and facts.packages["gpu4pyscf"] == "1.8.0"


def test_the_environment_check_command_is_one_bash_login_command_that_loads_the_modules():
    command = check_command(_slurm_target(modules=("python/3.12.4", "scipy-stack")))
    assert command.startswith("bash -lc '# qcw-environment 1")
    assert "module load python/3.12.4 >/dev/null 2>&1 ||" in command
    assert '. "$HOME/quachem/env"/bin/activate' in command


def test_a_ready_environment_reads_ready_with_its_pyscf_and_gpu4pyscf_versions():
    facts = parse_check(CHECK_OUTPUT, WHEN)
    assert status(_slurm_target(), facts).message == (
        "Ready: cluster software, PySCF 2.14.0, GPU4PySCF 1.8.0.")


def test_an_environment_that_does_not_exist_reads_not_set_up():
    facts = parse_check("home=/home/u\nenvironment=/home/u/quachem/env\n", WHEN)
    current = status(_slurm_target(), facts)
    assert (current.state, current.message) == ("not_set_up",
                                                "/home/u/quachem/env does not exist yet.")


def test_a_module_that_did_not_load_is_a_problem_with_its_name():
    facts = parse_check("home=/home/u\nproblem=module python/3.12 could not be loaded\n", WHEN)
    current = status(_slurm_target(), facts)
    assert (current.state, current.message) == (
        "problem", "The cluster's PySCF could not be loaded: module python/3.12 could not be "
                   "loaded.")


def test_an_environment_with_pyscf_below_the_floor_is_a_problem():
    facts = parse_check(CHECK_OUTPUT.replace("pyscf=2.14.0", "pyscf=2.9.0"), WHEN)
    current = status(_slurm_target(), facts)
    assert current.state == "problem"
    assert "pyscf 2.9.0 (needs 2.14.0 or later)" in current.message


# The setup commands ---------------------------------------------------------------------------

def test_the_newest_python_module_from_3_12_up_is_chosen():
    assert newest_python_module(("python/3.10.13", "python/3.12.4", "python/3.15.0",
                                 "python/3.11.5")) == "python/3.15.0"


def test_no_python_module_is_chosen_when_all_are_older_than_3_12():
    assert newest_python_module(("python/3.10.13", "python/3.11.5")) is None


def test_the_setup_on_a_cluster_with_a_wheel_collection_installs_with_no_index():
    plan = propose_setup(parse_check(CHECK_OUTPUT, WHEN), _slurm_target())
    assert plan.modules == ("python/3.15.0", "scipy-stack")
    assert plan.commands == (
        "module load python/3.15.0 scipy-stack",
        "python3 -m venv --clear /home/u/quachem/env",
        "source /home/u/quachem/env/bin/activate",
        "pip install --no-index pyscf geometric pyscf-dispersion pydantic basis-set-exchange "
        "dftd4",
    )


def test_the_setup_for_a_gpu_target_adds_gpu4pyscf_and_cupy():
    target = TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        host="h", username="u", remote_root="/home/u/qcw", runtime="cluster",
        slurm=SlurmConfig(gpus_per_job=1)))
    plan = propose_setup(parse_check(CHECK_OUTPUT, WHEN), target)
    assert plan.commands[-1] == "pip install --no-index gpu4pyscf cupy"


def test_the_setup_on_a_cluster_without_a_wheel_collection_installs_wheels_from_pypi():
    output = CHECK_OUTPUT.replace("wheelhouse=avail_wheels\n", "")
    plan = propose_setup(parse_check(output, WHEN), _slurm_target())
    assert plan.commands[-2:] == (
        "python -m pip install --upgrade pip",
        "pip install --only-binary=pyscf,pyscf-dispersion,numpy,scipy,h5py,pydantic-core pyscf "
        "geometric pyscf-dispersion pydantic basis-set-exchange",
    )


def test_the_setup_on_a_host_without_modules_uses_its_python3_from_3_12():
    facts = parse_check("home=/home/u\nsystem_python=3.12.3\n", WHEN)
    plan = propose_setup(facts, _slurm_target())
    assert plan.modules == ()
    assert plan.commands[0] == "python3 -m venv --clear /home/u/quachem/env"


def test_no_setup_is_proposed_when_the_cluster_has_only_python_3_11():
    facts = parse_check("home=/home/u\nmodule_system=lmod\npython_module=python/3.11.5\n", WHEN)
    plan = propose_setup(facts, _slurm_target())
    assert plan.commands == ()
    assert plan.problem.startswith("The cluster's python modules (python/3.11.5) are all older "
                                   "than Python 3.12")


def test_the_setup_command_prints_each_command_and_stops_at_the_first_failure():
    plan = propose_setup(parse_check(CHECK_OUTPUT, WHEN), _slurm_target())
    command = setup_command(plan)
    assert command.startswith("bash -lc 'exec 2>&1\nset -e\n")
    assert "printf '\"'\"'%s\\n'\"'\"' '\"'\"'$ module load python/3.15.0 scipy-stack" in command


# The runner's environment check ---------------------------------------------------------------

def _lookup(versions):
    return versions.get


READY = {"pyscf": "2.14.0", "numpy": "2.2.6", "scipy": "1.15.3", "pydantic": "2.14.4",
         "geometric": "1.1", "basis-set-exchange": "0.8.13", "pyscf-dispersion": "1.3.0"}


def test_the_runner_check_passes_the_versions_of_a_university_clusters_wheels():
    assert problems(python=(3, 12, 4), lookup=_lookup(READY)) == (0, "")


def test_the_runner_check_names_a_missing_package_with_exit_94():
    versions = {k: v for k, v in READY.items() if k != "geometric"}
    assert problems(python=(3, 12, 4), lookup=_lookup(versions)) == (
        MISSING_EXIT, "The cluster's environment lacks geometric, which the runner needs. "
                      "Install it into the environment, or run the target's setup again.")


def test_the_runner_check_names_a_package_below_its_floor_with_exit_95():
    code, message = problems(python=(3, 12, 4), lookup=_lookup({**READY, "pyscf": "2.13.1"}))
    assert (code, message) == (TOO_OLD_EXIT, "The cluster's environment has pyscf 2.13.1 "
                                             "(needs 2.14.0 or later). Update it in the "
                                             "environment.")


def test_the_runner_check_refuses_python_3_11_with_exit_95():
    code, message = problems(python=(3, 11, 5), lookup=_lookup(READY))
    assert code == TOO_OLD_EXIT and message.startswith("The cluster's Python 3.11.5 is older")


def test_the_runner_check_needs_gpu4pyscf_only_for_a_job_given_a_gpu():
    assert problems(python=(3, 12, 4), lookup=_lookup(READY), gpu=True)[0] == MISSING_EXIT
    gpu = {**READY, "gpu4pyscf": "1.8.0", "cupy": "14.1.0"}
    assert problems(python=(3, 12, 4), lookup=_lookup(gpu), gpu=True) == (0, "")


def test_a_version_compares_by_its_leading_numbers():
    assert version_tuple("2.14.0.post1") == (2, 14, 0)
    assert version_tuple("1.1") < version_tuple("1.1.1")


# The runner's files -----------------------------------------------------------------------------

def test_the_runner_files_are_the_core_runner_and_qcw_script_packages_without_bytecode():
    files = runner_files()
    for name in ("qchem_workbench/__init__.py", "qchem_workbench/core/basis_coverage.json",
                 "qchem_workbench/core/solvents.json", "qchem_workbench/runner/__main__.py",
                 "qchem_workbench/runner/envcheck.py", "qcw_script/__init__.py"):
        assert name in files
    assert not [n for n in files if "__pycache__" in n or n.endswith(".pyc")]
    assert not [n for n in files if n.startswith(("qchem_workbench/api/",
                                                  "qchem_workbench/remote/"))]


def test_the_runner_archive_is_the_same_bytes_each_time():
    assert runner_archive()[0] == runner_archive()[0]


def test_the_runner_archive_holds_a_sha256sums_file_that_lists_every_file():
    files = {"qchem_workbench/__init__.py": b"x = 1\n", "qcw_script/__init__.py": b""}
    archive, digest = runner_archive(files)
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        sums = tar.extractfile("SHA256SUMS").read()
    assert sums == manifest(files)
    assert sums.splitlines()[0] == (
        b"9e26bf369911c45c243c684147b23fc9e1dcfcf257d299a1c632016a6fcd33f4"
        b"  qchem_workbench/__init__.py")
    assert digest == hashlib.sha256(sums).hexdigest()


# Provenance -------------------------------------------------------------------------------------

def _provenance(**where) -> Provenance:
    return Provenance(workbench_version="0.8.0", engine_versions={"pyscf": "2.14.0"},
                      task=Task.SINGLE_POINT, settings={}, device="cpu", gpu=None,
                      gpu_mode=None, molecule_hash="h", target="hpc", route="cli",
                      actor=None, started_at=WHEN, finished_at=WHEN, **where)


RAN_IN = EngineEnvironment(modules=("python/3.12.4", "scipy-stack"), path="/home/u/quachem/env",
                           python="/home/u/quachem/env/bin/python", python_version="3.12.4",
                           packages={"pyscf": "2.14.0", "numpy": "2.2.6"})


def test_a_result_from_the_clusters_software_records_its_environment():
    prov = _provenance(environment=RAN_IN)
    assert prov.image is None
    assert prov.environment.packages == {"pyscf": "2.14.0", "numpy": "2.2.6"}
    assert prov.environment.describe() == ("the venv /home/u/quachem/env after module load "
                                           "python/3.12.4 scipy-stack, Python 3.12.4")


def test_a_result_with_neither_an_image_nor_an_environment_is_refused():
    with pytest.raises(ValidationError, match="either the engine image or the host's"):
        _provenance()


def test_a_result_with_both_an_image_and_an_environment_is_refused():
    image = EngineImage(reference="qcw-engine:0.8.0", digest="sha256:" + "a" * 64)
    with pytest.raises(ValidationError, match="either the engine image or the host's"):
        _provenance(image=image, environment=RAN_IN)


def test_an_environment_result_is_keyed_by_its_package_versions():
    assert engine_key(_provenance(environment=RAN_IN)) == (
        "environment:numpy=2.2.6,pyscf=2.14.0")


def test_a_result_from_the_clusters_pyscf_carries_the_unvalidated_note():
    assert environment_note(_provenance(environment=RAN_IN)) == (
        "Results from the cluster's PySCF 2.14.0 are unvalidated. Please check your work.")


def test_a_result_from_the_engine_image_carries_no_environment_note():
    image = EngineImage(reference="qcw-engine:0.8.0", digest="sha256:" + "a" * 64)
    assert environment_note(_provenance(image=image)) is None


def test_the_environment_note_follows_the_jobs_own_notes():

    class _Result:
        provenance = _provenance(environment=RAN_IN)

    assert result_notes(["Metals are unvalidated. Please check your work."], _Result()) == [
        "Metals are unvalidated. Please check your work.",
        "Results from the cluster's PySCF 2.14.0 are unvalidated. Please check your work."]


# r2SCAN-3c on the GPU ---------------------------------------------------------------------------

GPU = GpuInfo(name="NVIDIA A100", compute_capability="8.0", total_memory_bytes=40 * 2**30,
              concurrent_managed_access=True, driver_version=12040, runtime_version=12040)
GCP = EnginePatch(name="gpu4pyscf-3c-gcp", sha256="a" * 64, source_commit="c",
                  libxc_commit=None)


def test_auto_r2scan3c_runs_on_the_gpu_with_the_gcp_patch():
    choice = choose_device("auto", METHODS["r2scan-3c"], GPU, Task.SINGLE_POINT, patches=(GCP,))
    assert choice.device == "gpu"


def test_auto_r2scan3c_runs_on_the_cpu_without_the_gcp_patch_and_says_why():
    choice = choose_device("auto", METHODS["r2scan-3c"], GPU, Task.SINGLE_POINT, patches=())
    assert (choice.device, choice.reason) == (
        "cpu", "r2SCAN-3c runs on the GPU only with the engine image's GPU4PySCF patch "
               "gpu4pyscf-3c-gcp, which the installed GPU4PySCF lacks, so it runs on the CPU")


def test_a_gpu_request_for_r2scan3c_without_the_gcp_patch_is_refused():
    with pytest.raises(DeviceUnavailable, match="the GPU was requested, but r2SCAN-3c runs"):
        choose_device("gpu", METHODS["r2scan-3c"], GPU, Task.SINGLE_POINT, patches=())


def test_an_auto_r2scan3c_job_on_cluster_software_asks_for_no_gpu():
    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="r2scan-3c"))
    assert calculation_wants_gpu(calc) is True
    assert calculation_wants_gpu(calc, frozenset()) is False


# The failure codes ------------------------------------------------------------------------------

@pytest.mark.parametrize(("code", "reason"), [
    ("91", "environment_module_missing"), ("92", "environment_missing"),
    ("93", "runner_files_damaged"), ("94", "environment_packages_missing"),
    ("95", "environment_too_old")])
def test_each_environment_exit_code_has_its_own_failure_reason(tmp_path, code, reason):
    assert environment_failure(code, tmp_path)[0] == reason


def test_an_environment_failure_carries_the_sentence_the_job_script_wrote(tmp_path):
    (tmp_path / "qcw-state").mkdir()
    (tmp_path / "qcw-state" / "env_error").write_text(
        "The cluster's PySCF could not be loaded: module python/3.12 could not be loaded.\n",
        encoding="utf-8")
    assert environment_failure("91", tmp_path) == (
        "environment_module_missing",
        "The cluster's PySCF could not be loaded: module python/3.12 could not be loaded.")


def test_an_exit_code_outside_the_environment_codes_is_no_environment_failure(tmp_path):
    assert environment_failure("1", tmp_path) is None


# The runtime Krylov patch -----------------------------------------------------------------------

PATCH = (Path(__file__).parents[2] / "container" / "engine" / "patches"
         / "pyscf-krylov-per-rhs-lindep-2.15.1.patch")


def test_the_runtime_patch_hunks_are_the_function_hunks_of_the_reviewed_patch_file():
    text = PATCH.read_text(encoding="utf-8")
    hunks = text.split("\n@@ ")[2:]  # the first hunk is the file's notice
    for (old, new), hunk in zip(HUNKS, hunks, strict=True):
        body = hunk.split("\n", 1)[1].splitlines(keepends=True)
        removed = "".join(line[1:] for line in body if line.startswith("-"))
        added = "".join(line[1:] for line in body if line.startswith("+"))
        assert removed in old or not removed
        assert old.replace(removed, added) == new if removed else new.endswith(added)


def test_a_pyscf_without_the_per_root_fallback_needs_no_krylov_patch():
    assert krylov_state("def krylov(aop, b):\n    return b\n") == "absent"


def test_a_per_root_fallback_of_another_version_is_left_alone():
    assert krylov_state("def _per_rhs_refine(aop):\n    return aop\n") == "unknown"


# Features above the floor ------------------------------------------------------------------------

def test_a_uv_vis_step_is_refused_below_pyscf_2_15_with_the_reason():
    from qchem_workbench.core.engine_features import refusal

    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="b3lyp-d3bj",
                                      uv_vis={"solvent": "ethanol"}))
    assert refusal(calc, {"pyscf": "2.14.0"}) == (
        "UV-Vis spectra need PySCF 2.15 or later, on which the workbench's UV-Vis step was "
        "built and checked; on PySCF 2.14 its triplet excitation energies differ by "
        "electronvolts, and this environment has pyscf 2.14.0.")
    assert refusal(calc, {"pyscf": "2.15.1"}) is None


def test_a_ready_environment_lists_what_its_versions_cannot_run():
    facts = parse_check(CHECK_OUTPUT, WHEN)
    gpu_target = TargetConfig(name="hpc", kind="slurm", cpus_per_job=8, remote=RemoteConfig(
        host="h", username="u", remote_root="/home/u/qcw", runtime="cluster",
        slurm=SlurmConfig(gpus_per_job=1)))
    assert status(gpu_target, facts).limits == (
        "UV-Vis spectra need PySCF 2.15 or later, on which the workbench's UV-Vis step was built "
        "and checked; on PySCF 2.14 its triplet excitation energies differ by electronvolts; "
        "this environment has pyscf 2.14.0.",
        "UV-Vis spectra with a solvent need PySCF 2.15 or later, which sets the solvent's "
        "dielectric constants by name and has the optical one that non-equilibrium excitations "
        "use; this environment has pyscf 2.14.0.",
        "r2SCAN-3c and ωB97X-3c need PySCF 2.15 or later, which added the composite 3c methods; "
        "choose another method, such as B3LYP-D3(BJ), on this environment; this environment "
        "has pyscf 2.14.0.",
        "NMR shieldings need PySCF 2.15 or later, on which the workbench's NMR step was built and "
        "checked; this environment has pyscf 2.14.0.",
        "NMR shieldings need pyscf-properties (github.com/pyscf/properties), which holds the CPU "
        "shielding code; this environment does not have pyscf-properties.",
        "r2SCAN-3c runs on the GPU only with the engine image's GPU4PySCF patch "
        "gpu4pyscf-3c-gcp, which the installed GPU4PySCF lacks, so it runs on the CPU.")


# A university cluster's own output ------------------------------------------------------------

FIXTURES = Path(__file__).parents[1] / "fixtures" / "cluster-environment"


def _filtered(program: list[str], name: str, tmp_path: Path) -> str:
    """The fixture through one of the check's filters, run by a POSIX sh from a script file (a
    script file, because Windows command lines change quotes and backslashes; on Windows the
    workflow puts Git's sh on PATH, where "bash" can be WSL's)."""
    import shlex
    import shutil
    import subprocess

    if shutil.which("sh") is None:
        pytest.skip("needs a POSIX sh")
    script = tmp_path / "filter.sh"
    script.write_bytes((" ".join(shlex.quote(w) for w in program) + "\n").encode())
    with open(FIXTURES / name, "rb") as fixture:
        return subprocess.run(["sh", script.name], stdin=fixture, cwd=tmp_path,
                              capture_output=True, check=True).stdout.decode("utf-8")


def _cluster_facts(tmp_path: Path) -> EnvironmentFacts:
    from qchem_workbench.remote.environment import (
        PYTHON_MODULE_SED,
        STACK_MODULE_SED,
        WHEELS_AWK,
    )

    output = "home=/home/<user>\nmodule_system=lmod\nsystem_python=3.11.4\n"
    output += _filtered(["sed", "-n", PYTHON_MODULE_SED], "module-avail-python.txt", tmp_path)
    output += _filtered(["sed", "-n", STACK_MODULE_SED], "module-avail-scipy-stack.txt", tmp_path)
    output += "wheelhouse=avail_wheels\n"
    for name in ("avail-wheels.txt", "avail-wheels-dependencies.txt"):
        output += _filtered(["awk", WHEELS_AWK], name, tmp_path)
    output += "environment=/home/<user>/quachem/env\n"
    return parse_check(output, WHEN)


def test_the_check_reads_a_university_clusters_python_modules_and_wheels(tmp_path):
    facts = _cluster_facts(tmp_path)
    assert facts.python_modules == (
        "python/3.10", "python/3.10.13", "python/3.11", "python/3.11.5", "python/3.12",
        "python/3.12.4", "python/3.13", "python/3.13.2", "python/3.14", "python/3.14.2")
    assert facts.stack_modules[-1] == "scipy-stack/2026a"
    assert ("dftd4", "3.7.0", "cp313") in facts.wheels
    assert ("pyscf-dispersion", "1.3.0", "py3") in facts.wheels
    assert ("basis-set-exchange", "0.8.13", "py3") in facts.wheels


def test_the_setup_on_a_university_cluster_chooses_the_newest_python_with_every_wheel(
        tmp_path):
    plan = propose_setup(_cluster_facts(tmp_path), _slurm_target())
    # python/3.14.2 is newer, but the site has no dftd4 wheel for Python 3.14.
    assert plan.commands == (
        "module load python/3.13.2 scipy-stack",
        "python3 -m venv --clear /home/<user>/quachem/env",
        "source /home/<user>/quachem/env/bin/activate",
        "pip install --no-index pyscf geometric pyscf-dispersion pydantic basis-set-exchange "
        "dftd4",
    )


def test_an_nmr_step_is_refused_without_pyscf_properties_with_the_reason():
    from qchem_workbench.core.engine_features import refusal

    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="b3lyp-d3bj", nmr={}))
    assert refusal(calc, {"pyscf": "2.15.1"}) == (
        "NMR shieldings need pyscf-properties (github.com/pyscf/properties), which holds the CPU "
        "shielding code, and this environment does not have pyscf-properties.")
    assert refusal(calc, {"pyscf": "2.15.1", "pyscf-properties": "0.1.0"}) is None


def test_r2scan3c_is_refused_below_pyscf_2_15_with_the_reason():
    from qchem_workbench.core.engine_features import refusal

    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="r2scan-3c"))
    assert refusal(calc, {"pyscf": "2.14.0"}) == (
        "r2SCAN-3c and ωB97X-3c need PySCF 2.15 or later, which added the composite 3c methods; "
        "choose another method, such as B3LYP-D3(BJ), on this environment, and this environment "
        "has pyscf 2.14.0.")
    hf = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="b3lyp-d3bj"))
    assert refusal(hf, {"pyscf": "2.14.0"}) is None


def test_a_submission_the_targets_software_cannot_run_is_refused_with_the_reason():
    from types import SimpleNamespace

    from qchem_workbench.api.app import _refuse_unsupported
    from qchem_workbench.core.errors import InputError

    facts = parse_check(CHECK_OUTPUT, WHEN)
    ctx = SimpleNamespace(remote=SimpleNamespace(environments=SimpleNamespace(
        facts=lambda name: facts)))
    calc = resolve(CalculationRequest(task=Task.OPT_FREQ, method="r2scan-3c"))
    with pytest.raises(InputError, match="Target hpc cannot run this calculation: r2SCAN-3c"):
        _refuse_unsupported(ctx, _slurm_target(), calc)
    _refuse_unsupported(ctx, _slurm_target(),
                        resolve(CalculationRequest(task=Task.OPT_FREQ, method="b3lyp-d3bj")))


def test_a_calculation_is_not_refused_for_a_pyscf_the_runner_cannot_find():
    from qchem_workbench.core.engine_features import refusal

    calc = resolve(CalculationRequest(task=Task.SINGLE_POINT, method="r2scan-3c"))
    assert refusal(calc, {}) is None
