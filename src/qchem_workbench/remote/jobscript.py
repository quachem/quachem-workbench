"""The batch script for a Slurm job and the launch script for a workstation job.

Both record in qcw-state/ when the job started and finished and the runner's exit code, so the
workbench can reconcile a job from its folder when the scheduler no longer knows it. Both exit 0
when the runner exits 0 (completed result) or 2 (failed calculation), so Slurm reports a job
that finished as COMPLETED, as the local executor does.

With the cluster runtime the job runs no container: the script loads the target's modules,
activates its environment, checks the runner's files against their SHA256SUMS and the
environment against the runner's version floors (runner/envcheck.py), and runs
`python -m qchem_workbench.runner "$JOB"` with the shipped runner on PYTHONPATH
(remote/runner_files.py). Each step that fails writes one plain sentence to
qcw-state/env_error and exits with its own code (ENV_EXIT_CODES), which executors/slurm.py
turns into the job's failure reason.

With the enroot runtime the job runs `srun --container-image=<sqsh>` through Pyxis. When the
container fails to start, Pyxis prints an error and runs the command on the node itself
(docs/evidence/2026-12-03-pyxis-enroot-probes), so the command first checks that /qcw-image in
the image names the expected image ID and exits NOT_IN_IMAGE_EXIT otherwise.
"""

import re
from dataclasses import dataclass
from importlib import resources
from typing import Literal

from ..core.bundle import OUTPUT_DIR, EngineEnvironment, EngineImage
from ..core.gpu_memory import GpuMemoryRequest
from ..executors.base import KIND_LABEL, SCRIPT_ENV, gpu_memory_env, script_docker_isolation
from ..jobs.targets import SlurmConfig
from .commands import STATE_DIR, WORD, UnsafeCommand, job_dir, job_name

STAMP = "date -u +%Y-%m-%dT%H:%M:%SZ"
GPU_VALUE = re.compile(r"^(?:all|[0-9]{1,3})$")
VERSION = re.compile(r"^[A-Za-z0-9_.+-]{1,64}$")
# The exit code of an enroot job that started outside the engine image (executors/slurm.py
# reports it as a failure of its own).
NOT_IN_IMAGE_EXIT = 97
# The exit codes of a cluster-software job whose environment could not run the runner, with the
# job's failure reason for each (jobs/model.py). 94 and 95 come from runner/envcheck.py.
MODULE_EXIT, ENVIRONMENT_EXIT, RUNNER_FILES_EXIT = 91, 92, 93
PACKAGES_EXIT, VERSION_EXIT = 94, 95
ENV_EXIT_CODES = {
    MODULE_EXIT: "environment_module_missing",
    ENVIRONMENT_EXIT: "environment_missing",
    RUNNER_FILES_EXIT: "runner_files_damaged",
    PACKAGES_EXIT: "environment_packages_missing",
    VERSION_EXIT: "environment_too_old",
}
# A batch shell may start without the module command. The usual init scripts add it, or on some
# clusters only the whole login profile does (docs/decisions.md).
MODULE_INIT = (
    "if ! type module >/dev/null 2>&1; then",
    "  for f in /etc/profile.d/lmod.sh /etc/profile.d/modules.sh "
    "/usr/share/lmod/lmod/init/bash; do",
    '    if [ -f "$f" ]; then . "$f"; fi',
    "  done",
    "fi",
    "if ! type module >/dev/null 2>&1 && [ -f /etc/profile ]; then . /etc/profile; fi",
)
NO_MODULE_COMMAND = "the module command is not available in a batch job"
# The file in qcw-state/ that holds the sentence about a failed environment step.
ENV_ERROR_FILE = "env_error"


@dataclass(frozen=True)
class RunSpec:
    job_id: str
    root: str
    cpus: int
    image: EngineImage | None
    engine: Literal["real", "stub"]
    runtime: Literal["apptainer", "docker", "enroot", "cluster"]
    modules: tuple[str, ...] = ()
    isolate_network: bool = True
    gpu: str | None = None  # None, "all", or a device index
    stub_seconds: int = 5
    # enroot: "digest" checks that the image's /qcw-image names the image ID (an image the
    # workbench built); "exists" only that the file exists (an image named in the settings).
    image_check: Literal["digest", "exists"] = "digest"
    # A script job: no network whatever isolate_network says, the bundle read-only with only
    # output/ writable, no kernel cache, and HOME and CuPy's cache in /tmp (executors/base.py).
    script: bool = False
    # What a GPU job asks of the GPU's memory; None leaves the runner's default.
    gpu_memory: GpuMemoryRequest | None = None
    # Runtime "cluster": the environment to activate (its path absolute) and the folder of the
    # shipped runner (remote/runner_files.py).
    environment: EngineEnvironment | None = None
    runner_dir: str | None = None

    @property
    def no_network(self) -> bool:
        return self.isolate_network or self.script


def environment_failure(exit_code: str, bundle_dir) -> tuple[str, str] | None:
    """(reason, message) for a cluster-software job whose environment step failed with one of
    ENV_EXIT_CODES, with the sentence the job script wrote to qcw-state/env_error once the
    folder has been copied back; None for any other exit code."""
    from pathlib import Path

    try:
        reason = ENV_EXIT_CODES[int(exit_code)]
    except (ValueError, KeyError):
        return None
    path = Path(bundle_dir) / STATE_DIR / ENV_ERROR_FILE
    try:
        message = path.read_text(encoding="utf-8", errors="replace").strip()
    except OSError:
        message = ""
    return reason, message or _ENV_DEFAULT_MESSAGES[reason]


_ENV_DEFAULT_MESSAGES = {
    "environment_module_missing": "The cluster's PySCF could not be loaded: a module in the "
                                  "target's settings could not be loaded.",
    "environment_missing": "The target's environment does not exist or could not be activated.",
    "runner_files_damaged": "The runner's files on the cluster are missing or changed.",
    "environment_packages_missing": "The cluster's environment lacks a package the runner "
                                    "needs.",
    "environment_too_old": "The cluster's Python or a package in its environment is older than "
                           "the runner needs.",
}


def _plain(value: object, what: str) -> str:
    """A value written into a script or command: it must be in the quoting-free word set, so no
    character can end a word, start a command or add a line (docs/decisions.md, "Remote
    commands"). Settings are validated when they are loaded; this check holds for any caller."""
    text = str(value)
    if not WORD.fullmatch(text):
        raise UnsafeCommand(f"{what} {text!r} is not a plain word (letters, digits and "
                            "_@%+=:,./- only), so it is not written into a job script")
    return text


def _check(spec: RunSpec, slurm: SlurmConfig | None, version: str) -> None:
    job_dir(spec.root, spec.job_id)  # the job ID in UUID form, the root a plain path
    _plain(spec.root, "the remote root")
    if not isinstance(spec.cpus, int) or not isinstance(spec.stub_seconds, int):
        raise UnsafeCommand("cpus and stub_seconds must be whole numbers")
    for module in spec.modules:
        _plain(module, "module")
    if spec.gpu is not None and not GPU_VALUE.fullmatch(spec.gpu):
        raise UnsafeCommand(f"GPU {spec.gpu!r} must be 'all' or a device index")
    if spec.gpu_memory is not None:
        _plain(spec.gpu_memory.encode(), "GPU memory share")
    if spec.image is not None:
        _plain(spec.image.reference, "image reference")
        _plain(spec.image.digest, "image digest")
    if spec.engine == "real" and spec.runtime == "cluster":
        if spec.environment is None or spec.runner_dir is None:
            raise UnsafeCommand("a cluster-software job needs its environment and runner folder")
        _plain(spec.environment.path, "environment")
        _plain(spec.runner_dir, "runner folder")
        for module in spec.environment.modules:
            _plain(module, "module")
    if not VERSION.fullmatch(version):
        raise UnsafeCommand(f"version {version!r} is not a plain version string")
    if slurm is not None:
        for what, value in (("partition", slurm.partition), ("account", slurm.account),
                            ("time limit", slurm.time_limit), ("memory", slurm.mem_per_job),
                            ("GPU type", slurm.gpu_type)):
            if value is not None:
                _plain(value, what)
        if slurm.mail is not None:
            _plain(slurm.mail.user, "mail address")
            for kind in slurm.mail.types:
                _plain(kind, "mail type")
        for directive in slurm.extra_directives:
            _plain(directive, "extra directive")


def _apptainer(spec: RunSpec, directory: str) -> str:
    assert spec.image is not None
    parts = ["apptainer", "run", "--containall", "--cleanenv"]
    if spec.no_network:
        parts += ["--net", "--network", "none"]
    if spec.gpu is not None:
        parts.append("--nv")
        if spec.gpu != "all":
            parts += ["--env", f"CUDA_VISIBLE_DEVICES={spec.gpu}"]
        # The runner warns when an auto job given a GPU runs on the CPU (runner/device.py).
        parts += ["--env", "QCW_GPU_ASSIGNED=1"]
        for item in gpu_memory_env(spec.gpu_memory):
            parts += ["--env", item]
    if spec.script:
        parts += ["--bind", f"{directory}:/bundle:ro",
                  "--bind", f"{directory}/{OUTPUT_DIR}:/bundle/{OUTPUT_DIR}",
                  "--env", f"OMP_NUM_THREADS={spec.cpus}"]
        for item in SCRIPT_ENV:
            parts += ["--env", item]
    else:
        parts += ["--bind", f"{directory}:/bundle", "--bind", f"{spec.root}/cache:/cache",
                  "--env", f"OMP_NUM_THREADS={spec.cpus}"]
    parts += ["--env", f"QCW_IMAGE_REFERENCE={spec.image.reference}",
              "--env", f"QCW_IMAGE_DIGEST={spec.image.digest}",
              spec.image.reference, "/bundle"]
    return " ".join(parts)


def _enroot(spec: RunSpec, directory: str) -> list[str]:
    """The lines that run the engine through Pyxis. The job's exported variables reach the
    container; the site's task prolog runs inside it and needs /etc/slurm mounted."""
    assert spec.image is not None
    if spec.script:
        mounts = f"{directory}:/bundle:ro,{directory}/{OUTPUT_DIR}:/bundle/{OUTPUT_DIR}"
        env = f"OMP_NUM_THREADS={spec.cpus} {' '.join(SCRIPT_ENV)}"
    else:
        mounts = f"{directory}:/bundle,{spec.root}/cache:/cache"
        env = f"OMP_NUM_THREADS={spec.cpus}"
    lines = [f"MOUNTS={mounts}",
             'if [ -d /etc/slurm ]; then MOUNTS="/etc/slurm,$MOUNTS"; fi',
             f"export {env} QCW_IMAGE_REFERENCE={spec.image.reference} "
             f"QCW_IMAGE_DIGEST={spec.image.digest}"]
    if spec.gpu is not None and spec.gpu != "all":
        lines.append(f"export CUDA_VISIBLE_DEVICES={spec.gpu}")
    if spec.gpu is not None:
        lines.append("export QCW_GPU_ASSIGNED=1")
        lines += [f"export {item}" for item in gpu_memory_env(spec.gpu_memory)]
    # srun in a batch job does not take the job's --cpus-per-task (Slurm 22.05 and later).
    parts = ["srun", f"--cpus-per-task={_plain(spec.cpus, 'cpus')}",
             f"--container-image={spec.image.reference}",
             '--container-mounts="$MOUNTS"', "--container-workdir=/bundle",
             "--container-readonly", "--no-container-mount-home", "--no-container-remap-root"]
    if spec.no_network:
        parts.append("--container-unshare=net")
    check = (f"grep -qx {spec.image.digest} /qcw-image 2>/dev/null"
             if spec.image_check == "digest" else "[ -e /qcw-image ]")
    inner = (f"{check} || {{ echo \"The job did not start inside the engine image.\" >&2; "
             f"exit {NOT_IN_IMAGE_EXIT}; }}; exec python -m qchem_workbench.runner /bundle")
    parts += ["/bin/sh", "-c", f"'{inner}'"]
    return [*lines, " ".join(parts)]


def _cluster(spec: RunSpec, directory: str) -> list[str]:
    """The lines that run the runner with the host's own Python and PySCF (runtime "cluster").
    A function holds the steps, so that each failed step returns its own exit code and the
    script's tail still records it."""
    env = spec.environment
    assert env is not None and spec.runner_dir is not None
    runner = spec.runner_dir
    modules = " ".join(env.modules)
    lines = [
        "# The cluster's own software: no container.",
        "qcw_env_error() {",
        f'  printf "%s\\n" "$2" > "$STATE/{ENV_ERROR_FILE}"',
        '  printf "%s\\n" "$2" >&2',
        '  return "$1"',
        "}",
        "qcw_run() {",
    ]
    if env.modules:
        lines += [f"  {line}" for line in MODULE_INIT]
        lines.append(
            f"  type module >/dev/null 2>&1 || {{ qcw_env_error {MODULE_EXIT} \"The cluster's "
            f"PySCF could not be loaded: {NO_MODULE_COMMAND}.\"; return; }}")
        for module in env.modules:
            lines.append(
                f"  module load {module} || {{ qcw_env_error {MODULE_EXIT} \"The cluster's "
                f"PySCF could not be loaded: module {module} could not be loaded.\"; return; }}")
    if env.kind == "venv":
        lines += [
            f"  if [ ! -f {env.path}/bin/activate ]; then qcw_env_error {ENVIRONMENT_EXIT} "
            f"\"The environment {env.path} does not exist on this node. Set it up again from "
            f"the target's page, or with qcw targets setup-env.\"; return; fi",
            f"  . {env.path}/bin/activate || {{ qcw_env_error {ENVIRONMENT_EXIT} \"The "
            f"environment {env.path} could not be activated.\"; return; }}",
        ]
    elif env.kind == "conda":
        lines += [
            "  if ! command -v conda >/dev/null 2>&1; then qcw_env_error "
            f"{ENVIRONMENT_EXIT} \"conda is not available to activate {env.path}. Add the "
            "module that provides conda to the target's modules.\"; return; fi",
            '  eval "$(conda shell.posix hook)"',
            f"  conda activate {env.path} || {{ qcw_env_error {ENVIRONMENT_EXIT} \"The conda "
            f"environment {env.path} could not be activated.\"; return; }}",
        ]
    lines += [
        "  if ! command -v python >/dev/null 2>&1; then qcw_env_error "
        f"{ENVIRONMENT_EXIT} \"The environment {env.path} has no python command.\"; "
        "return; fi",
        f"  if ! (cd {runner} && sha256sum -c --quiet --status SHA256SUMS) 2>/dev/null; then "
        f"qcw_env_error {RUNNER_FILES_EXIT} \"The runner's files in {runner} are missing or "
        "changed. The workbench copies them again at the next submission.\"; return; fi",
        f"  export PYTHONPATH={runner}${{PYTHONPATH:+:$PYTHONPATH}}",
        f"  export QCW_ENVIRONMENT_PATH={env.path} QCW_ENVIRONMENT_KIND={env.kind} "
        f'QCW_ENVIRONMENT_MODULES="{modules}" QCW_ENVIRONMENT_SETUP={env.setup or ""}',
        f"  export OMP_NUM_THREADS={spec.cpus} MKL_NUM_THREADS={spec.cpus} "
        f"OPENBLAS_NUM_THREADS={spec.cpus}",
        '  export CUPY_CACHE_DIR="$JOB/cupy-cache"',
    ]
    if spec.gpu is not None and spec.gpu != "all":
        lines.append(f"  export CUDA_VISIBLE_DEVICES={spec.gpu}")
    if spec.gpu is not None:
        lines.append("  export QCW_GPU_ASSIGNED=1")
        lines += [f"  export {item}" for item in gpu_memory_env(spec.gpu_memory)]
    lines += [
        f'  python -m qchem_workbench.runner.envcheck "$STATE/{ENV_ERROR_FILE}" || return',
        '  python -m qchem_workbench.runner "$JOB"',
        "}",
        "qcw_run",
    ]
    return lines


def _docker(spec: RunSpec, directory: str) -> str:
    assert spec.image is not None
    parts = ["docker", "run", "--rm", "--name", job_name(spec.job_id),
             "--label", f"qcw.job_id={spec.job_id}"]
    if spec.script:
        parts += ["--label", f"{KIND_LABEL}=script"]
    parts += ["--network", "none", "--user", '"$(id -u):$(id -g)"']
    if spec.script:
        parts += script_docker_isolation(directory, f"{directory}/{OUTPUT_DIR}", spec.cpus)
    else:
        parts += ["-v", f"{directory}:/bundle", "-v", "qcw-cupy-cache:/cache",
                  "--cpus", str(spec.cpus), "-e", f"OMP_NUM_THREADS={spec.cpus}"]
    parts += ["-e", f"QCW_IMAGE_REFERENCE={spec.image.reference}",
              "-e", f"QCW_IMAGE_DIGEST={spec.image.digest}"]
    if spec.gpu is not None:
        parts += ["-e", "QCW_GPU_ASSIGNED=1",
                  "--gpus", "all" if spec.gpu == "all" else f"device={spec.gpu}"]
        for item in gpu_memory_env(spec.gpu_memory):
            parts += ["-e", item]
    return " ".join([*parts, spec.image.digest, "/bundle"])


def _body(spec: RunSpec, *, slurm: bool) -> list[str]:
    directory = job_dir(spec.root, spec.job_id)
    real = spec.engine == "real"
    folders = '"$STATE" "$JOB/output"'
    if real and spec.runtime in ("apptainer", "enroot") and not spec.script:
        folders += f" {spec.root}/cache"
    lines = [f"JOB={directory}", f'STATE="$JOB/{STATE_DIR}"', f"mkdir -p {folders}"]
    if slurm:
        lines.append('echo "${SLURM_JOB_ID:-}" > "$STATE/slurm_job_id"')
    lines.append(f'{STAMP} > "$STATE/started_at"')
    if real:
        if spec.runtime != "cluster" and spec.modules:
            lines += [*MODULE_INIT, *(f"module load {m}" for m in spec.modules)]
        if spec.runtime == "cluster":
            lines += _cluster(spec, directory)
        elif spec.runtime == "apptainer":
            lines.append(_apptainer(spec, directory))
        elif spec.runtime == "enroot":
            lines += _enroot(spec, directory)
        else:
            lines.append(_docker(spec, directory))
    else:
        lines.append(f"sleep {spec.stub_seconds}")
    lines += [
        "rc=$?",
        'echo "$rc" > "$STATE/exit_code"',
        f'{STAMP} > "$STATE/finished_at"',
        "# The runner exits 0 for a completed result and 2 for a failed calculation; both mean it",
        "# finished and wrote output/result.json, which the workbench reads.",
        'if [ "$rc" -eq 0 ] || [ "$rc" -eq 2 ]; then exit 0; fi',
        'exit "$rc"',
    ]
    return lines


def resource_directives(slurm: SlurmConfig, cpus: int, gpus: int) -> list[str]:
    """The #SBATCH lines that ask for a job's CPUs, time, memory, partition, account and
    GPUs."""
    lines = [f"#SBATCH --cpus-per-task={cpus}", f"#SBATCH --time={slurm.time_limit}"]
    if slurm.mem_per_job:
        lines.append(f"#SBATCH --mem={slurm.mem_per_job}")
    if slurm.partition:
        lines.append(f"#SBATCH --partition={slurm.partition}")
    if slurm.account:
        lines.append(f"#SBATCH --account={slurm.account}")
    if gpus:
        kind = f"{slurm.gpu_type}:" if slurm.gpu_type else ""
        lines.append(f"#SBATCH --gres=gpu:{kind}{gpus}")
    return lines


def slurm_script(spec: RunSpec, slurm: SlurmConfig, *, begin_seconds: int | None, gpus: int,
                 version: str) -> str:
    _check(spec, slurm, version)
    if not isinstance(gpus, int) or not isinstance(begin_seconds or 0, int):
        raise UnsafeCommand("gpus and begin_seconds must be whole numbers")
    directory = job_dir(spec.root, spec.job_id)
    header = ["#!/bin/bash",
              f"#SBATCH --job-name={job_name(spec.job_id)}",
              f"#SBATCH --output={directory}/{STATE_DIR}/slurm-%j.out",
              f"#SBATCH --chdir={directory}",
              "#SBATCH --nodes=1",
              "#SBATCH --ntasks=1",
              # Slurm requeues a job after a node failure or preemption by default on many
              # clusters, which would run it a second time in the same folder over the first
              # run's output; the workbench reports such a job as failed with Slurm's reason
              # and lets the researcher re-run it (docs/decisions.md).
              "#SBATCH --no-requeue",
              *resource_directives(slurm, spec.cpus, gpus)]
    if begin_seconds:
        # Relative, so the cluster's time zone does not matter (sbatch --begin "now+count").
        header.append(f"#SBATCH --begin=now+{begin_seconds}")
    if slurm.mail is not None:
        header.append(f"#SBATCH --mail-type={','.join(slurm.mail.types)}")
        header.append(f"#SBATCH --mail-user={slurm.mail.user}")
    header += [f"#SBATCH {d}" for d in slurm.extra_directives]
    header.append(f"# Written by Quachem Workbench {version} for job {spec.job_id}.")
    return "\n".join([*header, *_body(spec, slurm=True)]) + "\n"


def workstation_script(spec: RunSpec, *, version: str) -> str:
    _check(spec, None, version)
    header = ["#!/bin/sh", f"# Written by Quachem Workbench {version} for job {spec.job_id}."]
    return "\n".join([*header, *_body(spec, slurm=False)]) + "\n"


def ws_helper() -> str:
    return (resources.files("qchem_workbench.remote") / "scripts" / "qcw-ws.sh").read_text(
        encoding="utf-8")
