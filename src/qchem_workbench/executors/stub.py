"""A stand-in engine for building and demonstrating the app without running calculations.

The stub engine accepts any job bundle, waits a few seconds so the app can show a running
job, and writes a complete, schema-valid result. The values are plausible for the molecule
but are made up: no quantum chemistry runs. Every stub result names the stub engine in its
provenance (`STUB_ENGINE_KEY` in `engine_versions`, and the image reference `STUB_IMAGE`), so
the interface, the command line and the methods paragraph can label it as stand-in data. The
values are derived from the molecule's content hash, so the same molecule always gives the
same result.

The interface, service and command line are built and tested against stub
results while the engine's science is tested separately.
"""

import hashlib
import logging
import math
import os
import random
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from ..core.bundle import FILES_DIR, OUTPUT_DIR, RESULT_FILE, EngineImage, JobBundle
from ..core.calculation import Task
from ..core.elements import ATOMIC_NUMBER
from ..core.ids import new_id
from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.progress import PROGRESS_FILE, ProgressRecord, ProgressWriter
from ..core.result import (
    STUB_ENGINE_KEY,
    STUB_NOTICE,
    AtomShielding,
    ExcitedState,
    ExcitedStates,
    Irc,
    IrcEnd,
    IrcPoint,
    NmrShieldings,
    OptimisationStep,
    OrbitalPair,
    Orbitals,
    Provenance,
    ResidualGradient,
    Result,
    Scan,
    ScanPoint,
    Solvation,
    Thermochemistry,
    TsSearch,
    Vibrations,
    is_stub,
    write_result,
)
from ..core.script import ScriptInput, sha256_hex
from ..core.script_result import (
    OutputFile,
    Reported,
    ReportedEnergy,
    ReportedStructure,
    ScriptProvenance,
    ScriptResult,
)
from ..core.spectrum import HC_EV_NM
from ..core.units import HARTREE_TO_EV
from .base import (
    Allocation,
    Capacity,
    ExecutionState,
    ExecutorDefaults,
    ProgressRead,
    Submission,
    TargetFailure,
    read_bundle_progress,
)

__all__ = ["STUB_IMAGE", "StubExecutor", "is_stub", "stub_result", "stub_script_result",
           "write_stub_result"]

STUB_IMAGE = "qcw-stub-engine"
STUB_ENDED_WITH_SERVICE = ("The demonstration target runs its stand-in jobs inside the workbench "
                           "service, so this job ended when the service stopped, before it wrote "
                           "a result. Re-run the job.")
_DIGEST = "sha256:" + hashlib.sha256(b"qcw stub engine 1").hexdigest()
# Rough free-atom energies in hartree, so totals have a familiar size. Other elements use -10 Z.
_ATOM_ENERGY = {"H": -0.50, "C": -37.84, "N": -54.58, "O": -75.06, "F": -99.73,
                "Si": -289.36, "P": -341.26, "S": -398.11, "Cl": -460.15, "Br": -2574.0,
                "I": -297.0}
_Z = {"H": 1, "He": 2, "Li": 3, "Be": 4, "B": 5, "C": 6, "N": 7, "O": 8, "F": 9, "Ne": 10}
_CM1_TO_HARTREE = 4.556335e-6


def _linear(coords: tuple[tuple[float, float, float], ...]) -> bool:
    if len(coords) < 3:
        return True
    ax, ay, az = coords[0]
    bx, by, bz = coords[1]
    u = (bx - ax, by - ay, bz - az)
    for cx, cy, cz in coords[2:]:
        v = (cx - ax, cy - ay, cz - az)
        cross = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
        if math.sqrt(sum(c * c for c in cross)) > 1e-3:
            return False
    return True


def stub_progress(bundle: JobBundle) -> list[ProgressRecord]:
    """The stages a real job of this task passes through, with three optimisation steps. They
    carry no energies or gradients, because stand-in values are never reported as results. A
    script job reports one "script" stage with a message that says no script runs."""
    now = datetime.now(UTC)
    if bundle.script is not None:
        return [ProgressRecord(at=now, stage="script",
                               message="The demonstration target runs no script.")]
    task = bundle.calculation.task
    if task is Task.SCAN:
        return [ProgressRecord(at=now, stage="scan")]
    if task is Task.TS:
        stages = ("ts_hessian", "ts_search", "final_scf", "hessian", "ir_intensities")
        if bundle.calculation.ts["irc"].value:
            stages += ("irc", "irc_ends")
        return [ProgressRecord(at=now, stage=stage) for stage in stages]
    records = []
    if task in (Task.OPT, Task.OPT_FREQ):
        records += [ProgressRecord(at=now, stage="optimisation")]
        records += [ProgressRecord(at=now, stage="optimisation", step=n) for n in (1, 2, 3)]
        records += [ProgressRecord(at=now, stage="final_scf")]
    else:
        records += [ProgressRecord(at=now, stage="scf")]
    if task in (Task.FREQ, Task.OPT_FREQ):
        records += [ProgressRecord(at=now, stage="hessian"),
                    ProgressRecord(at=now, stage="ir_intensities")]
    return records


# The stand-in excited states: singlets 0.6 eV apart from 4.0 eV, these oscillator strengths
# repeating, one HOMO -> LUMO pair of weight 1 and an overlap diagnostic of 0.6.
_STUB_STATES = 10
_STUB_OSCILLATOR_STRENGTHS = (0.0, 0.05, 0.3, 0.1, 0.02)


def _stub_excited_states(bundle: JobBundle, energy: float) -> ExcitedStates:
    molecule = bundle.molecule
    uv = {k: v.value for k, v in bundle.calculation.uv_vis.items()}
    electrons = sum(ATOMIC_NUMBER[e] for e in molecule.elements) - molecule.charge
    homo = electrons // 2 - 1
    states = []
    for i in range(_STUB_STATES):
        ev = round(4.0 + 0.6 * i, 6)
        states.append(ExcitedState(
            index=i + 1, spin="singlet", energy_ev=ev, energy_hartree=ev / HARTREE_TO_EV,
            wavelength_nm=HC_EV_NM / ev,
            oscillator_strength=_STUB_OSCILLATOR_STRENGTHS[i % len(_STUB_OSCILLATOR_STRENGTHS)],
            transition_dipole_au=(0.0, 0.0, 0.0),
            pairs=(OrbitalPair(occupied=homo, virtual=homo + 1, label="HOMO → LUMO", weight=1.0),),
            overlap_lambda=0.6, converged=True))
    solvation = None
    if uv["solvent"] is not None:
        solvation = Solvation(model="IEF-PCM", solvent=uv["solvent"], epsilon=uv["epsilon"],
                              epsilon_optical=uv["epsilon_optical"], equilibrium="non-equilibrium")
    return ExcitedStates(
        method=uv["method"], basis=uv["basis"], approximation=uv["approximation"],
        solvation=solvation, states=tuple(states), states_requested=_STUB_STATES,
        states_computed=_STUB_STATES + uv["extra_states"], unconverged_extra_states=0,
        ground_state_energy_hartree=energy, molecule_hash=molecule.content_hash, device="cpu",
        device_reason="the stub engine runs no calculation", gpu=None, gpu_mode=None)


def _stand_in_energy(molecule: Molecule, rng: random.Random) -> float:
    """A total energy of a familiar size for the molecule, from rough free-atom energies,
    varied by a value drawn from `rng`."""
    n = len(molecule.elements)
    energy = sum(_ATOM_ENERGY.get(e, -10.0 * _Z.get(e, 20)) for e in molecule.elements)
    return energy - (0.035 * max(n - 1, 0) + rng.uniform(0.0, 0.01))


def _stub_shielding(molecule: Molecule, index: int) -> float:
    """Stand-in isotropic shieldings: TMS gets 31.6 ppm for H and 188.0 ppm for C, so that the
    stand-in shifts come out in the usual ranges; other molecules get H = 31.5 - 0.2 x (index mod
    5), C = 180.0 - 10.0 x (index mod 7), and every other element 250.0."""
    element = molecule.elements[index]
    if molecule.formula == "C4H12Si" and element in ("H", "C"):
        return 31.6 if element == "H" else 188.0
    if element == "H":
        return 31.5 - 0.2 * (index % 5)
    if element == "C":
        return 180.0 - 10.0 * (index % 7)
    return 250.0


def _stub_nmr(bundle: JobBundle, energy: float) -> NmrShieldings:
    molecule = bundle.molecule
    step = {k: v.value for k, v in bundle.calculation.nmr.items()}
    atoms = []
    for i, element in enumerate(molecule.elements):
        iso = _stub_shielding(molecule, i)
        atoms.append(AtomShielding(atom=i, element=element, isotropic_ppm=iso,
                                   tensor_ppm=((iso, 0.0, 0.0), (0.0, iso, 0.0), (0.0, 0.0, iso)),
                                   anisotropy_ppm=0.0, span_ppm=0.0))
    return NmrShieldings(
        method=step["method"], basis=step["basis"], gauge="giao", atoms=tuple(atoms),
        ground_state_energy_hartree=energy, cphf_converged=True, cphf_settings={},
        molecule_hash=molecule.content_hash, device="cpu",
        device_reason="the stub engine runs no calculation", gpu=None, gpu_mode=None)


def stub_result(bundle: JobBundle, started_at: datetime) -> Result:
    """Build the stand-in result for a bundle."""
    molecule = bundle.molecule
    calc = bundle.calculation
    rng = random.Random(molecule.content_hash + calc.task)
    n = len(molecule.elements)
    energy = _stand_in_energy(molecule, rng)
    method = calc.value("method")
    grid = None if METHODS[method].kind == "hf" else calc.value("grid_level")

    vibrations = thermo = None
    if calc.task in (Task.FREQ, Task.OPT_FREQ, Task.TS) and n > 1:
        modes = 3 * n - (5 if _linear(molecule.coordinates_angstrom) else 6)
        freqs = tuple(sorted(round(rng.uniform(350.0, 3800.0), 2) for _ in range(modes)))
        if calc.task is Task.TS:
            # One imaginary mode, so the stand-in is a first-order saddle point.
            freqs = (round(-rng.uniform(400.0, 1500.0), 2), *freqs[1:])
        intensities = tuple(round(rng.uniform(0.5, 150.0), 2) for _ in range(modes))
        gradient = tuple((rng.uniform(-1e-5, 1e-5), rng.uniform(-1e-5, 1e-5),
                          rng.uniform(-1e-5, 1e-5)) for _ in range(n))
        vibrations = Vibrations(
            frequencies_cm1=freqs, ir_intensities_km_mol=intensities,
            residual_gradient=ResidualGradient(
                gradient_hartree_per_bohr=gradient, rms_threshold_hartree_per_bohr=3e-4,
                max_threshold_hartree_per_bohr=4.5e-4, grid_level=grid),
            # Stand-in modes: the first atom moves along x, every other atom stays.
            normal_modes=tuple(tuple((1.0, 0.0, 0.0) if a == 0 else (0.0, 0.0, 0.0)
                                     for a in range(n)) for _ in freqs))
        zpe = 0.5 * sum(freqs) * _CM1_TO_HARTREE
        enthalpy = energy + zpe + 0.0038
        entropy = 2.4e-4 + 1e-5 * n
        thermo = Thermochemistry(
            temperature_k=calc.value("temperature_k"), pressure_pa=calc.value("pressure_pa"),
            zpe_hartree=zpe, enthalpy_hartree=enthalpy,
            gibbs_hartree=enthalpy - calc.value("temperature_k") * entropy,
            entropy_hartree_per_k=entropy, point_group="C1", symmetry_number=1,
            excluded_imaginary_cm1=freqs[0] if calc.task is Task.TS else None)
    blocks = _stub_path_blocks(bundle, energy, rng)
    if calc.task is Task.SCAN:
        energy = max(p.energy_hartree for p in blocks["scan"].points)

    optimised = calc.task in (Task.OPT, Task.OPT_FREQ, Task.TS)
    provenance = Provenance(
        workbench_version=_version(), engine_versions={STUB_ENGINE_KEY: STUB_NOTICE},
        image=bundle.image, task=calc.task, settings=calc.settings,
        settings_uv_vis=calc.uv_vis, settings_nmr=calc.nmr, settings_ts=calc.ts,
        settings_scan=calc.scan, device="cpu", gpu=None,
        gpu_mode=None, molecule_hash=molecule.content_hash, target=bundle.target,
        route=bundle.route, actor=bundle.actor, started_at=started_at,
        finished_at=datetime.now(UTC))
    return Result(
        result_id=new_id(), job_id=bundle.job_id, status="completed", energy_hartree=energy,
        final_molecule=molecule,
        dipole_debye=(round(rng.uniform(-2, 2), 3), round(rng.uniform(-2, 2), 3),
                      round(rng.uniform(-2, 2), 3)),
        dipole_origin="centre_of_mass",
        orbitals=Orbitals(homo_hartree=round(-0.25 - rng.uniform(0, 0.15), 4),
                          lumo_hartree=round(0.01 + rng.uniform(0, 0.1), 4)),
        vibrations=vibrations, thermochemistry=thermo, scf_converged=True,
        optimisation_converged=True if optimised else None,
        excited_states=_stub_excited_states(bundle, energy) if calc.uv_vis is not None else None,
        nmr=_stub_nmr(bundle, energy) if calc.nmr is not None else None,
        provenance=provenance, **blocks)


def _stub_path_blocks(bundle: JobBundle, energy: float, rng: random.Random) -> dict:
    """The stand-in search and IRC of a ts job, or the stand-in scan of a scan job. The
    structures are the job's own structure, because no calculation moves an atom."""
    from ..chem.compare import bond_set, fragment_formulas
    from ..core.paths import scan_guess_1d, scan_saddles_2d, serpentine
    from ..runner.scan import scan_coordinates

    molecule, calc = bundle.molecule, bundle.calculation
    if calc.task is Task.TS:
        # The last step is below the default convergence limits, as in a search that converged.
        steps = tuple(OptimisationStep(step=k + 1, energy_hartree=energy - 0.002 * 1e-4 ** k,
                                       max_gradient_hartree_per_bohr=0.02 * 0.1 ** k,
                                       rms_gradient_hartree_per_bohr=0.01 * 0.1 ** k)
                      for k in range(3))
        search = TsSearch(guess_molecule_hash=molecule.content_hash, guess_imaginary_count=1,
                          guess_lowest_frequencies_cm1=(-900.0, 300.0, 450.0), converged=True,
                          restarts=0, trajectory=steps, hessian_route="file")
        if not calc.ts["irc"].value or len(molecule.elements) < 2:
            return {"ts_search": search}
        coords = molecule.coordinates_angstrom
        names = fragment_formulas(molecule.elements, coords)
        bonds = tuple(sorted(bond_set(molecule.elements, coords)))
        drop = (round(rng.uniform(0.03, 0.06), 6), round(rng.uniform(0.01, 0.03), 6))
        points, ends = [], []
        for direction, fall in zip(("forward", "backward"), drop, strict=True):
            for k in range(4):
                points.append(IrcPoint(direction=direction, path_bohr_amu=0.5 * k,
                                       energy_hartree=energy - fall * k / 3,
                                       coordinates_angstrom=coords))
            ends.append(IrcEnd(direction=direction, last_energy_hartree=energy - fall,
                               optimised=molecule, optimised_energy_hartree=energy - fall - 1e-4,
                               optimisation_converged=True, fragments=names, bonds=bonds))
        return {"ts_search": search,
                "irc": Irc(points=tuple(points), ends=tuple(ends), evaluations=24,
                           topology_step=True)}
    if calc.task is Task.SCAN:
        coordinates = scan_coordinates(calc.scan)
        shape = tuple(len(c.values) for c in coordinates)
        order = serpentine(shape)

        def bump(index) -> float:
            # A maximum along the first coordinate and, with two, a minimum along the second,
            # so a two-coordinate grid has a saddle point at its centre.
            return energy + sum((0.01 if k == 0 else -0.01) * math.sin(math.pi * i / (n - 1))
                                for k, (i, n) in enumerate(zip(index, shape, strict=True)))

        points = tuple(ScanPoint(grid_index=index, targets=tuple(
            c.values[i] for c, i in zip(coordinates, index, strict=True)),
            achieved=tuple(c.values[i] for c, i in zip(coordinates, index, strict=True)),
            energy_hartree=bump(index), converged=True, steps=4,
            coordinates_angstrom=molecule.coordinates_angstrom) for index in order)
        position = {p.grid_index: k for k, p in enumerate(points)}
        if len(shape) == 1:
            guess, warning = scan_guess_1d([p.energy_hartree for p in sorted(
                points, key=lambda p: p.grid_index)])
            return {"scan": Scan(coordinates=coordinates, points=points,
                                 guess_point=position[(guess,)], guess_warning=warning)}
        grid = [[points[position[(i, j)]].energy_hartree for j in range(shape[1])]
                for i in range(shape[0])]
        saddles = tuple(position[s] for s in scan_saddles_2d(grid))
        return {"scan": Scan(coordinates=coordinates, points=points,
                             guess_point=saddles[0] if saddles else None,
                             guess_warning=None, saddle_points=saddles)}
    return {}


# A script job on the demonstration target: no script runs, and the stand-in result says so.
STUB_FILE = "stand-in.txt"
STUB_ENERGY_LABEL = "Stand-in energy"
STUB_STRUCTURE_LABEL = "Stand-in structure"
# About the energy of H2, for a script job without a molecule.
_NO_MOLECULE_ENERGY = -1.17


def stub_script_result(bundle: JobBundle, started_at: datetime) -> ScriptResult:
    """The stand-in result of a script job: completed with exit code 0, one energy labelled
    "Stand-in energy" (seeded by the molecule and the script, as stub_result seeds its values),
    the job's structure as "Stand-in structure" when it has one, and the file stand-in.txt
    holding STUB_NOTICE, which write_stub_result writes. STUB_ENGINE_KEY in its engine versions
    makes is_stub() true. The script itself never runs."""
    script, molecule = bundle.script, bundle.molecule
    rng = random.Random((molecule.content_hash if molecule is not None else "") + script.sha256)
    energy = (_stand_in_energy(molecule, rng) if molecule is not None
              else _NO_MOLECULE_ENERGY - rng.uniform(0.0, 0.01))
    structures = ()
    if molecule is not None:
        structures = (ReportedStructure(
            label=STUB_STRUCTURE_LABEL, elements=molecule.elements,
            coordinates_angstrom=molecule.coordinates_angstrom, charge=molecule.charge,
            multiplicity=molecule.multiplicity),)
    notice = STUB_NOTICE.encode("utf-8")
    return ScriptResult(
        result_id=new_id(), job_id=bundle.job_id, status="completed", exit_code=0,
        reported=Reported(energies=(ReportedEnergy(label=STUB_ENERGY_LABEL,
                                                   energy_hartree=energy),),
                          structures=structures),
        files=(OutputFile(path=STUB_FILE, bytes=len(notice), sha256=sha256_hex(notice)),),
        provenance=ScriptProvenance(
            workbench_version=_version(), engine_versions={STUB_ENGINE_KEY: STUB_NOTICE},
            python_packages={}, python_version="", image=bundle.image, device=script.device,
            gpu=None, gpu_mode=None, memory=None,
            script=ScriptInput(name=script.name, bytes=len(script.text.encode("utf-8")),
                               sha256=script.sha256),
            inputs=script.inputs,
            molecule_hash=molecule.content_hash if molecule is not None else None,
            time_limit_minutes=script.time_limit_minutes.value, target=bundle.target,
            route=bundle.route, actor=bundle.actor, started_at=started_at,
            finished_at=datetime.now(UTC)))


def write_stub_result(bundle_dir: Path, started_at: datetime) -> None:
    """Write the stand-in result of the job in `bundle_dir` into its output folder:
    stub_result for a calculation, and for a script job stub_script_result with the file it
    lists."""
    bundle = JobBundle.read(bundle_dir)
    out = Path(bundle_dir) / OUTPUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    if bundle.script is None:
        write_result(out / RESULT_FILE, stub_result(bundle, started_at))
        return
    (out / FILES_DIR).mkdir(exist_ok=True)
    (out / FILES_DIR / STUB_FILE).write_bytes(STUB_NOTICE.encode("utf-8"))
    write_result(out / RESULT_FILE, stub_script_result(bundle, started_at))


def _version() -> str:
    from .. import __version__
    return __version__


# How long a demonstration job runs, in seconds, unless RUN_SECONDS_ENV sets it.
DEFAULT_RUN_SECONDS = 3.0
# Read only for the demonstration target (jobs/targets.py, build_executor). Tests that must
# interrupt a stub job while it runs set it long, so a loaded machine never finishes the job
# first; researchers have no reason to set it.
RUN_SECONDS_ENV = "QCW_STUB_RUN_SECONDS"
# The longest run the variable may set: a day.
MAX_RUN_SECONDS = 86400.0


def demo_run_seconds() -> float:
    """The demonstration target's run time: RUN_SECONDS_ENV when it holds a number from 0 to
    MAX_RUN_SECONDS, otherwise DEFAULT_RUN_SECONDS (with a warning in the service log when the
    variable is set to anything else)."""
    text = os.environ.get(RUN_SECONDS_ENV)
    if text is None:
        return DEFAULT_RUN_SECONDS
    try:
        seconds = float(text)
    except ValueError:
        seconds = math.nan
    if not 0 <= seconds <= MAX_RUN_SECONDS:  # also refuses NaN
        logging.getLogger(__name__).warning(
            "%s is %r, which is not a number of seconds from 0 to %g; the demonstration jobs "
            "run for %g s", RUN_SECONDS_ENV, text, MAX_RUN_SECONDS, DEFAULT_RUN_SECONDS)
        return DEFAULT_RUN_SECONDS
    return seconds


class StubExecutor(ExecutorDefaults):
    """An executor whose jobs finish after `run_seconds` with a stub result. With
    run_seconds=0 a job's result is written during submit(), so the job has finished when
    submit() returns; tests use this to drive a stub job step by step."""

    name = "stub"
    owns_delayed_start = False
    min_poll_seconds = 0.2

    def __init__(self, run_seconds: float = DEFAULT_RUN_SECONDS):
        self.run_seconds = run_seconds
        self.last_error: str | None = None
        # job id -> (the thread writing its result, or None once written; its cancel flag)
        self._jobs: dict[str, tuple[threading.Thread | None, threading.Event]] = {}

    def image_reference(self) -> EngineImage:
        return EngineImage(reference=STUB_IMAGE, digest=_DIGEST)

    def capacity(self) -> Capacity:
        return Capacity(cpus=1, gpu_devices=())

    def stage_in(self, bundle_dir: Path) -> None:
        pass

    def stage_out(self, submission: Submission, bundle_dir: Path) -> None:
        pass

    def submit(self, bundle_dir: Path, allocation: Allocation | None = None,
               begin_at: datetime | None = None) -> Submission:
        if begin_at is not None:
            raise ValueError("the stub executor does not own delayed starts; the scheduler "
                             "starts the job at its start time")
        bundle_dir = Path(bundle_dir)
        bundle = JobBundle.read(bundle_dir)
        cancelled = threading.Event()
        started = datetime.now(UTC)

        out = bundle_dir / OUTPUT_DIR
        progress = ProgressWriter(out / PROGRESS_FILE)
        stages = stub_progress(bundle)

        def report(record: ProgressRecord) -> None:
            out.mkdir(parents=True, exist_ok=True)
            progress.record(record.model_copy(update={"at": datetime.now(UTC)}))

        def write() -> None:
            write_stub_result(bundle_dir, started)

        def work() -> None:
            # The stages are spread over the run, so the interface shows each in turn.
            pause = self.run_seconds / (len(stages) + 1)
            for record in stages:
                if cancelled.wait(pause):
                    return
                report(record)
            if not cancelled.wait(pause):
                write()

        submission = Submission(job_id=bundle.job_id, handle=f"stub-{bundle.job_id}")
        if self.run_seconds <= 0:
            for record in stages:
                report(record)
            write()
            self._jobs[bundle.job_id] = (None, cancelled)
            return submission
        thread = threading.Thread(target=work, name=f"stub-{bundle.job_id}", daemon=True)
        self._jobs[bundle.job_id] = (thread, cancelled)
        thread.start()
        return submission

    def status(self, submission: Submission) -> ExecutionState:
        entry = self._jobs.get(submission.job_id)
        if entry is None:
            return ExecutionState.GONE  # this executor instance did not start the job
        thread, cancelled = entry
        if cancelled.is_set():
            return ExecutionState.CANCELLED
        if thread is not None and thread.is_alive():
            return ExecutionState.RUNNING
        return ExecutionState.COMPLETED

    def find_submission(self, job_id: str) -> Submission | None:
        return Submission(job_id=job_id, handle=f"stub-{job_id}") if job_id in self._jobs else None

    def failure(self, submission: Submission) -> TargetFailure | None:
        """Why a job that this instance did not start (GONE) has no result: the stand-in jobs
        run in a thread of the service, so a job that was running when the service stopped
        ended with it."""
        if submission.job_id in self._jobs:
            return None
        return TargetFailure("engine_crashed", STUB_ENDED_WITH_SERVICE)

    def cancel(self, submission: Submission, actor: str | None = None) -> None:
        entry = self._jobs.get(submission.job_id)
        if entry is not None:
            entry[1].set()

    def read_progress(self, submission: Submission, bundle_dir: Path,
                      offset: int) -> ProgressRead:
        return read_bundle_progress(bundle_dir, offset)

    def run_to_completion(self, bundle_dir: Path, poll_seconds: float = 0.2) -> ExecutionState:
        submission = self.submit(bundle_dir)
        try:
            while (state := self.status(submission)) == ExecutionState.RUNNING:
                time.sleep(poll_seconds)
            return state
        except BaseException:
            self.cancel(submission)
            raise
