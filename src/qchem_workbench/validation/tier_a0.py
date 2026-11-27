"""Tier A0: CPU-against-GPU agreement, and Hartree-Fock and DFT energies against Psi4.

Tolerances from spec section 6, tier A0, provisional until a pilot run and a chemist's review.
"""

import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from ..core.calculation import Task
from ..core.methods import METHODS
from ..core.molecule import Molecule
from ..core.result import Result
from .jobs import JobOutcome, JobSpec, job_problems
from .psi4ref import assigned_value, output_nuclear_repulsions, output_total_energies
from .sources import DATA_DIR

A0_FILE = DATA_DIR / "a0.toml"
TOLERANCE_SOURCE = ("Spec section 6, tier A0 (provisional until a pilot run and a chemist's "
                    "review)")
# Every comparison is inclusive (a difference equal to its tolerance passes) and absolute (no
# relative scaling). The gradient metric is the largest absolute difference of any single
# Cartesian component over all atoms, not an RMS or a per-atom norm (docs/decisions.md).
TOLERANCES = {
    "energy_hartree": 1e-6,
    "gradient_hartree_per_bohr": 1e-5,
    "frequency_cm1": 0.5,
    "psi4_nuclear_repulsion_hartree": 1e-8,
    "psi4_hf_energy_hartree": 1e-6,
    "psi4_dft_energy_hartree": 5e-5,
}
# PySCF 2.15.1's bohr radius in angstrom (pyscf.data.nist.BOHR, CODATA 2010). The engine builds
# molecules with it, and runner/symmetry.py uses the same value. The engine test
# test_the_nuclear_repulsion_of_bh_at_one_angstrom_is_5_times_bohr_in_hartree shows it.
PYSCF_BOHR_ANGSTROM = 0.52917721092
# Methods whose energy includes a dispersion term that the result must record, from the
# method metadata (MethodSpec.has_dispersion, with its source).
DISPERSION_METHODS = tuple(name for name, spec in METHODS.items() if spec.has_dispersion)


@dataclass(frozen=True)
class A0Molecule:
    id: str
    smiles: str


@dataclass(frozen=True)
class Psi4Case:
    id: str
    kind: str  # "hf" or "dft"
    method: str
    basis: str
    source: str  # key in data/sources.toml
    molecule: Molecule
    nuclear_repulsion: dict | None
    energy: dict
    # The bohr radius in angstrom that Psi4 used to place the nuclei of this case's reference.
    bohr_angstrom: float


def psi4_molecule(xyz: str, unit: str, psi4_bohr_angstrom: float, name: str) -> Molecule:
    """The molecule of a Psi4 reference, with its nuclei where Psi4 placed them.

    Psi4 converts an angstrom coordinate x to x / psi4_bohr_angstrom bohr, and the engine
    converts the angstrom coordinate it receives to x / PYSCF_BOHR_ANGSTROM bohr. Scaling each
    angstrom coordinate by PYSCF_BOHR_ANGSTROM / psi4_bohr_angstrom puts the nuclei at the same
    bohr positions. A geometry given in bohr is converted with the engine's constant, so the
    nuclei sit at the given bohr positions.
    """
    molecule = Molecule.from_xyz(xyz, name=name)
    if unit == "bohr":
        factor = PYSCF_BOHR_ANGSTROM
    elif unit == "angstrom":
        factor = PYSCF_BOHR_ANGSTROM / psi4_bohr_angstrom
    else:
        raise ValueError(f"psi4 case {name}: unit must be angstrom or bohr")
    return molecule.model_copy(update={"coordinates_angstrom": tuple(
        tuple(v * factor for v in row) for row in molecule.coordinates_angstrom)})


def load_a0(path: Path = A0_FILE) -> tuple[list[A0Molecule], list[Psi4Case]]:
    data = tomllib.loads(Path(path).read_text(encoding="utf-8"))
    molecules = [A0Molecule(m["id"], m["smiles"]) for m in data["molecule"]]
    cases = []
    for c in data["psi4"]:
        if c["kind"] not in ("hf", "dft"):
            raise ValueError(f"psi4 case {c['id']}: kind must be hf or dft")
        cases.append(Psi4Case(c["id"], c["kind"], c["method"], c["basis"], c["source"],
                              psi4_molecule(c["xyz"], c.get("unit", "angstrom"),
                                            c["psi4_bohr_angstrom"], c["id"]),
                              c.get("nuclear_repulsion"), c["energy"],
                              c["psi4_bohr_angstrom"]))
    return molecules, cases


def psi4_reference_value(spec: dict, text: str) -> float:
    if "variable" in spec:
        value = assigned_value(text, spec["variable"])
        if "index" in spec:
            if not isinstance(value, list):
                raise ValueError(f"{spec['variable']} is a number, not a list")
            return value[spec["index"]]
        if isinstance(value, list):
            raise ValueError(f"{spec['variable']} is a list; the case needs an index")
        return value
    if "output_nuclear_repulsion_occurrence" in spec:
        values, line = output_nuclear_repulsions(text), "Nuclear repulsion"
        occurrence = spec["output_nuclear_repulsion_occurrence"]
    else:
        values, line = output_total_energies(text), "Total Energy"
        occurrence = spec["total_energy_occurrence"]
    if not 1 <= occurrence <= len(values):
        raise ValueError(f"the output has {len(values)} {line} lines, not {occurrence}")
    return values[occurrence - 1]


def _max_abs_difference(a, b, what: str) -> float:
    if len(a) != len(b):
        raise ValueError(f"{len(a)} {what} on the cpu, {len(b)} {what} on the gpu")
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def _by_frequency(vibrations) -> tuple[list[float], list[float]]:
    """Frequencies and the intensities that belong to them, in ascending frequency order.

    Result does not order the frequencies (Vibrations says only that an imaginary one is
    negative), so both devices are sorted the same way; ascending puts imaginary modes first.
    """
    pairs = sorted(zip(vibrations.frequencies_cm1, vibrations.ir_intensities_km_mol,
                       strict=True))
    return [f for f, _ in pairs], [i for _, i in pairs]


def compare_devices(cpu: Result, gpu: Result) -> dict:
    """The largest CPU-against-GPU differences of two results for the same job.

    A frequency job without vibrations on either device fails. A different atom count in the
    gradients or a different number of frequencies raises ValueError, stating both counts.
    """
    record = {"energy_difference_hartree": abs(cpu.energy_hartree - gpu.energy_hartree)}
    missing = [device for device, result in (("cpu", cpu), ("gpu", gpu))
               if result.provenance.task is Task.FREQ and result.vibrations is None]
    if missing:
        record["problem"] = "; ".join(f"the {d} result has no vibrations" for d in missing)
    elif cpu.vibrations is not None and gpu.vibrations is not None:
        cg = cpu.vibrations.residual_gradient.gradient_hartree_per_bohr
        gg = gpu.vibrations.residual_gradient.gradient_hartree_per_bohr
        if len(cg) != len(gg):
            raise ValueError(f"gradients of {len(cg)} atoms on the cpu, {len(gg)} atoms on "
                             "the gpu")
        record["gradient_difference_hartree_per_bohr"] = max(
            _max_abs_difference(a, b, "gradient components") for a, b in zip(cg, gg, strict=True))
        cpu_freq, cpu_int = _by_frequency(cpu.vibrations)
        gpu_freq, gpu_int = _by_frequency(gpu.vibrations)
        record["frequency_difference_cm1"] = _max_abs_difference(cpu_freq, gpu_freq,
                                                                 "frequencies")
        record["intensity_difference_km_mol"] = _max_abs_difference(cpu_int, gpu_int,
                                                                    "intensities")
    limits = (("energy_difference_hartree", "energy_hartree"),
              ("gradient_difference_hartree_per_bohr", "gradient_hartree_per_bohr"),
              ("frequency_difference_cm1", "frequency_cm1"))
    record["passed"] = "problem" not in record and all(
        record[k] <= TOLERANCES[t] for k, t in limits if k in record)
    return record


def run_device_comparison(run: Callable[[JobSpec], JobOutcome], molecules: list[A0Molecule],
                          methods: tuple[str, ...]) -> tuple[list[dict], list[dict]]:
    rows, skipped = [], []
    for method in methods:
        spec = METHODS[method]
        if not spec.gpu_enabled:
            skipped.append({"method": method, "reason": spec.gpu_source})
            continue
        task = "freq" if spec.cpu_gradients else "single-point"
        for molecule in molecules:
            outcomes = {device: run(JobSpec.make("a0", f"{molecule.id} {method} {device}",
                                                 molecule.smiles, task=task, method=method,
                                                 device=device))
                        for device in ("cpu", "gpu")}
            row = {"molecule": molecule.id, "method": method, "task": task}
            problems = job_problems(outcomes)
            if not problems:
                try:
                    row.update(compare_devices(outcomes["cpu"].result, outcomes["gpu"].result))
                except ValueError as error:
                    problems = [str(error)]
            if problems:
                row.update(passed=False, problem="; ".join(problems))
            rows.append(row)
    return rows, skipped


def run_psi4_comparison(run: Callable[[JobSpec], JobOutcome], cases: list[Psi4Case],
                        texts: dict[str, str], urls: dict[str, str]) -> list[dict]:
    rows = []
    for case in cases:
        outcome = run(JobSpec.make("a0", f"psi4 {case.id}", case.molecule, task="single-point",
                                   method=case.method, basis=case.basis, device="cpu"))
        row = {"case": case.id, "kind": case.kind, "method": case.method, "basis": case.basis,
               "reference_source": urls[case.source]}
        text = texts[case.source]
        energy_ref = psi4_reference_value(case.energy, text)
        problems = job_problems({"cpu": outcome})
        result = outcome.result
        if problems:
            row.update(passed=False, problem="; ".join(problems), energy_reference=energy_ref)
            rows.append(row)
            continue
        passed = True
        if case.nuclear_repulsion is not None:
            nuc_ref = psi4_reference_value(case.nuclear_repulsion, text)
            if result.nuclear_repulsion_hartree is None:
                row.update(passed=False, problem="the result records no nuclear repulsion",
                           nuclear_repulsion_reference=nuc_ref, energy_reference=energy_ref)
                rows.append(row)
                continue
            nuc_diff = abs(result.nuclear_repulsion_hartree - nuc_ref)
            row.update(nuclear_repulsion_reference=nuc_ref,
                       nuclear_repulsion_computed=result.nuclear_repulsion_hartree,
                       nuclear_repulsion_difference=nuc_diff)
            passed = nuc_diff <= TOLERANCES["psi4_nuclear_repulsion_hartree"]
        else:
            row["geometry_check"] = "none: the reference gives no nuclear repulsion"
        # The workbench's DFT methods include a dispersion correction that Psi4's references
        # lack, so the comparison removes the term the result records. A method with a
        # dispersion correction whose result records none is an error, never a zero term.
        if case.method in DISPERSION_METHODS and result.dispersion_hartree is None:
            raise ValueError(f"{case.id}: {case.method} includes a dispersion correction, but "
                             "the result records dispersion_hartree as None")
        computed = result.energy_hartree - (result.dispersion_hartree or 0.0)
        tolerance = TOLERANCES["psi4_hf_energy_hartree" if case.kind == "hf"
                               else "psi4_dft_energy_hartree"]
        difference = abs(computed - energy_ref)
        row.update(energy_reference=energy_ref, energy_computed=computed,
                   energy_difference=difference, energy_tolerance=tolerance,
                   dispersion_removed_hartree=result.dispersion_hartree or 0.0,
                   passed=passed and difference <= tolerance)
        rows.append(row)
    return rows
