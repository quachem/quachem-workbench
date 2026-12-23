from collections.abc import Callable

from ..core.calculation import ResolvedCalculation
from ..core.molecule import Molecule
from ..core.progress import ProgressWriter, Stage, gradient_norms
from ..core.result import OptimisationStep
from .engine import build_scf, to_numpy
from .errors import CalculationFailed


def step_callback(progress: ProgressWriter, calc: ResolvedCalculation,
                  steps: list[OptimisationStep] | None = None,
                  stage: Stage = "optimisation") -> Callable[[dict], None]:
    """The callback for PySCF's geomeTRIC interface, which records each optimisation step in
    `steps` (for the result's trajectory) and in the progress file. The list does not depend
    on the progress file: a step is appended before it is written there.

    PySCF 2.15.1 (pyscf/geomopt/geometric_solver.py, PySCFEngine.calc_new) calls it with
    calc_new's locals() after each energy and gradient evaluation, on the CPU and the GPU paths
    alike: `self` is the engine, whose `cycle` counts the evaluations from 1; `energy` and
    `gradients` (natm x 3, hartree/bohr) are the scanner's results; `g_scanner.converged` says
    whether that SCF converged. A step whose SCF did not converge is not recorded, because the
    optimisation raises there. `stage` names the progress stage of the records: a
    transition-state search and a scan record their steps under their own stages. The callback
    only reads these values and never raises, so it cannot change the optimisation."""
    convergence = calc.value("opt_convergence")

    def record(envs: dict) -> None:
        try:
            if not getattr(envs.get("g_scanner"), "converged", True):
                return
            gradient = to_numpy(envs["gradients"]).reshape(-1, 3).tolist()
            cycle, energy = int(envs["self"].cycle), float(envs["energy"])
            if steps is not None:
                rms, largest = gradient_norms(gradient)
                steps.append(OptimisationStep(step=cycle, energy_hartree=energy,
                                              max_gradient_hartree_per_bohr=largest,
                                              rms_gradient_hartree_per_bohr=rms))
            progress.optimisation_step(cycle, energy, gradient, convergence, stage)
        except Exception as exc:  # progress must never fail the job
            progress.fail(exc)

    return record


def optimise(molecule: Molecule, calc: ResolvedCalculation, device: str,
             progress: ProgressWriter | None = None,
             steps: list[OptimisationStep] | None = None) -> Molecule:
    from pyscf.geomopt.geometric_solver import kernel as geometric_kernel

    mf = build_scf(molecule, calc, device)
    try:
        # assert_convergence=True makes every SCF along the path converge or raise.
        converged, mol_eq = geometric_kernel(
            mf, assert_convergence=True, maxsteps=calc.value("opt_max_steps"),
            callback=step_callback(progress, calc, steps) if progress is not None else None,
            **calc.value("opt_convergence"),
        )
    except RuntimeError as exc:
        # PySCF 2.15.1, pyscf/geomopt/geometric_solver.py: the gradient scanner raises
        # RuntimeError('Nuclear gradients of %s not converged') when an SCF on the path fails.
        if "not converged" in str(exc):
            raise CalculationFailed(
                "scf_not_converged",
                f"The SCF did not converge at a step of the geometry optimisation ({exc}).",
                suggestions=["Increase scf_max_cycle.", "Start from a more reasonable "
                             "structure, for example after a force-field clean-up."],
            ) from exc
        raise
    result = molecule.with_coordinates(mol_eq.atom_coords(unit="Angstrom"))
    if not converged:
        raise CalculationFailed(
            "optimisation_not_converged",
            f"The geometry optimisation did not converge in {calc.value('opt_max_steps')} "
            "steps.",
            suggestions=["Increase opt_max_steps.", "Restart from the last structure, "
                         "which is saved with this failed result."],
            partial_molecule=result,
        )
    return result
