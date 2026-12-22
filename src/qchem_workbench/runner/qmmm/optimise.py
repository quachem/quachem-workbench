"""The QM/MM optimisation (QM/MM design, decision 2): one geomeTRIC optimisation whose
coordinates are only the movable atoms (the quantum atoms and the movable shell), with the exact
QM/MM gradient at every step and the rest of the system fixed.

The workbench's engine for geomeTRIC follows PySCF 2.15.1's own (pyscf/geomopt/
geometric_solver.py, PySCFEngine): geomeTRIC passes coordinates in bohr and takes the energy in
hartree and the gradient in hartree/bohr.
"""

import os
import tempfile
from dataclasses import dataclass, field

import numpy as np

from ...core.progress import ProgressWriter, gradient_norms
from ...core.result import OptimisationStep
from ...core.units import BOHR_IN_ANGSTROM
from .total import QmmmEnergyParts, QmmmModel


@dataclass
class QmmmOptimisation:
    converged: bool
    coordinates: np.ndarray  # every atom, ångström
    steps: list[OptimisationStep] = field(default_factory=list)
    energy: float | None = None
    parts: QmmmEnergyParts | None = None


def _engine_class():
    import geometric.engine

    class QmmmEngine(geometric.engine.Engine):
        def __init__(self, model: QmmmModel, record):
            import geometric.molecule

            molecule = geometric.molecule.Molecule()
            molecule.elem = [model.elements[i] for i in model.movable]
            molecule.xyzs = [model.coordinates[model.movable].copy()]
            super().__init__(molecule)
            self.model = model
            self.record = record
            self.cycle = 0
            # Every evaluation: the movable atoms' coordinates, the energy and its parts.
            self.evaluations: list[tuple[np.ndarray, float, QmmmEnergyParts]] = []

        def calc_new(self, coords, dirname):
            self.cycle += 1
            xyz = np.asarray(coords, dtype=float).reshape(-1, 3) * BOHR_IN_ANGSTROM
            energy, gradient, parts = self.model.energy_and_gradient(xyz)
            self.evaluations.append((xyz, energy, parts))
            self.record(self.cycle, energy, gradient)
            return {"energy": energy, "gradient": gradient.ravel()}

    return QmmmEngine


def optimise_qmmm(model: QmmmModel, progress: ProgressWriter | None = None
                  ) -> QmmmOptimisation:
    """Optimise the movable atoms with geomeTRIC in TRIC coordinates, with the resolved
    opt_convergence thresholds and opt_max_steps. Each step's energy and gradient norms are
    recorded, and written to the progress file when one is given."""
    import geometric.optimize
    from geometric.errors import GeomOptNotConvergedError

    calc = model.resolved.calculation
    convergence = calc.value("opt_convergence")
    steps: list[OptimisationStep] = []

    def record(cycle: int, energy: float, gradient: np.ndarray) -> None:
        rows = gradient.reshape(-1, 3).tolist()
        rms, largest = gradient_norms(rows)
        steps.append(OptimisationStep(step=cycle, energy_hartree=energy,
                                      max_gradient_hartree_per_bohr=largest,
                                      rms_gradient_hartree_per_bohr=rms))
        if progress is not None:
            try:
                progress.optimisation_step(cycle, energy, rows, convergence)
            except Exception as exc:  # progress must never fail the job
                progress.fail(exc)

    engine = _engine_class()(model, record)
    kwargs = dict(convergence)
    kwargs["maxiter"] = calc.value("opt_max_steps")
    log_ini = os.path.join(os.path.dirname(geometric.optimize.__file__), "log.ini")
    if not os.path.exists(log_ini):
        import pyscf.geomopt.geometric_solver as solver

        kwargs["logIni"] = os.path.join(os.path.dirname(solver.__file__), "log.ini")
    converged, final = True, None
    with tempfile.TemporaryDirectory() as folder:
        try:
            trajectory = geometric.optimize.run_optimizer(
                customengine=engine, input=os.path.join(folder, "qmmm"), coordsys="tric",
                **kwargs)
            final = np.asarray(trajectory.xyzs[-1], dtype=float)
        except GeomOptNotConvergedError:
            converged = False
    if not engine.evaluations:  # pragma: no cover - geomeTRIC always evaluates the start
        raise RuntimeError("the optimiser evaluated no structure")
    # The final structure is the one geomeTRIC returns; its energy is the evaluation at those
    # coordinates. A run that did not converge ends at its last evaluation.
    chosen = engine.evaluations[-1]
    if final is not None:
        matches = [e for e in engine.evaluations if np.abs(e[0] - final).max() < 1e-6]
        if matches:
            chosen = matches[-1]
        else:
            energy, _, parts = model.energy_and_gradient(final)
            chosen = (final, energy, parts)
    xyz, energy, parts = chosen
    return QmmmOptimisation(converged=converged, coordinates=model.full_coordinates(xyz),
                            steps=steps, energy=energy, parts=parts)
