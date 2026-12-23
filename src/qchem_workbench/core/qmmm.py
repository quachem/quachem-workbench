"""The QM/MM setup and its checks (docs/superpowers/specs/2026-12-08-qmmm-design.md).

The 3D editor writes a QmmmSetup when the researcher finishes selecting the quantum region of a
ProteinSystem. The setup holds the quantum atoms, their charge and multiplicity and, when the
researcher chose them, the movable atoms. The cut bonds are not part of it: check_setup() works
them out from the bonds that cross the selection, and returns every reason the job would refuse
the setup, so the editor can show the same problems while the researcher selects.
"""

import copy
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field

from .calculation import CalculationRequest, Device, ResolvedCalculation, Task, resolve
from .defaults import QMMM_DEFAULTS
from .elements import ATOMIC_NUMBER
from .methods import canonical_method_name
from .protein import ProteinSystem
from .setting import ResolvedSetting
from .validation_status import METALS

METAL_NOTE = "Metals are unvalidated. Please check your work."
BoundaryScheme = Literal["rcd", "z1"]
QmmmTask = Literal["single-point", "opt"]


class QmmmSetup(BaseModel):
    """The researcher's selection on one ProteinSystem, named by its content hash."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1] = 1
    system_hash: str = Field(pattern=r"^sha256:[0-9a-f]{64}$")
    quantum_atoms: tuple[int, ...] = Field(min_length=1)
    charge: int = Field(ge=-100, le=100)
    multiplicity: int = Field(default=1, ge=1, le=20)
    # The atoms that move in an optimisation besides the quantum atoms, when the researcher
    # chose them; None takes the whole residues within the job's movable radius.
    movable_atoms: tuple[int, ...] | None = None


class QmmmRequest(BaseModel):
    """What the [qmmm] table of a job file asks for. Unset fields take their defaults."""

    model_config = ConfigDict(extra="forbid")

    task: QmmmTask = "single-point"
    method: str | None = Field(default=None, min_length=1)
    basis: str | None = Field(default=None, min_length=1)
    boundary_charges: BoundaryScheme | None = None
    movable_radius_angstrom: float | None = Field(default=None, ge=0, le=20)
    device: Device | None = None
    scf_conv_tol: float | None = Field(default=None, gt=0)
    scf_max_cycle: int | None = Field(default=None, ge=1)
    grid_level: int | None = Field(default=None, ge=0, le=9)
    opt_max_steps: int | None = Field(default=None, ge=1)


class ResolvedQmmm(BaseModel):
    """The QM/MM settings made explicit: the quantum calculation and the QM/MM settings, each
    with where its value came from."""

    model_config = ConfigDict(frozen=True)

    calculation: ResolvedCalculation
    settings: dict[str, ResolvedSetting]

    def value(self, key: str) -> Any:
        return self.settings[key].value

    def provisional_defaults(self) -> list[str]:
        keys = [f"qmmm.{k}" for k, s in self.settings.items()
                if s.provisional and s.origin != "user"]
        return sorted(self.calculation.provisional_defaults() + keys)


_USER = "Set in the job input"


def resolve_qmmm(request: QmmmRequest) -> ResolvedQmmm:
    """Every setting of a QM/MM job, from the request and the QM/MM defaults."""
    method = request.method if request.method is not None else QMMM_DEFAULTS["method"].value
    calculation = resolve(CalculationRequest(
        task=Task(request.task), method=method, basis=request.basis, device=request.device,
        scf_conv_tol=request.scf_conv_tol, scf_max_cycle=request.scf_max_cycle,
        grid_level=request.grid_level, opt_max_steps=request.opt_max_steps))
    if request.method is None:
        d = QMMM_DEFAULTS["method"]
        settings = dict(calculation.settings)
        settings["method"] = ResolvedSetting(value=canonical_method_name(method),
                                             origin="default", source=d.source,
                                             provisional=d.provisional)
        calculation = calculation.model_copy(update={"settings": settings})
    settings: dict[str, ResolvedSetting] = {}
    for key in ("boundary_charges", "movable_radius_angstrom"):
        user = getattr(request, key)
        if user is not None:
            settings[key] = ResolvedSetting(value=user, origin="user", source=_USER,
                                            provisional=False)
        else:
            d = QMMM_DEFAULTS[key]
            settings[key] = ResolvedSetting(value=copy.deepcopy(d.value), origin="default",
                                            source=d.source, provisional=d.provisional)
    for key in ("link_ratio", "max_quantum_atoms", "max_movable_atoms"):
        d = QMMM_DEFAULTS[key]
        settings[key] = ResolvedSetting(value=d.value, origin="default", source=d.source,
                                        provisional=d.provisional)
    return ResolvedQmmm(calculation=calculation, settings=settings)


def boundary_bonds(system: ProteinSystem, quantum: set[int]) -> list[tuple[int, int, float]]:
    """Every bond with one atom in the quantum region, as (quantum atom Q1, classical atom M1,
    bond order), in the order of the system's bonds."""
    cut = []
    for a, b, order in system.bonds:
        if (a in quantum) != (b in quantum):
            q, m = (a, b) if a in quantum else (b, a)
            cut.append((q, m, order))
    return cut


def movable_atoms(system: ProteinSystem, setup: QmmmSetup, radius: float) -> list[int]:
    """The atoms an optimisation moves: the quantum atoms, and the researcher's chosen atoms or
    every atom of each whole residue (or water) with an atom within `radius` ångström of a
    quantum atom. Sorted."""
    quantum = sorted(set(setup.quantum_atoms))
    if setup.movable_atoms is not None:
        return sorted(set(quantum) | set(setup.movable_atoms))
    xyz = np.array([a.xyz for a in system.atoms])
    moved = set(quantum)
    q = xyz[quantum]
    for residue in system.residues():
        r = xyz[residue]
        if (np.linalg.norm(r[:, None] - q[None], axis=-1) <= radius).any():
            moved.update(residue)
    return sorted(moved)


def _label(system: ProteinSystem, i: int) -> str:
    a = system.atoms[i]
    return f"{a.name} of {a.residue} {a.chain}{a.residue_number}{a.insertion_code} (atom {i})"


def metal_note(system: ProteinSystem, setup: QmmmSetup) -> str | None:
    """The standing note for a quantum region that holds a metal, or None."""
    in_range = [i for i in setup.quantum_atoms if 0 <= i < len(system.atoms)]
    if any(system.atoms[i].element in METALS for i in in_range):
        return METAL_NOTE
    return None


# The d-block metals of groups 3 to 11, whose partly filled d shells give the open-shell states
# that the engine probe could not converge (docs/evidence/2026-12-08-qmmm-probe, item 8). Zinc,
# cadmium and mercury (group 12) are left out: a zinc(I) doublet converged on both devices.
OPEN_SHELL_METALS = frozenset({
    "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh",
    "Pd", "Ag", "La", "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au"})


def open_shell_metal_note(system: ProteinSystem, setup: QmmmSetup) -> str | None:
    """A warning for a quantum region that holds a transition metal of groups 3 to 11 with a
    multiplicity above 2 (a high-spin state), or None. In the engine probe of 2026-12-23 an
    iron(II) quintet did not converge with the default SCF settings on the CPU or the GPU, while
    a zinc(I) doublet did. A job whose SCF does not converge fails with that reason, so the
    warning concerns the chance of a failed job, not the values of a converged one."""
    in_range = [i for i in setup.quantum_atoms if 0 <= i < len(system.atoms)]
    metals = sorted({system.atoms[i].element for i in in_range} & OPEN_SHELL_METALS)
    if not metals or setup.multiplicity <= 2:
        return None
    return (f"The quantum region holds {', '.join(metals)} in a state of multiplicity "
            f"{setup.multiplicity}. High-spin transition-metal states often fail to converge "
            "with the default SCF settings: in the engine's own test, an iron(II) quintet did not "
            "converge on the CPU or the GPU. The job then stops with an SCF that did not "
            "converge, and no energy is reported.")


def check_setup(system: ProteinSystem, setup: QmmmSetup, *, movable_radius: float | None = None,
                max_quantum_atoms: int | None = None,
                max_movable_atoms: int | None = None) -> list[str]:
    """Every reason a QM/MM job refuses this setup on this system, in plain words, or an empty
    list. The limits default to the QM/MM defaults (core/defaults.py, QMMM_DEFAULTS)."""
    radius = (QMMM_DEFAULTS["movable_radius_angstrom"].value if movable_radius is None
              else movable_radius)
    max_q = max_quantum_atoms or QMMM_DEFAULTS["max_quantum_atoms"].value
    max_m = max_movable_atoms or QMMM_DEFAULTS["max_movable_atoms"].value
    problems: list[str] = []
    if setup.system_hash != system.content_hash():
        problems.append("The setup was made for another version of the system (its system hash "
                        "differs); select the quantum region again.")
        return problems
    n = len(system.atoms)
    outside = sorted(i for i in set(setup.quantum_atoms) if not 0 <= i < n)
    if outside:
        problems.append(f"The quantum atoms {outside} are not in the system of {n} atoms.")
        return problems
    if len(set(setup.quantum_atoms)) != len(setup.quantum_atoms):
        problems.append("The quantum region lists an atom more than once.")
    quantum = set(setup.quantum_atoms)
    neighbours = system.neighbours()
    cuts = boundary_bonds(system, quantum)
    for q, m, order in cuts:
        qa, ma = system.atoms[q], system.atoms[m]
        if qa.element in METALS or ma.element in METALS:
            problems.append(f"The selection cuts the bond from {_label(system, q)} to "
                            f"{_label(system, m)}, a bond to a metal; a metal's whole first "
                            "coordination shell must be in the quantum region.")
        elif order != 1:
            problems.append(f"The selection cuts the bond of order {order:g} between "
                            f"{_label(system, q)} and {_label(system, m)}; only single bonds "
                            "can be cut.")
        elif qa.element != "C" or len(neighbours[q]) != 4 or any(
                o != 1 for _, o in neighbours[q]):
            problems.append(f"The selection cuts the bond between {_label(system, q)} and "
                            f"{_label(system, m)}, but a cut needs an sp3 carbon (four single "
                            "bonds) on the quantum side; move the boundary to a C-C bond such "
                            "as CA-CB.")
    if system.force_field.name != "amber-prmtop":
        for ligand in system.ligands:
            members = set(system.ligand_atoms(ligand))
            inside = members & quantum
            if inside and inside != members:
                problems.append(f"The ligand {ligand.name} {ligand.chain}"
                                f"{ligand.residue_number} is split between the regions; without "
                                "an imported topology a ligand lies wholly in the quantum region.")
            if not inside:
                problems.append(f"The ligand {ligand.name} {ligand.chain}"
                                f"{ligand.residue_number} is outside the quantum region; without "
                                "an imported topology the force field has no parameters for it.")
    formal = system.formal_charges()
    expected = sum(formal[i] for i in quantum)
    if expected != setup.charge:
        problems.append(f"The quantum region's charge is {setup.charge}, but the formal charges "
                        f"of its atoms add up to {expected}.")
    links = len(cuts)
    electrons = sum(ATOMIC_NUMBER[system.atoms[i].element] for i in quantum) + links \
        - setup.charge
    unpaired = setup.multiplicity - 1
    if electrons < unpaired or (electrons - unpaired) % 2:
        problems.append(f"The quantum region has {electrons} electrons, which cannot have "
                        f"multiplicity {setup.multiplicity}.")
    if len(quantum) + links > max_q:
        problems.append(f"The quantum region has {len(quantum) + links} atoms including "
                        f"{links} link atoms; the most is {max_q}.")
    moved = movable_atoms(system, setup, radius)
    if len(moved) > max_m:
        problems.append(f"An optimisation would move {len(moved)} atoms; the most is {max_m}. "
                        "Choose a smaller movable radius or fewer movable atoms.")
    return problems
