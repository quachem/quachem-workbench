"""Helpers shared by test modules: the command line's canned executor and its inputs. Test
modules import them as `from helpers import ...`; tests/ is on the import path because
pytest puts the folder of the root conftest.py there."""

import hashlib
import json
import re
import threading
import time
from pathlib import Path

from typer.testing import CliRunner

from qchem_workbench.core.bundle import OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from qchem_workbench.core.calculation import Task
from qchem_workbench.core.gpu import GpuProbe
from qchem_workbench.core.result import (
    ExcitedState,
    ExcitedStates,
    Failure,
    OrbitalPair,
    Result,
    write_result,
)
from qchem_workbench.executors.base import ExecutionState, SubmissionFailed
from qchem_workbench.executors.stub import RUN_SECONDS_ENV

EXAMPLE = Path(__file__).parents[1] / "examples" / "water-opt-freq.toml"
runner = CliRunner()

_ANSI_ESCAPE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_BOX_DRAWING = re.compile(r"[\u2500-\u257f]")


def plain_text(output: str) -> str:
    """Command-line output as plain words separated by single spaces. Typer renders help through
    Rich, which wraps lines at the terminal's width, draws panels with box-drawing characters and,
    where it detects CI (GITHUB_ACTIONS, FORCE_COLOR), adds ANSI styles inside words such as
    option names; this removes all three so a test can look for a sentence on any terminal."""
    return " ".join(_BOX_DRAWING.sub(" ", _ANSI_ESCAPE.sub("", output)).split())


class CannedExecutor:
    """Writes a canned result into each bundle instead of starting a container."""

    def __init__(self, template: Result, fail_names=(), refuse_names=(), no_device_names=(),
                 raises=None, corrupt_names=()):
        self.template, self.fail_names, self.bundles = template, set(fail_names), []
        self.refuse_names, self.no_device_names = set(refuse_names), set(no_device_names)
        self.raises, self.corrupt_names = raises or {}, set(corrupt_names)

    probe = GpuProbe(None, "CUDARuntimeError: no CUDA-capable device is detected")

    def image_reference(self):
        return EngineImage(reference="qcw-engine:test", digest="sha256:" + "e" * 64)

    def probe_gpu(self):
        return self.probe

    def run_to_completion(self, bundle_dir, poll_seconds=2.0):
        bundle = JobBundle.read(bundle_dir)
        self.bundles.append(bundle)
        if bundle.molecule.name in self.refuse_names:
            raise SubmissionFailed("docker run failed: no such runtime")
        if bundle.molecule.name in self.raises:
            raise self.raises[bundle.molecule.name]
        if bundle.molecule.name in self.corrupt_names:
            (bundle_dir / OUTPUT_DIR).mkdir()
            (bundle_dir / OUTPUT_DIR / RESULT_FILE).write_text("{not json", encoding="utf-8")
            return ExecutionState.COMPLETED
        data = self.template.model_dump()
        data["job_id"] = bundle.job_id
        if bundle.molecule.name in self.fail_names:
            data.update(status="failed", vibrations=None, thermochemistry=None,
                        failure=Failure(reason="scf_not_converged", message="SCF did not "
                                        "converge in 100 cycles.").model_dump())
        if bundle.molecule.name in self.no_device_names:
            data["provenance"]["device"] = None
        (bundle_dir / OUTPUT_DIR).mkdir()
        write_result(bundle_dir / OUTPUT_DIR / RESULT_FILE, Result.model_validate(data))
        return ExecutionState.COMPLETED



WATER_BLOCK = "3\nwater\nO 0 0 0.1173\nH 0 0.7572 -0.4692\nH 0 -0.7572 -0.4692"

# Hydrogen (2 atoms) and water (3 atoms): with max_atoms = 2 only water is above the limit.
SMALL_AND_LARGE_INPUT = (
    '[calculation]\ntask = "single-point"\nmethod = "hf"\nbasis = "def2-svp"\ndevice = "cpu"\n'
    '[[molecule]]\nname = "hydrogen"\nxyz = """\n2\nhydrogen\nH 0 0 0\nH 0 0 0.74\n"""\n'
    f'[[molecule]]\nname = "water"\nxyz = """\n{WATER_BLOCK}\n"""\n')


def small_and_large_input(tmp_path) -> Path:
    path = tmp_path / "small-and-large.toml"
    path.write_text(SMALL_AND_LARGE_INPUT, encoding="utf-8")
    return path


def two_molecule_input(tmp_path, second="two") -> Path:
    path = tmp_path / "two.toml"
    path.write_text(
        '[calculation]\ntask = "opt"\n'
        f'[[molecule]]\nname = "one"\nxyz = """\n{WATER_BLOCK}\n"""\n'
        f'[[molecule]]\nname = "{second}"\nxyz = """\n{WATER_BLOCK}\n"""\n', encoding="utf-8")
    return path


# The demo service's stub run time in interrupt_a_real_qcw_run: far longer than any delay
# between the submission and the signal, and the cancel ends the job long before it.
STUB_RUN_SECONDS = 600


def interrupt_a_real_qcw_run(tmp_path, send_signal) -> tuple[int, list[str]]:
    """Start a real demo service on a data folder in tmp_path, start the real `qcw run` entry
    point against it on the stub target, call send_signal(process) once the job is submitted,
    and return the exit code of `qcw run` and the states of the service's jobs. The service is
    stopped afterwards. Its stub jobs run for STUB_RUN_SECONDS, so the job is still running
    when the signal arrives however loaded the machine is."""
    import json
    import os
    import subprocess
    import sys
    import time

    env = {**os.environ, "QCW_HOME": str(tmp_path / "home"), "PYTHONUTF8": "1",
           RUN_SECONDS_ENV: str(STUB_RUN_SECONDS)}
    qcw = [sys.executable, "-m", "qchem_workbench.cli.main"]
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if sys.platform == "win32" else 0
    subprocess.run([*qcw, "service", "start", "--demo", "--json"], env=env, check=True,
                   capture_output=True, timeout=120)
    try:
        child = subprocess.Popen(
            [*qcw, "run", str(EXAMPLE), "--out", str(tmp_path / "project"), "--target", "stub"],
            env=env, creationflags=flags, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True)
        try:
            for line in child.stderr:  # "qcw: submitted 1 job(s) ..." comes before the wait
                if "submitted" in line:
                    break
            time.sleep(1.0)  # let the command reach its wait
            send_signal(child)
            child.communicate(timeout=60)
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
        listing = subprocess.run([*qcw, "jobs", "list", "--json"], env=env, capture_output=True,
                                 text=True, timeout=60)
        return child.returncode, [j["state"] for j in json.loads(listing.stdout)["jobs"]]
    finally:
        subprocess.run([*qcw, "service", "stop", "--json"], env=env, capture_output=True,
                       timeout=120)


class WatcherStopped(BaseException):
    """Ends an image-build watcher's thread at the end of a test, the way a stopping service
    does: a BaseException, so the provisioner leaves its record as it is."""


class SteppedWait:
    """An image-build watcher's pause (ImageProvisioner's `wait`) that the test drives. The
    watcher's thread stops in each pause until the test calls step(), which lets it make one
    check and returns once it pauses again or its thread ends. Nothing then runs beside the
    test: the test moves the clock itself, between checks, and the order of the watcher's
    checks and the job manager's passes is the order the test writes, on a fast or a slow
    machine. LIMIT_SECONDS only turns a watcher that never pauses into a failure."""

    LIMIT_SECONDS = 60.0

    def __init__(self):
        self._cond = threading.Condition()
        self._pauses = 0  # pauses the watcher has entered
        self._released = 0  # pauses the test has ended
        self._closed = False
        self._thread: threading.Thread | None = None

    def __call__(self, seconds: float) -> None:
        with self._cond:
            self._thread = threading.current_thread()
            self._pauses += 1
            pause = self._pauses
            self._cond.notify_all()
            self._cond.wait_for(lambda: self._released >= pause or self._closed)
            if self._closed:
                raise WatcherStopped()

    def _ended(self) -> bool:
        return self._thread is not None and not self._thread.is_alive()

    def _wait_until(self, condition, what: str, *, or_ended: bool) -> None:
        deadline = time.monotonic() + self.LIMIT_SECONDS
        with self._cond:
            while not condition() and not (or_ended and self._ended()):
                if time.monotonic() >= deadline:
                    raise AssertionError(f"the image-build watcher {what} within "
                                         f"{self.LIMIT_SECONDS:g} s")
                self._cond.wait(0.05)  # wakes at once on a pause; the timeout sees a thread end

    def _pending(self) -> bool:
        return self._pauses > self._released

    def paused(self) -> None:
        """Wait until a watcher is in a pause: after start(), its first one, which follows the
        upload and the submission of the build."""
        self._wait_until(self._pending, "did not pause", or_ended=False)

    def step(self) -> None:
        """Let the watcher make one check, and return once it pauses again or its thread ended
        (at once when it has already ended)."""
        self._wait_until(self._pending, "did not pause", or_ended=True)
        with self._cond:
            if not self._pending():
                return  # the thread ended
            self._released = after = self._pauses
            self._cond.notify_all()
        self._wait_until(lambda: self._pauses > after, "did not pause again", or_ended=True)

    def close(self) -> None:
        """End the watcher's thread: a pause raises WatcherStopped, and the thread is joined, so
        no watcher outlives its test, even one that failed in the middle of a build."""
        with self._cond:
            self._closed = True
            self._cond.notify_all()
            thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(self.LIMIT_SECONDS)
            if thread.is_alive():
                raise AssertionError(f"the image-build watcher did not stop within "
                                     f"{self.LIMIT_SECONDS:g} s")


# A finished job set of three C2H4O isomers --------------------------------------------------

ISOMER_FIXTURE = Path(__file__).parent / "fixtures" / "isomer-comparison.json"

# Stand-in IR modes (cm-1, km/mol): acetaldehyde's strongest band near 1750 and vinyl alcohol's
# near 3650, where their measured spectra have them; the values are test data.
ISOMER_MODES = {"acetaldehyde": ((1750.0, 150.0), (2900.0, 40.0)),
                "vinyl alcohol": ((1650.0, 60.0), (3650.0, 120.0)),
                "oxirane": ((870.0, 80.0), (3050.0, 30.0))}


def isomer_inputs(case: str) -> dict[str, dict]:
    """The inputs of one case of the shared comparison fixture, by job name."""
    cases = json.loads(ISOMER_FIXTURE.read_text("utf-8"))["cases"]
    return {i["name"]: i for i in next(c for c in cases if c["name"] == case)["inputs"]}


def finished_isomer_set(env, completed_result, jobs, case="three C2H4O isomers"):
    """Finish each of `jobs` (acetaldehyde, vinyl alcohol and oxirane, as submitted) with the
    fixture case's energies, the stand-in modes above and a stand-in C2H4O structure: seven
    atoms 1.5 Å apart on a line. Returns the jobs."""
    from qchem_workbench.core.molecule import Molecule
    from qchem_workbench.core.result import Vibrations

    inputs = isomer_inputs(case)
    structure = Molecule(elements=("C", "C", "O", "H", "H", "H", "H"),
                         coordinates_angstrom=tuple((1.5 * i, 0.0, 0.0) for i in range(7)))
    gradient = completed_result.vibrations.residual_gradient.model_copy(
        update={"gradient_hartree_per_bohr": tuple((0.0, 0.0, 0.0) for _ in range(7))})
    for job in jobs:  # the local target runs one job at a time
        env.tick()
        values, modes = inputs[job["name"]], ISOMER_MODES[job["name"]]
        thermo = completed_result.thermochemistry.model_copy(update={
            "gibbs_hartree": values["gibbs_hartree"], "zpe_hartree": values["zpe_hartree"],
            "enthalpy_hartree": values["enthalpy_hartree"]})
        env.executor.finish(job["job_id"], completed_result.model_copy(update={
            "energy_hartree": values["energy_hartree"], "final_molecule": structure,
            "vibrations": Vibrations(frequencies_cm1=tuple(f for f, _ in modes),
                                     ir_intensities_km_mol=tuple(i for _, i in modes),
                                     residual_gradient=gradient),
            "thermochemistry": thermo}))
    env.tick()
    return jobs


# A launcher for a real service that reports another code folder, as a service started from a
# removed worktree or another install does. It replaces the ServiceInfo that run_service builds
# with one whose code_dir is argv[1], and runs the service on the data folder in argv[2].
_STALE_SERVICE = (
    "import functools, sys\n"
    "import qchem_workbench.service.host as host\n"
    "host.ServiceInfo = functools.partial(host.ServiceInfo, code_dir=sys.argv[1])\n"
    "from qchem_workbench.service.__main__ import main\n"
    "sys.exit(main(['run', '--home', sys.argv[2]]))\n")


def run_qcw_against_a_stale_service(tmp_path, runs) -> list:
    """Start a real service whose code_dir names another folder, call each run in runs with
    (qcw, env), where qcw is the argument list that runs the real `qcw` entry point and env its
    environment, and return what each returns. piped() and in_a_console() make such runs. The
    environment carries neither QCW_ACTOR nor QCW_NO_INPUT unless a run adds one. The service is
    stopped afterwards."""
    import os
    import subprocess
    import sys

    home = tmp_path / "home"
    other = tmp_path / "other-install" / "src" / "qchem_workbench"
    other.mkdir(parents=True)
    env = {key: value for key, value in os.environ.items()
           if key not in ("QCW_ACTOR", "QCW_NO_INPUT")}
    env.update(QCW_HOME=str(home), PYTHONUTF8="1", QCW_NO_AUTOSTART="1")
    qcw = [sys.executable, "-m", "qchem_workbench.cli.main"]
    service = subprocess.Popen([sys.executable, "-c", _STALE_SERVICE, str(other), str(home)],
                               env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL)
    try:
        deadline = time.monotonic() + 60
        while True:
            status = subprocess.run([*qcw, "service", "status", "--json"], env=env,
                                    capture_output=True, text=True, timeout=60)
            if status.returncode == 0 and json.loads(status.stdout)["running"]:
                break
            if service.poll() is not None or time.monotonic() > deadline:
                raise AssertionError(f"the stale service did not start: {status.stderr}")
            time.sleep(0.5)
        return [run(qcw, env) for run in runs]
    finally:
        subprocess.run([*qcw, "service", "stop", "--json"], env=env, capture_output=True,
                       timeout=120)
        try:
            service.wait(timeout=30)
        except subprocess.TimeoutExpired:
            service.kill()
            service.wait()


def piped(args, stdin, extra_env=None):
    """A run of `qcw args` with stdout and stderr piped and stdin from stdin
    (subprocess.DEVNULL, or subprocess.PIPE closed at once), as a script or an agent's shell
    tool runs it. It returns the CompletedProcess. The run has 60 s, so a command that waits
    for an answer fails the test with TimeoutExpired."""
    import subprocess

    def run(qcw, env):
        return subprocess.run([*qcw, *args], env={**env, **(extra_env or {})}, stdin=stdin,
                              capture_output=True, text=True, encoding="utf-8", timeout=60)
    return run


# Runs qcw with argv[2:] after replacing input() with a recorder: each call appends "asked" to
# the file argv[1] and ends the input, which the restart question counts as no. A run in a console
# therefore never blocks, and the file shows whether the command asked.
_RECORDING_QCW = (
    "import builtins, sys\n"
    "report = sys.argv[1]\n"
    "open(report, 'w').close()\n"
    "def recorded(*args):\n"
    "    with open(report, 'a') as out:\n"
    "        out.write('asked' + chr(10))\n"
    "    raise EOFError\n"
    "builtins.input = recorded\n"
    "sys.argv = ['qcw', *sys.argv[2:]]\n"
    "from qchem_workbench.cli.main import app\n"
    "app()\n")


class ConsoleRun:
    """What a run in a console did: its exit code, whether it read standard input (asked), and
    on POSIX what it wrote to the pseudo-terminal (on Windows the console's text is not read,
    and output is None)."""

    def __init__(self, returncode: int, asked: bool, output: str | None):
        self.returncode, self.asked, self.output = returncode, asked, output


def in_a_console(args, report: Path, extra_env=None):
    """A run of `qcw args` with standard input and standard output on an interactive console, as
    a person at a terminal, or an agent whose shell tool gives commands a pseudo-terminal, runs
    it. On Windows the child gets a new console of its own (with a hidden window); on POSIX its
    standard input, output and error are a pseudo-terminal. input() is recorded in report
    (_RECORDING_QCW). It returns a ConsoleRun; the run has 60 s."""
    import subprocess
    import sys

    def run(qcw, env):
        command = [sys.executable, "-c", _RECORDING_QCW, str(report), *args]
        env = {**env, **(extra_env or {})}
        if sys.platform == "win32":
            startup = subprocess.STARTUPINFO()
            startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            startup.wShowWindow = 0  # SW_HIDE: the console gets no visible window
            done = subprocess.run(command, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE,
                                  startupinfo=startup, timeout=60)
            output = None
        else:
            done, output = _run_in_a_pseudo_terminal(command, env)
        asked = "asked" in report.read_text(encoding="utf-8")
        return ConsoleRun(done.returncode, asked, output)
    return run


def _run_in_a_pseudo_terminal(command, env):
    """Run command with standard input, output and error on a new pseudo-terminal, and return
    the finished Popen and the text it wrote. The run has 60 s."""
    import os
    import pty
    import select
    import subprocess

    leader, follower = pty.openpty()
    try:
        process = subprocess.Popen(command, env=env, stdin=follower, stdout=follower,
                                   stderr=follower)
    finally:
        os.close(follower)
    chunks: list[bytes] = []
    deadline = time.monotonic() + 60
    try:
        while True:
            left = deadline - time.monotonic()
            if left <= 0:
                process.kill()
                raise AssertionError("the command did not end within 60 s: "
                                     + b"".join(chunks).decode(errors="replace"))
            ready, _, _ = select.select([leader], [], [], min(left, 0.5))
            if ready:
                try:
                    data = os.read(leader, 4096)
                except OSError:  # Linux reports EIO once every follower is closed
                    break
                if not data:
                    break
                chunks.append(data)
            elif process.poll() is not None:
                break
        process.wait(timeout=30)
    finally:
        os.close(leader)
    return process, b"".join(chunks).decode("utf-8", errors="replace")


def excited_state(i=1, e=4.0, f=0.0, spin="singlet", converged=True):
    return ExcitedState(index=i, spin=spin, energy_ev=e, energy_hartree=e / 27.211386245981,
                        wavelength_nm=1239.8419843320026 / e, oscillator_strength=f,
                        transition_dipole_au=(0.0, 0.0, 0.0),
                        pairs=(OrbitalPair(occupied=7, virtual=8, label="HOMO → LUMO",
                                           weight=0.97),),
                        converged=converged)


def excited_block(water, states, molecule_hash=None):
    return ExcitedStates(method="cam-b3lyp", basis="def2-tzvp", approximation="tddft",
                         solvation=None, states=tuple(states), states_requested=len(states),
                         states_computed=len(states) + 3, unconverged_extra_states=0,
                         ground_state_energy_hartree=-114.0,
                         molecule_hash=molecule_hash or water.content_hash, device="cpu",
                         device_reason="the CPU was requested", gpu=None, gpu_mode=None)


def uv_result_for(water, block, status="completed", failure=None):
    """A water result like the completed_result fixture, with an excited-states block."""
    from conftest import make_provenance
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status=status,
                  energy_hartree=-76.41888582246563, final_molecule=water,
                  scf_converged=True, optimisation_converged=True, failure=failure,
                  excited_states=block,
                  provenance=make_provenance(water, task=Task.OPT, uv_vis={}))


def atom_shielding(atom, element, iso):
    from qchem_workbench.core.result import AtomShielding

    return AtomShielding(atom=atom, element=element, isotropic_ppm=iso,
                         tensor_ppm=((iso, 0.0, 0.0), (0.0, iso, 0.0), (0.0, 0.0, iso)),
                         anisotropy_ppm=0.0, span_ppm=0.0)


def nmr_block(molecule, isos, molecule_hash=None, cphf_converged=True):
    """An NMR block at the default B3LYP/pcSseg-2 level with diagonal tensors."""
    from qchem_workbench.core.result import NmrShieldings

    return NmrShieldings(
        method="b3lyp", basis="pcsseg-2", gauge="giao",
        atoms=tuple(atom_shielding(i, e, v) for i, (e, v) in
                    enumerate(zip(molecule.elements, isos, strict=False))),
        ground_state_energy_hartree=-76.4, cphf_converged=cphf_converged,
        cphf_settings={"conv_tol": 1e-9}, molecule_hash=molecule_hash or molecule.content_hash,
        device="cpu", device_reason="the CPU was requested", gpu=None, gpu_mode=None)


def nmr_result_for(molecule, block, status="completed", failure=None):
    """A completed opt result of `molecule` with an NMR block."""
    from conftest import make_provenance
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status=status,
                  energy_hartree=-76.41888582246563, final_molecule=molecule,
                  scf_converged=True, optimisation_converged=True, failure=failure,
                  nmr=block, provenance=make_provenance(molecule, task=Task.OPT, nmr={}))


def step_failed_result(result):
    """`result` as a job whose opt-freq finished and whose UV-Vis step then failed leaves it:
    every ground-state field kept, status failed, and the step's reason."""
    from qchem_workbench.core.result import Failure

    return result.model_copy(update={
        "status": "failed", "ground_state_complete": True,
        "failure": Failure(reason="excited_states_not_converged",
                           message="3 of 5 excited states converged")})


WATER_HASH = "sha256:cc6cb0c42a47e7c7dc4cd6557f92b54c9184787e85c2b8b8fa2c09522a1691ac"


def script_result(**changes):
    """A completed ScriptResult of the script run.py ("print(1)\\n") for water: one reported
    energy of -76.0 hartree and one output file out.txt of 3 bytes ("abc"). `changes` replace
    its fields, and the model's checks run on the result."""
    from datetime import UTC, datetime

    from qchem_workbench.core.script import ScriptInput
    from qchem_workbench.core.script_result import (
        OutputFile,
        Reported,
        ReportedEnergy,
        ScriptProvenance,
        ScriptResult,
    )

    at = datetime(2026, 11, 23, 12, 0, 0, tzinfo=UTC)
    fields = dict(
        result_id="55555555-5555-4555-8555-555555555555",
        job_id="22222222-2222-4222-8222-222222222222", status="completed", exit_code=0,
        failure=None,
        reported=Reported(energies=(ReportedEnergy(label="SCF energy", energy_hartree=-76.0,
                                                   method="HF/STO-3G"),)),
        files=(OutputFile(path="out.txt", bytes=3, sha256="ba7816bf8f01cfea414140de5dae2223b0"
                                                          "0361a396177a9cb410ff61f20015ad"),),
        provenance=ScriptProvenance(
            workbench_version="0.6.0", engine_versions={"pyscf": "2.15.1"},
            python_packages={"numpy": "2.2.6", "pyscf": "2.15.1"}, python_version="3.12.12",
            image=EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64),
            device="cpu", gpu=None, gpu_mode=None, memory=None,
            script=ScriptInput(name="run.py", bytes=9, sha256="cc42155088fca5730758db72b2a5bca3"
                                                              "3112a941dfaa2d43098ec422ce4ea213"),
            molecule_hash=WATER_HASH, time_limit_minutes=1440, target="local", route="cli",
            actor=None, started_at=at, finished_at=at))
    fields.update(changes)
    return ScriptResult(**fields)


# The runner's script tests (tests/unit/test_runner_script.py).
SCRIPT_IMAGE = EngineImage(reference="qcw-engine:test", digest="sha256:" + "a" * 64)
SCRIPT_SHA = {text: hashlib.sha256(text.encode("utf-8")).hexdigest()
              for text in ("pass\n",)}
NO_GPU_PROBE = GpuProbe(None, "no GPU in this test")


def script_bundle(directory: Path, text: str, *, minutes: int = 1, molecule=None,
                  device: str = "cpu") -> JobBundle:
    """A script job's bundle for the script run.py holding `text`, written to `directory` with
    its bundle.json, script and structure files, as the executors stage it."""
    from datetime import UTC, datetime

    from qchem_workbench.core.bundle import write_bundle_files
    from qchem_workbench.core.script import ScriptRequest, resolve_script

    script = resolve_script(ScriptRequest(file="run.py", device=device,
                                          time_limit_minutes=minutes), text, {})
    bundle = JobBundle(job_id="job-script", created_at=datetime(2026, 12, 8, tzinfo=UTC),
                       molecule=molecule, calculation=None, script=script, image=SCRIPT_IMAGE)
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "bundle.json").write_text(bundle.model_dump_json(), encoding="utf-8")
    write_bundle_files(directory, bundle.files({}))
    return bundle


# Transition states and scans -------------------------------------------------------------------

# HF/def2-SVP saddle point of HCN <-> HNC (docs/evidence/2026-11-27-spectroscopy-ts-probe,
# probe-ts-cpu.txt, TRIC search), and the HCN and HNC literals of tests/unit/test_compare.py.
TS_HCN_COORDS = ((-0.0198, 0.1311, 0.0), (1.1066, -0.1692, 0.0), (0.4931, 1.1684, 0.0))
HCN_COORDS = ((0.0, 0.0, 0.0), (1.156, 0.0, 0.0), (-1.065, 0.0, 0.0))
HNC_COORDS = ((1.17, 0.0, 0.0), (0.0, 0.0, 0.0), (-0.995, 0.0, 0.0))


def _hcn(coords, name="hcn-ts"):
    from qchem_workbench.core.molecule import Molecule
    return Molecule(name=name, elements=("C", "N", "H"), coordinates_angstrom=coords)


def _gibbs_thermo(gibbs, excluded=None):
    """Thermochemistry at 298.15 K and 101325 Pa whose zero-point energy is 0 and whose enthalpy
    and Gibbs energy are both `gibbs`, so barriers in G equal barriers in that value."""
    from qchem_workbench.core.result import Thermochemistry

    return Thermochemistry(temperature_k=298.15, pressure_pa=101325.0, zpe_hartree=0.0,
                           enthalpy_hartree=gibbs, gibbs_hartree=gibbs,
                           entropy_hartree_per_k=0.0, point_group="C1", symmetry_number=1,
                           excluded_imaginary_cm1=excluded)


MINIMUM_STRUCTURES = {
    "HCN": (("C", "N", "H"), HCN_COORDS), "HNC": (("C", "N", "H"), HNC_COORDS),
    "H2": (("H", "H"), ((0.0, 0.0, 0.0), (0.74, 0.0, 0.0))),
    "A": (("H", "F"), ((0.0, 0.0, 0.0), (0.92, 0.0, 0.0))),
    "B": (("H", "Cl"), ((0.0, 0.0, 0.0), (1.27, 0.0, 0.0))),
}


def minimum_result(name, energy, *, gibbs=None, grid_level=None, method="hf",
                   basis="def2-svp"):
    """A completed opt-freq result at a stationary minimum of the named structure (HCN, HNC,
    H2, A or B), with literal values; with `gibbs`, thermochemistry from _gibbs_thermo."""
    from conftest import _residual_gradient, make_provenance

    from qchem_workbench.core.methods import METHODS
    from qchem_workbench.core.molecule import Molecule
    from qchem_workbench.core.result import Vibrations

    elements, coords = MINIMUM_STRUCTURES[name]
    molecule = Molecule(name=name, elements=elements, coordinates_angstrom=coords)
    request = {"method": method, "basis": basis}
    if grid_level is not None:
        request["grid_level"] = grid_level
    prov = make_provenance(molecule, task=Task.OPT_FREQ, **request)
    grid = None if METHODS[method].kind == "hf" else prov.settings["grid_level"].value
    n = 3 * len(elements) - (5 if len(elements) <= 3 else 6)
    freqs = tuple(500.0 + 700.0 * k for k in range(n))
    stationary = tuple((1e-5, 0.0, 0.0) for _ in elements)
    vib = Vibrations(frequencies_cm1=freqs, ir_intensities_km_mol=tuple(10.0 for _ in freqs),
                     residual_gradient=_residual_gradient(stationary, grid_level=grid))
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status="completed",
                  energy_hartree=energy, final_molecule=molecule, scf_converged=True,
                  optimisation_converged=True, vibrations=vib,
                  thermochemistry=_gibbs_thermo(gibbs) if gibbs is not None else None,
                  provenance=prov)


def ts_result(frequencies=(-1199.7, 2267.3, 2902.4), *, energy=-92.72140066, task="ts",
              thermochemistry=False, irc=False, mode_rows=3, guess_imaginary=1, ts=None,
              gibbs=None):
    """A completed HF/def2-SVP ts job on the HCN <-> HNC saddle point, with literal values."""
    from conftest import _residual_gradient, make_provenance

    from qchem_workbench.core.result import (
        Irc,
        IrcEnd,
        IrcPoint,
        OptimisationStep,
        Thermochemistry,
        TsSearch,
        Vibrations,
    )
    molecule = _hcn(TS_HCN_COORDS)
    stationary = ((1e-5, 0.0, 0.0), (1e-5, 0.0, 0.0), (1e-5, 0.0, 0.0))
    mode = tuple((0.1, 0.0, 0.0) for _ in range(mode_rows))
    vibrations = Vibrations(frequencies_cm1=frequencies, ir_intensities_km_mol=(30.0, 5.0, 60.0),
                            residual_gradient=_residual_gradient(stationary, grid_level=None),
                            normal_modes=tuple(mode for _ in frequencies))
    imaginary = [f for f in frequencies if f < 0]
    thermo = Thermochemistry(
        temperature_k=298.15, pressure_pa=101325.0, zpe_hartree=0.0117, enthalpy_hartree=-92.7059,
        gibbs_hartree=-92.7302, entropy_hartree_per_k=8.15e-5, point_group="Cs",
        symmetry_number=1,
        excluded_imaginary_cm1=min(imaginary) if imaginary else None) if thermochemistry else None
    if gibbs is not None:
        thermo = _gibbs_thermo(gibbs, min(imaginary) if imaginary else None)
    search = None
    irc_block = None
    if task == "ts":
        search = TsSearch(
            guess_molecule_hash=molecule.content_hash, guess_imaginary_count=guess_imaginary,
            guess_lowest_frequencies_cm1=(-1077.641, 2201.0, 2890.0), converged=True, restarts=0,
            trajectory=(OptimisationStep(step=1, energy_hartree=-92.7194,
                                         max_gradient_hartree_per_bohr=0.02,
                                         rms_gradient_hartree_per_bohr=0.015),
                        OptimisationStep(step=2, energy_hartree=energy,
                                         max_gradient_hartree_per_bohr=1e-5,
                                         rms_gradient_hartree_per_bohr=1e-5)),
            hessian_route="file")
    if irc:
        points = tuple(
            IrcPoint(direction=d, path_bohr_amu=s, energy_hartree=e, coordinates_angstrom=c)
            for d, s, e, c in (("forward", 0.0, energy, TS_HCN_COORDS),
                               ("forward", 0.5, -92.7858171779, HNC_COORDS),
                               ("backward", 0.0, energy, TS_HCN_COORDS),
                               ("backward", 0.5, -92.8013889099, HCN_COORDS)))
        ends = (IrcEnd(direction="forward", last_energy_hartree=-92.7858171779,
                       optimised=_hcn(HNC_COORDS, "hnc"), optimised_energy_hartree=-92.7858171779,
                       optimisation_converged=True, fragments=("CHN",), bonds=((0, 1), (1, 2))),
                IrcEnd(direction="backward", last_energy_hartree=-92.8013889099,
                       optimised=_hcn(HCN_COORDS, "hcn"), optimised_energy_hartree=-92.8013889099,
                       optimisation_converged=True, fragments=("CHN",), bonds=((0, 1), (0, 2))))
        irc_block = Irc(points=points, ends=ends, evaluations=63, topology_step=True)
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status="completed",
                  energy_hartree=energy, final_molecule=molecule, scf_converged=True,
                  optimisation_converged=True, vibrations=vibrations, thermochemistry=thermo,
                  ts_search=search, irc=irc_block,
                  provenance=make_provenance(molecule, task=Task(task), method="hf",
                                             basis="def2-svp",
                                             **({"ts": ts} if ts is not None else {})))


def scan_result(values=(0.9, 1.0, 1.1), energies=(-76.0, -76.1, -76.2), guess_point=None):
    """A completed water scan job over the O-H distance (atoms 1 and 2) with literal values."""
    from conftest import WATER_XYZ, make_provenance

    from qchem_workbench.core.molecule import Molecule
    from qchem_workbench.core.result import Scan, ScanCoordinate, ScanPoint
    water = Molecule.from_xyz(WATER_XYZ, name="water")
    points = tuple(
        ScanPoint(grid_index=(i,), targets=(values[i],),
                  achieved=None if e is None else (values[i],),
                  energy_hartree=e, converged=e is not None, steps=4,
                  coordinates_angstrom=water.coordinates_angstrom)
        for i, e in enumerate(energies))
    scan = Scan(coordinates=(ScanCoordinate(kind="distance", atoms=(1, 2), values=values,
                                            unit="angstrom"),),
                points=points, guess_point=guess_point, guess_warning=None)
    request = {"coordinates": [{"kind": "distance", "atoms": [1, 2], "start": values[0],
                                "stop": values[-1], "points": len(values)}]}
    return Result(result_id="11111111-1111-4111-8111-111111111111",
                  job_id="22222222-2222-4222-8222-222222222222", status="completed",
                  energy_hartree=-76.2, final_molecule=water, scf_converged=True,
                  optimisation_converged=True, scan=scan,
                  provenance=make_provenance(water, task=Task.SCAN, method="hf",
                                             basis="def2-svp", scan=request))


def ts_search_block(converged=True, steps=2, guess_hash=WATER_HASH):
    """A literal TsSearch with `steps` steps whose energies fall by 1e-3 hartree each."""
    from qchem_workbench.core.result import OptimisationStep, TsSearch

    return TsSearch(
        guess_molecule_hash=guess_hash, guess_imaginary_count=1,
        guess_lowest_frequencies_cm1=(-1077.641, 2201.0, 2890.0), converged=converged,
        restarts=0, hessian_route="file",
        trajectory=tuple(OptimisationStep(step=i, energy_hartree=-92.72 - 1e-3 * i,
                                          max_gradient_hartree_per_bohr=0.02 / i,
                                          rms_gradient_hartree_per_bohr=0.015 / i)
                         for i in range(1, steps + 1)))


def hcn_set(product=True, thermo=False, **ts_kwargs):
    """The HCN -> HNC reaction set's members (member, result, name, state) from the probe's
    energies (tests/fixtures/barrier-arithmetic.json, barrier_hcn_hnc). With thermo, every
    member's Gibbs energy equals its electronic energy, so the G barriers equal the E barriers."""
    from qchem_workbench.core.reaction_sets import ReactionMember

    ts_e, hcn_e, hnc_e = -92.72140066, -92.8013889099, -92.7858171779
    g = (lambda e: e) if thermo else (lambda e: None)
    ts_kwargs.setdefault("frequencies", (-1199.7, 2267.3, 2902.4))
    ts_kwargs.setdefault("irc", True)
    members = [
        (ReactionMember(job_id="r", role="reactant"), minimum_result("HCN", hcn_e, gibbs=g(hcn_e)),
         "HCN", "completed"),
        (ReactionMember(job_id="t", role="ts"), ts_result(energy=ts_e, gibbs=g(ts_e), **ts_kwargs),
         "TS", "completed")]
    if product:
        members.append((ReactionMember(job_id="p", role="product"),
                        minimum_result("HNC", hnc_e, gibbs=g(hnc_e)), "HNC", "completed"))
    return members
