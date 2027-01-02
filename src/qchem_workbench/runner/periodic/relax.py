"""Relax a crystal or slab with ASE: the atoms in a fixed cell, or the atoms and the cell at zero
pressure.

ASE's BFGS moves the atoms, through FrechetCellFilter when the cell relaxes too. FixAtoms holds
the fixed atoms and FixSymmetry keeps the space group. Convergence is the workbench's own test on
the atoms' forces and the cell's stress after each step, because the filter scales the stress
into forces that depend on the number of atoms.
"""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import numpy as np

from ...core.cell import wrap_fractional
from ...core.crystal import PeriodicStructure
from ...core.elements import ATOMIC_NUMBER
from ...core.magnetism import symmetry_labels
from ...core.periodic import PeriodicTask, ResolvedPeriodic
from ...core.periodic_result import RelaxationStep
from ...core.units import HARTREE_TO_EV
from ..engine import to_numpy
from ..errors import CalculationFailed
from .forces import (
    EV_PER_ANGSTROM3_TO_GPA,
    HARTREE_PER_BOHR3_TO_GPA,
    HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM,
    EnergyForcesStress,
    energy_forces_stress,
)
from .magnetism import on_device
from .scf import Device, build_cell, build_kscf, run_kscf
from .symmetry import SYMPREC_ANGSTROM

VOIGT = ((0, 0), (1, 1), (2, 2), (1, 2), (0, 2), (0, 1))


@dataclass(frozen=True)
class Evaluation:
    """A converged SCF with its derivatives at one structure."""

    structure: PeriodicStructure
    mf: Any
    scf_energy: float  # without the dispersion term
    values: EnergyForcesStress


def starting_moments(resolved: ResolvedPeriodic) -> tuple[float, ...] | None:
    return None if resolved.magnetism is None else resolved.magnetism.atom_moments


class Evaluator:
    """The energy, forces and stress at each structure of a relaxation. Every step uses the
    plane-wave mesh of the first, so that the energies belong to one smooth surface, and starts
    its SCF from the density of the step before."""

    def __init__(self, resolved: ResolvedPeriodic, device: Device):
        self.resolved, self.device = resolved, device
        self.mesh = None
        self._density = None
        self._images = None

    def __call__(self, structure: PeriodicStructure) -> Evaluation:
        cell = build_cell(structure, self.resolved, self.device)
        if self.mesh is None:
            self.mesh = [int(n) for n in cell.mesh]
        cell.mesh = self.mesh
        mf = build_kscf(cell, self.resolved, self.device)
        # An atom that crossed a face has a new image in the cell, which changes the phase of
        # its orbitals at every k-point, so the old density no longer fits.
        fractional = np.array(structure.fractional_coordinates())
        images = np.rint(fractional - wrap_fractional(fractional))
        start = None
        if self._density is not None and np.array_equal(images, self._images):
            start = on_device(mf, self._density)
        energy = run_kscf(mf, self.resolved, start)
        self._density, self._images = np.array(to_numpy(mf.make_rdm1())), images
        values = energy_forces_stress(
            mf, energy, self.resolved.method,
            with_stress=self.resolved.task is PeriodicTask.RELAX_CELL,
            force_cutoff_hartree=self.resolved.value("force_cutoff_hartree"),
            starting_moments=starting_moments(self.resolved))
        return Evaluation(structure, mf, energy, values)


def _calculator(structure: PeriodicStructure, evaluate: Callable[[PeriodicStructure], Evaluation]):
    from ase.calculators.calculator import Calculator, all_changes

    class WorkbenchCalculator(Calculator):
        implemented_properties = ["energy", "forces", "stress"]
        latest: Evaluation | None = None

        def calculate(self, atoms=None, properties=("energy",), system_changes=all_changes):
            super().calculate(atoms, properties, system_changes)
            try:
                moved = structure.moved(self.atoms.get_positions(), self.atoms.cell.array)
            except ValueError as exc:
                raise CalculationFailed(
                    "relaxation_not_converged",
                    f"The relaxation reached a structure the job cannot compute: {exc}",
                    suggestions=["Start from a structure closer to equilibrium."]) from exc
            self.latest = found = evaluate(moved)
            self.results = {
                "energy": found.values.energy_hartree * HARTREE_TO_EV,
                "forces": found.values.forces_hartree_per_bohr
                * HARTREE_PER_BOHR_TO_EV_PER_ANGSTROM}
            stress = found.values.stress_hartree_per_bohr3
            if stress is not None:
                self.results["stress"] = np.array(
                    [stress[i, j] for i, j in VOIGT]) * (HARTREE_PER_BOHR3_TO_GPA
                                                         / EV_PER_ANGSTROM3_TO_GPA)

    return WorkbenchCalculator()


def relax(structure: PeriodicStructure, resolved: ResolvedPeriodic,
          evaluate: Callable[[PeriodicStructure], Evaluation],
          on_step: Callable[[RelaxationStep, PeriodicStructure], None]) -> Evaluation:
    """Relax the structure and return the SCF at the relaxed one. on_step receives every step
    with its structure, so that a relaxation that fails later keeps them. Raises
    CalculationFailed("relaxation_not_converged") at the step limit."""
    from ase import Atoms
    from ase.constraints import FixAtoms, FixSymmetry
    from ase.filters import FrechetCellFilter
    from ase.optimize import BFGS

    cell_too = resolved.task is PeriodicTask.RELAX_CELL
    # FixSymmetry reads only these numbers, so atoms with different starting moments get
    # different ones. Nothing else here uses the atoms' elements.
    labels = symmetry_labels([ATOMIC_NUMBER[e] for e in structure.elements],
                             starting_moments(resolved))
    atoms = Atoms(numbers=labels, cell=structure.lattice_vectors_angstrom,
                  positions=structure.coordinates_angstrom, pbc=True)
    constraints = []
    if resolved.value("keep_symmetry"):
        # This moves the atoms and the cell onto the space group found within the tolerance.
        constraints.append(FixSymmetry(atoms, symprec=SYMPREC_ANGSTROM,
                                       adjust_cell=cell_too))
    if structure.fixed_atoms:
        constraints.append(FixAtoms(indices=list(structure.fixed_atoms)))
    atoms.set_constraint(constraints)
    atoms.calc = calculator = _calculator(structure, evaluate)
    optimiser = BFGS(FrechetCellFilter(atoms) if cell_too else atoms, logfile=None)
    limit = resolved.value("relax_max_steps")
    force_limit = resolved.value("force_threshold_ev_per_angstrom")
    # fmax = 0 leaves the decision to the test below.
    for number, _ in enumerate(optimiser.irun(fmax=0.0, steps=limit - 1), start=1):
        force = float(np.linalg.norm(atoms.get_forces(), axis=1).max())
        stress = (float(np.abs(atoms.get_stress()).max()) * EV_PER_ANGSTROM3_TO_GPA
                  if cell_too else None)
        found = calculator.latest
        on_step(RelaxationStep(step=number, energy_hartree=found.values.energy_hartree,
                               max_force_ev_per_angstrom=force, max_stress_gpa=stress,
                               lattice=found.structure.lattice_parameters()), found.structure)
        if force < force_limit and (
                stress is None or stress < resolved.value("stress_threshold_gpa")):
            return found
    raise CalculationFailed(
        "relaxation_not_converged", f"The relaxation did not converge in {limit} steps.",
        suggestions=["Increase relax_max_steps in the [periodic] table.",
                     "Restart from the last structure, which is saved with this failed result."],
        last_energy_hartree=calculator.latest.values.energy_hartree)
