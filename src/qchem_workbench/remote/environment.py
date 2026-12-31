"""The host's own Python and PySCF for targets with runtime "cluster" (docs/decisions.md,
"Cluster software on Slurm").

The environment check runs one bash login command over the interactive login. It reports the
home folder, the module system (Lmod or Environment Modules), the python and scipy-stack
modules, the system's python3, whether pip is set up for a site wheel collection, and whether
the target's environment exists. When it does, the check loads the target's modules, activates
the environment and reports its Python version and the versions of the packages the runner
uses. The facts are kept in environment.json in the target's folder, so a job can be submitted
over the automation host while the interactive login is closed.

From the facts, propose_setup() writes the commands that set up ~/quachem/env: the newest
python module from 3.12 up for which the site's wheel collection has every package the setup
installs (avail_wheels lists each wheel's Python tag; a university cluster's newest python, 3.14,
had no dftd4 wheel), with scipy-stack where the site has it, a venv, and pip install
from the site's wheel collection (--no-index) or from PyPI, where the packages with compiled code
must come as wheels (COMPILED), so nothing is compiled on the cluster; geometric and
basis-set-exchange are pure Python, and pip builds geometric from its source archive.
EnvironmentService runs those commands over the interactive login in the background and keeps
their output for the interface and the command line.

A target whose setting setup is "uv" gets other commands (propose_uv_setup): they download a
pinned uv release and check its SHA-256, let uv put its own Python in ~/quachem/python, and
install the engine image's core locks (build.lock, requirements.lock, sent with the runner)
into ~/quachem/env with every hash checked, so the cluster runs the image's PySCF and its
versions. No module is loaded. The setup needs the login node to reach github.com and
pypi.org, which the environment check tries, and installs the CPU packages only.

A target whose setting setup is "module" loads a module that the cluster's operators installed
for every user (cluster-module/README.md), and the workbench sets up nothing. The check lists
the quachem-engine modules and loads the newest, so a cluster's setup can propose it.
"""

import json
import logging
import re
import shlex
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from datetime import datetime
from typing import Literal

from ..core.bundle import EngineEnvironment
from ..jobs.targets import TargetConfig
from ..runner.envcheck import FLOORS, GPU_FLOORS, PYTHON_FLOOR, problems, version_tuple
from ..storage.files import replace_text
from ..storage.folders import utc_now
from .jobscript import NO_MODULE_COMMAND

log = logging.getLogger("qchem_workbench.remote.environment")

STATE_FILE = "environment.json"
MANAGED_ENV = "quachem/env"  # relative to the home folder
CHECK_TIMEOUT_SECONDS = 120.0  # provisional: a module load on a busy login node can be slow
SETUP_IDLE_SECONDS = 600.0  # provisional: pip can be silent while it resolves
MAX_OUTPUT_LINES = 400
# The distributions the environment check reports, by the names pip installs them under.
PACKAGES = ("pyscf", "gpu4pyscf", "gpu4pyscf-cuda12x", "cupy", "cupy-cuda12x", "geometric",
            "pyscf-dispersion", "dftd4", "pydantic", "basis-set-exchange", "numpy", "scipy",
            "h5py", "pyscf-properties")
CORE_PACKAGES = ("pyscf", "geometric", "pyscf-dispersion", "pydantic", "basis-set-exchange")
WHEELHOUSE_EXTRA = ("dftd4",)  # a site wheel; on PyPI dftd4 has no wheels
GPU_WHEELHOUSE = ("gpu4pyscf", "cupy")
GPU_PYPI = ("gpu4pyscf-cuda12x", "cupy-cuda12x")
# The packages with compiled code that pip must take as wheels from PyPI, never building them.
COMPILED = ("pyscf", "pyscf-dispersion", "numpy", "scipy", "h5py", "pydantic-core")
# The filters of the environment check, kept apart so that the tests run them on a university
# cluster's own output (tests/fixtures/cluster-environment). `module -t avail` lists
# "python/3.12(@python/3.12.4)" for an alias and "python/3.12.4" for a module.
PYTHON_MODULE_SED = r"s#^\(python/[0-9][0-9.]*\).*#python_module=\1#p"
STACK_MODULE_SED = r"s#^\(scipy-stack[^ (]*\).*#stack_module=\1#p"
WHEELS_AWK = 'NR > 2 && NF >= 3 {print "wheel=" $1 "=" $2 "=" $3}'
# The compiled packages that pip installs as dependencies; the Python chosen for the setup must
# have their wheels as well.
DEPENDENCIES = ("numpy", "scipy", "h5py", "pydantic-core")
# The packages the environment check asks avail_wheels about.
WHEEL_PACKAGES = CORE_PACKAGES + DEPENDENCIES + WHEELHOUSE_EXTRA + GPU_WHEELHOUSE
# The uv setup. The release and its SHA-256 per machine, from the release's .sha256 files
# (https://github.com/astral-sh/uv/releases/tag/0.13.15); uv is MIT or Apache-2.0
# (docs/decisions.md, "Cluster software on Slurm").
UV_VERSION = "0.13.15"
UV_SHA256 = {
    "x86_64": "0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab",
    "aarch64": "9c7ffc5ef480251577f6388ef1c09b5d717a61df5b23bdbd03ebf63ee9102767",
}
UV_PYTHON = "3.12"  # the engine image's Python; uv picks the newest 3.12 it knows
QUACHEM_FOLDER = "quachem"  # relative to the home folder
UV_GLIBC_FLOOR = (2, 17)  # uv's Linux builds, and the manylinux_2_17 wheels of the core lock
# What the environment check fetches to see whether the login node reaches the uv setup's
# sources; any HTTP answer counts, so a redirect or a 404 still shows the host is reachable.
REACH_URLS = {"github": "https://github.com/astral-sh/uv/releases",
              "pypi": "https://pypi.org/simple/pyscf/"}
REACH_SECONDS = 8  # provisional
# The module that a cluster's operators can install for every user (cluster-module/README.md).
ENGINE_MODULE = "quachem-engine"
ENGINE_MODULE_SED = r"s#^\(quachem-engine/[0-9A-Za-z._-]*[0-9A-Za-z]\).*#\1#p"
_PYTHON_MODULE = re.compile(r"^python/(\d+(?:\.\d+)*)$")
_WORD = re.compile(r"^[A-Za-z0-9_@%+=:,./-]+$")


@dataclass(frozen=True)
class EnvironmentFacts:
    """What the last environment check found."""

    checked_at: datetime
    home: str | None
    module_system: Literal["lmod", "environment-modules"] | None = None
    python_modules: tuple[str, ...] = ()
    stack_modules: tuple[str, ...] = ()
    system_python: str | None = None
    wheelhouse: bool = False
    # The site's wheels of the packages the setup installs, as avail_wheels lists them:
    # (lower-case name with "-", version, Python tag such as "py3" or "cp312").
    wheels: tuple[tuple[str, str, str], ...] = ()
    environment: str | None = None  # the environment that was checked, an absolute path
    environment_exists: bool = False
    python_version: str | None = None
    packages: dict[str, str] = field(default_factory=dict)
    # Why the environment could not be checked, for example a module that did not load.
    problem: str | None = None
    # For the uv setup: `uname -m`, the C library's version, the download command (curl or
    # wget), and whether the login node reached github.com and pypi.org (None: not tried).
    machine: str | None = None
    glibc: str | None = None
    downloader: Literal["curl", "wget"] | None = None
    reaches_github: bool | None = None
    reaches_pypi: bool | None = None
    # The environment's base Python (sys.base_prefix), which shows how ~/quachem/env was made:
    # under ~/quachem/python by the uv setup, elsewhere from a module or the system's python3.
    python_base: str | None = None
    # The quachem-engine modules the cluster lists, oldest first, and what the newest holds. The
    # check loads the newest only for a target that does not use one already.
    engine_modules: tuple[str, ...] = ()
    newest_engine_python: str | None = None
    newest_engine_packages: dict[str, str] = field(default_factory=dict)
    # The shared module whose Python and packages the fields above report (setup "module");
    # None when they report an environment.
    loaded_module: str | None = None

    def to_json(self) -> dict:
        data = asdict(self)
        data["checked_at"] = self.checked_at.isoformat()
        return data

    @classmethod
    def from_json(cls, data: dict) -> "EnvironmentFacts":
        data = dict(data)
        data["checked_at"] = datetime.fromisoformat(data["checked_at"])
        for key in ("python_modules", "stack_modules", "engine_modules"):
            data[key] = tuple(data.get(key, ()))
        data["wheels"] = tuple(tuple(w) for w in data.get("wheels", ()))
        return cls(**data)


def managed_environment(home: str) -> str:
    return f"{home}/{MANAGED_ENV}"


def environment_path(config: TargetConfig, home: str | None) -> str | None:
    """The environment a target's jobs activate: its setting, or ~/quachem/env. A target that
    loads a shared module activates none; the check reports that module's folder."""
    remote = config.remote
    if remote.environment is not None:
        return remote.environment
    return managed_environment(home) if home else None


def used_module(config: TargetConfig) -> str | None:
    """The shared module a target's jobs load in place of an environment, or None."""
    remote = config.remote
    return remote.engine_module if remote.setup == "module" and remote.environment is None \
        else None


def _plain(value: str, what: str) -> str:
    if not _WORD.fullmatch(value):
        raise ValueError(f"{what} {value!r} is not a plain word")
    return value


def _reach_lines() -> list[str]:
    """The lines that say which download command there is and whether each of REACH_URLS
    answers, tried at the same time. curl prints 000 when it reaches nothing; wget exits 4 on
    a network failure and 8 on an HTTP error, which still shows the host answered."""
    curl = [f"  (printf 'reach_{name}=%s\\n' \"$(curl -s -o /dev/null -w '%{{http_code}}' "
            f"--max-time {REACH_SECONDS} {url})\") &" for name, url in REACH_URLS.items()]
    wget = [f"  (wget -q -O /dev/null --timeout={REACH_SECONDS} --tries=1 {url}; "
            f"printf 'reach_{name}=wget%s\\n' \"$?\") &" for name, url in REACH_URLS.items()]
    return ["if command -v curl >/dev/null 2>&1; then", "  echo downloader=curl", *curl,
            "  wait", "elif command -v wget >/dev/null 2>&1; then", "  echo downloader=wget",
            *wget, "  wait", "fi"]


def _reached(value: str | None) -> bool | None:
    if not value:
        return None
    if value.startswith("wget"):
        return value[4:] in ("0", "8")
    return value.isdigit() and value != "000"


def check_command(config: TargetConfig, home_hint: str | None = None) -> str:
    """The bash login command of the environment check."""
    return "bash -lc " + shlex.quote("\n".join(check_lines(config)))


def _probe(python_key: str, package_key: str, *more: str) -> str:
    """A Python program that prints the Python version and the versions of PACKAGES."""
    return "\n".join(["import platform, sys",
                      "from importlib.metadata import PackageNotFoundError, version",
                      f"print('{python_key}=' + platform.python_version())", *more,
                      f"for n in '{' '.join(PACKAGES)}'.split():",
                      "    try:",
                      f"        print('{package_key}=' + n + '=' + version(n))",
                      "    except PackageNotFoundError:",
                      "        pass"])


def _newest_engine_lines() -> list[str]:
    """The lines that load the newest quachem-engine module and report what it holds, so the
    workbench proposes the module only when it works."""
    return ["if [ -n \"${qcw_engine:-}\" ]; then (",
            '  module load "$(printf \'%s\\n\' "$qcw_engine" | tail -n 1)" >/dev/null 2>&1 || '
            "exit 0",
            "  python - <<'QCW_PROBE'", _probe("engine_python", "engine_package"),
            "QCW_PROBE", ") 2>/dev/null; fi"]


def check_lines(config: TargetConfig, *, wheels: bool = True) -> list[str]:
    """The bash lines of the environment check. The environment is the target's setting, or
    ~/quachem/env under the home folder the lines find. A cluster's test job runs the same
    lines on a compute node (remote/cluster_test.py), without the site's wheel list
    (wheels=False), which the login node has already given."""
    remote = config.remote
    modules = [_plain(m, "module") for m in remote.modules]
    env = _plain(remote.environment, "environment") if remote.environment else None
    env_expr = env if env else f'"$HOME/{MANAGED_ENV}"'
    activate = (f'. {env_expr}/bin/activate' if remote.environment_kind == "venv" else
                f'eval "$(conda shell.posix hook)" && conda activate {env_expr}')
    shared = used_module(config)
    if shared is not None:
        modules = [_plain(shared, "module")]
    probe = _probe("env_python", "package", "print('env_base=' + sys.base_prefix)",
                   *(["print('environment=' + sys.prefix)"] if shared else []))
    lines = [
        "# qcw-environment 1",
        "printf 'home=%s\\n' \"$HOME\"",
        "if type module >/dev/null 2>&1; then",
        "  if [ -n \"${LMOD_VERSION:-}\" ]; then echo module_system=lmod; "
        "else echo module_system=environment-modules; fi",
        f"  module -t avail python 2>&1 | sed -n '{PYTHON_MODULE_SED}'",
        f"  module -t avail scipy-stack 2>&1 | sed -n '{STACK_MODULE_SED}'",
        "  qcw_engine=$(module -t avail " + ENGINE_MODULE + " 2>&1 | "
        f"sed -n '{ENGINE_MODULE_SED}' | sort -uV)",
        "  if [ -n \"$qcw_engine\" ]; then printf 'engine_module=%s\\n' $qcw_engine; fi",
        "fi",
        "if command -v python3 >/dev/null 2>&1; then printf 'system_python=%s\\n' "
        "\"$(python3 -c 'import platform; print(platform.python_version())' 2>/dev/null)\"; fi",
        *(["if command -v avail_wheels >/dev/null 2>&1; then echo wheelhouse=avail_wheels; "
           f"avail_wheels {' '.join(WHEEL_PACKAGES)} 2>/dev/null | "
           f"awk '{WHEELS_AWK}'; fi"] if wheels else []),
        "if [ -n \"${PIP_CONFIG_FILE:-}\" ] && grep -qs find-links \"$PIP_CONFIG_FILE\"; then "
        "echo wheelhouse=pip_config; fi",
        "printf 'machine=%s\\n' \"$(uname -m)\"",
        "printf 'glibc=%s\\n' \"$(getconf GNU_LIBC_VERSION 2>/dev/null | awk '{print $2}')\"",
        *_reach_lines(),
        *([f"echo loaded_module={shared}"] if shared else
          [*_newest_engine_lines(), f"printf 'environment=%s\\n' {env_expr}"]),
        "(",
    ]
    if modules:
        lines.append(f"  type module >/dev/null 2>&1 || {{ echo 'problem={NO_MODULE_COMMAND}'; "
                     "exit 0; }")
    for module in modules:
        lines.append(f"  module load {module} >/dev/null 2>&1 || "
                     f"{{ echo 'problem=module {module} could not be loaded'; exit 0; }}")
    lines += [
        "  command -v python >/dev/null 2>&1 || "
        f"{{ echo 'problem=module {shared} has no python command'; exit 0; }}",
        "  echo environment_exists=1",
    ] if shared else [
        f"  if [ -d {env_expr} ]; then echo environment_exists=1; else exit 0; fi",
        f"  {activate} >/dev/null 2>&1 || "
        "{ echo 'problem=the environment could not be activated'; exit 0; }",
    ]
    lines += [
        "  python - <<'QCW_PROBE'",
        probe,
        "QCW_PROBE",
        ")",
    ]
    return lines


def parse_check(stdout: str, checked_at: datetime) -> EnvironmentFacts:
    values: dict[str, list[str]] = {}
    for line in stdout.splitlines():
        key, sep, value = line.partition("=")
        if sep:
            values.setdefault(key.strip(), []).append(value.strip())
    first = lambda key: values.get(key, [None])[0] or None  # noqa: E731

    def packages(key: str) -> dict[str, str]:
        found = (item.partition("=") for item in values.get(key, []))
        return {name: version for name, _, version in found if name and version}

    wheels = []
    for item in values.get("wheel", []):
        parts = item.split("=")
        if len(parts) == 3 and all(parts):
            wheels.append((parts[0].lower().replace("_", "-"), parts[1], parts[2].lower()))
    system = first("module_system")
    downloader = first("downloader")
    return EnvironmentFacts(
        machine=first("machine"), glibc=first("glibc"),
        downloader=downloader if downloader in ("curl", "wget") else None,
        reaches_github=_reached(first("reach_github")),
        reaches_pypi=_reached(first("reach_pypi")), python_base=first("env_base"),
        checked_at=checked_at, home=first("home"),
        module_system=system if system in ("lmod", "environment-modules") else None,
        python_modules=tuple(dict.fromkeys(values.get("python_module", []))),
        stack_modules=tuple(dict.fromkeys(values.get("stack_module", []))),
        system_python=first("system_python"),
        wheelhouse=bool(values.get("wheelhouse")), wheels=tuple(wheels),
        environment=first("environment"),
        environment_exists=first("environment_exists") == "1",
        python_version=first("env_python"), packages=packages("package"),
        problem=first("problem"), loaded_module=first("loaded_module"),
        engine_modules=tuple(dict.fromkeys(values.get("engine_module", []))),
        newest_engine_python=first("engine_python"),
        newest_engine_packages=packages("engine_package"))


def _version_of(module: str) -> tuple[int, ...]:
    match = _PYTHON_MODULE.fullmatch(module)
    return version_tuple(match.group(1)) if match else ()


def newest_python_module(modules: tuple[str, ...]) -> str | None:
    """The python module with the highest version from 3.12 up, or None."""
    usable = [m for m in modules if _version_of(m)[:2] >= PYTHON_FLOOR]
    return max(usable, key=_version_of) if usable else None


def wheels_missing(wheels: tuple[tuple[str, str, str], ...], packages: tuple[str, ...],
                   python: tuple[int, ...]) -> list[str]:
    """The packages that have no wheel for this Python (a py3 wheel, or one tagged cpXY)."""
    tag = f"cp{python[0]}{python[1]}"
    return [name for name in packages
            if not any(w[0] == name and w[2] in ("py3", "py2.py3", tag) for w in wheels)]


def python_module_for_wheels(modules: tuple[str, ...], wheels: tuple[tuple[str, str, str], ...],
                             packages: tuple[str, ...]) -> tuple[str | None, str | None]:
    """(module, None) for the newest python module from 3.12 up whose Python every package has a
    wheel for; without wheel information, the newest module. (None, why) when none fits."""
    usable = sorted((m for m in modules if _version_of(m)[:2] >= PYTHON_FLOOR),
                    key=_version_of, reverse=True)
    if not usable:
        return None, None
    if not wheels:
        return usable[0], None
    for module in usable:
        if not wheels_missing(wheels, packages, _version_of(module)):
            return module, None
    newest = usable[0]
    missing = ", ".join(wheels_missing(wheels, packages, _version_of(newest)))
    return None, (f"The site's wheel collection has no wheels of {missing} for any python "
                  f"module from 3.12 up ({', '.join(usable)}). Ask the cluster's support for "
                  "them, or use an existing environment.")


@dataclass(frozen=True)
class SetupPlan:
    """The commands that set up ~/quachem/env, and the modules jobs then load."""

    modules: tuple[str, ...]
    environment: str
    commands: tuple[str, ...]
    wheelhouse: bool
    gpu: bool
    # Why no commands can be proposed (no Python 3.12 or later); None otherwise.
    problem: str | None = None
    setup: Literal["cluster", "uv", "module"] = "cluster"

    @property
    def text(self) -> str:
        return "\n".join(self.commands)


def wants_gpu(config: TargetConfig, gpus: tuple[str, ...] = ()) -> bool:
    """Whether the target's jobs can get a GPU: a Slurm target that asks for GPUs, or an SSH
    workstation whose probe found them."""
    slurm = config.remote.slurm
    return slurm.gpus_per_job > 0 if slurm is not None else bool(gpus)


def propose_setup(facts: EnvironmentFacts, config: TargetConfig,
                  gpus: tuple[str, ...] = ()) -> SetupPlan:
    """The setup commands for the target, from the environment check."""
    gpu = wants_gpu(config, gpus)
    if used_module(config) is not None:
        return SetupPlan((), "", (), False, gpu, problem=(
            f"Jobs load the cluster's module {used_module(config)}, so there is nothing to set "
            "up."), setup="module")
    if config.remote.setup == "uv":
        return propose_uv_setup(facts, gpu)
    home = facts.home or "$HOME"
    env = managed_environment(home)
    modules: tuple[str, ...] = ()
    if facts.module_system is not None and facts.python_modules:
        # The design's setup installs dftd4 from a wheel collection, so the chosen Python must
        # have its wheel too, although the runner itself needs only pyscf-dispersion's D4.
        needed = (CORE_PACKAGES + WHEELHOUSE_EXTRA + DEPENDENCIES
                  + (GPU_WHEELHOUSE if gpu else ()))
        python, why = (python_module_for_wheels(facts.python_modules, facts.wheels, needed)
                       if facts.wheelhouse else
                       (newest_python_module(facts.python_modules), None))
        if why is not None:
            return SetupPlan((), env, (), facts.wheelhouse, gpu, problem=why)
        if python is None:
            found = ", ".join(facts.python_modules)
            return SetupPlan((), env, (), facts.wheelhouse, gpu, problem=(
                f"The cluster's python modules ({found}) are all older than Python "
                f"{'.'.join(map(str, PYTHON_FLOOR))}, which the runner needs. Ask the "
                "cluster's support for a newer python module."))
        modules = (python, *(("scipy-stack",) if facts.stack_modules else ()))
    elif version_tuple(facts.system_python or "")[:2] < PYTHON_FLOOR:
        found = (f"its python3 is {facts.system_python}" if facts.system_python
                 else "it has no python3")
        return SetupPlan((), env, (), facts.wheelhouse, gpu, problem=(
            f"The host has no python module, and {found}. The runner needs Python "
            f"{'.'.join(map(str, PYTHON_FLOOR))} or later; load one with the target's modules "
            "and use an existing environment, or ask the host's support."))
    commands = [f"module load {' '.join(modules)}"] if modules else []
    commands += [f"python3 -m venv --clear {env}", f"source {env}/bin/activate"]
    if facts.wheelhouse:
        python_version = _version_of(modules[0]) if modules else ()
        extra = tuple(name for name in WHEELHOUSE_EXTRA
                      if not facts.wheels or not python_version
                      or not wheels_missing(facts.wheels, (name,), python_version))
        commands.append("pip install --no-index " + " ".join(CORE_PACKAGES + extra))
        if gpu:
            commands.append("pip install --no-index " + " ".join(GPU_WHEELHOUSE))
    else:
        commands.append("python -m pip install --upgrade pip")
        commands.append(f"pip install --only-binary={','.join(COMPILED)} "
                        + " ".join(CORE_PACKAGES))
        if gpu:
            commands.append("pip install --only-binary=:all: " + " ".join(GPU_PYPI))
    return SetupPlan(modules, env, tuple(commands), facts.wheelhouse, gpu)


def propose_uv_setup(facts: EnvironmentFacts, gpu: bool) -> SetupPlan:
    """The uv setup's commands, or the reason the host cannot take them. The lock files are in
    the runner's folder, which the workbench copies there before the setup runs."""
    from .runner_files import lock_path

    home = facts.home or "$HOME"
    env = managed_environment(home)

    def refused(why: str) -> SetupPlan:
        return SetupPlan((), env, (), False, gpu, problem=why, setup="uv")

    if gpu:
        return refused("The uv setup installs the CPU packages only for now. For GPU jobs, use "
                       "the cluster's packages or an environment of your own.")
    if facts.machine not in UV_SHA256:
        return refused(f"The uv setup runs on x86_64 and aarch64 Linux, and this host reports "
                       f"{facts.machine or 'no machine type'}.")
    if facts.glibc and version_tuple(facts.glibc)[:2] < UV_GLIBC_FLOOR:
        return refused(f"The uv setup needs glibc {'.'.join(map(str, UV_GLIBC_FLOOR))} or "
                       f"later, and this host has {facts.glibc}. Use the cluster's packages.")
    if facts.downloader is None:
        return refused("The uv setup downloads uv with curl or wget, and the host has neither.")
    unreachable = [host for host, reached in (("github.com", facts.reaches_github),
                                              ("pypi.org", facts.reaches_pypi))
                   if reached is False]
    if unreachable:
        return refused(f"The login node could not reach {' or '.join(unreachable)}, which the "
                       "uv setup downloads from. Use the cluster's packages, or ask the "
                       "cluster's support whether the login node can reach them.")
    folder = f"{home}/{QUACHEM_FOLDER}"
    archive = f"uv-{facts.machine}-unknown-linux-gnu.tar.gz"
    url = f"https://github.com/astral-sh/uv/releases/download/{UV_VERSION}/{archive}"
    fetch = (f"curl -fsSL -o {folder}/bin/{archive} {url}" if facts.downloader == "curl" else
             f"wget -q -O {folder}/bin/{archive} {url}")
    uv = f"{folder}/bin/uv"
    commands = (
        f"mkdir -p {folder}/bin",
        fetch,
        f"echo '{UV_SHA256[facts.machine]}  {folder}/bin/{archive}' | sha256sum -c -",
        f"tar -xzf {folder}/bin/{archive} -C {folder}/bin --strip-components=1",
        f"rm {folder}/bin/{archive}",
        f"export UV_PYTHON_INSTALL_DIR={folder}/python UV_CACHE_DIR={folder}/cache "
        "UV_NO_CONFIG=1",
        f"{uv} venv --managed-python --python {UV_PYTHON} --clear {env}",
        f"{uv} pip install --python {env} --require-hashes --no-deps "
        f"-r {lock_path(home, 'build.lock')}",
        f"{uv} pip install --python {env} --require-hashes --no-deps --no-build-isolation "
        f"-r {lock_path(home, 'requirements.lock')}",
        f"{uv} cache clean",
    )
    return SetupPlan((), env, commands, False, gpu, setup="uv")


def made_by_uv(facts: EnvironmentFacts) -> bool:
    """Whether the checked environment's Python is one the uv setup put in ~/quachem/python."""
    if not facts.home or not facts.python_base:
        return False
    return facts.python_base.startswith(f"{facts.home}/{QUACHEM_FOLDER}/python/")


def setup_command(plan: SetupPlan) -> str:
    """The plan's commands as one bash login command that stops at the first failure and
    prints each command before it runs, with standard error in the output."""
    lines = ["exec 2>&1", "set -e"]
    for command in plan.commands:
        lines.append(f"printf '%s\\n' {shlex.quote('$ ' + command)}")
        lines.append(command)
    return "bash -lc " + shlex.quote("\n".join(lines))


Readiness = Literal["unchecked", "ready", "not_set_up", "problem"]


@dataclass(frozen=True)
class EnvironmentStatus:
    """The target's environment as the interface and the command line show it."""

    state: Readiness
    message: str
    facts: EnvironmentFacts | None
    plan: SetupPlan | None
    # What the environment's versions cannot run, in plain sentences (core/engine_features.py,
    # and r2SCAN-3c on the GPU without the engine image's gcp patch).
    limits: tuple[str, ...] = ()


def status(config: TargetConfig, facts: EnvironmentFacts | None,
           gpus: tuple[str, ...] = ()) -> EnvironmentStatus:
    """Whether the target's environment can run jobs, in one plain sentence."""
    if facts is None:
        return EnvironmentStatus("unchecked", "The workbench checks the cluster's Python and "
                                 "PySCF when you connect.", None, None)
    shared = used_module(config)
    if facts.loaded_module != shared:
        # The last check looked at the other kind of setup.
        what = f"the module {shared}" if shared else "the environment"
        return EnvironmentStatus("unchecked", f"The workbench has not checked {what} yet.",
                                 facts, None)
    plan = (propose_setup(facts, config, gpus)
            if config.remote.environment is None and shared is None else None)
    env = facts.environment or environment_path(config, facts.home) or "the environment"
    if facts.problem is not None:
        return EnvironmentStatus("problem", f"The cluster's PySCF could not be loaded: "
                                 f"{facts.problem}.", facts, plan)
    if not facts.environment_exists:
        return EnvironmentStatus("not_set_up", f"{env} does not exist yet.", facts, plan)
    if shared and not (facts.environment and _WORD.fullmatch(facts.environment)):
        return EnvironmentStatus("problem", f"The Python of module {shared} is in a folder "
                                 "whose name has characters a job script cannot use.", facts,
                                 None)
    managed = config.remote.environment is None and shared is None
    uv = managed and config.remote.setup == "uv"
    if managed and facts.python_base and made_by_uv(facts) != uv:
        made, wanted = (("with uv", "the cluster's packages") if not uv else
                        ("from the cluster's packages", "uv"))
        return EnvironmentStatus("not_set_up", f"{env} was made {made}. Set it up again to "
                                 f"use {wanted}.", facts, plan)
    python = version_tuple(facts.python_version or "0")
    lookup = facts.packages.get
    code, message = problems(python=python, lookup=lookup, gpu=wants_gpu(config, gpus))
    if code:
        return EnvironmentStatus("problem", message, facts, plan)
    gpu4pyscf = lookup("gpu4pyscf") or lookup("gpu4pyscf-cuda12x")
    text = (f"Ready: uv environment, Python {facts.python_version}, PySCF {lookup('pyscf')}"
            if uv else
            f"Ready: {shared}, Python {facts.python_version}, PySCF {lookup('pyscf')}"
            if shared else f"Ready: cluster software, PySCF {lookup('pyscf')}")
    if gpu4pyscf:
        text += f", GPU4PySCF {gpu4pyscf}"
    return EnvironmentStatus("ready", text + ".", facts, plan,
                             limits=environment_limits(facts.packages, wants_gpu(config, gpus)))


def newest_engine_problem(facts: EnvironmentFacts, *, gpu: bool) -> str | None:
    """Why the cluster's newest quachem-engine module cannot run jobs; None when it can."""
    module = facts.engine_modules[-1]
    if facts.newest_engine_python is None:
        return f"The module {module} could not be loaded."
    return problems(python=version_tuple(facts.newest_engine_python),
                    lookup=facts.newest_engine_packages.get, gpu=gpu)[1] or None


def environment_limits(packages: dict[str, str], gpu: bool) -> tuple[str, ...]:
    """What a ready environment cannot run, in plain sentences."""
    from ..core.engine_features import missing_features, what_it_has
    from ..core.methods import METHODS, gpu_patch_missing

    limits = [f"{f.message}; {what_it_has(f, packages)}." for f in missing_features(packages)]
    if gpu:
        limits.append(gpu_patch_missing(METHODS["r2scan-3c"]) + ".")
    return tuple(limits)


def floors_text() -> str:
    """The version floors in one line, for messages and the docs."""
    items = [f"Python {'.'.join(map(str, PYTHON_FLOOR))}"]
    items += [f"{name} {floor}" for name, floor in FLOORS.items()]
    items += [f"{names[0]} {floor} (GPU jobs)" for names, floor in GPU_FLOORS.items()]
    return ", ".join(items)


# The record kept per target --------------------------------------------------------------

def load_facts(hub, name: str) -> EnvironmentFacts | None:
    path = hub.target_dir(name) / STATE_FILE
    try:
        return EnvironmentFacts.from_json(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return None
    except (ValueError, KeyError, TypeError) as exc:
        log.warning("the environment record of target %s cannot be read: %s", name, exc)
        return None


def save_facts(hub, name: str, facts: EnvironmentFacts) -> None:
    folder = hub.target_dir(name)
    folder.mkdir(parents=True, exist_ok=True)
    replace_text(folder / STATE_FILE, json.dumps(facts.to_json(), indent=2))


def remote_home(hub, name: str) -> str:
    """The home folder the last environment check found. EngineUnavailable before any check."""
    from ..executors.base import EngineUnavailable

    facts = load_facts(hub, name)
    if facts is None or not facts.home:
        raise EngineUnavailable(f"The workbench has not checked {hub.config(name).remote.host} "
                                "yet. Connect once from the workbench window.")
    return facts.home


def environment_reference(hub, name: str) -> EngineEnvironment:
    """The environment a new job of the target names in its bundle. EngineUnavailable (with
    what to do) when the environment has not been checked or is not ready."""
    from ..executors.base import EngineUnavailable

    config = hub.config(name)
    facts = load_facts(hub, name)
    gpus = hub.facts(name).gpus if hub.facts(name) is not None else ()
    current = status(config, facts, gpus)
    if current.state != "ready":
        hint = (f" Set it up on the target's page, or with qcw targets setup-env {name}."
                if current.state == "not_set_up" else
                " Connect so the workbench can check it." if current.state == "unchecked"
                else "")
        raise EngineUnavailable(current.message + hint)
    shared = used_module(config)
    if shared is not None:
        return EngineEnvironment(modules=(shared,), path=facts.environment, kind="module",
                                 setup="module")
    return EngineEnvironment(modules=config.remote.modules,
                             path=environment_path(config, facts.home),
                             kind=config.remote.environment_kind,
                             setup=("own" if config.remote.environment is not None
                                    else config.remote.setup))


# Running the check and the setup ---------------------------------------------------------

@dataclass(frozen=True)
class SetupRun:
    state: Literal["idle", "running", "succeeded", "failed"] = "idle"
    commands: tuple[str, ...] = ()
    output: tuple[str, ...] = ()
    started_at: datetime | None = None
    finished_at: datetime | None = None
    exit_status: int | None = None
    message: str = ""


class _Lines:
    """A sink for the setup's output that keeps its last lines."""

    def __init__(self, changed: Callable[[tuple[str, ...]], None]):
        self._buffer = b""
        self.lines: list[str] = []
        self._changed = changed

    def write(self, data: bytes) -> int:
        self._buffer += data
        *done, self._buffer = self._buffer.split(b"\n")
        if done:
            self.lines += [d.decode("utf-8", "replace").rstrip("\r") for d in done]
            self.lines = self.lines[-MAX_OUTPUT_LINES:]
            self._changed(tuple(self.lines))
        return len(data)

    def flush(self) -> None:
        if self._buffer:
            self.lines.append(self._buffer.decode("utf-8", "replace"))
            self._buffer = b""
            self._changed(tuple(self.lines[-MAX_OUTPUT_LINES:]))


class SetupRunning(Exception):
    """A setup of this target's environment is already running."""


class EnvironmentService:
    """Checks targets' environments and runs their setup, over the interactive login only.
    on_setup(name, plan) is called after a successful setup, so the service can save the
    modules the setup chose in the target's settings."""

    def __init__(self, hub, *, clock: Callable[[], datetime] = utc_now,
                 on_setup: Callable[[str, SetupPlan], None] | None = None):
        self.hub = hub
        self._clock = clock
        self._on_setup = on_setup
        self._runs: dict[str, SetupRun] = {}
        self._lock = threading.Lock()

    def facts(self, name: str) -> EnvironmentFacts | None:
        return load_facts(self.hub, name)

    def status(self, name: str) -> EnvironmentStatus:
        config = self.hub.config(name)
        link = self.hub.facts(name)
        return status(config, self.facts(name), link.gpus if link is not None else ())

    def run_state(self, name: str) -> SetupRun:
        with self._lock:
            return self._runs.get(name, SetupRun())

    def check(self, name: str) -> EnvironmentFacts:
        """Run the environment check over the interactive login and keep its facts."""
        config = self.hub.config(name)
        result = self.hub.run(name, check_command(config), agent=False,
                              timeout=CHECK_TIMEOUT_SECONDS, interactive_only=True)
        facts = parse_check(result.text, self._clock())
        if facts.home is None:
            raise RuntimeError(f"the environment check on {config.remote.host} did not answer "
                               f"(exit {result.exit_status}): {result.stderr.strip()}")
        save_facts(self.hub, name, facts)
        self.hub.announce(name)
        return facts

    def plan(self, name: str) -> SetupPlan:
        facts = self.facts(name) or self.check(name)
        link = self.hub.facts(name)
        return propose_setup(facts, self.hub.config(name), link.gpus if link else ())

    def start_setup(self, name: str) -> SetupRun:
        """Run the proposed setup commands in the background; the run's output grows as they
        print. Refused while a setup of the target runs."""
        if not self.hub.interactive_open(name):
            from .hub import NotConnected

            raise NotConnected(f"Connect to {self.hub.config(name).remote.host} first; the "
                               "setup runs over your login.")
        plan = self.plan(name)
        if plan.problem is not None:
            raise ValueError(plan.problem)
        with self._lock:
            if self._runs.get(name, SetupRun()).state == "running":
                raise SetupRunning(f"the environment of target {name} is being set up")
            run = SetupRun("running", plan.commands, (), self._clock())
            self._runs[name] = run
        threading.Thread(target=self._setup, args=(name, plan), daemon=True,
                         name=f"qcw-env-setup-{name}").start()
        self.hub.announce(name)
        return run

    def _update(self, name: str, **changes) -> None:
        with self._lock:
            self._runs[name] = replace(self._runs.get(name, SetupRun()), **changes)
        self.hub.announce(name)

    def _setup(self, name: str, plan: SetupPlan) -> None:
        sink = _Lines(lambda lines: self._update(name, output=lines))
        try:
            if plan.setup == "uv":
                # The commands install the lock files that travel with the runner.
                from .runner_files import ensure_runner

                ensure_runner(self.hub, name, remote_home(self.hub, name))
            result = self.hub.stream(name, setup_command(plan), sink, agent=False,
                                     idle_seconds=SETUP_IDLE_SECONDS, max_bytes=64 * 2**20)
            sink.flush()
            if result.exit_status != 0:
                self._update(name, state="failed", finished_at=self._clock(),
                             exit_status=result.exit_status,
                             message=f"A setup command failed (exit {result.exit_status}); "
                                     "its output is above.")
                return
            if self._on_setup is not None:
                self._on_setup(name, plan)
            facts = self.check(name)
            current = status(self.hub.config(name), facts)
            self._update(name, state="succeeded", finished_at=self._clock(), exit_status=0,
                         message=current.message)
        except Exception as exc:  # the run's state reports every failure
            log.warning("the environment setup of target %s failed: %s", name, exc)
            sink.flush()
            self._update(name, state="failed", finished_at=self._clock(),
                         message=f"The setup stopped: {exc}")
