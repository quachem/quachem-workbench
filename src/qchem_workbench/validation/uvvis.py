"""UV-Vis validation, tiers A0, A1, B and C.

Tier A0 compares the CPU and the GPU for the same UV-Vis step: five singlet states of each of
six QUESTDB geometries, in the gas phase and in ethanol, for each UV-Vis method. Tier A1
compares the workbench with the TDDFT excitation energies and oscillator strengths that
Sarkar et al. (J. Chem. Theory Comput. 2021, 17, 1117) published for B3LYP, PBE0 and CAM-B3LYP
in aug-cc-pVTZ at the QUESTDB geometries. Tier B reports each UV-Vis method's deviations from
QUESTDB's theoretical best estimates, by kind of state, with no pass or fail. Tier C compares the
default UV-Vis step, in the gas phase and in the solvent of the measurement, with measured band
maxima in solution from the experimental set of Jacquemin et al. (J. Chem. Theory Comput. 2009,
5, 2420), also with no pass or fail.

Tolerances come from design 2026-11-28 section 2.8 and are provisional until a pilot run and a
chemist's review. Every comparison is inclusive (a difference equal to its tolerance passes) and
absolute.
"""

import csv
import math
import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..core.methods import UV_VIS_METHODS
from ..core.molecule import Molecule
from ..core.result import ExcitedState, ExcitedStates
from ..core.solvents import find_solvent
from ..core.spectrum import ev_to_nm, nm_to_ev
from ..core.uvvis import UV_VIS_DEFAULTS
from .jobs import JobOutcome, JobSpec, job_problems
from .quest import QuestState, match_quest, read_quest
from .sources import DATA_DIR, Source
from .stats import deviation_stats

TIER = "uv-vis"
A0_FILE = DATA_DIR / "uvvis_a0.toml"
A1_FILE = DATA_DIR / "uvvis_sarkar_a1.toml"
B_FILE = DATA_DIR / "uvvis_quest.toml"
C_FILE = DATA_DIR / "uvvis_experiment.toml"

TOLERANCE_SOURCE = ("Design 2026-11-28 section 2.8 (provisional until a pilot run and a "
                    "chemist's review)")
UV_VIS_A0_TOLERANCES = {"energy_ev": 1e-4, "oscillator_strength": 1e-4}
UV_VIS_A1_TOLERANCES = {"energy_ev": 0.02, "oscillator_strength": 0.005}

# Tier A0 settings: the states, the basis and the solvent of the second phase. The basis is a
# workbench choice, def2-SVP, which the GPU engine tests also use (core/methods.py _gpu_source);
# a method that fixes its own basis (ωB97X-3c) keeps it.
A0_STATES = 5
A0_BASIS = "def2-svp"
A0_SOLVENT = "ethanol"
# The ground-state job of a UV-Vis validation job. The UV-Vis step runs its own SCF, so this
# single point is only the job's required first task; a cheap Hartree-Fock keeps it short.
GROUND = {"task": "single-point", "method": "hf", "basis": "def2-svp"}

A1_BASIS = "aug-cc-pvtz"
NO_A1_DATA = "no reference data: the run has no tier A1 cases"
# State matching of tier A1. A reference state that names its irreducible representation
# (``irrep``) with index k is matched to the k-th computed singlet of that representation, in
# energy order and in Mulliken's axis convention (validation/symmetry_labels.py); the job then
# asks the UV-Vis step for state labels (validation_symmetry). The index is QUESTDB's position
# of the state. When the method itself places a state of the same representation and another
# character below it, which neither QUESTDB nor the reference lists, the data file gives the
# state's position in that method's own order (``tddft_index``) with the reason, from the
# orbital character of the states. A reference state without a representation is matched to
# the k-th computed singlet of any representation.
MATCHING_NOTE = ("A reference state that names its irreducible representation is matched to "
                 "the computed singlet state of the same representation and the same position "
                 "in energy order within it. The position is QUESTDB's, unless the method "
                 "places a state of the same representation and another character below it "
                 "that the reference does not list; the data file then gives the position in "
                 "the method's own order with the reason, and the state's table says so. A "
                 "reference state without a representation is matched to the computed singlet "
                 "state of the same position in energy order, so a state that the workbench "
                 "orders differently from the reference shows as a difference.")
# What PySCF 2.15.1 and GPU4PySCF 1.9.2 offer: PySCF's TD classes take a frozen-orbitals
# argument (pyscf/tdscf/__init__.py, TDDFT(mf, frozen=None)), and GPU4PySCF 1.9.2's tdscf
# package has none. The engine's UV-Vis step (runner/excited.py) passes none and runs on both
# devices, so freezing the core would need an engine change and a new ENGINE_VERSION.
FROZEN_CORE_NOTE = (
    "The reference computed its excitations with Gaussian 16 and a frozen core, and the "
    "workbench correlates all electrons: PySCF's TDDFT classes accept frozen orbitals on the "
    "CPU, GPU4PySCF 1.9.2 has no such option, and the UV-Vis step passes none, so freezing the "
    "core would need an engine change. The reference also used Gaussian's ultrafine grid, and "
    "the workbench uses its default integration grid. The size of these differences is not yet "
    "measured; the first run that has reference data measures it.")


@dataclass(frozen=True)
class UvVisMolecule:
    id: str
    molecule: Molecule
    source: str  # key in data/sources.toml


@dataclass(frozen=True)
class ReferenceState:
    method: str
    # 1-based, in energy order among the singlet states of the reference calculation, or among
    # those of the representation ``irrep`` when it is given.
    index: int
    label: str
    energy_ev: float
    oscillator_strength: float
    irrep: str | None = None  # in PySCF's spelling and Mulliken's frame, for example "A2"
    # The position within ``irrep`` in this method's own energy order, when it differs from
    # QUESTDB's ``index``, and the reason (MATCHING_NOTE).
    tddft_index: int | None = None
    tddft_index_note: str | None = None

    @property
    def position(self) -> int:
        """The position the state is matched at (MATCHING_NOTE)."""
        return self.tddft_index if self.tddft_index is not None else self.index


@dataclass(frozen=True)
class A1Case:
    id: str
    molecule: Molecule
    source: str
    basis: str
    states: tuple[ReferenceState, ...] = field(default_factory=tuple)

    def methods(self) -> list[str]:
        """The reference methods in the order the file lists them."""
        return list(dict.fromkeys(s.method for s in self.states))


@dataclass(frozen=True)
class A0Entry:
    id: str
    source: str  # key in data/sources.toml


def load_a0_entries(path: Path = A0_FILE) -> list[A0Entry]:
    """The molecules of data/uvvis_a0.toml, by id and QUESTDB file key."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    return [A0Entry(m["id"], m["source"]) for m in data["molecule"]]


def read_xyz(entries: list[A0Entry], sources: dict[str, Source],
             file: Callable[[Source], Path]) -> list[UvVisMolecule]:
    """Download each entry's QUESTDB XYZ file through ``file`` (the fetcher, which checks its
    checksum) and read it as a neutral singlet."""
    return [UvVisMolecule(e.id, Molecule.from_xyz(
        file(sources[e.source]).read_text(encoding="utf-8"), name=e.id), e.source)
        for e in entries]


def load_a1_entries(path: Path = A1_FILE) -> list[dict] | None:
    """The cases of data/uvvis_sarkar_a1.toml, or None when the file does not exist yet."""
    path = Path(path)
    if not path.is_file():
        return None
    return tomllib.loads(path.read_text(encoding="utf-8"))["case"]


def read_a1_cases(entries: list[dict], sources: dict[str, Source],
                  file: Callable[[Source], Path]) -> list[A1Case]:
    cases = []
    for entry in entries:
        molecule = Molecule.from_xyz(file(sources[entry["source"]]).read_text(encoding="utf-8"),
                                     name=entry["id"])
        states = tuple(ReferenceState(s["method"], s["index"], s["label"], s["energy_ev"],
                                      s["oscillator_strength"], s.get("irrep"),
                                      s.get("tddft_index"), s.get("tddft_index_note"))
                       for s in entry["state"])
        for s in states:
            if s.method not in UV_VIS_METHODS:
                raise ValueError(f"{entry['id']}: unknown UV-Vis method {s.method!r}")
            if s.tddft_index is not None and (s.irrep is None or not s.tddft_index_note):
                raise ValueError(f"{entry['id']}: {s.method} {s.label} gives tddft_index "
                                 "without an irrep and a tddft_index_note")
        cases.append(A1Case(entry["id"], molecule, entry["source"],
                            entry.get("basis", A1_BASIS), states))
    return cases


def step_settings(method: str, *, basis: str | None, states: int,
                  solvent: str | None = None, spin: str = "singlet",
                  labels: bool = False, min_wavelength_nm: float | None = None,
                  approximation: str = "tddft") -> dict:
    """The [calculation.uv_vis] table of a validation job: states of one spin by TDDFT, or by
    ``approximation`` "tda", with their irreducible representations when ``labels`` is set
    (validation_symmetry), and more states than ``states`` when needed to reach
    ``min_wavelength_nm``."""
    step: dict = {"method": method, "states": states, "spin": spin,
                  "approximation": approximation}
    if min_wavelength_nm is not None:
        step["min_wavelength_nm"] = min_wavelength_nm
    if basis is not None and not UV_VIS_METHODS[method].basis_fixed:
        step["basis"] = basis
    if solvent is not None:
        step["solvent"] = solvent
    if labels:
        step["validation_symmetry"] = True
    return step


def singlets(block: ExcitedStates) -> list[ExcitedState]:
    return sorted((s for s in block.states if s.spin == "singlet"), key=lambda s: s.energy_hartree)


def _block(outcome: JobOutcome, name: str) -> tuple[ExcitedStates | None, str | None]:
    result = outcome.result
    if result is None or result.excited_states is None:
        return None, f"the {name} result has no excited states"
    block = result.excited_states
    unconverged = [s.index for s in singlets(block) if not s.converged]
    if unconverged:
        return None, f"the {name} result has unconverged states {unconverged}"
    return block, None


def compare_devices(cpu: ExcitedStates, gpu: ExcitedStates) -> dict:
    """The per-state CPU-against-GPU differences of two UV-Vis blocks, states in energy order.
    A different number of singlet states is a problem."""
    a, b = singlets(cpu), singlets(gpu)
    if not a and not b:
        return {"problem": "no singlet states were computed on the cpu or the gpu"}
    if len(a) != len(b):
        return {"problem": f"{len(a)} singlet states on the cpu, {len(b)} on the gpu"}
    states = [{"index": k, "cpu_ev": x.energy_ev, "gpu_ev": y.energy_ev,
               "energy_difference_ev": abs(x.energy_ev - y.energy_ev),
               "cpu_oscillator_strength": x.oscillator_strength,
               "gpu_oscillator_strength": y.oscillator_strength,
               "oscillator_strength_difference": abs(x.oscillator_strength
                                                     - y.oscillator_strength)}
              for k, (x, y) in enumerate(zip(a, b, strict=True), 1)]
    max_e = max((s["energy_difference_ev"] for s in states), default=0.0)
    max_f = max((s["oscillator_strength_difference"] for s in states), default=0.0)
    return {"states": states, "max_energy_difference_ev": max_e,
            "max_oscillator_strength_difference": max_f,
            "passed": bool(states)
            and max_e <= UV_VIS_A0_TOLERANCES["energy_ev"]
            and max_f <= UV_VIS_A0_TOLERANCES["oscillator_strength"]}


def run_uvvis_a0(run: Callable[[JobSpec], JobOutcome], molecules: list[UvVisMolecule],
                 methods: list[str] | tuple[str, ...]) -> dict:
    """Tier A0: each molecule and method as a UV-Vis step on the CPU and on the GPU, in the gas
    phase and in ethanol, compared state by state. A method that the workbench records as not
    running on the GPU is listed in ``skipped``."""
    rows, skipped = [], []
    for method in methods:
        spec = UV_VIS_METHODS[method]
        for solvent in (None, A0_SOLVENT):
            enabled, reason = ((spec.gpu_enabled, spec.gpu_source) if solvent is None
                               else (spec.pcm_gpu_enabled, spec.pcm_gpu_source))
            if not enabled:
                skipped.append({"method": method, "solvent": solvent, "reason": reason})
                continue
            for molecule in molecules:
                outcomes = {}
                for device in ("cpu", "gpu"):
                    phase = solvent or "gas"
                    label = f"{molecule.id} {method} {phase} {device}"
                    outcomes[device] = run(JobSpec.make(
                        TIER, label, molecule.molecule,
                        uv_vis=step_settings(method, basis=A0_BASIS, states=A0_STATES,
                                             solvent=solvent),
                        device=device, **GROUND))
                row = {"molecule": molecule.id, "method": method, "solvent": solvent}
                problems = job_problems(outcomes)
                blocks = {}
                if not problems:
                    for device, outcome in outcomes.items():
                        block, problem = _block(outcome, device)
                        if problem:
                            problems.append(problem)
                        blocks[device] = block
                if not problems:
                    row.update(compare_devices(blocks["cpu"], blocks["gpu"]))
                    if "problem" in row:
                        problems = [row.pop("problem")]
                if problems:
                    row.update(passed=False, problem="; ".join(problems))
                rows.append(row)
    return {"tolerances": UV_VIS_A0_TOLERANCES, "tolerance_source": TOLERANCE_SOURCE,
            "states": A0_STATES, "basis": A0_BASIS, "solvent": A0_SOLVENT, "rows": rows,
            "skipped": skipped}


def _a1_partner(ref: ReferenceState, computed: list[ExcitedState]) -> ExcitedState | str:
    """The computed singlet matched to ``ref`` (MATCHING_NOTE), or why there is none."""
    if ref.irrep is None:
        if ref.index > len(computed):
            return (f"the reference state {ref.index} ({ref.label}) has no computed singlet "
                    f"state: {len(computed)} were computed")
        return computed[ref.index - 1]
    same = [c for c in computed if c.symmetry == ref.irrep]
    if ref.position > len(same):
        return (f"the reference state {ref.index} {ref.irrep} ({ref.label}) has no computed "
                f"singlet state: {len(same)} {ref.irrep} states were computed")
    partner = same[ref.position - 1]
    if any(c.symmetry is None and c.energy_ev <= partner.energy_ev for c in computed):
        return (f"the reference state {ref.index} {ref.irrep} ({ref.label}) cannot be matched: "
                f"a computed singlet without a label lies at or below {partner.energy_ev:.3f} eV")
    return partner


def a1_states_requested(reference: list[ReferenceState]) -> int:
    """The singlet states a tier A1 job asks for: the last position of a state matched by
    order, and for states matched by representation twice the sum of each representation's
    last position, so that the states of other representations between them are computed too
    (workbench choice, provisional); at most 50."""
    by_order = [s.index for s in reference if s.irrep is None]
    by_irrep: dict[str, int] = {}
    for s in reference:
        if s.irrep is not None:
            by_irrep[s.irrep] = max(by_irrep.get(s.irrep, 0), s.position)
    return min(50, max(max(by_order, default=0), 2 * sum(by_irrep.values())))


def compare_reference(reference: list[ReferenceState], block: ExcitedStates) -> dict:
    """The per-state differences between a method's reference states and a computed block,
    matched within the singlets by representation or by position (MATCHING_NOTE)."""
    computed = singlets(block)
    states = []
    for ref in sorted(reference, key=lambda r: (r.irrep or "", r.index)):
        c = _a1_partner(ref, computed)
        if isinstance(c, str):
            return {"problem": c}
        e_diff = abs(c.energy_ev - ref.energy_ev)
        f_diff = abs(c.oscillator_strength - ref.oscillator_strength)
        states.append({
            "index": ref.index, "label": ref.label, "irrep": ref.irrep,
            **({"tddft_index": ref.tddft_index, "tddft_index_note": ref.tddft_index_note}
               if ref.tddft_index is not None else {}),
            "reference_ev": ref.energy_ev, "computed_ev": c.energy_ev,
            "energy_difference_ev": e_diff,
            "reference_oscillator_strength": ref.oscillator_strength,
            "computed_oscillator_strength": c.oscillator_strength,
            "oscillator_strength_difference": f_diff,
            "passed": e_diff <= UV_VIS_A1_TOLERANCES["energy_ev"]
            and f_diff <= UV_VIS_A1_TOLERANCES["oscillator_strength"]})
    return {"states": states,
            "max_energy_difference_ev": max(s["energy_difference_ev"] for s in states),
            "max_oscillator_strength_difference": max(s["oscillator_strength_difference"]
                                                      for s in states),
            "passed": all(s["passed"] for s in states)}


def a1_section(rows: list[dict], *, skipped: list[dict] | None = None,
               skipped_cases: list[str] | None = None,
               no_reference_data: str | None = None) -> dict:
    section = {"tolerances": UV_VIS_A1_TOLERANCES, "tolerance_source": TOLERANCE_SOURCE,
               "basis": A1_BASIS, "matching_note": MATCHING_NOTE,
               "frozen_core_note": FROZEN_CORE_NOTE, "rows": rows,
               "skipped": skipped or [], "skipped_cases": skipped_cases or []}
    if no_reference_data:
        section["no_reference_data"] = no_reference_data
    return section


def _recording_devices(run: Callable[[JobSpec], JobOutcome],
                       used: set[str]) -> Callable[[JobSpec], JobOutcome]:
    """``run``, also noting in ``used`` the device each result's provenance names."""
    def recording(spec: JobSpec) -> JobOutcome:
        outcome = run(spec)
        if outcome.result is not None and outcome.result.provenance.device is not None:
            used.add(outcome.result.provenance.device)
        return outcome
    return recording


def _device_label(device: str | None, default: str | None) -> str:
    """The suffix that tells a job on another device than the tier's default apart in its
    label; jobs on the default device keep the labels they always had."""
    return "" if device == default else f" {device}"


def run_uvvis_a1(run: Callable[[JobSpec], JobOutcome], cases: list[A1Case] | None,
                 device: str = "gpu") -> dict:
    """Tier A1: each case's reference methods as UV-Vis singlet states at the case's geometry,
    compared state by state with the published values. ``None`` or an empty list of cases (no
    reference data) runs nothing and says so in the section. The jobs run on the GPU unless
    ``device`` says otherwise (run --uv-vis-device); the section records the device asked
    for and the devices the jobs' provenance names."""
    if not cases:
        return {**a1_section([], no_reference_data=NO_A1_DATA), "device": device,
                "devices_used": []}
    used: set[str] = set()
    run = _recording_devices(run, used)
    rows, skipped = [], []
    for case in cases:
        for method in case.methods():
            spec = UV_VIS_METHODS[method]
            if device == "gpu" and not spec.gpu_enabled:
                skipped.append({"molecule": case.id, "method": method,
                                "reason": spec.gpu_source})
                continue
            reference = [s for s in case.states if s.method == method]
            labels = any(s.irrep is not None for s in reference)
            outcome = run(JobSpec.make(
                TIER, f"{case.id} {method} {case.basis}{_device_label(device, 'gpu')}",
                case.molecule,
                uv_vis=step_settings(method, basis=case.basis,
                                     states=a1_states_requested(reference), labels=labels),
                device=device, **GROUND))
            row = {"molecule": case.id, "method": method, "basis": case.basis}
            problems = job_problems({device: outcome})
            if not problems:
                block, problem = _block(outcome, device)
                if problem:
                    problems.append(problem)
                else:
                    row.update(compare_reference(reference, block))
                    if "problem" in row:
                        problems = [row.pop("problem")]
            if problems:
                row.update(passed=False, problem="; ".join(problems))
            rows.append(row)
    return {**a1_section(rows, skipped=skipped), "device": device,
            "devices_used": sorted(used)}


# Tier B: deviations from QUESTDB's theoretical best estimates (TBE/AVTZ), with no pass or fail.
# By default it covers every UV-Vis choice the workbench offers: each method of the step in the
# step's default basis set, def2-TZVP (a method that defines its own basis runs once in it), for
# singlets and triplets. Other combinations are not claimed (docs/decisions.md, "UV-Vis
# references and their programs"; provisional until the chemist's review).
B_METHODS = tuple(UV_VIS_METHODS)
B_BASES = (UV_VIS_DEFAULTS["basis"].value,)
# The wider plan of the UV-Vis design, for the optional profile uv-vis-b-all-bases: def2-TZVPD
# adds the diffuse functions that Rydberg states need.
B_ALL_BASES = ("def2-tzvp", "def2-tzvpd")


@dataclass(frozen=True)
class BLevel:
    """One level tier B runs: a UV-Vis method, its basis set (None: the method's own) and the
    approximation, "tddft" (TDHF for Hartree-Fock) or "tda" (CIS for Hartree-Fock)."""

    method: str
    basis: str | None
    approximation: str = "tddft"


def b_levels(methods: list[str] | tuple[str, ...],
             bases: list[str] | tuple[str, ...]) -> tuple[BLevel, ...]:
    """Every method in every basis set with full TDDFT; a method that defines its own basis
    appears once."""
    return tuple(BLevel(m, b) for m in methods
                 for b in ((None,) if UV_VIS_METHODS[m].basis_fixed else bases))


# The levels of the optional profile uv-vis-tda-bases, which the published report of 2026-12-31
# does not cover, the most used first because a to-do list keeps this order: TDA at the step's
# default basis, TDA in def2-SVP, then full TDDFT in def2-SVP and in def2-TZVPD. Workbench
# choice, provisional; docs/decisions.md ("UV-Vis references and their programs") says what it
# leaves out and why.
B_FUNCTIONALS = ("cam-b3lyp", "pbe0", "b3lyp")
B_TDA_AND_BASES_LEVELS = (
    *(BLevel(level.method, level.basis, "tda") for level in b_levels(B_METHODS, B_BASES)),
    *(BLevel(m, "def2-svp", "tda") for m in B_FUNCTIONALS),
    *(BLevel(m, "def2-svp") for m in B_FUNCTIONALS),
    *(BLevel(m, "def2-tzvpd") for m in B_FUNCTIONALS),
)
B_CATEGORIES = ("valence singlets", "valence triplets", "Rydberg", "charge transfer",
                "mixed valence-Rydberg", "partial double")
# How far above a spin's highest QUESTDB estimate a tier B job computes states, so that a
# computed state the method places higher than QUESTDB still falls in the list. Workbench
# choice, provisional: the smoke run's Rydberg states in def2-TZVP lie about 1.1 eV high.
B_REACH_MARGIN_EV = 1.5
B_MATCHING_NOTE = (
    "Each job computes the states of one spin with their irreducible representations in the "
    "axis convention of Mulliken (J. Chem. Phys. 23, 1997 (1955)), which fixes the axes from "
    "the structure alone. Within each spin and representation, the n-th QUESTDB state in "
    "energy order is paired with the n-th computed state in energy order. A QUESTDB state with "
    "no computed partner is reported, and no other state is put in its place. It counts as not "
    "reached when the job's computed states of that spin stop below its estimate plus "
    f"{B_REACH_MARGIN_EV:g} eV, which happens when the job reached the limit of 50 states or "
    "the solver returned fewer states than the job asked for, and as unmatched otherwise.")
B_CATEGORY_NOTE = (
    "Deviations are computed minus QUESTDB's TBE/AVTZ, in eV. A state flagged wCT or sCT counts "
    "as charge transfer even when it is also flagged PD, another PD state as partial double, "
    "and the others by QUESTDB's nature: "
    "valence (singlets and triplets apart), Rydberg, or mixed. States QUESTDB marks as not safe "
    "(an estimate not within about 50 meV) are paired and shown but left out of the statistics "
    "and counted.")
_FLUORESCENCE = ("an emission energy at QUESTDB's excited-state structure, which is another "
                 "geometry")
_DOUBLE = ("a genuine double excitation (GD), which linear-response TDDFT cannot describe, so "
           "it is not paired with a computed state")
HF_TRIPLET_UNSTABLE = "the Hartree-Fock reference is unstable for triplets"
KS_TRIPLET_UNSTABLE = "the restricted Kohn-Sham reference is unstable for triplets"
# A TDA job stops with the same reason when its lowest root is below zero or too close to it
# (runner/excited.py, check_tda_lowest_root), so its text does not claim an instability.
TDA_TRIPLET_TOO_LOW = ("the lowest triplet root of the Tamm-Dancoff calculation is below the "
                       "step's limit of 1e-3 hartree, so the restricted reference is unstable "
                       "for triplets or close to it")
# TDA states against full TDDFT at the same level. For real orbitals and a stable reference,
# the TDDFT energies are the singular values of (A-B)^1/2 (A+B)^1/2 and the TDA energies the
# eigenvalues of A = ((A-B) + (A+B))/2. The arithmetic-geometric mean inequality for singular
# values (Bhatia and Kittaneh, SIAM J. Matrix Anal. Appl. 1990, 11, 272,
# https://doi.org/10.1137/0611018) then puts the n-th TDA energy of a spin and representation
# at or above the n-th TDDFT energy. The tolerance covers the solver's convergence and the 1e-4
# eV by which engine versions differ; workbench choice, provisional.
B_TDA_ORDER_TOLERANCE_EV = 1e-3
B_TDA_NOTE = (
    "TDA states are paired with QUESTDB by the same rule as TDDFT states, so each TDA state is "
    "compared with the TDDFT state of the same position in the same spin and representation. "
    "With the same ground state, the n-th TDA energy of a spin and representation is never "
    "below the n-th TDDFT energy (Bhatia and Kittaneh, SIAM J. Matrix Anal. Appl. 1990, 11, "
    "272). A TDA state more than "
    f"{B_TDA_ORDER_TOLERANCE_EV:g} eV below its TDDFT partner therefore shows a missed or "
    "mislabelled state in one of the two jobs, and is listed as a finding.")


@dataclass(frozen=True)
class QuestEntry:
    id: str
    json: str  # key in data/sources.toml
    xyz: str  # key in data/sources.toml
    group: str  # the structure's point group, found by PySCF 2.15.1
    charge: int = 0


@dataclass(frozen=True)
class QuestData:
    entries: list[QuestEntry]
    # Molecules of QUESTDB's MAIN set with at most 6 non-hydrogen atoms whose point group is
    # not abelian: (id, group).
    outside: list[tuple[str, str]]
    # Molecules tier B leaves out, by id, with the reason.
    excluded: dict[str, str]


@dataclass(frozen=True)
class QuestMolecule:
    id: str
    molecule: Molecule
    group: str
    states: tuple[QuestState, ...]


def load_b_data(path: Path = B_FILE) -> QuestData:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    entries = [QuestEntry(m["id"], m["json"], m["xyz"], m["group"], m.get("charge", 0))
               for m in data["molecule"]]
    outside = [(m["id"], m["group"]) for m in data.get("outside", [])]
    excluded = dict(data.get("excluded", {}))
    unknown = sorted(set(excluded) - {e.id for e in entries})
    if unknown:
        raise ValueError(f"{path}: [excluded] names molecules it does not list: {unknown}")
    return QuestData(entries, outside, excluded)


def read_quest_molecules(entries: list[QuestEntry], sources: dict[str, Source],
                         file: Callable[[Source], Path]) -> list[QuestMolecule]:
    """Each entry's structure and states, from its QUESTDB files through ``file`` (the
    fetcher, which checks each file's checksum)."""
    molecules = []
    for e in entries:
        xyz = file(sources[e.xyz]).read_text(encoding="utf-8")
        states = read_quest(file(sources[e.json]).read_text(encoding="utf-8"))
        molecules.append(QuestMolecule(
            e.id, Molecule.from_xyz(xyz, charge=e.charge, name=e.id), e.group, tuple(states)))
    return molecules


def b_left_out(state: QuestState) -> str | None:
    """Why a QUESTDB state is not paired with a computed state, or None."""
    if "FL" in state.flags:
        return _FLUORESCENCE
    if "GD" in state.flags:
        return _DOUBLE
    if state.spin not in (1, 3):
        return f"multiplicity {state.spin}: the tier computes singlets and triplets"
    if state.label_multiplicity != state.spin:
        return (f"QUESTDB's label {state.label} gives multiplicity {state.label_multiplicity} "
                f"and its Spin field {state.spin}")
    return None


def b_category(state: QuestState) -> str:
    """The kind of state a deviation counts under. A state flagged as charge transfer (wCT or
    sCT) counts as charge transfer even when it is also flagged PD."""
    if state.flags & {"wCT", "sCT"}:
        return "charge transfer"
    if "PD" in state.flags:
        return "partial double"
    if state.nature == "R":
        return "Rydberg"
    if state.nature == "M":
        return "mixed valence-Rydberg"
    return "valence singlets" if state.spin == 1 else "valence triplets"


def b_states_requested(references: int) -> int:
    """The fewest states of one spin a tier B job asks for: one and a half times the QUESTDB
    states it pairs, plus two, so that states the method orders differently are computed too
    (workbench choice, provisional); at most 50, the step's limit."""
    return min(50, math.ceil(1.5 * references) + 2)


def b_reach_ev(references: list[QuestState]) -> float:
    """The energy a tier B job computes states up to: the highest QUESTDB estimate it pairs
    plus B_REACH_MARGIN_EV. Pairing is per representation, and the computed states of the other
    representations can push the last state of one representation beyond any fixed count, so
    the job asks the step for states until one lies at or above this energy
    (min_wavelength_nm), up to the step's limit of 50."""
    return max(s.tbe_ev for s in references) + B_REACH_MARGIN_EV


def _failure_reason(outcome: JobOutcome) -> str | None:
    if outcome.failure:
        return outcome.failure.get("reason")
    if outcome.result is not None and outcome.result.failure is not None:
        return outcome.result.failure.reason
    return None


def _b_states(outcome: JobOutcome, spin: str,
              device: str = "gpu") -> tuple[list[ExcitedState] | None, str | None]:
    problems = job_problems({device: outcome})
    if problems:
        return None, "; ".join(problems)
    block = outcome.result.excited_states
    if block is None:
        return None, f"the {device} result has no excited states"
    states = sorted((s for s in block.states if s.spin == spin), key=lambda s: s.energy_ev)
    unconverged = [s.index for s in states if not s.converged]
    if unconverged:
        return None, f"the {device} result has unconverged states {unconverged}"
    return states, None


def _unstable_triplets(level: BLevel) -> str:
    if level.approximation == "tda":
        return TDA_TRIPLET_TOO_LOW
    return HF_TRIPLET_UNSTABLE if level.method == "hf" else KS_TRIPLET_UNSTABLE


def _b_molecule(run, molecule: QuestMolecule, level: BLevel, device: str = "gpu") -> dict:
    """One molecule of one plan: its paired states, the states left out, and any problems."""
    method, basis = level.method, level.basis
    # A TDDFT job's label names no approximation, so the jobs of earlier runs keep their keys.
    shown = f"{basis or 'own basis'}{' tda' if level.approximation == 'tda' else ''}"
    row: dict = {"molecule": molecule.id, "group": molecule.group, "states": [],
                 "left_out": [], "not_computed": [], "problems": []}
    paired = []
    for state in molecule.states:
        reason = b_left_out(state)
        if reason:
            row["left_out"].append({"label": state.label, "spin": state.spin_name,
                                    "tbe_ev": state.tbe_ev, "reason": reason})
        else:
            paired.append(state)
    for spin in (1, 3):
        references = [s for s in paired if s.spin == spin]
        if not references:
            continue
        name = references[0].spin_name
        outcome = run(JobSpec.make(
            TIER, f"{molecule.id} {method} {shown} {name}"
                  f"{_device_label(device, 'gpu')}", molecule.molecule,
            uv_vis=step_settings(method, basis=basis, states=b_states_requested(len(references)),
                                 spin=name, labels=True, approximation=level.approximation,
                                 min_wavelength_nm=round(ev_to_nm(b_reach_ev(references)), 3)),
            device=device, **GROUND))
        if (spin == 3 and outcome.status != "completed"
                and _failure_reason(outcome) == "ground_state_unstable"):
            # A restricted reference (RHF or RKS) that is unstable toward triplets, or a TDA
            # triplet root too close to zero, is a result of the method, not a failure of the
            # run (docs/decisions.md, "UV-Vis references and their programs"; provisional).
            row["not_computed"].append({
                "spin": name, "states": len(references),
                "reason": _unstable_triplets(level)})
            continue
        computed, problem = _b_states(outcome, name, device)
        if problem:
            row["problems"].append(f"{name} job: {problem}")
            continue
        top = max((s.energy_ev for s in computed), default=None)
        for m in match_quest(computed, references):
            ref = m.reference
            entry = {"label": ref.label, "irrep": ref.irrep, "spin": name,
                     "category": b_category(ref), "tbe_ev": ref.tbe_ev, "safe": ref.safe,
                     "flags": sorted(ref.flags)}
            if m.computed is None and m.shortfall and (
                    top is None or top < ref.tbe_ev + B_REACH_MARGIN_EV):
                entry["not_reached"] = (
                    f"{m.reason}; the computed {name} states stop at "
                    + ("no state" if top is None else f"{top:.3f} eV")
                    + f", below this state's estimate plus {B_REACH_MARGIN_EV:g} eV")
            elif m.computed is None:
                entry["unmatched"] = m.reason
            else:
                entry.update(computed_index=m.computed.index, computed_ev=m.computed.energy_ev,
                             deviation_ev=m.computed.energy_ev - ref.tbe_ev)
            row["states"].append(entry)
    return row


def b_statistics(rows: list[dict]) -> dict:
    """MSD, MAD, RMSD and the largest absolute deviation per category, over the paired states
    QUESTDB marks as safe, and the counts of the states left out of them."""
    stats = {}
    states = [s for r in rows for s in r["states"]]
    for category in B_CATEGORIES:
        deviations = [s["deviation_ev"] for s in states
                      if s["category"] == category and s["safe"] and "deviation_ev" in s]
        if deviations:
            d = deviation_stats(deviations)
            stats[category] = {"n": d.n, "msd": d.md, "mad": d.mad, "rmsd": d.rmsd,
                               "max_abs": d.max_abs}
    return {"stats": stats,
            "paired": sum("deviation_ev" in s for s in states),
            "unsafe_left_out": sum("deviation_ev" in s and not s["safe"] for s in states),
            "unmatched": sum("unmatched" in s for s in states),
            "not_reached": sum("not_reached" in s for s in states),
            "not_paired": sum(len(r["left_out"]) for r in rows),
            "not_computed_molecules": sum(bool(r["not_computed"]) for r in rows),
            "not_computed_states": sum(n["states"] for r in rows for n in r["not_computed"]),
            "failed_molecules": sum(bool(r["problems"]) for r in rows)}


def run_uvvis_b(run: Callable[[JobSpec], JobOutcome], molecules: list[QuestMolecule],
                levels: list[BLevel] | tuple[BLevel, ...], data: QuestData,
                left_out: list[QuestEntry] | tuple[QuestEntry, ...] = (),
                device: str = "gpu") -> dict:
    """Tier B: for each level (method, basis set and approximation), each molecule's singlets
    and triplets on the GPU with state labels, paired with QUESTDB's states (quest.match_quest)
    and summarised by kind of state. The molecules of ``left_out``, and any of ``molecules``
    that ``data.excluded`` names, are listed with the reason and not run. The jobs run on the
    GPU unless ``device`` says otherwise (run --uv-vis-device); the section records the device
    asked for, and each plan the devices its jobs' provenance names."""
    excluded = [(e.id, e.group) for e in left_out] + [
        (m.id, m.group) for m in molecules if m.id in data.excluded]
    left = [{"molecule": i, "group": g, "reason": data.excluded[i]} for i, g in excluded]
    included = [m for m in molecules if m.id not in data.excluded]
    plans, skipped = [], []
    for level in levels:
        spec = UV_VIS_METHODS[level.method]
        if device == "gpu" and not spec.gpu_enabled:
            skip = {"method": level.method, "reason": spec.gpu_source}
            if skip not in skipped:
                skipped.append(skip)
            continue
        used: set[str] = set()
        recording = _recording_devices(run, used)
        rows = [_b_molecule(recording, m, level, device) for m in included]
        plans.append({"method": level.method, "basis": level.basis or spec.default_basis,
                      "approximation": level.approximation, "rows": rows,
                      **b_statistics(rows), "devices_used": sorted(used)})
    return {"reference": "TBE/AVTZ", "categories": list(B_CATEGORIES),
            "matching_note": B_MATCHING_NOTE, "category_note": B_CATEGORY_NOTE, "plans": plans,
            "skipped": skipped, "device": device, "left_out_molecules": left,
            "outside": [{"molecule": i, "group": g} for i, g in data.outside]}


# The states of one tier B plan: (molecule, QUESTDB label, estimate to 1e-3 eV) -> computed eV.
# A label carries the multiplicity, and the estimate tells two states of one label apart.
LevelStates = dict[tuple[str, str, float], float]


def read_tddft_states(path: Path) -> dict[tuple[str, str], LevelStates]:
    """The full-TDDFT states of a published tier B table (tier-b-states.csv of
    docs/evidence/2026-12-31-uv-vis-validation), by method and basis set."""
    levels: dict[tuple[str, str], LevelStates] = {}
    with Path(path).open(encoding="utf-8", newline="") as file:
        for r in csv.DictReader(file):
            levels.setdefault((r["method"], r["basis"]), {})[
                (r["molecule"], r["state"], round(float(r["questdb_tbe_ev"]), 3))] = float(
                    r["computed_ev"])
    return levels


def _plan_states(plan: dict) -> LevelStates:
    return {(r["molecule"], s["label"], round(s["tbe_ev"], 3)): s["computed_ev"]
            for r in plan["rows"] for s in r["states"] if "computed_ev" in s}


def compare_tda(section: dict, published: dict[tuple[str, str], LevelStates],
                published_source: str) -> list[dict]:
    """Each TDA plan of a tier B section against full TDDFT with the same method and basis set:
    the section's own TDDFT plan, or else the ``published`` states. The statistics cover the
    states that both have and QUESTDB marks as safe; ``below`` lists every state that breaks
    the order of B_TDA_NOTE."""
    own = {(p["method"], p["basis"]): _plan_states(p) for p in section["plans"]
           if p.get("approximation", "tddft") == "tddft"}
    compared = []
    for plan in section["plans"]:
        if plan.get("approximation") != "tda":
            continue
        level = (plan["method"], plan["basis"])
        entry: dict = {"method": level[0], "basis": level[1]}
        compared.append(entry)
        source = "this run" if level in own else published_source if level in published else None
        entry["tddft_source"] = source
        if source is None:
            continue
        tddft = own[level] if level in own else published[level]
        tda = _plan_states(plan)
        below, by_kind = [], {c: [] for c in B_CATEGORIES}
        for r in plan["rows"]:
            for s in r["states"]:
                key = (r["molecule"], s["label"], round(s["tbe_ev"], 3))
                if key not in tda or key not in tddft:
                    continue
                if tda[key] < tddft[key] - B_TDA_ORDER_TOLERANCE_EV:
                    below.append({"molecule": r["molecule"], "label": s["label"],
                                  "tda_ev": tda[key], "tddft_ev": tddft[key]})
                if s["safe"]:
                    by_kind[s["category"]].append((tda[key], tddft[key], s["tbe_ev"]))
        kinds = {}
        for kind, values in by_kind.items():
            if values:
                shift = deviation_stats([a - t for a, t, _ in values])
                kinds[kind] = {"n": shift.n, "mean_shift": shift.md, "max_shift": shift.max_abs,
                               "tda_mad": deviation_stats([a - q for a, _, q in values]).mad,
                               "tddft_mad": deviation_stats([t - q for _, t, q in values]).mad}
        entry.update(kinds=kinds, below=below, only_tda=len(tda.keys() - tddft.keys()),
                     only_tddft=len(tddft.keys() - tda.keys()))
    return compared


# Tier C: measured band maxima in solution, with no pass or fail.
C_BAND = "lowest bright"
# The lowest computed singlet with at least this oscillator strength stands for the measured
# lowest bright band (workbench rule, provisional, for the chemist's review).
C_BRIGHT_F = 0.1
C_BRIGHT_SOURCE = ("Workbench rule, provisional: the lowest computed singlet state with an "
                   "oscillator strength of at least 0.1 stands for the measured lowest bright "
                   "band")
NO_C_DATA = "no reference data: the run has no tier C molecules"
NO_BRIGHT_STATE = "no bright state computed"
C_NOTE = (
    "The reference values are measured band maxima in solution, which differ from vertical "
    "excitation energies. The workbench models neither vibronic structure nor specific "
    "interactions between solute and solvent, such as hydrogen bonds, and the gas-phase values "
    "model no solvent at all, so the report shows what IEF-PCM changes. Each structure is "
    "optimised with the default ground-state method, and each UV-Vis step uses the step's "
    "defaults.")


@dataclass(frozen=True)
class ExperimentEntry:
    id: str
    name: str
    smiles: str
    solvent: str  # the solvent table's name for it (core/solvents.py)
    lambda_max_nm: float
    source: str  # the primary reference, as Jacquemin et al. 2009 give it
    band: str = C_BAND
    # The band maximum in eV when the source tabulates it in eV (Jacquemin et al. 2009 do);
    # lambda_max_nm is then converted from it, and the tier compares with this value.
    measured_ev: float | None = None

    def energy_ev(self) -> float:
        return self.measured_ev if self.measured_ev is not None else nm_to_ev(self.lambda_max_nm)


def load_c_entries(path: Path = C_FILE) -> list[ExperimentEntry]:
    """The molecules of data/uvvis_experiment.toml. Each entry gives the band maximum as its
    source tabulates it, either ``measured_ev`` or ``lambda_max_nm``. An entry whose solvent the
    workbench does not know, whose value has no source, whose band is not the lowest bright one,
    or that gives both values or neither is refused, because the tier could not compare it as
    the file states."""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    entries, seen = [], set()
    for m in data.get("molecule", []):
        where = f"{Path(path).name}, {m.get('id', '?')}"
        if m["id"] in seen:
            raise ValueError(f"{where}: the id is listed twice")
        seen.add(m["id"])
        try:
            solvent = find_solvent(m["solvent"]).name
        except Exception as error:
            raise ValueError(f"{where}: unknown solvent {m['solvent']!r}: {error}") from None
        if not str(m.get("source", "")).strip():
            raise ValueError(f"{where}: the value has no source")
        band = m.get("band", C_BAND)
        if band != C_BAND:
            raise ValueError(f"{where}: the band is {band!r}; the tier compares only "
                             f"{C_BAND!r} bands")
        if ("measured_ev" in m) == ("lambda_max_nm" in m):
            raise ValueError(f"{where}: give either measured_ev or lambda_max_nm")
        key = "measured_ev" if "measured_ev" in m else "lambda_max_nm"
        value = float(m[key])
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{where}: {key} must be a positive number")
        ev = value if key == "measured_ev" else None
        nm = ev_to_nm(value) if key == "measured_ev" else value
        entries.append(ExperimentEntry(m["id"], m["name"], m["smiles"], solvent, nm,
                                       m["source"], band, ev))
    return entries


def lowest_bright(block: ExcitedStates) -> ExcitedState | None:
    return next((s for s in singlets(block) if s.oscillator_strength >= C_BRIGHT_F), None)


def _c_phase(outcome: JobOutcome, measured_ev: float) -> dict:
    problems = job_problems({"UV-Vis": outcome}, check_device=False)
    if problems:
        return {"problem": "; ".join(problems)}
    block, problem = _block(outcome, "UV-Vis")
    if problem:
        return {"problem": problem}
    bright = lowest_bright(block)
    if bright is None:
        return {"no_bright_state": NO_BRIGHT_STATE, "states": len(singlets(block))}
    return {"state_index": bright.index, "computed_ev": bright.energy_ev,
            "computed_nm": ev_to_nm(bright.energy_ev),
            "oscillator_strength": bright.oscillator_strength,
            "deviation_ev": bright.energy_ev - measured_ev}


def _c_statistics(rows: list[dict], phase: str) -> dict:
    deviations = [r[phase]["deviation_ev"] for r in rows
                  if "deviation_ev" in (r.get(phase) or {})]
    if not deviations:
        return {"n": 0}
    d = deviation_stats(deviations)
    return {"n": d.n, "msd_ev": d.md, "mad_ev": d.mad, "rmsd_ev": d.rmsd,
            "max_abs_ev": d.max_abs}


def run_uvvis_c(run: Callable[[JobSpec], JobOutcome],
                entries: list[ExperimentEntry] | None, device: str | None = None) -> dict:
    """Tier C: each entry's structure from SMILES, optimised once with the default ground-state
    method, then the default UV-Vis step at that structure in the gas phase and in the solvent
    of the measurement (IEF-PCM). The lowest bright state of each is compared with the measured
    band maximum, and the section gives MSD, MAD and RMSD in eV for each phase. No entries (no
    reference data) runs nothing and says so. The jobs name no device, so the target's default
    runs them, unless ``device`` names one (run --uv-vis-device); the section records the
    device asked for and the devices the jobs' provenance names."""
    used: set[str] = set()
    run = _recording_devices(run, used)
    pinned = {} if device is None else {"device": device}
    suffix = _device_label(device, None)
    section: dict = {"band": C_BAND, "bright_threshold": C_BRIGHT_F,
                     "bright_source": C_BRIGHT_SOURCE, "note": C_NOTE, "rows": [],
                     "device": device, "devices_used": []}
    if not entries:
        section["no_reference_data"] = NO_C_DATA
        section["gas"] = section["pcm"] = {"n": 0}
        return section
    for entry in entries:
        measured = entry.energy_ev()
        row: dict = {"molecule": entry.id, "name": entry.name, "solvent": entry.solvent,
                     "lambda_max_nm": entry.lambda_max_nm, "measured_ev": measured,
                     "source": entry.source}
        structure = run(JobSpec.make(TIER, f"{entry.id} structure{suffix}", entry.smiles,
                                     task="opt", **pinned))
        problems = job_problems({"structure": structure}, check_device=False)
        if problems or structure.result.final_molecule is None:
            row["problem"] = "; ".join(problems) or "the structure job has no final structure"
            section["rows"].append(row)
            continue
        molecule = structure.result.final_molecule
        for phase, step in (("gas", {}), ("pcm", {"solvent": entry.solvent})):
            label = f"{entry.id} {'gas' if phase == 'gas' else 'solvent'}{suffix}"
            row[phase] = _c_phase(run(JobSpec.make(TIER, label, molecule, uv_vis=step,
                                                   **GROUND, **pinned)), measured)
        section["rows"].append(row)
    section["gas"] = _c_statistics(section["rows"], "gas")
    section["pcm"] = _c_statistics(section["rows"], "pcm")
    section["devices_used"] = sorted(used)
    return section
