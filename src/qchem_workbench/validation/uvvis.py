"""UV-Vis validation, tiers A0 and A1.

Tier A0 compares the CPU and the GPU for the same UV-Vis step: five singlet states of each of
six QUESTDB geometries, in the gas phase and in ethanol, for each UV-Vis method. Tier A1
compares the workbench with the TDDFT excitation energies and oscillator strengths that
Sarkar et al. (J. Chem. Theory Comput. 2021, 17, 1117) published for B3LYP, PBE0 and CAM-B3LYP
in aug-cc-pVTZ at the QUESTDB geometries.

Tolerances come from design 2026-11-28 section 2.8 and are provisional until a pilot run and a
chemist's review. Every comparison is inclusive (a difference equal to its tolerance passes) and
absolute.
"""

import tomllib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from ..core.methods import UV_VIS_METHODS
from ..core.molecule import Molecule
from ..core.result import ExcitedState, ExcitedStates
from .jobs import JobOutcome, JobSpec, job_problems
from .sources import DATA_DIR, Source

TIER = "uv-vis"
A0_FILE = DATA_DIR / "uvvis_a0.toml"
A1_FILE = DATA_DIR / "uvvis_sarkar_a1.toml"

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
NO_A1_DATA = ("no reference data yet: the Sarkar et al. 2021 supporting-information tables are "
              "still to be transcribed")
# State matching of tier A1. Tier A1 should match a computed state to a reference state by its
# irreducible representation (Task 18 of the UV-Vis plan). Until that exists, a reference
# state of index k (1-based, in energy order within its spin, as listed in the reference file)
# is matched to the k-th computed singlet state.
MATCHING_NOTE = ("Each reference state is matched to the computed singlet state of the same "
                 "position in energy order. The comparison does not yet match by irreducible "
                 "representation, so a state that the workbench orders differently from the "
                 "reference shows as a difference.")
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
    index: int  # 1-based, among the singlet states of the reference calculation
    label: str
    energy_ev: float
    oscillator_strength: float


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
                                      s["oscillator_strength"]) for s in entry["state"])
        for s in states:
            if s.method not in UV_VIS_METHODS:
                raise ValueError(f"{entry['id']}: unknown UV-Vis method {s.method!r}")
        cases.append(A1Case(entry["id"], molecule, entry["source"],
                            entry.get("basis", A1_BASIS), states))
    return cases


def step_settings(method: str, *, basis: str | None, states: int,
                  solvent: str | None = None) -> dict:
    """The [calculation.uv_vis] table of a validation job: singlet states by TDDFT."""
    step: dict = {"method": method, "states": states, "spin": "singlet",
                  "approximation": "tddft"}
    if basis is not None and not UV_VIS_METHODS[method].basis_fixed:
        step["basis"] = basis
    if solvent is not None:
        step["solvent"] = solvent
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


def compare_reference(reference: list[ReferenceState], block: ExcitedStates) -> dict:
    """The per-state differences between a method's reference states and a computed block,
    matched by position in energy order among the singlets (MATCHING_NOTE)."""
    computed = singlets(block)
    states = []
    for ref in sorted(reference, key=lambda r: r.index):
        if ref.index > len(computed):
            return {"problem": f"the reference state {ref.index} ({ref.label}) has no computed "
                               f"singlet state: {len(computed)} were computed"}
        c = computed[ref.index - 1]
        e_diff = abs(c.energy_ev - ref.energy_ev)
        f_diff = abs(c.oscillator_strength - ref.oscillator_strength)
        states.append({
            "index": ref.index, "label": ref.label,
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


def run_uvvis_a1(run: Callable[[JobSpec], JobOutcome], cases: list[A1Case] | None) -> dict:
    """Tier A1: each case's reference methods as UV-Vis singlet states at the case's geometry,
    compared state by state with the published values. ``None`` or an empty list of cases (no
    reference data yet) runs nothing and says so in the section."""
    if not cases:
        return a1_section([], no_reference_data=NO_A1_DATA)
    rows, skipped = [], []
    for case in cases:
        for method in case.methods():
            spec = UV_VIS_METHODS[method]
            if not spec.gpu_enabled:
                skipped.append({"molecule": case.id, "method": method,
                                "reason": spec.gpu_source})
                continue
            reference = [s for s in case.states if s.method == method]
            n = max(s.index for s in reference)
            outcome = run(JobSpec.make(
                TIER, f"{case.id} {method} {case.basis}", case.molecule,
                uv_vis=step_settings(method, basis=case.basis, states=n),
                device="gpu", **GROUND))
            row = {"molecule": case.id, "method": method, "basis": case.basis}
            problems = job_problems({"gpu": outcome})
            if not problems:
                block, problem = _block(outcome, "gpu")
                if problem:
                    problems.append(problem)
                else:
                    row.update(compare_reference(reference, block))
                    if "problem" in row:
                        problems = [row.pop("problem")]
            if problems:
                row.update(passed=False, problem="; ".join(problems))
            rows.append(row)
    return a1_section(rows, skipped=skipped)
