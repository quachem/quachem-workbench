"""Which capabilities the validation suite has shown correct, and the note for every other one.

Validation does not gate a feature (docs/principles.md, "Claims and evidence"). A capability
ships when it works, and until a validation tier has compared it with published reference data,
every job that uses it carries the note "<Feature> is unvalidated. Please check your work." on the
New job form, the approval screen, the job page, the result's warnings and the command line.

Each entry of REGISTRY names the reference data and tier that validate the capability, with the
evidence for a validated one and the planned run for any other. The seed is conservative: a
capability counts as validated only when a published validation report compares it with
reference data. docs/validation-status.md is written from this registry:

    python -m uv run python -m qchem_workbench.core.validation_status docs/validation-status.md

and tests/unit/test_validation_status.py fails when the committed page differs from it.
"""

import argparse
import sys
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict

from .basis import display_name
from .calculation import ResolvedCalculation, Task
from .elements import ELEMENTS, METALS
from .methods import BASIS_DISPLAY, METHODS, UV_VIS_METHODS, method_display

# validated: a published validation report compares the capability with reference data.
# queued: a tier and its reference data are named and waiting to run. running: a run has
# started and its report is not published yet. not planned: no tier can validate it, such as a
# researcher's own script.
Status = Literal["validated", "queued", "running", "not planned"]

NOTE_END = "Please check your work."

_WORKSTATION = "docs/evidence/2026-11-28-validation-workstation/README.md"
_A1_RESCORED = "docs/evidence/2026-11-28-validation-workstation/a1-rescored-2026-11-30/README.md"
_GROUND_STATE_DATA = ("GMTKN55 isomer and conformer subsets (Goerigk et al. 2017); Shimanouchi "
                      "NSRDS-NBS 39 fundamentals; NIST CCCBDB geometries and dipoles; Psi4 test "
                      "suite")
_UV_VIS = "docs/evidence/2026-12-31-uv-vis-validation/README.md"
_COVERAGE = "docs/evidence/2026-12-31-coverage/README.md"
_BARRIERS = "docs/evidence/2026-12-31-ts-barriers/README.md"
# The UV-Vis levels that tiers A1 and B compared with reference data: (method, basis set,
# approximation), the approximation "tddft" or "tda" (TDHF or CIS for Hartree-Fock). A level
# counts only with its own approximation, so a report on TDA adds its levels here one by one.
VALIDATED_UV_VIS_LEVELS: frozenset[tuple[str, str, str]] = frozenset(
    {(m, "def2-tzvp", "tddft") for m in ("cam-b3lyp", "pbe0", "b3lyp", "hf")}
    | {(m, "aug-cc-pvtz", "tddft") for m in ("cam-b3lyp", "pbe0", "b3lyp")}
    | {("wb97x-3c", "grimme vdzp", "tddft")})
_ALL_TASKS = frozenset(Task)
_HESSIAN_TASKS = frozenset({Task.FREQ, Task.OPT_FREQ, Task.TS})

# The elements of the molecules the published tiers computed: GMTKN55 ISO34, TAUT15, ACONF, SCONF,
# BUT14DIOL and Amino20x4 (H, C, N, O and S), and the Shimanouchi set (adds F and Cl).
VALIDATED_ELEMENTS: frozenset[str] = frozenset({"H", "C", "N", "O", "F", "S", "Cl"})
# The elements whose molecules were compared for single-point energies only: GMTKN55 PA26 (Si and
# P), HEAVY28 (Br, Sb, Te and I) and the barriers of BHDIV10 and INV24 (B). HEAVY28 also holds the
# hydrides of lead and bismuth, which keep the metals note, because weak interactions of two
# hydrides say little about metals.
ENERGY_ONLY_ELEMENTS: frozenset[str] = frozenset({"B", "Si", "P", "Br", "Sb", "Te", "I"})
# The charges compared for single-point energies: PA26 holds cations of charge +1, and BH76 small
# anions of charge -1.
ENERGY_ONLY_CHARGES: frozenset[int] = frozenset({-1, 1})
# The largest molecule the published tiers computed: GMTKN55 Amino20x4 reaches 36 atoms.
LARGEST_VALIDATED_ATOMS = 36


@dataclass(frozen=True)
class Capability:
    """One entry of the validation pipeline. `subject` begins the note, and `plural` chooses
    "are" over "is". For a validated capability, `evidence` is the published report; otherwise
    `plan` says which run will validate it."""

    key: str
    kind: Literal["method", "property", "spectrum", "solvent", "elements", "charge", "size",
                  "job type"]
    subject: str
    plural: bool
    status: Status
    tier: str
    reference: str
    evidence: str | None = None
    plan: str | None = None
    # For a method entry: the tasks the evidence covers.
    tasks: frozenset[Task] = _ALL_TASKS

    @property
    def validated(self) -> bool:
        return self.status == "validated"

    def note(self, subject: str | None = None) -> str:
        """The note a job that uses this capability carries, while it is unvalidated."""
        text = subject or self.subject
        return f"{text} {'are' if self.plural else 'is'} unvalidated. {NOTE_END}"


def _method(name: str, basis: str | None = None, *, tier: str, evidence: str,
            tasks: frozenset[Task] = _ALL_TASKS, reference: str = _GROUND_STATE_DATA
            ) -> Capability:
    spec = METHODS[name]
    basis = basis or spec.default_basis
    return Capability(key=f"method:{name}/{basis}", kind="method",
                      subject=method_display(name, basis), plural=False, status="validated",
                      tier=tier, reference=reference, evidence=evidence, tasks=tasks)


_REGISTRY: tuple[Capability, ...] = (
    _method("r2scan-3c", tier="A1, B and C", evidence=_A1_RESCORED),
    _method("wb97x-3c", tier="A0, B and C", evidence=_WORKSTATION),
    _method("b3lyp-d3bj", tier="A0, B and C", evidence=_WORKSTATION),
    _method("pbe0-d3bj", tier="A0, B and C", evidence=_WORKSTATION),
    _method("pbe0-d3bj", "def2-qzvp", tier="A1 (ACONF energies)", evidence=_A1_RESCORED,
            tasks=frozenset({Task.SINGLE_POINT}),
            reference="GMTKN55 ACONF published PBE0-D3(BJ)/def2-QZVP results"),
    _method("wb97x-v", tier="A0, B and C", evidence=_WORKSTATION),
    _method("hf", tier="A0, B and C", evidence=_WORKSTATION),
    Capability(
        key="method:other", kind="method", subject="This method and basis set", plural=False,
        status="queued", tier="A0 and B",
        reference="GMTKN55 isomer and conformer subsets, in the chosen basis set",
        plan="Run tiers A0 and B for each method in the curated basis sets of the New job form"),
    Capability(
        key="elements:organic", kind="elements",
        subject="Molecules of H, C, N, O, F, S and Cl", plural=True, status="validated",
        tier="A0, B and C", reference=_GROUND_STATE_DATA, evidence=_WORKSTATION),
    Capability(
        key="elements:metals", kind="elements", subject="Metals", plural=True, status="queued",
        tier="B", reference="MOR41 closed-shell metal-organic reactions (Dohm et al., J. Chem. "
        "Theory Comput. 2018, 14, 2596)",
        plan="Add the MOR41 reactions to tier B"),
    Capability(
        key="elements:other", kind="elements", subject="Molecules with other elements",
        plural=True, status="queued", tier="C",
        reference="Shimanouchi NSRDS-NBS 39 fundamentals and NIST CCCBDB geometries of small "
                  "molecules with Si, P, Br and I",
        plan="Add molecules of these elements to tier C"),
    Capability(
        key="elements:energies", kind="elements",
        subject="Single-point energies of molecules with Si, P, Br, Sb, Te and I", plural=True,
        status="validated", tier="A1 and B",
        reference="GMTKN55 PA26 proton affinities (Si and P) and HEAVY28 interaction energies "
                  "of hydrides (Br, Sb, Te and I)",
        evidence=_COVERAGE),
    Capability(
        key="elements:boron-energies", kind="elements",
        subject="Single-point energies of molecules with B", plural=True, status="validated",
        tier="A1 and B",
        reference="GMTKN55 BHDIV10 and INV24 barrier heights (six reactions with boron)",
        evidence=_BARRIERS),
    Capability(
        key="charge:ions", kind="charge", subject="Charged molecules", plural=True,
        status="queued", tier="B",
        reference="Measured structures and vibrational frequencies of closed-shell ions, still "
                  "to be chosen",
        plan="Choose reference data for the structures and frequencies of ions. Energies of "
             "charge +1 and -1 are validated"),
    Capability(
        key="charge:cation-energies", kind="charge",
        subject="Single-point energies of cations of charge +1", plural=True,
        status="validated", tier="A1 and B",
        reference="GMTKN55 PA26 proton affinities (closed-shell cations)", evidence=_COVERAGE),
    Capability(
        key="charge:anion-energies", kind="charge",
        subject="Single-point energies of anions of charge -1", plural=True,
        status="validated", tier="A1 and B",
        reference="GMTKN55 BH76 barrier heights of substitutions by fluoride, chloride and "
                  "hydroxide ions, whose errors are smaller with diffuse functions",
        evidence=_BARRIERS),
    Capability(
        key="size:large", kind="size",
        subject=f"Molecules of more than {LARGEST_VALIDATED_ATOMS} atoms", plural=True,
        status="queued", tier="B",
        reference="GMTKN55 PCONF21 (37 to 43 atoms) and MCONF (33 atoms); L7 large "
                  "non-covalent complexes, 48 to 112 atoms (Sedlak et al., J. Chem. Theory "
                  "Comput. 2013, 9, 3364); S30L host-guest complexes, 69 to 205 atoms (Sure and "
                  "Grimme, J. Chem. Theory Comput. 2015, 11, 3785)",
        plan="Run tier B on PCONF21, MCONF, L7 and S30L on a data-centre GPU "
             "(validation/large.py)"),
    Capability(
        key="property:thermochemistry", kind="property", subject="Thermochemistry",
        plural=False, status="queued", tier="C",
        reference="NIST CCCBDB experimental entropies and heat capacities",
        plan="Compare RRHO entropies and heat capacities in tier C"),
    Capability(
        key="property:ir-intensities", kind="property", subject="IR intensities", plural=True,
        status="queued", tier="C", reference="NIST CCCBDB experimental IR intensities",
        plan="Compare computed intensities in tier C"),
    Capability(
        key="spectrum:uv-vis", kind="spectrum", subject="UV-Vis spectra", plural=True,
        status="validated", tier="A0, A1, B and C",
        reference="GPU against CPU spectra; Sarkar et al. 2021 TD-DFT excitation energies on "
                  "QUESTDB geometries; QUESTDB theoretical best estimates; Jacquemin et al. "
                  "2009 measured band maxima",
        evidence=_UV_VIS),
    Capability(
        key="spectrum:uv-vis-other", kind="spectrum",
        subject="UV-Vis spectra with this method", plural=True, status="queued", tier="B",
        reference="QUESTDB theoretical best estimates; for TDA in aug-cc-pVTZ, the values of "
                  "Liang et al., J. Chem. Theory Comput. 2022, 18, 3460",
        plan="Run the profile uv-vis-tda-bases: tier B with the Tamm-Dancoff approximation "
             "(every method in its default basis set, and CAM-B3LYP, PBE0 and B3LYP in "
             "def2-SVP), and with full TDDFT for the three functionals in def2-SVP and "
             "def2-TZVPD. The published report covers full TDDFT with CAM-B3LYP, PBE0, "
             "B3LYP and HF in def2-TZVP, with ωB97X-3c, and with the three functionals in "
             "aug-cc-pVTZ"),
    Capability(
        key="spectrum:nmr", kind="spectrum", subject="NMR shifts", plural=True,
        status="queued", tier="A0 and C",
        reference="GPU against CPU shieldings; DELTA50 measured shifts (Cohen et al. 2023); "
                  "Teale et al. 2013 once its full text is read",
        plan="Tier A0 passed: GPU and CPU shieldings agree within 1e-3 ppm "
             "(docs/evidence/2026-12-23-nmr-tier-a0). Tier C compared shifts with DELTA50's "
             "measured shifts (docs/evidence/2026-12-24-nmr-delta50): with the fitted line, "
             "leave-one-out RMSD 0.12 to 0.14 ppm for 1H and 1.8 to 2.1 ppm for 13C, on the "
             "molecules the line was fitted to. Left: DELTA50's independent probe set and a "
             "chemist's review"),
    Capability(
        key="solvent:pcm", kind="solvent", subject="Solvent models", plural=True,
        status="validated", tier="C",
        reference="Jacquemin et al. 2009 band maxima measured in solution",
        evidence=_UV_VIS),
    Capability(
        key="job-type:qmmm", kind="job type", subject="QM/MM", plural=False, status="queued",
        tier="Q0, Q1 and Q2",
        reference="Psi4 tests/extern1 (embedding); full-DFT side-chain deprotonation energies "
                  "beside Wang and Truhlar, J. Chem. Theory Comput. 2010, 6, 359 (boundary); "
                  "Sun and Ryde, J. Chem. Theory Comput. 2025, 21, 7711, Table 1 (carmofur in "
                  "the SARS-CoV-2 main protease)",
        plan="Run the QM/MM tiers of the QM/MM plan (docs/superpowers/plans/2026-12-08-qmmm.md, "
             "Tasks 29 to 31)"),
    Capability(
        key="job-type:periodic", kind="job type", subject="Periodic DFT", plural=False,
        status="queued", tier="A0, A1, B and C for crystals",
        reference="The all-electron PBE equations of state of Bosoni et al., Nat. Rev. Phys. "
                  "2024, 6, 45; measured band gaps (Borlido et al., J. Chem. Theory Comput. "
                  "2019, 15, 5069); measured lattice constants (Hao et al., Phys. Rev. B 2012, "
                  "85, 014111); the revised X23 molecular crystals (Dolgonos, Hoja and Boese, "
                  "Phys. Chem. Chem. Phys. 2019, 21, 24333)",
        plan="Run the crystal tiers of docs/superpowers/plans/2026-12-08-periodic-dft.md, Tasks "
             "19 to 22"),
    Capability(
        key="job-type:transition-state", kind="job type", subject="Transition-state searches",
        plural=True, status="queued", tier="A1, B and the search tier",
        reference="GMTKN55 closed-shell barrier heights (BHPERI, BHDIV10, BHROT27, INV24, PX13, "
                  "WCPT18 and the closed-shell reactions of BH76); success rate of searches "
                  "from perturbed guesses",
        plan="The energies of barriers are compared "
             "(docs/evidence/2026-12-31-ts-barriers). The search tier is running: Task 29 of "
             "docs/superpowers/plans/2026-11-28-transition-states.md"),
    Capability(
        key="job-type:relaxed-scan", kind="job type", subject="Relaxed scans", plural=True,
        status="queued", tier="the search tier",
        reference="Guesses from relaxed scans along the reaction coordinate of the barrier "
                  "subsets",
        plan="Start searches from scan guesses in the search tier of the transition-state plan"),
    Capability(
        key="job-type:custom-script", kind="job type", subject="Your own scripts", plural=True,
        status="not planned", tier="none",
        reference="none: the chemistry of a script is the researcher's own",
        plan="None; every script job carries the note"),
)

REGISTRY: dict[str, Capability] = {c.key: c for c in _REGISTRY}


def lookup(key: str) -> Capability:
    """The registry entry for `key`. Raises KeyError for a key the registry does not hold."""
    return REGISTRY[key]


class UnvalidatedCapability(BaseModel):
    """A capability a job uses that the validation suite has not yet shown correct, and the note
    the job carries for it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    key: str
    note: str


def _flag(key: str, subject: str | None = None) -> UnvalidatedCapability:
    return UnvalidatedCapability(key=key, note=REGISTRY[key].note(subject))


def method_capability(method: str, basis: str, task: Task) -> Capability:
    """The registry entry for this method in this basis set, for this task."""
    entry = REGISTRY.get(f"method:{method}/{basis}")
    if entry is not None and task in entry.tasks:
        return entry
    return REGISTRY["method:other"]


def _uv_vis_flag(uv_vis) -> UnvalidatedCapability:
    """The entry of a UV-Vis step, by the method, basis set and approximation it uses."""
    name, basis = uv_vis["method"].value, uv_vis["basis"].value
    approximation = uv_vis["approximation"].value
    if (name, basis.lower(), approximation) in VALIDATED_UV_VIS_LEVELS:
        return _flag("spectrum:uv-vis")
    method = UV_VIS_METHODS[name]
    level = method.display
    if not method.basis_fixed:
        level += f"/{BASIS_DISPLAY.get(basis) or display_name(basis)}"
    if approximation == "tda":
        level += " (TDA)"
    return _flag("spectrum:uv-vis-other", f"UV-Vis spectra with {level}")


def unvalidated_capabilities(calculation: ResolvedCalculation, elements: Iterable[str],
                             charges: Iterable[int] = (), atom_counts: Iterable[int] = ()
                             ) -> tuple[UnvalidatedCapability, ...]:
    """Every capability a job of this calculation on molecules of these elements, charges and
    numbers of atoms uses that is not validated, in the order the registry lists them."""
    found: list[UnvalidatedCapability] = []
    method, basis = calculation.value("method"), calculation.value("basis")
    entry = method_capability(method, basis, calculation.task)
    if not entry.validated:
        found.append(_flag(entry.key, method_display(method, basis)))
    energy_only = (calculation.task is Task.SINGLE_POINT and calculation.uv_vis is None
                   and calculation.nmr is None)
    present = set(elements)
    if present & METALS:
        found.append(_flag("elements:metals"))
    compared = VALIDATED_ELEMENTS | (ENERGY_ONLY_ELEMENTS if energy_only else frozenset())
    others = sorted(present - compared - METALS,
                    key=lambda e: ELEMENTS.index(e) if e in ELEMENTS else len(ELEMENTS))
    if others:
        found.append(_flag("elements:other", f"Molecules with {', '.join(others)}"))
    if any(c not in ({0} | ENERGY_ONLY_CHARGES if energy_only else {0}) for c in charges):
        found.append(_flag("charge:ions"))
    if any(n > LARGEST_VALIDATED_ATOMS for n in atom_counts):
        found.append(_flag("size:large"))
    if calculation.task in _HESSIAN_TASKS:
        found.append(_flag("property:thermochemistry"))
        found.append(_flag("property:ir-intensities"))
    if calculation.task is Task.TS:
        found.append(_flag("job-type:transition-state"))
    if calculation.task is Task.SCAN:
        found.append(_flag("job-type:relaxed-scan"))
    if calculation.uv_vis is not None:
        found.append(_uv_vis_flag(calculation.uv_vis))
        if calculation.uv_vis["solvent"].value is not None:
            found.append(_flag("solvent:pcm"))
    if calculation.nmr is not None:
        found.append(_flag("spectrum:nmr"))
    return tuple(f for f in found if not REGISTRY[f.key].validated)


def qmmm_capabilities(calculation: ResolvedCalculation, qmmm) -> tuple[UnvalidatedCapability,
                                                                         ...]:
    """The notes a QM/MM job carries: its quantum method's when that is unvalidated, QM/MM's
    own, and the metal note when the quantum region holds a metal (qmmm is a QmmmJob)."""
    found: list[UnvalidatedCapability] = []
    method, basis = calculation.value("method"), calculation.value("basis")
    entry = method_capability(method, basis, calculation.task)
    if not entry.validated:
        found.append(_flag(entry.key, method_display(method, basis)))
    found.append(_flag("job-type:qmmm"))
    if qmmm.metal_note is not None:
        found.append(_flag("elements:metals"))
    return tuple(f for f in found if not REGISTRY[f.key].validated)


def periodic_capabilities(periodic) -> tuple[UnvalidatedCapability, ...]:
    """The notes a periodic job carries: periodic DFT's own, the metal note when it holds a
    metal or runs with smearing, and the note for other elements outside the validated set
    (periodic is a PeriodicJob)."""
    present = set(periodic.structure.elements)
    found = [_flag("job-type:periodic")]
    if present & METALS or periodic.resolved.value("smearing") is not None:
        found.append(_flag("elements:metals"))
    others = sorted(present - VALIDATED_ELEMENTS - METALS, key=ELEMENTS.index)
    if others:
        found.append(_flag("elements:other", f"Crystals with {', '.join(others)}"))
    return tuple(f for f in found if not REGISTRY[f.key].validated)


def preparation_capabilities() -> tuple[UnvalidatedCapability, ...]:
    """The note a protein preparation carries: QM/MM's, whose structures it prepares."""
    return (_flag("job-type:qmmm"),)


def custom_script_capabilities() -> tuple[UnvalidatedCapability, ...]:
    """The notes a custom script job carries."""
    return (_flag("job-type:custom-script"),)


# The docs page --------------------------------------------------------------------------------

DEFAULT_PAGE = Path("docs") / "validation-status.md"
REGENERATE = ("python -m uv run python -m qchem_workbench.core.validation_status "
              "docs/validation-status.md")


def _link(path: str | None) -> str:
    if path is None:
        return ""
    relative = path.removeprefix("docs/")
    return f"[{Path(relative).parent.name}]({relative})"


def render_page() -> str:
    """docs/validation-status.md, written from the registry."""
    lines = [
        "# Validation status",
        "",
        "This page lists every capability of the workbench with its validation status. The "
        "workbench writes it from `src/qchem_workbench/core/validation_status.py`; regenerate it "
        f"with `{REGENERATE}`.",
        "",
        "A capability is validated when a published validation report compares it with "
        "reference data. A job that uses any other capability carries the note "
        f"\"<Feature> is unvalidated. {NOTE_END}\" on the New job form, the approval screen, "
        "the job page, the result's warnings and the command line (`docs/principles.md`, "
        "\"Claims and evidence\"). The validated entries cover closed-shell molecules "
        "computed with the default numerical settings, in the gas phase except for UV-Vis "
        "spectra. So far, they cover molecules of up to "
        f"{LARGEST_VALIDATED_ATOMS} atoms.",
        "",
        "| Capability | Status | Tier | Reference data | Evidence or plan "
        "| Note while unvalidated |",
        "|---|---|---|---|---|---|",
    ]
    for c in _REGISTRY:
        subject = c.subject
        if c.kind == "method" and c.validated and c.tasks != _ALL_TASKS:
            subject += " (" + ", ".join(t.value for t in Task if t in c.tasks) + ")"
        where = _link(c.evidence) if c.validated else (c.plan or "")
        note = "" if c.validated else c.note()
        lines.append(f"| {subject} | {c.status} | {c.tier} | {c.reference} | {where} | {note} |")
    lines += [
        "",
        "Every method and basis set not listed as validated, such as a method in a basis set "
        "other than its default, carries the note of the \"This method and basis set\" row with "
        "its own name, for example \"B3LYP-D3(BJ)/6-31G* is unvalidated. Please check your "
        "work.\" The \"Molecules with other elements\" note names the elements, for example "
        "\"Molecules with Br, I are unvalidated. Please check your work.\" The \"UV-Vis spectra "
        "with this method\" note names the method, the basis set and TDA, for example \"UV-Vis "
        "spectra with PBE0/def2-TZVP (TDA) are unvalidated. Please check your work.\"",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m qchem_workbench.core.validation_status",
        description="Write the validation status page from the registry.")
    parser.add_argument("path", nargs="?", default=str(DEFAULT_PAGE))
    args = parser.parse_args(argv)
    path = Path(args.path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_page(), encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())


# The cluster environments (by their PySCF and GPU4PySCF versions) on which the validation suite
# has run. A result computed in any other cluster environment carries environment_note().
VALIDATED_ENVIRONMENTS: frozenset[tuple[str | None, str | None]] = frozenset()


def environment_note(provenance) -> str | None:
    """The note of a result computed with a cluster's own PySCF that the validation suite has
    not run on, or None for a result from the engine image (docs/decisions.md, "Cluster
    software on Slurm")."""
    env = getattr(provenance, "environment", None)
    if env is None:
        return None
    packages = env.packages
    key = (packages.get("pyscf"),
           packages.get("gpu4pyscf") or packages.get("gpu4pyscf-cuda12x"))
    if key in VALIDATED_ENVIRONMENTS:
        return None
    version = packages.get("pyscf") or "of unknown version"
    if env.setup == "module":
        return (f"Results from PySCF {version} in the cluster's module "
                f"{' '.join(env.modules)} are unvalidated. {NOTE_END}")
    if env.setup == "uv":
        return (f"Results from PySCF {version} installed with uv on the cluster are "
                f"unvalidated. {NOTE_END}")
    return f"Results from the cluster's PySCF {version} are unvalidated. {NOTE_END}"


def result_notes(spec_notes, result) -> list[str]:
    """The job's notes, with the cluster-environment note of its result after them."""
    notes = list(spec_notes)
    extra = environment_note(result.provenance) if result is not None else None
    return notes + [extra] if extra and extra not in notes else notes

